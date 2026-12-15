"""Research chat, retrieval lab and comparison endpoints."""
from __future__ import annotations

import json
import logging
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_workspace_membership
from app.core.database import get_db
from app.core.config import settings
from app.agent.graph import run_research
from app.agent.llm import provider_status
from app.models.auth import User, WorkspaceMember
from app.models.documents import Document
from app.models.monitoring import ExecutionTrace
from app.models.research import Citation, Conversation, Message
from app.retrieval.hybrid_search import STRATEGIES, run_retrieval
from app.retrieval.index_manager import get_index_manager
from app.retrieval.results import RetrievalFilter
from app.services.ratelimit import rate_limit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/workspaces/{workspace_id}", tags=["research"])


# --------------------------------------------------------------------------- schemas


class ConversationCreate(BaseModel):
    title: str = Field(default="New research chat", max_length=512)


class QueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=8000)
    conversation_id: int | None = None
    retrieval_strategy: str = "hybrid_rerank"
    top_k: int | None = Field(default=None, ge=1, le=50)
    document_ids: list[int] | None = None


class RetrievalRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    strategy: str = "hybrid_rerank"
    top_k: int = Field(default=5, ge=1, le=50)
    dense_candidates: int | None = Field(default=None, ge=1, le=200)
    sparse_candidates: int | None = Field(default=None, ge=1, le=200)
    fused_candidates: int | None = Field(default=None, ge=1, le=200)
    document_ids: list[int] | None = None
    year_from: int | None = None
    year_to: int | None = None
    doc_types: list[str] | None = None


# --------------------------------------------------------------------------- conversations


@router.post("/conversations", status_code=status.HTTP_201_CREATED)
def create_conversation(
    workspace_id: int,
    payload: ConversationCreate,
    member: WorkspaceMember = Depends(get_workspace_membership),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = Conversation(workspace_id=workspace_id, user_id=user.id, title=payload.title)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return _conv_out(conv)


@router.get("/conversations")
def list_conversations(
    workspace_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    convs = (
        db.query(Conversation)
        .filter(Conversation.workspace_id == workspace_id, Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc())
        .limit(100)
        .all()
    )
    return [_conv_out(c) for c in convs]


def _conv_out(conv: Conversation) -> dict:
    return {
        "id": conv.id,
        "workspace_id": conv.workspace_id,
        "title": conv.title,
        "created_at": conv.created_at.isoformat() if conv.created_at else None,
        "updated_at": conv.updated_at.isoformat() if conv.updated_at else None,
    }


@router.get("/conversations/{conversation_id}/messages")
def list_messages(
    workspace_id: int,
    conversation_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = _get_conv(workspace_id, conversation_id, user, db)
    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.id)
        .all()
    )
    out = []
    for m in messages:
        citations = (
            db.query(Citation).filter(Citation.message_id == m.id).order_by(Citation.id).all()
        )
        out.append(_message_out(m, citations))
    return {"conversation": _conv_out(conv), "messages": out}


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    workspace_id: int,
    conversation_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = _get_conv(workspace_id, conversation_id, user, db)
    db.delete(conv)
    db.commit()
    return {"ok": True, "message": "Conversation deleted"}


def _get_conv(workspace_id: int, conversation_id: int, user: User, db: Session) -> Conversation:
    conv = db.get(Conversation, conversation_id)
    if conv is None or conv.workspace_id != workspace_id or conv.user_id != user.id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv


def _message_out(m: Message, citations: list[Citation]) -> dict:
    return {
        "id": m.id,
        "role": m.role,
        "content": m.content,
        "provider": m.provider,
        "model": m.model,
        "prompt_version": m.prompt_version,
        "workflow": m.workflow,
        "retrieval_strategy": m.retrieval_strategy,
        "retrieved_count": m.retrieved_count,
        "context_size": m.context_size,
        "latency_ms": m.latency_ms,
        "token_usage": m.token_usage,
        "cost_estimate_usd": m.cost_estimate_usd,
        "abstained": bool(m.abstained),
        "trace_id": m.trace_id,
        "created_at": m.created_at.isoformat() if m.created_at else None,
        "citations": [
            {
                "id": c.id,
                "source_label": c.source_label,
                "document_id": c.document_id,
                "chunk_id": c.chunk_id,
                "page_number": c.page_number,
                "section_heading": c.section_heading,
                "quote": c.quote,
                "is_valid": c.is_valid,
                "validation_notes": c.validation_notes,
            }
            for c in citations
        ],
    }


# --------------------------------------------------------------------------- research query


@router.post("/query")
def research_query(
    workspace_id: int,
    payload: QueryRequest,
    request: Request,
    member: WorkspaceMember = Depends(get_workspace_membership),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Run the LangGraph research workflow and persist the full exchange."""
    rate_limit(request, bucket="query", limit=60)
    if payload.retrieval_strategy not in STRATEGIES:
        raise HTTPException(
            status_code=400,
            detail=f"strategy must be one of {list(STRATEGIES)}",
        )

    conv = None
    if payload.conversation_id is not None:
        conv = _get_conv(workspace_id, payload.conversation_id, user, db)
    else:
        title = payload.query[:60] + ("…" if len(payload.query) > 60 else "")
        conv = Conversation(workspace_id=workspace_id, user_id=user.id, title=title)
        db.add(conv)
        db.commit()
        db.refresh(conv)

    # history for query rewriting / context
    history_rows = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id, Message.role.in_(["user", "assistant"]))
        .order_by(Message.id.desc())
        .limit(6)
        .all()
    )
    history = [
        {"role": m.role, "content": m.content}
        for m in reversed(history_rows)
    ]

    user_msg = Message(conversation_id=conv.id, role="user", content=payload.query)
    db.add(user_msg)
    db.commit()

    trace_id = uuid.uuid4().hex[:16]
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    t0 = time.perf_counter()

    final = run_research(
        query=payload.query,
        workspace_id=workspace_id,
        user_id=user.id,
        conversation_id=conv.id,
        history=history,
        retrieval_strategy=payload.retrieval_strategy,
        top_k=payload.top_k,
        document_ids=payload.document_ids,
    )

    latency_ms = int((time.perf_counter() - t0) * 1000)
    status_value = final.get("status", "ok")
    if status_value == "error":
        db.rollback()
        assistant = Message(
            conversation_id=conv.id,
            role="assistant",
            content=final.get("answer") or "Workflow error.",
            provider=provider_status()["effective_provider"],
            prompt_version=settings.contextforge_prompt_version,
            workflow="research_agent",
            retrieval_strategy=payload.retrieval_strategy,
            latency_ms=latency_ms,
            trace_id=trace_id,
        )
        db.add(assistant)
        db.commit()
        _write_trace(db, request_id, trace_id, conv, user, workspace_id, final, latency_ms, status_value)
        db.commit()
        raise HTTPException(status_code=500, detail=final.get("error") or "Research workflow failed")

    answer = final.get("answer", "")
    citation_report = final.get("citation_report") or {}
    evidence = final.get("evidence") or []

    assistant = Message(
        conversation_id=conv.id,
        role="assistant",
        content=answer,
        provider=final.get("provider"),
        model=final.get("model"),
        prompt_version=final.get("prompt_version"),
        workflow="research_agent",
        retrieval_strategy=(final.get("retrieval_meta") or {}).get("strategy"),
        retrieved_count=len(evidence),
        context_size=final.get("context_token_count"),
        latency_ms=latency_ms,
        token_usage=final.get("token_usage"),
        cost_estimate_usd=final.get("cost_estimate_usd"),
        abstained=1 if final.get("abstained") else 0,
        trace_id=trace_id,
    )
    db.add(assistant)
    db.flush()

    validity_by_label = {
        c.get("marker", "").replace("Source", "").strip(): c
        for c in citation_report.get("checks", [])
    }
    for ev in evidence:
        label = ev.get("source_label", "")
        key = label.replace("Source", "").strip()
        check = validity_by_label.get(key)
        db.add(
            Citation(
                message_id=assistant.id,
                source_label=label,
                document_id=ev.get("document_id"),
                chunk_id=ev.get("chunk_id"),
                page_number=ev.get("page_number"),
                section_heading=ev.get("section_heading"),
                quote=(ev.get("text") or "")[:500],
                score=ev.get("score"),
                is_valid=(None if check is None else int(bool(check.get("valid")))),
                validation_notes=(
                    "; ".join(check.get("notes", [])) if check else "not validated"
                ),
            )
        )
    from app.models.auth import utcnow as _utcnow

    conv.updated_at = _utcnow()  # bump conversation ordering
    db.commit()

    _write_trace(db, request_id, trace_id, conv, user, workspace_id, final, latency_ms, status_value)
    db.commit()

    db.refresh(assistant)
    citations = db.query(Citation).filter(Citation.message_id == assistant.id).all()

    return {
        "conversation": _conv_out(conv),
        "message": _message_out(assistant, citations),
        "intent": final.get("intent"),
        "plan_notes": final.get("plan_notes", []),
        "retrieval": final.get("retrieval_meta", {}),
        "context_notes": final.get("retrieval_meta", {}).get("notes", []),
        "citation_report": citation_report,
        "tool_calls": final.get("tool_calls", []),
        "generation_warnings": final.get("generation_warnings", []),
        "sufficiency_notes": final.get("sufficiency_notes", []),
        "evidence": evidence,
        "abstained": bool(final.get("abstained")),
        "workflow_latency_ms": final.get("workflow_latency_ms"),
        "provider": provider_status(),
    }


def _write_trace(
    db: Session,
    request_id: str,
    trace_id: str,
    conv: Conversation,
    user: User,
    workspace_id: int,
    final: dict,
    latency_ms: int,
    status_value: str,
) -> None:
    retrieval_meta = final.get("retrieval_meta") or {}
    tool_results = final.get("tool_results") or []
    db.add(
        ExecutionTrace(
            request_id=request_id,
            trace_id=trace_id,
            conversation_id=conv.id,
            user_id=user.id,
            workspace_id=workspace_id,
            workflow="research_agent",
            provider=final.get("provider"),
            model=final.get("model"),
            prompt_version=final.get("prompt_version"),
            retrieval_strategy=retrieval_meta.get("strategy"),
            retrieved_count=retrieval_meta.get("retrieved_count"),
            context_size=final.get("context_token_count"),
            tool_calls=[{"name": t.get("name"), "ok": t.get("ok")} for t in tool_results],
            tool_latencies_ms={
                t.get("name", "?"): t.get("latency_ms") for t in tool_results
            },
            latency_ms=latency_ms,
            token_usage=final.get("token_usage"),
            cost_estimate_usd=final.get("cost_estimate_usd"),
            citation_failures=(final.get("citation_report") or {}).get("invalid_count", 0),
            status="ok" if status_value in ("ok", "abstained", "ok_with_citation_warnings") else "error",
            error=final.get("error"),
        )
    )


# --------------------------------------------------------------------------- retrieval lab


@router.post("/retrieval")
def retrieval_lab(
    workspace_id: int,
    payload: RetrievalRequest,
    request: Request,
    member: WorkspaceMember = Depends(get_workspace_membership),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Stateless retrieval experiment: returns raw candidates + all stage scores."""
    rate_limit(request, bucket="retrieval", limit=120)
    if payload.strategy not in STRATEGIES:
        raise HTTPException(status_code=400, detail=f"strategy must be one of {list(STRATEGIES)}")
    filt = RetrievalFilter(
        document_ids=payload.document_ids,
        year_from=payload.year_from,
        year_to=payload.year_to,
        doc_types=payload.doc_types,
    )
    faiss_store, bm25_store = get_index_manager().get_stores(workspace_id, db)
    result = run_retrieval(
        payload.query,
        payload.strategy,
        faiss_store,
        bm25_store,
        top_k=payload.top_k,
        dense_candidates=payload.dense_candidates,
        sparse_candidates=payload.sparse_candidates,
        fused_candidates=payload.fused_candidates,
        filt=filt,
    )
    out = result.to_dict()
    out["index_stats"] = get_index_manager().stats(workspace_id, db)
    out["provider"] = provider_status()
    return out


@router.get("/retrieval/strategies")
def retrieval_strategies(
    workspace_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
):
    return {
        "strategies": [
            {"id": "dense", "label": "A — Dense (FAISS)", "description": "Sentence-Transformer cosine similarity only."},
            {"id": "sparse", "label": "B — Sparse (BM25)", "description": "Keyword/term frequency retrieval."},
            {"id": "hybrid", "label": "C — Hybrid (RRF)", "description": "FAISS + BM25 fused with Reciprocal Rank Fusion."},
            {"id": "hybrid_rerank", "label": "D — Hybrid + Rerank", "description": "RRF candidates re-scored by a cross-encoder."},
        ],
        "defaults": {
            "dense_candidates": settings.contextforge_dense_candidates,
            "sparse_candidates": settings.contextforge_sparse_candidates,
            "fused_candidates": settings.contextforge_fused_candidates,
            "rerank_top_k": settings.contextforge_rerank_top_k,
        },
    }
