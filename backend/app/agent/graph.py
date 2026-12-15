"""LangGraph research workflow.

    START → plan → retrieve → [abstain | generate] → validate → (retry once) → END

Bounded by construction: ≤3 tool rounds per generation, ≤1 citation-retry,
deterministic routing, and every node wrapped with error handling so a single
node failure ends the run with `status=error` instead of hanging.
"""
from __future__ import annotations

import logging
import time
from typing import Any, Callable

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from app.agent import nodes
from app.agent.state import ResearchState

logger = logging.getLogger(__name__)

_checkpointer = MemorySaver()


def _safe(fn: Callable[[ResearchState], dict]) -> Callable[[ResearchState], dict]:
    def wrapper(state: ResearchState) -> dict:
        try:
            return fn(state)
        except Exception as exc:  # node-level containment
            logger.exception("Research node %s failed", fn.__name__)
            return {
                "status": "error",
                "error": f"{fn.__name__}: {exc}",
                "notes": (state.get("notes") or []) + [f"error in {fn.__name__}"],
            }

    wrapper.__name__ = f"safe_{fn.__name__}"
    return wrapper


def _route_after_retrieve(state: ResearchState) -> str:
    if state.get("status") == "error":
        return "error"
    if state.get("abstained") or not state.get("evidence"):
        return "abstain"
    return "generate"


def _route_after_validate(state: ResearchState) -> str:
    if state.get("status") == "error":
        return "error"
    if state.get("status") == "retrying":
        return "generate"
    return "end"


def build_graph():
    g = StateGraph(ResearchState)
    g.add_node("plan", _safe(nodes.plan))
    g.add_node("retrieve", _safe(nodes.retrieve))
    g.add_node("generate", _safe(nodes.generate))
    g.add_node("validate", _safe(nodes.validate))
    g.add_node("abstain", _safe(nodes.abstain))
    g.add_node("error", _safe(nodes.handle_error))

    g.add_edge(START, "plan")
    g.add_edge("plan", "retrieve")
    g.add_conditional_edges(
        "retrieve",
        _route_after_retrieve,
        {"abstain": "abstain", "generate": "generate", "error": "error"},
    )
    g.add_edge("generate", "validate")
    g.add_conditional_edges(
        "validate",
        _route_after_validate,
        {"generate": "generate", "end": END, "error": "error"},
    )
    g.add_edge("abstain", END)
    g.add_edge("error", END)
    return g.compile(checkpointer=_checkpointer)


_graph = None


def get_graph():
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph


def run_research(
    *,
    query: str,
    workspace_id: int,
    user_id: int | None = None,
    conversation_id: int | None = None,
    history: list[dict[str, str]] | None = None,
    retrieval_strategy: str = "hybrid_rerank",
    top_k: int | None = None,
    document_ids: list[int] | None = None,
) -> dict[str, Any]:
    """Execute the research workflow and return the final serialisable state."""
    initial: ResearchState = {
        "query": query,
        "workspace_id": workspace_id,
        "user_id": user_id,
        "conversation_id": conversation_id,
        "history": history or [],
        "retrieval_strategy": retrieval_strategy,
        "top_k": top_k or 0,
        "document_ids": document_ids,
        "retry_count": 0,
        "notes": [],
        "status": "ok",
        "error": None,
        "abstained": False,
        "tool_calls": [],
        "tool_results": [],
        "generation_warnings": [],
        "evidence": [],
        "subqueries": [],
    }
    t0 = time.perf_counter()
    config = {
        "configurable": {
            "thread_id": f"conversation-{conversation_id}" if conversation_id else f"adhoc-{workspace_id}-{int(t0 * 1000)}"
        },
        "recursion_limit": 30,
    }
    final_state = get_graph().invoke(initial, config)
    final_state = dict(final_state)
    final_state["workflow_latency_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    return final_state
