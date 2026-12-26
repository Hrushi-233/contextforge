"""Seed a demo workspace with the generated corpus for demos and MCP tests.

Usage:  python scripts/seed_demo_workspace.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.database import SessionLocal, init_db  # noqa: E402
from app.models.auth import User, Workspace, WorkspaceMember  # noqa: E402
from app.services import document_service  # noqa: E402

DEMO_EMAIL = "demo@contextforge.dev"  # .local is a reserved TLD rejected by EmailStr
DEMO_PASSWORD = "DemoPass123!"
WS_NAME = "AIOps Research"
DOCS = ROOT / "data" / "demo_documents"


class _Upload:
    """Minimal UploadFile stand-in for seeding from disk."""

    def __init__(self, path: Path):
        self.filename = path.name
        self._path = path
        self.size = path.stat().st_size
        self.content_type = (
            "application/pdf" if path.suffix.lower() == ".pdf" else "text/plain"
        )
        self._fh = open(path, "rb")

    async def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            size = -1
        return self._fh.read(size)

    def close(self) -> None:
        if not self._fh.closed:
            self._fh.close()


async def main() -> int:
    init_db()
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == DEMO_EMAIL).first()
        if user is None:
            import asyncio

            from app.core.security import hash_password

            user = User(
                email=DEMO_EMAIL,
                hashed_password=hash_password(DEMO_PASSWORD),
                full_name="Rohan Verma",
                is_active=True,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            print(f"created user {DEMO_EMAIL} / {DEMO_PASSWORD}")
        elif user.full_name != "Rohan Verma":
            # keep the demo profile name in sync with the current sample data
            user.full_name = "Rohan Verma"
            db.commit()
            print("updated demo user display name to 'Rohan Verma'")

        ws = db.query(Workspace).filter(Workspace.name == WS_NAME).first()
        if ws is None:
            ws = Workspace(name=WS_NAME, description="Synthetic AIOps demo corpus",
                           created_by=user.id)
            db.add(ws)
            db.commit()
            db.refresh(ws)
            print(f"created workspace '{WS_NAME}' (id={ws.id})")

        # always ensure the demo user is a member (workspace may pre-exist)
        member = (
            db.query(WorkspaceMember)
            .filter(
                WorkspaceMember.workspace_id == ws.id,
                WorkspaceMember.user_id == user.id,
            )
            .first()
        )
        if member is None:
            db.add(WorkspaceMember(workspace_id=ws.id, user_id=user.id, role="owner"))
            db.commit()
            print(f"added {DEMO_EMAIL} as owner of workspace '{WS_NAME}'")

        from app.models.documents import Document, DocumentStatus

        existing = {
            d.filename: d
            for d in db.query(Document).filter(Document.workspace_id == ws.id).all()
        }
        any_new = False
        for path in sorted(DOCS.iterdir()):
            if not path.is_file():
                continue
            prior = existing.get(path.name)
            if prior is not None and prior.status == DocumentStatus.processed:
                continue
            if prior is not None:
                # stale/failed row from an earlier run — reprocess in place
                doc = document_service.process_document(prior.id, db, rebuild_index=False)
                print(f"  reprocessed {doc.filename}: {doc.chunk_count} chunks, status={doc.status}")
                any_new = True
                continue
            upload = _Upload(path)
            try:
                doc = await document_service.save_upload(upload, ws.id, user.id, db)
            finally:
                upload.close()
            doc = document_service.process_document(doc.id, db, rebuild_index=False)
            any_new = True
            print(f"  ingested {doc.filename}: {doc.chunk_count} chunks, status={doc.status}")
        if any_new:
            document_service.finalize_workspace_index(ws.id, db)

        print(f"\nSeed complete. Workspace '{WS_NAME}' id={ws.id}")
        print(f"Demo login: {DEMO_EMAIL} / {DEMO_PASSWORD}")
        print(f"MCP env:    CONTEXTFORGE_MCP_DEMO_WORKSPACE={WS_NAME}")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    import asyncio

    raise SystemExit(asyncio.run(main()))
