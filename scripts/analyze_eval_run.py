"""Analyze evaluation run results per strategy (rows are ordered dense,
sparse, hybrid, hybrid_rerank per case). Prints latency, citation and
abstention diagnostics to explain aggregate differences.

Usage:  python scripts/analyze_eval_run.py [run_id]
"""
from __future__ import annotations

import json
import sqlite3
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "runtime" / "contextforge.db"

NAMES = ["dense", "sparse", "hybrid", "hybrid_rerank"]


def main() -> int:
    run_id = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    con = sqlite3.connect(DB)
    rows = con.execute(
        "select id, case_uid, latency_ms, metrics, answer "
        "from evaluation_results where run_id=? order by id",
        (run_id,),
    ).fetchall()
    if not rows:
        print(f"no results for run {run_id}")
        return 1

    groups: dict[str, list] = {n: [] for n in NAMES}
    for i, r in enumerate(rows):
        groups[NAMES[i % len(NAMES)]].append(r)

    for name in NAMES:
        g = groups[name]
        mets = [json.loads(r[3]) for r in g]
        wf = [m.get("latency_ms", 0) for m in mets]
        retr = [r[2] for r in g]
        invalid = sum(1 for m in mets if m.get("invalid_citations", 0) > 0)
        abst = sum(1 for m in mets if m.get("abstained"))
        nocit = sum(1 for m in mets if not m.get("has_citation"))
        print(
            f"{name:14s} n={len(g)} "
            f"wf_mean={statistics.mean(wf):8.1f} wf_max={max(wf):7.1f} "
            f"retr_mean={statistics.mean(retr):7.1f} retr_max={max(retr):6d} "
            f"invalid_citation_rows={invalid} abstained={abst} no_citation={nocit}"
        )

    print("\n--- hybrid_rerank problem rows (invalid citations or abstained, first 8) ---")
    shown = 0
    for r in groups["hybrid_rerank"]:
        m = json.loads(r[3])
        if m.get("invalid_citations", 0) > 0 or m.get("abstained"):
            ans = (r[4] or "")[:260].replace("\n", " ")
            print(
                f"{r[1]}: validity={m.get('citation_validity')} "
                f"abstained={m.get('abstained')} wf={m.get('latency_ms')} "
                f"invalid={m.get('invalid_citations')} ans={ans!r}"
            )
            shown += 1
            if shown >= 8:
                break

    print("\n--- hybrid (working) same cases for contrast ---")
    by_case = {r[1]: r for r in groups["hybrid"]}
    for r in groups["hybrid_rerank"]:
        m = json.loads(r[3])
        if m.get("invalid_citations", 0) > 0 or m.get("abstained"):
            other = by_case.get(r[1])
            if other:
                om = json.loads(other[3])
                ans = (other[4] or "")[:200].replace("\n", " ")
                print(
                    f"{r[1]}: hybrid validity={om.get('citation_validity')} "
                    f"abstained={om.get('abstained')} ans={ans!r}"
                )
            shown += 1
            if shown >= 16:
                break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
