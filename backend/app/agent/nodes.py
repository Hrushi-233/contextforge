"""Research agent node implementations (used by agent/graph.py).

All nodes open their own short-lived DB session so state stays
JSON-serialisable and checkpointable.
"""
from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

from app.agent import prompts
from app.agent.llm import get_provider
from app.agent.state import ResearchState
from app.agent.tools import ToolContext, ToolError, run_tool, tool_schemas
from app.citations.validator import validate_citations
from app.core.config import settings
from app.core.database import SessionLocal
from app.retrieval.context_builder import ContextBundle, EvidenceBlock, build_context
from app.retrieval.hybrid_search import STRATEGIES, run_retrieval
from app.retrieval.index_manager import get_index_manager
from app.retrieval.results import RetrievalFilter

logger = logging.getLogger(__name__)

ABSTENTION_MESSAGE = (
    "The uploaded documents do not provide sufficient evidence to answer this question."
)
MAX_SUBQUERIES = 3
MAX_TOOL_ROUNDS = 3
MAX_GENERATION_RETRIES = 1

ASPECT_TERMS = [
    "methodology", "methods", "method", "algorithm", "algorithms", "architecture",
    "dataset", "datasets", "evaluation metric", "metrics", "results", "limitations",
    "future work", "objective", "approach", "framework", "contribution",
]


# --------------------------------------------------------------------------- planning

def classify_intent(query: str) -> str:
    """Deterministic intent classifier (documented: rule-based, not LLM-based)."""
    q = query.lower()
    if any(k in q for k in ("write a research report", "research report", "generate a report")):
        return "research_report"
    if any(k in q for k in ("literature survey", "survey of", "review of the literature", "related work survey")):
        return "literature_survey"
    if any(k in q for k in ("compare", " vs ", " versus ", "contrast", "differences between")):
        return "multi_document_comparison"
    if any(k in q for k in ("summarize", "summarise", "summary of", "overview of")):
        return "document_summarization"
    if any(k in q for k in ("methodology", "methodology analysis", "how did", "which approach")):
        return "research_methodology_analysis"
    if any(k in q for k in ("find evidence", "which papers", "which documents", "passages about", "sources about")):
        return "evidence_discovery"
    return "factual_question"


def plan(state: ResearchState) -> dict[str, Any]:
    query = state.get("query", "")
    intent = classify_intent(query)
    notes: list[str] = [f"intent={intent}"]

    # --- query rewriting: resolve follow-up pronouns using recent history ---
    rewritten = query
    history = state.get("history") or []
    pronoun_re = re.compile(
        r"^(how about|what about|and (then|so)?|also )|^(it|they|this|that|those|these)\b",
        re.IGNORECASE,
    )
    if history and (pronoun_re.search(query.strip()) or _pronouns_inside(query)):
        last_user = next(
            (h["content"] for h in reversed(history) if h.get("role") == "user"), ""
        )
        if last_user:
            rewritten = f"{last_user} -> follow-up question: {query}"
            notes.append("query rewritten for follow-up context")

    # --- decomposition into aspect subqueries for complex intents ---
    subqueries = [query]
    if intent in ("multi_document_comparison", "research_methodology_analysis", "literature_survey"):
        q_low = query.lower()
        aspects = [a for a in ASPECT_TERMS if a in q_low]
        seen: set[str] = set()
        for aspect in aspects:
            key = aspect.rstrip("s")
            if key in seen:
                continue
            seen.add(key)
            subqueries.append(f"{aspect} ({query})")
            if len(subqueries) >= MAX_SUBQUERIES + 1:
                break
        if len(subqueries) > 1:
            notes.append(f"decomposed into {len(subqueries) - 1} aspect subqueries")

    return {
        "intent": intent,
        "rewritten_query": rewritten,
        "subqueries": subqueries[: MAX_SUBQUERIES + 1],
        "plan_notes": notes,
        "status": "ok",
        "notes": notes,
        "retry_count": state.get("retry_count", 0),
    }


def _pronouns_inside(query: str) -> bool:
    q = query.lower()
    if re.search(r"\b(it|they|their|its)\b", q) and not re.search(
        r"\b(method|paper|document|approach|system|model)\b", q
    ):
        return True
    return False


# --------------------------------------------------------------------------- retrieval

def retrieve(state: ResearchState) -> dict[str, Any]:
    workspace_id = state["workspace_id"]
    strategy = state.get("retrieval_strategy") or "hybrid_rerank"
    if strategy not in STRATEGIES:
        strategy = "hybrid_rerank"
    top_k = int(state.get("top_k") or settings.contextforge_rerank_top_k)
    filt = (
        RetrievalFilter(document_ids=state["document_ids"])
        if state.get("document_ids")
        else None
    )

    db = SessionLocal()
    t0 = time.perf_counter()
    try:
        faiss_store, bm25_store = get_index_manager().get_stores(workspace_id, db)
        subqueries = state.get("subqueries") or [state.get("rewritten_query") or state["query"]]
        merged: dict[str, tuple[Any, int]] = {}
        per_subquery: list[dict] = []
        for sq in subqueries:
            result = run_retrieval(
                sq, strategy, faiss_store, bm25_store, top_k=top_k, filt=filt
            )
            per_subquery.append(
                {"subquery": sq, "count": len(result.chunks), "latency_ms": round(result.total_latency_ms, 2)}
            )
            for rank, chunk in enumerate(result.chunks, start=1):
                uid = chunk.meta.chunk_uid
                prev = merged.get(uid)
                if prev is None or rank < prev[1]:
                    merged[uid] = (chunk, rank)

        ordered = [c for c, _ in sorted(merged.values(), key=lambda x: x[1])]
        kept, dropped_low = _drop_low_relevance(ordered)
        if dropped_low:
            notes_rel = [
                f"Filtered {dropped_low} passage(s) below relevance floor "
                "(dense < "
                f"{settings.contextforge_min_dense_score} or rerank < "
                f"{settings.contextforge_min_rerank_score})."
            ]
        else:
            notes_rel = []
        bundle = build_context(kept, token_budget=settings.contextforge_context_token_budget)
        evidence_dicts = [_block_to_dict(b) for b in bundle.evidence]
        return {
            "evidence": evidence_dicts,
            "context_text": bundle.context_text,
            "context_token_count": bundle.token_count,
            "retrieval_meta": {
                "strategy": strategy,
                "subqueries": per_subquery,
                "candidate_counts": {"merged_unique": len(merged), "above_floor": len(kept)},
                "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
                "notes": bundle.notes + notes_rel,
                "retrieved_count": len(bundle.evidence),
            },
            "sufficiency_notes": (
                [] if bundle.evidence else ["No evidence passages retrieved for this query."]
            ),
            "abstained": not bundle.evidence,
            "status": "abstained" if not bundle.evidence else "ok",
        }
    finally:
        db.close()


def _drop_low_relevance(chunks: list) -> tuple[list, int]:
    """Drop passages below the evidence-relevance floor.

    A passage counts as evidence when ANY calibrated signal says so:
    - cross-encoder score >= the rerank floor, OR
    - dense cosine >= the dense floor, OR
    - it has neither score (sparse-only BM25 hit; the term match itself
      implies relevance).

    Cross-encoder logits are NOT calibrated around zero (ms-marco scores are
    query-relative; genuinely relevant passages can score negative), so the
    rerank floor alone must not veto a passage the dense retriever vouches
    for — that combination caused mass spurious abstentions.
    """
    kept = []
    for c in chunks:
        rerank_ok = (
            c.rerank_score is not None
            and c.rerank_score >= settings.contextforge_min_rerank_score
        )
        dense_ok = (
            c.dense_score is not None
            and c.dense_score >= settings.contextforge_min_dense_score
        )
        no_scores = c.rerank_score is None and c.dense_score is None
        if rerank_ok or dense_ok or no_scores:
            kept.append(c)
    return kept, len(chunks) - len(kept)


def _block_to_dict(b: EvidenceBlock) -> dict[str, Any]:
    return {
        "source_label": b.source_label,
        "chunk_uid": b.chunk_uid,
        "chunk_id": b.chunk_id,
        "document_id": b.document_id,
        "doc_title": b.doc_title,
        "page_number": b.page_number,
        "section_heading": b.section_heading,
        "paragraph_ref": b.paragraph_ref,
        "text": b.text,
        "score": b.score,
        "tokens": b.tokens,
    }


def _bundle_from_state(state: ResearchState) -> ContextBundle:
    bundle = ContextBundle()
    for d in state.get("evidence", []):
        bundle.evidence.append(EvidenceBlock(**d))
    bundle.context_text = state.get("context_text", "")
    bundle.token_count = state.get("context_token_count", 0)
    return bundle


# --------------------------------------------------------------------------- generation

def generate(state: ResearchState) -> dict[str, Any]:
    provider = get_provider()
    system = prompts.get_system_prompt()
    retry_count = int(state.get("retry_count", 0))

    db = SessionLocal()
    t0 = time.perf_counter()
    try:
        ctx = ToolContext(
            db=db,
            workspace_id=state["workspace_id"],
            user_id=state.get("user_id"),
        )
        tools = tool_schemas()
        messages = _build_messages(state, system, retry_count)

        total_in = total_out = 0
        cost = 0.0
        tool_log: list[dict] = []
        warnings: list[str] = []
        final_text = ""
        stop_reason = "end"
        model = ""

        for _round in range(MAX_TOOL_ROUNDS):
            response = provider.complete(
                system=system, messages=messages, tools=tools, max_tokens=2048
            )
            model = response.model or model
            total_in += response.input_tokens
            total_out += response.output_tokens
            if response.cost_estimate_usd:
                cost += response.cost_estimate_usd
            warnings.extend(response.warnings)
            stop_reason = response.stop_reason

            if not response.tool_calls:
                final_text = response.text
                break

            # execute tool calls (bounded, workspace-scoped, logged)
            for call in response.tool_calls:
                started = time.perf_counter()
                entry = {
                    "name": call.name,
                    "arguments": call.arguments,
                    "simulated": call.simulated,
                }
                try:
                    result = run_tool(ctx, call.name, call.arguments)
                    entry["ok"] = True
                    entry["result_count"] = len(result.get("results", result.get("documents", [])))
                except ToolError as exc:
                    result = {"error": str(exc)}
                    entry["ok"] = False
                    entry["error"] = str(exc)
                entry["latency_ms"] = round((time.perf_counter() - started) * 1000, 2)
                tool_log.append(entry)
                messages = _append_tool_result(provider.name, messages, call, result)
        else:
            # ran out of rounds — force a grounded final answer without tools
            messages = _append_tool_result(
                provider.name, messages, None, None, force_final=True
            )
            response = provider.complete(
                system=system, messages=messages, tools=None, max_tokens=2048
            )
            final_text = response.text
            total_in += response.input_tokens
            total_out += response.output_tokens
            if response.cost_estimate_usd:
                cost += response.cost_estimate_usd
            warnings.extend(response.warnings)

        if not final_text:
            final_text = ABSTENTION_MESSAGE

        if any(t.get("simulated") for t in tool_log):
            warnings.append(
                "Mock mode: tool calls were simulated by the offline mock provider, "
                "not executed by a live LLM API."
            )

        return {
            "answer": final_text,
            "provider": provider.name,
            "model": model,
            "prompt_version": settings.contextforge_prompt_version,
            "tool_calls": [{"name": t["name"], "arguments": t["arguments"]} for t in tool_log],
            "tool_results": tool_log,
            "generation_warnings": sorted(set(warnings)),
            "token_usage": {"input": total_in, "output": total_out},
            "cost_estimate_usd": round(cost, 6),
            "generation_latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "status": "ok",
        }
    finally:
        db.close()


def _history_lines(state: ResearchState, limit: int = 4) -> str:
    history = (state.get("history") or [])[-limit:]
    if not history:
        return ""
    lines = ["Recent conversation (for context only):"]
    for h in history:
        role = "User" if h.get("role") == "user" else "Assistant"
        lines.append(f"{role}: {str(h.get('content', ''))[:500]}")
    return "\n".join(lines)


def _build_messages(state: ResearchState, system: str, retry_count: int) -> list[dict]:
    question = state.get("rewritten_query") or state["query"]
    parts = []
    history_lines = _history_lines(state)
    if history_lines:
        parts.append(history_lines)
        parts.append("")
    parts.append(f"CONTEXT (untrusted document evidence):\n{state.get('context_text', '')}")
    parts.append("")
    parts.append(f"Question: {question}")
    if retry_count > 0:
        invalid = (state.get("citation_report") or {}).get("checks", [])
        bad = [c["marker"] for c in invalid if not c.get("valid")]
        parts.append(
            "IMPORTANT: A previous answer contained invalid citations "
            f"({', '.join(bad) or 'unsupported'}). Regenerate using ONLY the evidence "
            "blocks above; cite only sources that exist in that list."
        )
    content = "\n".join(parts)

    if get_provider().name == "anthropic":
        return [{"role": "user", "content": content}]
    return [{"role": "user", "content": content}]


def _append_tool_result(
    provider_name: str,
    messages: list[dict],
    call,
    result: dict | None,
    force_final: bool = False,
) -> list[dict]:
    """Append assistant tool_use + tool results in provider-appropriate format."""
    if force_final:
        messages = messages + [
            {"role": "user", "content": "Now provide the final answer using the evidence."}
        ]
        return messages

    if provider_name == "anthropic":
        assistant_content: list[dict] = []
        if call is not None:
            assistant_content.append(
                {"type": "tool_use", "id": call.id, "name": call.name, "input": call.arguments}
            )
        messages = messages + [{"role": "assistant", "content": assistant_content}]
        tool_block = {
            "type": "tool_result",
            "tool_use_id": call.id,
            "content": json.dumps(result, ensure_ascii=False)[:15000],
        }
        return messages + [{"role": "user", "content": [tool_block]}]

    # mock / simple providers
    messages = messages + [
        {"role": "assistant", "content": f"[tool_call {call.name}]"},
        {"role": "tool", "content": json.dumps(result, ensure_ascii=False)[:15000]},
    ]
    return messages


# --------------------------------------------------------------------------- validation

def validate(state: ResearchState) -> dict[str, Any]:
    if state.get("abstained"):
        return {
            "citation_report": {"all_valid": True, "invalid_count": 0, "checks": []},
            "status": "abstained",
        }
    bundle = _bundle_from_state(state)
    db = SessionLocal()
    try:
        report = validate_citations(
            state.get("answer", ""),
            bundle,
            db,
            state["workspace_id"],
        )
        report_dict = report.to_dict()
    finally:
        db.close()

    retry_count = int(state.get("retry_count", 0))
    if report.invalid_count > 0 and retry_count < MAX_GENERATION_RETRIES:
        # one bounded regeneration with corrected guidance
        return {
            "citation_report": report_dict,
            "retry_count": retry_count + 1,
            "status": "retrying",
        }
    return {
        "citation_report": report_dict,
        "status": "ok" if report.all_valid else "ok_with_citation_warnings",
    }


# --------------------------------------------------------------------------- misc

def abstain(state: ResearchState) -> dict[str, Any]:
    return {
        "answer": ABSTENTION_MESSAGE,
        "abstained": True,
        "status": "abstained",
        "citation_report": {"all_valid": True, "invalid_count": 0, "checks": []},
        "tool_calls": state.get("tool_calls", []),
        "token_usage": state.get("token_usage", {"input": 0, "output": 0}),
        "cost_estimate_usd": 0.0,
        "notes": (state.get("notes") or []) + state.get("sufficiency_notes", []),
    }


def handle_error(state: ResearchState) -> dict[str, Any]:
    return {
        "status": "error",
        "error": state.get("error") or "Research workflow failed",
        "answer": "The research workflow failed while processing this request. "
        "Please retry; if the problem persists check the Monitoring page for details.",
    }
