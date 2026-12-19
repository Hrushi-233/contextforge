"""Pytest fixtures — isolated temp DB + data dir per test session.

The environment is configured BEFORE any `app.*` import so Settings picks it up.
Everything runs in mock LLM mode; no network, no paid APIs.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import uuid
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# --- isolated environment (must precede app imports) -------------------------
_RUN_DIR = Path(tempfile.gettempdir()) / f"contextforge_pytest_{int(time.time() * 1000)}"
_RUN_DIR.mkdir(parents=True, exist_ok=True)
os.environ["CONTEXTFORGE_DATABASE_URL"] = f"sqlite:///{_RUN_DIR / 'test.db'}"
os.environ["CONTEXTFORGE_DATA_DIR"] = str(_RUN_DIR / "data")
os.environ["CONTEXTFORGE_LLM_PROVIDER"] = "mock"
os.environ["CONTEXTFORGE_RATE_LIMIT_PER_MINUTE"] = "100000"
os.environ["CONTEXTFORGE_MAX_UPLOAD_MB"] = "1"
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def client():
    from app.core.database import init_db
    from app.main import app

    init_db()
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def user(client):
    """Register a fresh user and return (email, password, headers)."""
    email = f"t_{uuid.uuid4().hex[:12]}@test.dev"
    password = "TestPass123!"
    r = client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "full_name": "Pytest User"},
    )
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    return email, password, headers


@pytest.fixture()
def make_user(client):
    """Factory for additional distinct users within one test."""

    def _make() -> tuple[str, str, dict]:
        email = f"t_{uuid.uuid4().hex[:12]}@test.dev"
        password = "TestPass123!"
        r = client.post(
            "/api/auth/register",
            json={"email": email, "password": password, "full_name": "Pytest User"},
        )
        assert r.status_code == 201, r.text
        r = client.post(
            "/api/auth/login", json={"email": email, "password": password}
        )
        assert r.status_code == 200, r.text
        return email, password, {"Authorization": f"Bearer {r.json()['access_token']}"}

    return _make


@pytest.fixture()
def workspace(client, user):
    """Create a workspace; returns (workspace_id, headers)."""
    _email, _pw, headers = user
    r = client.post(
        "/api/workspaces",
        json={"name": f"WS {uuid.uuid4().hex[:8]}", "description": "pytest"},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"], headers
