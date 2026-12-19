"""Auth API tests: register, login, me, token validation, duplicate handling."""
from __future__ import annotations

import uuid


def _email() -> str:
    return f"a_{uuid.uuid4().hex[:12]}@test.dev"


def test_register_login_me(client):
    email = _email()
    r = client.post(
        "/api/auth/register",
        json={"email": email, "password": "StrongPass123", "full_name": "A"},
    )
    assert r.status_code == 201, r.text

    r = client.post("/api/auth/login", json={"email": email, "password": "StrongPass123"})
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    assert token

    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["email"] == email


def test_duplicate_register_conflict(client):
    email = _email()
    payload = {"email": email, "password": "StrongPass123", "full_name": "A"}
    assert client.post("/api/auth/register", json=payload).status_code == 201
    r = client.post("/api/auth/register", json=payload)
    assert r.status_code == 409


def test_wrong_password_rejected(client):
    email = _email()
    client.post(
        "/api/auth/register",
        json={"email": email, "password": "StrongPass123", "full_name": "A"},
    )
    r = client.post("/api/auth/login", json={"email": email, "password": "WrongPass1"})
    assert r.status_code in (401, 403)
    assert "access_token" not in r.json()


def test_invalid_token_rejected(client):
    r = client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-token"})
    assert r.status_code == 401


def test_missing_token_rejected(client):
    assert client.get("/api/auth/me").status_code == 401
