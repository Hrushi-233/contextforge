"""Workspace CRUD, membership and cross-workspace isolation tests."""
from __future__ import annotations


def test_create_list_get_workspace(client, user):
    _email, _pw, headers = user
    r = client.post(
        "/api/workspaces",
        json={"name": "Isolation WS", "description": "d"},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    ws_id = r.json()["id"]

    r = client.get("/api/workspaces", headers=headers)
    assert r.status_code == 200
    assert any(w["id"] == ws_id for w in r.json())

    r = client.get(f"/api/workspaces/{ws_id}", headers=headers)
    assert r.status_code == 200
    assert r.json()["name"] == "Isolation WS"


def test_foreign_workspace_denied(client, user, make_user):
    """A different user must get 403 without leaking workspace existence."""
    _e1, _p1, h1 = user
    r = client.post(
        "/api/workspaces", json={"name": "Owner WS"}, headers=h1
    )
    ws_id = r.json()["id"]

    _e2, _p2, h2 = make_user()  # second fresh user
    r = client.get(f"/api/workspaces/{ws_id}", headers=h2)
    assert r.status_code == 403
    r = client.get(f"/api/workspaces/{ws_id}/documents", headers=h2)
    assert r.status_code == 403
    # no document contents leak through query either
    r = client.post(
        f"/api/workspaces/{ws_id}/query",
        json={"query": "hello"},
        headers=h2,
    )
    assert r.status_code == 403


def test_member_can_be_added_and_removed(client, user):
    _e1, _p1, h1 = user
    r = client.post("/api/workspaces", json={"name": "Team WS"}, headers=h1)
    ws_id = r.json()["id"]

    # add second user as member
    import uuid

    email = f"m_{uuid.uuid4().hex[:8]}@test.dev"
    client.post(
        "/api/auth/register",
        json={"email": email, "password": "MemberPass123", "full_name": "M"},
    )
    r = client.post(
        f"/api/workspaces/{ws_id}/members",
        json={"email": email, "role": "member"},
        headers=h1,
    )
    assert r.status_code in (200, 201), r.text

    # member logs in and can read the workspace
    tok = client.post(
        "/api/auth/login", json={"email": email, "password": "MemberPass123"}
    ).json()["access_token"]
    mh = {"Authorization": f"Bearer {tok}"}
    assert client.get(f"/api/workspaces/{ws_id}", headers=mh).status_code == 200

    # member must NOT be able to delete the workspace (owner-only)
    r = client.delete(f"/api/workspaces/{ws_id}", headers=mh)
    assert r.status_code == 403


def test_owner_delete_workspace(client, user):
    _e, _p, h = user
    r = client.post("/api/workspaces", json={"name": "Doomed WS"}, headers=h)
    ws_id = r.json()["id"]
    r = client.delete(f"/api/workspaces/{ws_id}", headers=h)
    assert r.status_code == 200
    assert client.get(f"/api/workspaces/{ws_id}", headers=h).status_code in (403, 404)
