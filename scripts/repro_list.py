"""Quick repro: upload a txt to a fresh workspace, then list documents."""
from __future__ import annotations

import os
import sys
import tempfile
import time
import uuid
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

run = Path(tempfile.gettempdir()) / f"cf_repro_{int(time.time()*1000)}"
run.mkdir(parents=True, exist_ok=True)
os.environ["CONTEXTFORGE_DATABASE_URL"] = f"sqlite:///{run / 'r.db'}"
os.environ["CONTEXTFORGE_DATA_DIR"] = str(run / "data")
os.environ["CONTEXTFORGE_LLM_PROVIDER"] = "mock"
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

from fastapi.testclient import TestClient  # noqa: E402

from app.core.database import init_db  # noqa: E402
from app.main import app  # noqa: E402

init_db()
client = TestClient(app)

email = f"r_{uuid.uuid4().hex[:8]}@test.dev"
client.post("/api/auth/register", json={"email": email, "password": "ReproPass123", "full_name": "R"})
tok = client.post("/api/auth/login", json={"email": email, "password": "ReproPass123"}).json()["access_token"]
h = {"Authorization": f"Bearer {tok}"}
ws = client.post("/api/workspaces", json={"name": "Repro WS"}, headers=h).json()["id"]

body = b"# Test\n\nPlain text paragraph for repro.\n"
r = client.post(
    f"/api/workspaces/{ws}/documents",
    files=[("files", ("t.txt", body, "text/plain"))],
    headers=h,
)
print("upload:", r.status_code, str(r.json())[:400])

r = client.get(f"/api/workspaces/{ws}/documents", headers=h)
print("list:", r.status_code, type(r.json()).__name__, str(r.json())[:600])
