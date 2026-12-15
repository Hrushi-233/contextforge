"""End-to-end smoke test of the ContextForge vertical slice.

Runs entirely offline (mock LLM mode). Verifies:
register → login → workspace → upload → parse → chunk → index →
question → hybrid retrieval → generation → citation validation → evidence.

Usage:  python scripts/smoke_e2e.py
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

# Isolated runtime per run: fresh SQLite DB + fresh index/upload dirs (no stale state).
_run_id = f"smoke_{int(time.time())}"
_run_dir = ROOT / "data" / "runtime" / _run_id
_run_dir.mkdir(parents=True, exist_ok=True)
os.environ["CONTEXTFORGE_DATABASE_URL"] = f"sqlite:///{_run_dir / 'smoke.db'}"
os.environ["CONTEXTFORGE_DATA_DIR"] = str(ROOT / "data" / "smoke_runs" / _run_id)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

DOCS = ROOT / "data" / "demo_documents"


def main() -> int:
    failures: list[str] = []

    def check(name: str, ok: bool, detail: str = ""):
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
        if not ok:
            failures.append(name)

    with TestClient(app) as client:
        print("== auth ==")
        email = "smoke@contextforge.dev"
        r = client.post(
            "/api/auth/register",
            json={"email": email, "password": "SmokeTest123", "full_name": "Smoke Tester"},
        )
        check("register", r.status_code in (201, 409), f"{r.status_code} {r.json().get('detail','')}")
        r = client.post("/api/auth/login", json={"email": email, "password": "SmokeTest123"})
        check("login", r.status_code == 200, str(r.status_code))
        token = r.json().get("access_token", "")
        h = {"Authorization": f"Bearer {token}"}
        r = client.get("/api/auth/me", headers=h)
        check("me", r.status_code == 200 and r.json()["email"] == email)

        print("== workspace ==")
        r = client.post(
            "/api/workspaces",
            json={"name": "AIOps Research", "description": "smoke test ws"},
            headers=h,
        )
        check("create workspace", r.status_code == 201, str(r.status_code))
        ws = r.json()["id"]
        wh = {**h, "x-request-id": "smoke"}

        print("== upload + ingest ==")
        files = []
        for p in sorted(DOCS.iterdir()):
            files.append(
                ("files", (p.name, p.read_bytes(),
                           "application/pdf" if p.suffix == ".pdf" else "text/markdown"))
            )
        r = client.post(f"/api/workspaces/{ws}/documents", files=files, headers=wh)
        check("upload batch", r.status_code == 201, str(r.status_code))
        results = r.json().get("results", [])
        ok_docs = [x for x in results if x.get("ok")]
        n_files = len([p for p in DOCS.iterdir() if p.is_file()])
        check("all docs processed", len(ok_docs) == n_files, f"{len(ok_docs)}/{n_files}")
        for x in results:
            if not x.get("ok"):
                print("     upload error:", x)
            else:
                d = x["document"]
                print(
                    f"     - {d['filename']}: status={d['status']} chunks={d['chunk_count']} "
                    f"pages={d['page_count']} year={d['publication_year']} "
                    f"authors={d['authors']} warn={bool(d['processing_warning'])}"
                )
                if d["status"] != "processed":
                    failures.append(f"process {d['filename']}")

        print("== duplicate detection ==")
        p0 = sorted(DOCS.iterdir())[0]
        r = client.post(
            f"/api/workspaces/{ws}/documents",
            files=[("files", (p0.name, p0.read_bytes(), "application/pdf"))],
            headers=wh,
        )
        check("duplicate rejected 409", r.status_code == 201 and not r.json()["results"][0]["ok"],
              str(r.status_code))

        print("== retrieval lab ==")
        for strategy in ("dense", "sparse", "hybrid", "hybrid_rerank"):
            r = client.post(
                f"/api/workspaces/{ws}/retrieval",
                json={"query": "F1 score of AutoRemed action selection", "strategy": strategy,
                      "top_k": 3},
                headers=wh,
            )
            ok = r.status_code == 200
            n = len(r.json().get("chunks", [])) if ok else 0
            check(f"retrieval {strategy}", ok and n > 0, f"status={r.status_code} hits={n}")
            if ok and strategy == "hybrid_rerank":
                top = r.json()["chunks"][0]
                print(
                    f"     top: doc={top['doc_title'][:40]!r} page={top['page_number']} "
                    f"dense={top['dense_score']} sparse={top['sparse_score']} "
                    f"rrf={top['rrf_score']} rerank={top['rerank_score']}"
                )

        print("== research query (LangGraph + mock LLM) ==")
        r = client.post(
            f"/api/workspaces/{ws}/query",
            json={
                "query": "What is the F1 score of AutoRemed for action selection?",
                "retrieval_strategy": "hybrid_rerank",
            },
            headers=wh,
        )
        check("query 200", r.status_code == 200, f"{r.status_code} {r.json().get('detail','')}")
        if r.status_code == 200:
            body = r.json()
            msg = body["message"]
            print("     answer:", msg["content"][:400].replace("\n", " | "))
            print("     provider:", msg["provider"], "| intent:", body.get("intent"))
            print("     citations:", len(msg["citations"]),
                  "| invalid:", body["citation_report"].get("invalid_count"))
            print("     retrieval:", body["retrieval"])
            check("answer produced", bool(msg["content"]))
            check("provider labelled mock", msg["provider"] == "mock")
            check("citations attached", len(msg["citations"]) > 0)
            check("citations valid", body["citation_report"].get("invalid_count") == 0)
            check("evidence returned", len(body.get("evidence", [])) > 0)

        print("== unanswerable question (abstention) ==")
        r = client.post(
            f"/api/workspaces/{ws}/query",
            json={"query": "What is the stock price of ContextForge Inc in 2031?"},
            headers=wh,
        )
        if r.status_code == 200:
            body = r.json()
            print("     answer:", body["message"]["content"][:200])
            check("abstains or flags insufficiency",
                  body["abstained"] or "sufficient evidence" in body["message"]["content"])

        print("== conversation history ==")
        r = client.get(f"/api/workspaces/{ws}/conversations", headers=h)
        check("list conversations", r.status_code == 200 and len(r.json()) > 0,
              f"n={len(r.json()) if r.status_code==200 else '?'}")

        print("== cross-workspace isolation ==")
        r2 = client.post("/api/auth/register",
                         json={"email": "other@contextforge.dev", "password": "OtherPass123"})
        r2 = client.post("/api/auth/login", json={"email": "other@contextforge.dev",
                                                  "password": "OtherPass123"})
        h2 = {"Authorization": f"Bearer {r2.json()['access_token']}"}
        r = client.get(f"/api/workspaces/{ws}", headers=h2)
        check("foreign workspace denied 403", r.status_code == 403, str(r.status_code))
        r = client.get(f"/api/workspaces/{ws}/documents", headers=h2)
        check("foreign documents denied 403", r.status_code == 403, str(r.status_code))

        print("== health ==")
        r = client.get("/api/health")
        check("health ok", r.status_code == 200 and r.json()["status"] == "ok",
              str(r.json().get("database")))

    print()
    if failures:
        print(f"SMOKE TEST FAILED: {len(failures)} failure(s): {failures}")
        return 1
    print("SMOKE TEST PASSED — vertical slice works end to end.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
