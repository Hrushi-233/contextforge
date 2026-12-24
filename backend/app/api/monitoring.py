"""Monitoring, observability, dashboard stats and user feedback."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_workspace_membership
from app.core.database import get_db
from app.models.auth import User, WorkspaceMember
from app.models.documents import Document, DocumentChunk, DocumentStatus
from app.models.evaluation import EvaluationRun
from app.models.monitoring import ExecutionTrace, UserFeedback
from app.models.research import Conversation, LiteratureSurvey, Message, ResearchReport

router = APIRouter(prefix="/api/workspaces/{workspace_id}", tags=["monitoring"])


# --------------------------------------------------------------------------- dashboard


@router.get("/dashboard")
def dashboard(
    workspace_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Real application counters (no fabricated values)."""
    ws = lambda model: getattr(model, "workspace_id") == workspace_id  # noqa: E731

    total_docs = db.query(func.count(Document.id)).filter(ws(Document)).scalar() or 0
    processed_docs = (
        db.query(func.count(Document.id))
        .filter(ws(Document), Document.status == DocumentStatus.processed)
        .scalar()
        or 0
    )
    chunks = db.query(func.count(DocumentChunk.id)).filter(ws(DocumentChunk)).scalar() or 0
    conversations = db.query(func.count(Conversation.id)).filter(ws(Conversation)).scalar() or 0
    messages = (
        db.query(func.count(Message.id))
        .join(Conversation, Conversation.id == Message.conversation_id)
        .filter(ws(Conversation), Message.role == "assistant")
        .scalar()
        or 0
    )
    surveys = db.query(func.count(LiteratureSurvey.id)).filter(ws(LiteratureSurvey)).scalar() or 0
    reports = db.query(func.count(ResearchReport.id)).filter(ws(ResearchReport)).scalar() or 0
    eval_runs = (
        db.query(func.count(EvaluationRun.id)).filter(ws(EvaluationRun)).scalar() or 0
    )

    recent = (
        db.query(ExecutionTrace)
        .filter(ws(ExecutionTrace))
        .order_by(ExecutionTrace.created_at.desc())
        .limit(10)
        .all()
    )
    last_activity = []
    for t in recent:
        last_activity.append(
            {
                "kind": t.workflow or "request",
                "status": t.status,
                "latency_ms": t.latency_ms,
                "strategy": t.retrieval_strategy,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "citation_failures": t.citation_failures,
            }
        )

    return {
        "total_documents": total_docs,
        "processed_documents": processed_docs,
        "indexed_chunks": chunks,
        "research_conversations": conversations,
        "assistant_messages": messages,
        "generated_surveys": surveys,
        "generated_reports": reports,
        "evaluation_runs": eval_runs,
        "recent_activity": last_activity,
    }


# --------------------------------------------------------------------------- traces


@router.get("/traces")
def list_traces(
    workspace_id: int,
    page: int = 1,
    page_size: int = 25,
    workflow: str | None = None,
    status_filter: str | None = None,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    q = db.query(ExecutionTrace).filter(ExecutionTrace.workspace_id == workspace_id)
    if workflow:
        q = q.filter(ExecutionTrace.workflow == workflow)
    if status_filter:
        q = q.filter(ExecutionTrace.status == status_filter)
    total = q.count()
    rows = (
        q.order_by(ExecutionTrace.created_at.desc())
        .offset(max(0, page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": t.id,
                "request_id": t.request_id,
                "trace_id": t.trace_id,
                "conversation_id": t.conversation_id,
                "workflow": t.workflow,
                "provider": t.provider,
                "model": t.model,
                "prompt_version": t.prompt_version,
                "retrieval_strategy": t.retrieval_strategy,
                "retrieved_count": t.retrieved_count,
                "context_size": t.context_size,
                "tool_calls": t.tool_calls,
                "tool_latencies_ms": t.tool_latencies_ms,
                "latency_ms": t.latency_ms,
                "token_usage": t.token_usage,
                "cost_estimate_usd": t.cost_estimate_usd,
                "citation_failures": t.citation_failures,
                "status": t.status,
                "error": t.error,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in rows
        ],
    }


@router.get("/monitoring/summary")
def monitoring_summary(
    workspace_id: int,
    days: int = 7,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    since = datetime.now(timezone.utc) - timedelta(days=max(1, min(days, 90)))
    q = db.query(ExecutionTrace).filter(
        ExecutionTrace.workspace_id == workspace_id, ExecutionTrace.created_at >= since
    )
    rows = q.all()
    latencies = [t.latency_ms for t in rows if t.latency_ms is not None]
    tokens_in = sum((t.token_usage or {}).get("input", 0) for t in rows)
    tokens_out = sum((t.token_usage or {}).get("output", 0) for t in rows)
    cost = sum(t.cost_estimate_usd or 0.0 for t in rows)
    by_strategy: dict[str, int] = {}
    by_prompt: dict[str, int] = {}
    for t in rows:
        by_strategy[t.retrieval_strategy or "unknown"] = (
            by_strategy.get(t.retrieval_strategy or "unknown", 0) + 1
        )
        by_prompt[t.prompt_version or "unknown"] = by_prompt.get(t.prompt_version or "unknown", 0) + 1

    return {
        "window_days": max(1, min(days, 90)),
        "requests": len(rows),
        "errors": sum(1 for t in rows if t.status == "error"),
        "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
        "p95_latency_ms": sorted(latencies)[int(len(latencies) * 0.95)] if latencies else None,
        "total_tokens": {"input": tokens_in, "output": tokens_out},
        "cost_estimate_usd": round(cost, 6),
        "cost_note": "Estimate based on configured provider list prices; not a bill.",
        "citation_failures": sum(t.citation_failures or 0 for t in rows),
        "retrieval_strategy_breakdown": by_strategy,
        "prompt_version_breakdown": by_prompt,
        "avg_retrieved_count": round(
            sum(t.retrieved_count for t in rows if t.retrieved_count is not None)
            / max(1, sum(1 for t in rows if t.retrieved_count is not None)),
            2,
        ),
    }


# --------------------------------------------------------------------------- feedback


class FeedbackIn(BaseModel):
    category: str = Field(default="general", max_length=64)
    answer_usefulness: int | None = Field(default=None, ge=1, le=5)
    citation_usefulness: int | None = Field(default=None, ge=1, le=5)
    retrieval_relevance: int | None = Field(default=None, ge=1, le=5)
    ease_of_use: int | None = Field(default=None, ge=1, le=5)
    survey_quality: int | None = Field(default=None, ge=1, le=5)
    missing_features: str | None = Field(default=None, max_length=4000)
    reported_errors: str | None = Field(default=None, max_length=4000)
    comment: str | None = Field(default=None, max_length=4000)


@router.post("/feedback", status_code=status.HTTP_201_CREATED)
def submit_feedback(
    workspace_id: int,
    payload: FeedbackIn,
    member: WorkspaceMember = Depends(get_workspace_membership),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    fb = UserFeedback(user_id=user.id, workspace_id=workspace_id, **payload.model_dump())
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return {"id": fb.id, "ok": True, "message": "Thank you for your feedback"}


@router.get("/feedback")
def list_feedback(
    workspace_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(UserFeedback)
        .filter(UserFeedback.workspace_id == workspace_id)
        .order_by(UserFeedback.created_at.desc())
        .limit(200)
        .all()
    )
    return {
        "items": [
            {
                "id": f.id,
                "category": f.category,
                "answer_usefulness": f.answer_usefulness,
                "citation_usefulness": f.citation_usefulness,
                "retrieval_relevance": f.retrieval_relevance,
                "ease_of_use": f.ease_of_use,
                "survey_quality": f.survey_quality,
                "missing_features": f.missing_features,
                "reported_errors": f.reported_errors,
                "comment": f.comment,
                "created_at": f.created_at.isoformat() if f.created_at else None,
            }
            for f in rows
        ],
        "total": len(rows),
    }
