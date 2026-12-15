"""LLM provider abstraction.

`mock`   — deterministic, offline, extractive answerer. Clearly labelled
           `provider=mock` in every response, trace and UI badge. Never
           presented as a real API execution.
`anthropic` — Claude via the official SDK with NATIVE tool calling.

Add a provider by implementing `LLMProvider.complete()` and registering it
in PROVIDERS — no application code changes needed elsewhere.
"""
from __future__ import annotations

import logging
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.core.config import settings

logger = logging.getLogger(__name__)

# Pricing assumptions ($ per 1M tokens) — ESTIMATES only, override with env vars.
# Sources: Anthropic public pricing pages. Update when prices change.
PRICING_PER_MTOK = {
    "claude-sonnet-4-5": (3.0, 15.0),
    "claude-sonnet-4-20250514": (3.0, 15.0),
    "claude-3-5-sonnet-latest": (3.0, 15.0),
    "claude-haiku-4-5": (1.0, 5.0),
    "claude-opus-4-1": (15.0, 75.0),
}


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]
    simulated: bool = False  # True only in mock mode


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    provider: str = "mock"
    model: str = ""
    prompt_version: str = "v1"
    stop_reason: str = "end"
    input_tokens: int = 0
    output_tokens: int = 0
    cost_estimate_usd: float | None = None
    latency_ms: float = 0.0
    warnings: list[str] = field(default_factory=list)


class LLMProvider(Protocol):
    name: str

    def complete(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 2048,
    ) -> LLMResponse: ...


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float | None:
    pricing = PRICING_PER_MTOK.get(model)
    if pricing is None:
        return None
    return round((input_tokens * pricing[0] + output_tokens * pricing[1]) / 1_000_000, 6)


# --------------------------------------------------------------------------- mock


class MockProvider:
    """Deterministic offline provider.

    - No network, no credentials, no fabricated 'API' behaviour.
    - When tools are supplied it emits clearly-flagged *simulated* tool calls
      (ToolCall.simulated=True) so the agent loop can be exercised offline;
      the API response always carries provider="mock".
    """

    name = "mock"

    def complete(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        t0 = time.perf_counter()
        user_text = _last_user_text(messages)
        evidence = _extract_evidence(system, messages)

        # --- one simulated tool-call round for discovery questions ---
        if tools and _should_call_tool(user_text) and not _has_tool_results(messages):
            tool = tools[0]
            args = _mock_tool_args(tool, user_text)
            return LLMResponse(
                text="",
                tool_calls=[
                    ToolCall(
                        id="mock-call-1",
                        name=tool["name"],
                        arguments=args,
                        simulated=True,
                    )
                ],
                provider="mock",
                model="mock-llm-v1",
                prompt_version=settings.contextforge_prompt_version,
                stop_reason="tool_use",
                latency_ms=(time.perf_counter() - t0) * 1000,
                warnings=["Mock mode: tool call simulated, not a real provider execution."],
            )

        answer, warnings = _mock_answer(user_text, evidence, system)
        input_tokens = _approx_tokens(system) + sum(_approx_tokens(str(m)) for m in messages)
        output_tokens = _approx_tokens(answer)
        return LLMResponse(
            text=answer,
            provider="mock",
            model="mock-llm-v1",
            prompt_version=settings.contextforge_prompt_version,
            stop_reason="end",
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_estimate_usd=0.0,
            latency_ms=(time.perf_counter() - t0) * 1000,
            warnings=warnings,
        )


def _last_user_text(messages: list[dict[str, Any]]) -> str:
    for m in reversed(messages):
        if m.get("role") == "user":
            content = m.get("content", "")
            return content if isinstance(content, str) else str(content)
    return ""


def _approx_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)


_EVIDENCE_RE = re.compile(
    r'<evidence id="(Source \d+)" document_id="(\d+)" title="([^"]*)"[^>]*>(.*?)</evidence>',
    re.DOTALL,
)


def _extract_evidence(system: str, messages: list[dict[str, Any]]) -> list[dict[str, str]]:
    blob = system + "\n" + "\n".join(
        str(m.get("content", "")) for m in messages if m.get("role") == "user"
    )
    out = []
    for m in _EVIDENCE_RE.finditer(blob):
        out.append(
            {"label": m.group(1), "document_id": m.group(2), "title": m.group(3),
             "text": m.group(4).strip()}
        )
    return out


def _has_tool_results(messages: list[dict[str, Any]]) -> bool:
    return any(m.get("role") == "tool" for m in messages)


def _should_call_tool(text: str) -> bool:
    low = text.lower()
    return any(
        k in low
        for k in ("list documents", "what documents", "show documents", "which papers")
    )


def _mock_tool_args(tool: dict[str, Any], user_text: str) -> dict[str, Any]:
    schema = tool.get("input_schema", {}) or tool.get("args_schema", {})
    props = schema.get("properties", {}) if isinstance(schema, dict) else {}
    args: dict[str, Any] = {}
    for key, spec in props.items():
        if key in ("query", "search_query"):
            args[key] = user_text
        elif spec.get("type") == "integer":
            args[key] = 5
        elif spec.get("type") == "array":
            args[key] = []
        elif spec.get("type") == "string":
            args[key] = ""
    return args


_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")


def _mock_answer(
    question: str, evidence: list[dict[str, str]], system: str
) -> tuple[str, list[str]]:
    warnings: list[str] = ["Mock mode: deterministic extractive answer, no LLM API was called."]
    q_terms = {
        t for t in re.findall(r"[a-z0-9]+", question.lower()) if len(t) > 2
    } - {"what", "how", "the", "are", "does", "this", "that", "for", "and"}

    if not evidence:
        return (
            "The uploaded documents do not provide sufficient evidence to answer this "
            "question. [No supporting sources]"
        ), warnings

    scored: list[tuple[float, dict[str, str], str]] = []
    for ev in evidence:
        best_sent, best_score = "", 0.0
        for sent in _SENT_SPLIT.split(ev["text"]):
            terms = set(re.findall(r"[a-z0-9]+", sent.lower()))
            score = len(q_terms & terms) / (len(q_terms) or 1)
            if score > best_score:
                best_sent, best_score = sent, score
        if best_sent:
            scored.append((best_score, ev, best_sent))
    scored.sort(key=lambda x: -x[0])
    top = scored[:3]
    if not top or top[0][0] == 0.0:
        return (
            "The uploaded documents do not provide sufficient evidence to answer this "
            "question."
        ), warnings
    # require at least 2 query terms (or half the query) to appear in the sentence
    min_matches = 2 if len(q_terms) >= 3 else 1
    top = [t for t in top if round(t[0] * max(len(q_terms), 1)) >= min_matches][:3]
    if not top:
        return (
            "The uploaded documents do not provide sufficient evidence to answer this "
            "question."
        ), warnings

    lines = [(ev, sent.strip()) for _score, ev, sent in top]
    answer = "Based on the retrieved evidence:\n\n"
    for i, (ev, sent) in enumerate(lines, start=1):
        answer += f"{sent.rstrip()} [{ev['label']}]\n\n"
    answer += (
        "_Sources: "
        + "; ".join(
            f"{ev['label']} — {ev['title']}" for ev, _ in lines
        )
        + "_"
    )
    return answer, warnings


# --------------------------------------------------------------------------- anthropic


class AnthropicProvider:
    name = "anthropic"

    def __init__(self) -> None:
        from anthropic import Anthropic

        self._client = Anthropic(api_key=settings.anthropic_api_key)
        self._model = settings.contextforge_anthropic_model

    def complete(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        t0 = time.perf_counter()
        kwargs: dict[str, Any] = {
            "model": self._model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = tools
        response = self._client.messages.create(**kwargs)

        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []
        for block in response.content:
            btype = getattr(block, "type", None)
            if btype == "text":
                text_parts.append(block.text)
            elif btype == "tool_use":
                tool_calls.append(
                    ToolCall(id=block.id, name=block.name, arguments=dict(block.input))
                )
        usage = response.usage
        in_tok = int(getattr(usage, "input_tokens", 0) or 0)
        out_tok = int(getattr(usage, "output_tokens", 0) or 0)
        return LLMResponse(
            text="".join(text_parts).strip(),
            tool_calls=tool_calls,
            provider=self.name,
            model=self._model,
            prompt_version=settings.contextforge_prompt_version,
            stop_reason=str(getattr(response, "stop_reason", "end") or "end"),
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_estimate_usd=estimate_cost(self._model, in_tok, out_tok),
            latency_ms=(time.perf_counter() - t0) * 1000,
        )


_PROVIDERS: dict[str, Any] = {"mock": MockProvider, "anthropic": AnthropicProvider}
_provider_instance: LLMProvider | None = None


def get_provider() -> LLMProvider:
    """Cached provider resolved from config (falls back to mock without a key)."""
    global _provider_instance
    provider_id = settings.effective_llm_provider
    if _provider_instance is not None and _provider_instance.name == provider_id:
        return _provider_instance
    if provider_id == "anthropic" and not settings.anthropic_api_key:
        provider_id = "mock"
    _provider_instance = _PROVIDERS[provider_id]()
    return _provider_instance


def reset_provider() -> None:
    global _provider_instance
    _provider_instance = None


def provider_status() -> dict[str, Any]:
    configured = settings.contextforge_llm_provider.lower().strip()
    has_key = bool(settings.anthropic_api_key or os.getenv("ANTHROPIC_API_KEY"))
    effective = settings.effective_llm_provider
    return {
        "configured_provider": configured,
        "effective_provider": effective,
        "live_credentials": has_key,
        "model": settings.contextforge_anthropic_model if effective == "anthropic" else "mock-llm-v1",
        "mock": effective == "mock",
        "note": (
            "Mock mode: answers are deterministic and extractive; no external LLM API is used."
            if effective == "mock"
            else "Live mode: selected evidence passages are transmitted to the configured "
            "LLM provider (Anthropic)."
        ),
    }
