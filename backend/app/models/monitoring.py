"""Execution traces (observability) and user feedback."""
from datetime import datetime

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.auth import utcnow


class ExecutionTrace(Base):
    __tablename__ = "execution_traces"
    __table_args__ = (
        Index("ix_trace_ws_created", "workspace_id", "created_at"),
        Index("ix_trace_request", "request_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    request_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    conversation_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    workspace_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    workflow: Mapped[str] = mapped_column(String(64), default="")  # research_agent|retrieval_lab|...
    provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(16), nullable=True)
    retrieval_strategy: Mapped[str | None] = mapped_column(String(32), nullable=True)
    retrieved_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    context_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tool_calls: Mapped[list | None] = mapped_column(JSON, nullable=True)
    tool_latencies_ms: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    token_usage: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    cost_estimate_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    citation_failures: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="ok")  # ok | error
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class UserFeedback(Base):
    __tablename__ = "user_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    workspace_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    category: Mapped[str] = mapped_column(String(64), default="general")
    answer_usefulness: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1-5
    citation_usefulness: Mapped[int | None] = mapped_column(Integer, nullable=True)
    retrieval_relevance: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ease_of_use: Mapped[int | None] = mapped_column(Integer, nullable=True)
    survey_quality: Mapped[int | None] = mapped_column(Integer, nullable=True)
    missing_features: Mapped[str | None] = mapped_column(Text, nullable=True)
    reported_errors: Mapped[str | None] = mapped_column(Text, nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
