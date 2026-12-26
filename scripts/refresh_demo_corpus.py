"""Refresh the demo workspace after regenerating data/demo_documents/.

Deletes everything derived from the OLD corpus text (documents, chunks,
sections, conversations/messages/citations, surveys, reports, traces,
feedback + stored upload/index files) and keeps the recorded evaluation
runs. Run seed_demo_workspace.py afterwards to re-ingest the new files.

Usage:  python scripts/refresh_demo_corpus.py [workspace_id]
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.database import SessionLocal, init_db  # noqa: E402
from app.models.auth import WorkspaceMember  # noqa: E402
from app.models.documents import Document, DocumentChunk, DocumentSection  # noqa: E402
from app.models.evaluation import EvaluationRun  # noqa: E402
from app.models.monitoring import ExecutionTrace, UserFeedback  # noqa: E402
from app.models.research import (  # noqa: E402
    Citation,
    Conversation,
    LiteratureSurvey,
    Message,
    ResearchReport,
)


def main() -> int:
    init_db()
    ws_id = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    db = SessionLocal()
    try:
        member = (
            db.query(WorkspaceMember)
            .filter(WorkspaceMember.workspace_id == ws_id)
            .first()
        )
        if member is None:
            print(f"workspace {ws_id} not found — nothing to do")
            return 1

        doc_ids = [
            r[0]
            for r in db.query(Document.id).filter(Document.workspace_id == ws_id)
        ]
        conv_ids = [
            r[0]
            for r in db.query(Conversation.id).filter(Conversation.workspace_id == ws_id)
        ]
        def wipe(model, *filters) -> int:
            q = db.query(model).filter(*filters)
            n = q.count()
            q.delete(synchronize_session=False)
            return n

        in_doc_ids = [d.id for d in db.query(Document).filter(Document.workspace_id == ws_id)]

        counts = {}
        if in_doc_ids:
            counts["citations"] = wipe(
                Citation,
                Citation.message_id.in_(
                    db.query(Message.id)
                    .filter(Message.conversation_id.in_(conv_ids))
                    .scalar_subquery()
                ),
            )
            counts["messages"] = wipe(Message, Message.conversation_id.in_(conv_ids))
            counts["sections"] = wipe(DocumentSection, DocumentSection.document_id.in_(in_doc_ids))
            counts["chunks"] = wipe(DocumentChunk, DocumentChunk.document_id.in_(in_doc_ids))
        counts["conversations"] = wipe(
            Conversation, Conversation.workspace_id == ws_id
        )
        counts["surveys"] = wipe(LiteratureSurvey, LiteratureSurvey.workspace_id == ws_id)
        counts["reports"] = wipe(ResearchReport, ResearchReport.workspace_id == ws_id)
        counts["traces"] = wipe(ExecutionTrace, ExecutionTrace.workspace_id == ws_id)
        counts["feedback"] = wipe(UserFeedback, UserFeedback.workspace_id == ws_id)
        counts["documents"] = wipe(Document, Document.workspace_id == ws_id)
        db.commit()

        # stored uploads + index sidecars for this workspace
        for rel in (f"data/uploads/{ws_id}", f"data/indexes/{ws_id}"):
            p = ROOT / rel
            if p.exists():
                shutil.rmtree(p, ignore_errors=True)
                counts[rel] = "removed"

        print(f"workspace {ws_id} refreshed:")
        for k, v in counts.items():
            print(f"  {k}: {v}")
        kept = (
            db.query(EvaluationRun)
            .filter(EvaluationRun.workspace_id == ws_id)
            .count()
        )
        print(f"  evaluation_runs kept: {kept} (recorded history)")
        print("next: python scripts/seed_demo_workspace.py")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
