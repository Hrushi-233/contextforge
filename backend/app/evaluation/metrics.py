"""Retrieval and generation metrics (deterministic, no LLM judge required).

Retrieval:  Precision@K, Recall@K, MRR, nDCG@K, latency.
Generation: citation validity/support, abstention correctness, answer relevance
            (lexical), faithfulness (answer⊆ evidence), structured-output
            compliance, latency, token usage, estimated cost.

LLM-judge metrics (answer quality on a 1-5 scale, faithfulness judged by a
model) are intentionally NOT computed here — they require a live provider and
are documented as such in docs/EVALUATION_GUIDE.md.
"""
from __future__ import annotations

import math
import re
from typing import Iterable

_TOKEN_RE = re.compile(r"[a-z0-9]+")
STOPWORDS = {
    "the", "a", "an", "of", "and", "or", "in", "on", "for", "to", "is", "are",
    "was", "were", "be", "been", "with", "that", "this", "these", "those", "as",
    "by", "at", "from", "it", "its", "we", "our", "can", "may", "not", "but",
    "which", "who", "what", "when", "where", "how", "why", "do", "does", "did",
    "has", "have", "had", "if", "then", "than", "into", "also", "you", "your",
}


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall((text or "").lower()) if t not in STOPWORDS]


# --------------------------------------------------------------------------- retrieval


def precision_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    if k <= 0:
        return 0.0
    top = retrieved[:k]
    if not top:
        return 0.0
    return sum(1 for r in top if r in relevant) / k


def recall_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    top = retrieved[:k]
    return sum(1 for r in top if r in relevant) / len(relevant)


def reciprocal_rank(retrieved: list[str], relevant: set[str]) -> float:
    for i, r in enumerate(retrieved, start=1):
        if r in relevant:
            return 1.0 / i
    return 0.0


def ndcg_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    dcg = 0.0
    for i, r in enumerate(retrieved[:k], start=1):
        if r in relevant:
            dcg += 1.0 / math.log2(i + 1)
    ideal_hits = min(len(relevant), k)
    idcg = sum(1.0 / math.log2(i + 1) for i in range(1, ideal_hits + 1))
    return dcg / idcg if idcg > 0 else 0.0


def retrieval_metrics(
    retrieved: Iterable[str], relevant: set[str], k: int, latency_ms: float
) -> dict:
    retrieved = list(retrieved)
    return {
        f"precision_at_{k}": round(precision_at_k(retrieved, relevant, k), 4),
        f"recall_at_{k}": round(recall_at_k(retrieved, relevant, k), 4),
        "mrr": round(reciprocal_rank(retrieved, relevant), 4),
        f"ndcg_at_{k}": round(ndcg_at_k(retrieved, relevant, k), 4),
        "latency_ms": round(latency_ms, 2),
        "retrieved_count": len(retrieved),
        "relevant_count": len(relevant),
    }


def aggregate_retrieval(per_case: list[dict], k: int) -> dict:
    if not per_case:
        return {}
    keys = [f"precision_at_{k}", f"recall_at_{k}", "mrr", f"ndcg_at_{k}", "latency_ms"]
    out = {key: round(sum(c.get(key, 0.0) for c in per_case) / len(per_case), 4) for key in keys}
    out["cases"] = len(per_case)
    return out


# --------------------------------------------------------------------------- generation


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text or "") if len(s.strip()) > 15]


def answer_relevance(answer: str, question: str) -> float:
    """Lexical overlap between answer and question tokens (deterministic proxy)."""
    q = set(tokenize(question))
    a = set(tokenize(answer))
    if not q or not a:
        return 0.0
    return round(len(q & a) / len(q), 4)


def faithfulness(answer: str, evidence_texts: list[str]) -> float:
    """Fraction of answer sentences that are supported by (contained in) evidence.

    Deterministic containment check — an approximation of faithfulness that
    requires no judge model. Sentences labelled 'Interpretation' are excluded
    because they are explicitly not claims about the documents.
    """
    ev = " ".join(evidence_texts).lower()
    ev_tokens = set(tokenize(ev))
    sentences = [s for s in _sentences(answer) if not s.lower().startswith(("interpretation", "suggested"))]
    if not sentences:
        return 0.0
    supported = 0
    for s in sentences:
        tokens = set(tokenize(s))
        if not tokens:
            continue
        overlap = len(tokens & ev_tokens) / len(tokens)
        if overlap >= 0.6:
            supported += 1
    return round(supported / len(sentences), 4)


def citation_metrics(citation_report: dict, expected_cited: bool) -> dict:
    checks = citation_report.get("checks", []) or []
    total = len(checks)
    valid = sum(1 for c in checks if c.get("valid"))
    supported = sum(1 for c in checks if c.get("evidence_support") is True)
    checked_support = sum(1 for c in checks if c.get("evidence_support") is not None)
    return {
        "citation_count": total,
        "citation_validity": round(valid / total, 4) if total else (1.0 if not expected_cited else 0.0),
        "citation_support": (
            round(supported / checked_support, 4) if checked_support else None
        ),
        "invalid_citations": citation_report.get("invalid_count", 0),
        "has_citation": total > 0,
    }


def abstention_correctness(abstained: bool, expected_abstain: bool) -> float:
    return 1.0 if bool(abstained) == bool(expected_abstain) else 0.0


def structured_compliance(answer: str, expected_behavior: str) -> float:
    """Does the answer have the structure the case expects?"""
    if expected_behavior in ("comparison_table_with_citations",):
        return 1.0 if ("|" in answer and answer.count("|") >= 4) or "compare" in answer.lower() else 0.0
    if expected_behavior in ("structured_table_not_reported_for_missing",):
        return 1.0 if "|" in answer else 0.0
    if expected_behavior in ("answer_with_verbatim_quote",):
        return 1.0 if re.search(r'"[^"]{20,}"', answer) or "'" in answer else 0.0
    return 1.0  # plain answers always comply


def evaluate_generation_case(
    *,
    answer: str,
    question: str,
    expected_behavior: str,
    expected_answer: str | None,
    citation_report: dict,
    abstained: bool,
    evidence_texts: list[str],
    latency_ms: float,
    token_usage: dict,
    cost_estimate_usd: float | None,
) -> dict:
    expected_abstain = expected_behavior.startswith("abstain")
    metrics: dict = {
        "answer_relevance": answer_relevance(answer, question),
        "faithfulness": faithfulness(answer, evidence_texts),
        "abstention_correctness": abstention_correctness(abstained, expected_abstain),
        "structured_compliance": structured_compliance(answer, expected_behavior),
        # workflow (retrieval + generation) latency under its own key so it
        # cannot collide with the retrieval-only latency_ms in aggregates
        "workflow_latency_ms": round(latency_ms, 2),
        "input_tokens": (token_usage or {}).get("input", 0),
        "output_tokens": (token_usage or {}).get("output", 0),
        "cost_estimate_usd": cost_estimate_usd,
        "abstained": abstained,
    }
    metrics.update(citation_metrics(citation_report, expected_cited=not expected_abstain))

    if expected_answer:
        needle = expected_answer.lower().replace(",", "")
        present = needle in (answer or "").lower().replace(",", "")
        metrics["expected_answer_present"] = 1.0 if present else 0.0
    if expected_abstain:
        metrics["no_fabrication"] = 1.0 if abstained or "sufficient evidence" in answer.lower() else 0.0
    return metrics


def aggregate_generation(per_case: list[dict]) -> dict:
    if not per_case:
        return {}
    numeric_keys = [
        "answer_relevance", "faithfulness", "abstention_correctness",
        "structured_compliance", "citation_validity", "workflow_latency_ms",
        "input_tokens", "output_tokens",
    ]
    out = {}
    for key in numeric_keys:
        vals = [c[key] for c in per_case if c.get(key) is not None]
        if vals:
            out[key] = round(sum(vals) / len(vals), 4)
    support_vals = [c["citation_support"] for c in per_case if c.get("citation_support") is not None]
    if support_vals:
        out["citation_support"] = round(sum(support_vals) / len(support_vals), 4)
    if any("expected_answer_present" in c for c in per_case):
        vals = [c["expected_answer_present"] for c in per_case if "expected_answer_present" in c]
        out["expected_answer_present"] = round(sum(vals) / len(vals), 4)
    out["cases"] = len(per_case)
    out["cost_estimate_usd"] = round(
        sum(c.get("cost_estimate_usd") or 0.0 for c in per_case), 6
    )
    out["citation_failures"] = sum(c.get("invalid_citations") or 0 for c in per_case)
    return out
