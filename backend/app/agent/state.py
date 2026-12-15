"""Research agent state (LangGraph StateGraph state schema).

State is plain JSON-serialisable data so it can be checkpointed; the heavy
ContextBundle is rebuilt from `evidence` when needed.
"""
from __future__ import annotations

from typing import Any, TypedDict


class ResearchState(TypedDict, total=False):
    # input
    query: str
    workspace_id: int
    user_id: int | None
    conversation_id: int | None
    history: list[dict[str, str]]  # [{role, content}] recent turns
    retrieval_strategy: str
    top_k: int
    document_ids: list[int] | None

    # planning
    intent: str
    rewritten_query: str
    subqueries: list[str]
    plan_notes: list[str]

    # retrieval
    evidence: list[dict[str, Any]]  # serialised EvidenceBlock
    retrieval_meta: dict[str, Any]
    context_text: str
    context_token_count: int
    sufficiency_notes: list[str]

    # generation
    answer: str
    provider: str
    model: str
    prompt_version: str
    tool_calls: list[dict[str, Any]]
    tool_results: list[dict[str, Any]]
    generation_warnings: list[str]
    token_usage: dict[str, int]
    cost_estimate_usd: float | None
    generation_latency_ms: float

    # validation
    citation_report: dict[str, Any]
    abstained: bool
    retry_count: int

    # control
    status: str  # ok | abstained | error
    error: str | None
    notes: list[str]
