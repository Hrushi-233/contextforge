"""Ensure the demo user owns the demo workspace (repair membership)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.database import SessionLocal  # noqa: E402
from app.models.auth import User, Workspace, WorkspaceMember  # noqa: E402

db = SessionLocal()
try:
    demo = db.query(User).filter(User.email == "demo@contextforge.dev").first()
    ws = db.query(Workspace).filter(Workspace.name == "AIOps Research").first()
    if not demo or not ws:
        print("missing:", "demo" if not demo else "", "ws" if not ws else "")
        raise SystemExit(1)
    existing = (
        db.query(WorkspaceMember)
        .filter(WorkspaceMember.workspace_id == ws.id, WorkspaceMember.user_id == demo.id)
        .first()
    )
    if existing:
        print(f"already a member: workspace={ws.id} user={demo.id} role={existing.role}")
    else:
        db.add(WorkspaceMember(workspace_id=ws.id, user_id=demo.id, role="owner"))
        db.commit()
        print(f"added: workspace={ws.id} user={demo.id} role=owner")
    rows = (
        db.query(WorkspaceMember)
        .order_by(WorkspaceMember.id)
        .all()
    )
    print("members now:", [(m.workspace_id, m.user_id, m.role) for m in rows])
finally:
    db.close()
