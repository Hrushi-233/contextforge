"""Document upload validation, duplicate detection, metadata and delete."""
from __future__ import annotations


def _upload(client, ws_id, headers, name: str, content: bytes, ctype: str = "text/plain"):
    return client.post(
        f"/api/workspaces/{ws_id}/documents",
        files=[("files", (name, content, ctype))],
        headers=headers,
    )


def test_upload_txt_processes(client, workspace):
    ws_id, headers = workspace
    body = (
        "# Test document\n\nThis is a small plain text document used by pytest. "
        "It contains a couple of paragraphs so chunking has material to work with.\n\n"
        "## Section two\n\nSecond section with more words for the chunker to pack."
    ).encode()
    r = _upload(client, ws_id, headers, "test_doc.txt", body)
    assert r.status_code == 201, r.text
    result = r.json()["results"][0]
    assert result["ok"], result
    doc = result["document"]
    assert doc["status"] == "processed"
    assert doc["chunk_count"] >= 1

    # appears in list (endpoint is paginated: {"items": [...], "total": n})
    r = client.get(f"/api/workspaces/{ws_id}/documents", headers=headers)
    assert any(d["filename"] == "test_doc.txt" for d in r.json()["items"])


def test_rejected_extension(client, workspace):
    ws_id, headers = workspace
    r = _upload(client, ws_id, headers, "evil.exe", b"MZ binary", "application/octet-stream")
    assert r.status_code == 201
    result = r.json()["results"][0]
    assert result["ok"] is False
    assert "error" in result


def test_duplicate_content_rejected(client, workspace):
    ws_id, headers = workspace
    body = b"Unique content for duplicate detection test. " * 10
    r1 = _upload(client, ws_id, headers, "dup_a.txt", body)
    assert r1.json()["results"][0]["ok"] is True
    r2 = _upload(client, ws_id, headers, "dup_b.txt", body)
    result = r2.json()["results"][0]
    assert result["ok"] is False
    assert "duplicate" in str(result["error"]).lower()


def test_metadata_patch_and_sections_and_delete(client, workspace):
    ws_id, headers = workspace
    body = b"# Title\n\nSome paragraph text for the metadata test document.\n"
    r = _upload(client, ws_id, headers, "meta.txt", body)
    doc_id = r.json()["results"][0]["document"]["id"]

    # correct metadata
    r = client.patch(
        f"/api/workspaces/{ws_id}/documents/{doc_id}",
        json={"title": "Corrected Title", "publication_year": 2024},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    assert r.json()["title"] == "Corrected Title"
    assert r.json()["publication_year"] == 2024

    # sections readable
    r = client.get(f"/api/workspaces/{ws_id}/documents/{doc_id}/sections", headers=headers)
    assert r.status_code == 200
    assert len(r.json()) >= 1

    # delete
    r = client.delete(f"/api/workspaces/{ws_id}/documents/{doc_id}", headers=headers)
    assert r.status_code == 200
    r = client.get(f"/api/workspaces/{ws_id}/documents", headers=headers)
    assert all(d["id"] != doc_id for d in r.json()["items"])


def test_oversize_upload_rejected(client, workspace):
    """Max upload is 1 MB in tests (conftest)."""
    ws_id, headers = workspace
    big = b"x" * (1024 * 1024 + 100)
    r = _upload(client, ws_id, headers, "big.txt", big)
    assert r.status_code == 201
    result = r.json()["results"][0]
    assert result["ok"] is False
    assert "MB" in str(result["error"])
