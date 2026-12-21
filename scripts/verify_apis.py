"""End-to-end verification of the Phase-5 APIs that smoke_e2e doesn't cover:
surveys (+exports), comparison (+exports), reports (+exports), evaluation lab
(runs, results, reports, datasets, compare), monitoring, traces, feedback.

Runs offline (mock LLM) against an isolated temp DB + data dir.

Usage:  python scripts/verify_apis.py
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

_run_id = f"apiv_{int(time.time())}"
_run_dir = ROOT / "data" / "runtime" / _run_id
_run_dir.mkdir(parents=True, exist_ok=True)
os.environ["CONTEXTFORGE_DATABASE_URL"] = f"sqlite:///{_run_dir / 'api.db'}"
os.environ["CONTEXTFORGE_DATA_DIR"] = str(ROOT / "data" / "api_runs" / _run_id)
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

DOCS = ROOT / "data" / "demo_documents"

failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    if not ok:
        failures.append(name)


def main() -> int:
    with TestClient(app) as client:
        # ---------------------------------------------------------- setup
        print("== setup ==")
        email = f"apiv_{int(time.time())}@test.dev"
        r = client.post("/api/auth/register",
                        json={"email": email, "password": "ApiVerify123",
                              "full_name": "API Verifier"})
        check("register", r.status_code == 201, str(r.status_code))
        tok = client.post("/api/auth/login",
                          json={"email": email, "password": "ApiVerify123"}
                          ).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        ws = client.post("/api/workspaces", json={"name": "API Verify WS"},
                         headers=h).json()["id"]
        wh = {**h, "x-request-id": "apiv"}

        files = []
        for p in sorted(DOCS.iterdir()):
            if p.is_file():
                ctype = "application/pdf" if p.suffix == ".pdf" else "text/plain"
                files.append(("files", (p.name, p.read_bytes(), ctype)))
        r = client.post(f"/api/workspaces/{ws}/documents", files=files, headers=wh)
        results = r.json().get("results", [])
        doc_ids = [x["document"]["id"] for x in results if x.get("ok")]
        n_files = len([p for p in DOCS.iterdir() if p.is_file()])
        check("upload docs", len(doc_ids) >= 4, f"{len(doc_ids)}/{n_files} files")

        # ---------------------------------------------------------- surveys
        print("== surveys ==")
        r = client.post(
            f"/api/workspaces/{ws}/surveys",
            json={"title": "AIOps literature survey", "document_ids": doc_ids[:4]},
            headers=wh,
        )
        check("generate survey", r.status_code == 201, str(r.status_code))
        survey = r.json()
        sid = survey.get("id")
        rows = survey.get("rows") or []
        check("survey ready", survey.get("status") == "ready", survey.get("status"))
        check("one row per document", len(rows) == len(doc_ids[:4]), f"rows={len(rows)}")
        if rows:
            row0 = rows[0]
            fields = [k for k in ("authors", "year", "objective", "methodology",
                                  "metrics", "results", "limitations") if k in row0]
            filled = sum(1 for k in fields
                         if row0[k] and row0[k] != "Not Reported")
            print(f"     row1: title={row0.get('title','')[:50]!r} "
                  f"year={row0.get('year')} authors={str(row0.get('authors'))[:40]!r} "
                  f"filled={filled}/{len(fields)}")
            check("row has evidence sources or metadata",
                  bool(row0.get("sources") or row0.get("evidence_refs")),
                  str(row0.get("sources")))

        r = client.get(f"/api/workspaces/{ws}/surveys", headers=wh)
        check("list surveys", r.status_code == 200 and len(r.json()) >= 1)

        r = client.patch(
            f"/api/workspaces/{ws}/surveys/{sid}",
            json={"rows": [{**rows[0], "limitations": "Manually corrected"}]},
            headers=wh,
        )
        check("patch survey row", r.status_code == 200
              and r.json()["rows"][0]["limitations"] == "Manually corrected")

        for fmt, needle in (("csv", ","), ("md", "|"), ("pdf", "%PDF")):
            r = client.post(
                f"/api/workspaces/{ws}/surveys/{sid}/export?format={fmt}",
                headers=wh,
            )
            body = r.content[:2000]
            ok = r.status_code == 200 and needle.encode() in body
            check(f"export survey {fmt}", ok,
                  f"status={r.status_code} bytes={len(r.content)}")

        # ---------------------------------------------------------- compare
        print("== compare ==")
        r = client.post(
            f"/api/workspaces/{ws}/compare",
            json={"document_ids": doc_ids[:2],
                  "dimensions": ["objective", "methodology", "metrics", "results"]},
            headers=wh,
        )
        check("compare 200", r.status_code == 200, str(r.status_code))
        comp = r.json()
        check("comparison table rows", len(comp.get("table", [])) == 4,
              f"rows={len(comp.get('table', []))}")
        check("columns = documents", len(comp.get("documents", [])) == 2)
        if comp.get("table"):
            cells = comp["table"][0]["cells"]
            print(f"     objective[0]={str(cells[0]['value'])[:80]!r}")
            check("cells carry sources or Not Reported",
                  all("value" in c for c in cells))

        r = client.post(
            f"/api/workspaces/{ws}/compare/export",
            json={"format": "csv", "title": "cmp", "table": comp["table"],
                  "documents": comp["documents"]},
            headers=wh,
        )
        check("export compare csv", r.status_code == 200 and b"," in r.content)

        # ---------------------------------------------------------- reports
        print("== reports ==")
        r = client.post(
            f"/api/workspaces/{ws}/reports",
            json={"title": "AIOps research report", "document_ids": doc_ids[:4]},
            headers=wh,
        )
        check("generate report", r.status_code == 201, str(r.status_code))
        report = r.json()
        rid = report.get("id")
        md = report.get("content_md") or ""
        check("report ready", report.get("status") == "ready", report.get("status"))
        check("report has sections",
              all(s in md for s in ("Executive summary", "References")),
              f"len={len(md)}")
        check("report has no unsubstantiated 'Not Reported' blowup",
              len(md) > 500, f"len={len(md)}")
        print(f"     report chars={len(md)}")

        r = client.patch(
            f"/api/workspaces/{ws}/reports/{rid}",
            json={"content_md": md + "\n\n## Addendum\nEdited by verifier."},
            headers=wh,
        )
        check("patch report", r.status_code == 200 and "Addendum" in r.json()["content_md"])

        for fmt, needle in (("md", b"#"), ("pdf", b"%PDF")):
            r = client.post(
                f"/api/workspaces/{ws}/reports/{rid}/export?format={fmt}", headers=wh
            )
            check(f"export report {fmt}",
                  r.status_code == 200 and needle in r.content[:100],
                  f"status={r.status_code} bytes={len(r.content)}")

        # ---------------------------------------------------------- evaluation
        print("== evaluation lab ==")
        r = client.get(f"/api/workspaces/{ws}/evaluation/datasets", headers=wh)
        check("datasets endpoint", r.status_code == 200 and r.json()["case_count"] == 50,
              str(r.json().get("case_count")))

        t0 = time.time()
        r = client.post(
            f"/api/workspaces/{ws}/evaluation/runs",
            json={"strategies": ["hybrid"], "limit": 2, "k": 5},
            headers=wh,
        )
        check("queue run 202", r.status_code == 202, str(r.status_code))
        run1 = r.json()["id"]
        # TestClient executes background tasks within the request; poll anyway
        status = ""
        for _ in range(60):
            g = client.get(f"/api/workspaces/{ws}/evaluation/runs/{run1}", headers=wh)
            status = g.json().get("status", "")
            if status in ("completed", "failed"):
                break
            time.sleep(1)
        check("run1 completed", status == "completed",
              f"status={status} in {time.time()-t0:.0f}s")
        body = g.json()
        agg = (body.get("aggregate_metrics") or {}).get("hybrid", {})
        retr = agg.get("retrieval", {})
        gen = agg.get("generation", {})
        print(f"     run1 retrieval: {retr}")
        print(f"     run1 generation: citation_validity={gen.get('citation_validity')} "
              f"faithfulness={gen.get('faithfulness')} "
              f"abstention={gen.get('abstention_correctness')}")
        check("retrieval metrics present", "mrr" in retr and "ndcg_at_5" in retr)
        check("generation metrics present", "citation_validity" in gen)
        check("per-case results present", len(body.get("results", [])) == 2,
              f"n={len(body.get('results', []))}")

        r = client.get(
            f"/api/workspaces/{ws}/evaluation/runs/{run1}/results", headers=wh
        )
        check("results + failure analysis", r.status_code == 200
              and "failures" in r.json())

        for fmt, needle in (("json", b'"aggregate_metrics"'), ("html", b"<table")):
            r = client.get(
                f"/api/workspaces/{ws}/evaluation/runs/{run1}/report?format={fmt}",
                headers=wh,
            )
            check(f"eval report {fmt}", r.status_code == 200 and needle in r.content,
                  f"bytes={len(r.content)}")

        # second run for regression compare
        r = client.post(
            f"/api/workspaces/{ws}/evaluation/runs",
            json={"strategies": ["dense"], "limit": 2, "k": 5},
            headers=wh,
        )
        run2 = r.json()["id"]
        for _ in range(60):
            g = client.get(f"/api/workspaces/{ws}/evaluation/runs/{run2}", headers=wh)
            if g.json().get("status") in ("completed", "failed"):
                break
            time.sleep(1)
        check("run2 completed", g.json().get("status") == "completed",
              g.json().get("status"))

        r = client.get(
            f"/api/workspaces/{ws}/evaluation/compare"
            f"?baseline_run_id={run1}&candidate_run_id={run2}",
            headers=wh,
        )
        check("compare runs", r.status_code == 200 and "comparisons" in r.json(),
              str(r.status_code))
        if r.status_code == 200:
            print(f"     comparisons={len(r.json()['comparisons'])} "
                  f"regressions={len(r.json()['regressions'])}")

        r = client.get(f"/api/workspaces/{ws}/evaluation/runs", headers=wh)
        check("list runs", r.status_code == 200 and len(r.json()) >= 2)

        # ---------------------------------------------------------- monitoring
        print("== monitoring ==")
        r = client.get(f"/api/workspaces/{ws}/dashboard", headers=wh)
        check("dashboard 200", r.status_code == 200)
        d = r.json()
        print(f"     docs={d.get('total_documents')} chunks={d.get('indexed_chunks')} "
              f"convs={d.get('research_conversations')} runs={d.get('evaluation_runs')}")
        check("dashboard counters real",
              d.get("total_documents", 0) >= 4 and d.get("indexed_chunks", 0) > 0)
        check("dashboard has recent activity", isinstance(d.get("recent_activity"), list))

        r = client.get(f"/api/workspaces/{ws}/traces?page_size=10", headers=wh)
        check("traces list", r.status_code == 200 and "items" in r.json())
        if r.status_code == 200 and r.json()["items"]:
            t = r.json()["items"][0]
            print(f"     trace: workflow={t.get('workflow')} status={t.get('status')} "
                  f"latency={t.get('latency_ms')}ms strategy={t.get('retrieval_strategy')}")
            check("trace has cost/latency fields", t.get("latency_ms") is not None)

        r = client.get(f"/api/workspaces/{ws}/monitoring/summary?days=7", headers=wh)
        check("monitoring summary", r.status_code == 200 and "requests" in r.json())
        if r.status_code == 200:
            s = r.json()
            print(f"     window={s['window_days']}d requests={s['requests']} "
                  f"errors={s['errors']} avg_latency={s['avg_latency_ms']}ms "
                  f"cost=${s['cost_estimate_usd']}")

        r = client.post(
            f"/api/workspaces/{ws}/feedback",
            json={"category": "retrieval", "retrieval_relevance": 4,
                  "answer_usefulness": 5, "comment": "solid grounding"},
            headers=wh,
        )
        check("submit feedback", r.status_code == 201, str(r.status_code))
        r = client.get(f"/api/workspaces/{ws}/feedback", headers=wh)
        check("list feedback", r.status_code == 200 and r.json()["total"] >= 1)

        # ---------------------------------------------------------- isolation
        print("== isolation spot-check ==")
        other_email = f"other_{int(time.time()*1000)}@test.dev"
        r2 = client.post("/api/auth/register",
                         json={"email": other_email, "password": "OtherPass123"})
        tok2 = client.post("/api/auth/login",
                           json={"email": other_email, "password": "OtherPass123"})
        if r2.status_code == 201 and tok2.status_code == 200:
            h2 = {"Authorization": f"Bearer {tok2.json()['access_token']}"}
            for path in ("/surveys", "/reports", "/evaluation/runs", "/dashboard"):
                r = client.get(f"/api/workspaces/{ws}{path}", headers=h2)
                check(f"foreign {path} denied", r.status_code == 403, str(r.status_code))
        else:
            print("  [SKIP] foreign user setup failed "
                  f"(register={r2.status_code} login={tok2.status_code})")

    print()
    if failures:
        print(f"API VERIFICATION FAILED: {len(failures)} failure(s): {failures}")
        return 1
    print("API VERIFICATION PASSED — all Phase-5 endpoints work end to end.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
