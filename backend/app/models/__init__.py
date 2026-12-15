"""SQLAlchemy ORM models.

Split by domain but all registered on the shared DeclarativeBase so that
`Base.metadata.create_all` and Alembic autogenerate see every table.
"""
from app.models.auth import AuditLog, User, Workspace, WorkspaceMember
from app.models.documents import (
    Document,
    DocumentChunk,
    DocumentSection,
    IndexMetadata,
)
from app.models.evaluation import (
    EvaluationCase,
    EvaluationDataset,
    EvaluationResult,
    EvaluationRun,
)
from app.models.monitoring import ExecutionTrace, UserFeedback
from app.models.research import (
    Citation,
    Conversation,
    LiteratureSurvey,
    Message,
    ResearchReport,
)

__all__ = [
    "User",
    "Workspace",
    "WorkspaceMember",
    "AuditLog",
    "Document",
    "DocumentSection",
    "DocumentChunk",
    "IndexMetadata",
    "Conversation",
    "Message",
    "Citation",
    "LiteratureSurvey",
    "ResearchReport",
    "EvaluationDataset",
    "EvaluationCase",
    "EvaluationRun",
    "EvaluationResult",
    "ExecutionTrace",
    "UserFeedback",
]
