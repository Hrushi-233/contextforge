"""Run the full 50-case evaluation across all strategies on the demo workspace.

Executes in-process (mock LLM offline), persists the run + per-case results,
prints per-strategy aggregates and exports JSON/HTML reports.

Usage:  python scripts/run_full_evaluation.py [workspace_id]
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

from app.core.database import SessionLocal  # noqa: E402
from app.evaluation.runner import (  # noqa: E402
    DEFAULT_STRATEGIES,
    export_html,
    export_json,
    run_evaluation,
)


def _fmt(metrics: dict) -> str:
    parts = []
    for key, value in metrics.items():
        if isinstance(value, bool):
            parts.append(f"{key}={value}")
        elif isinstance(value, (int, float)):
            parts.append(f"{key}={value:.3f}")
    return " ".join(parts)


def main() -> int:
    workspace_id = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    db = SessionLocal()
    try:
        t0 = time.time()
        print(
            f"Full evaluation: strategies={list(DEFAULT_STRATEGIES)} "
            f"workspace={workspace_id} cases=50",
            flush=True,
        )
        run = run_evaluation(
            db, workspace_id=workspace_id, strategies=DEFAULT_STRATEGIES, k=5
        )
        elapsed = time.time() - t0
        print(
            f"\nrun id={run.id} status={run.status} mode={run.mode} "
            f"model={run.model} prompt={run.prompt_version} "
            f"in {elapsed:.0f}s"
        )
        if run.status != "completed":
            print(f"FAILED: {run.error}")
            return 1

        for strategy, block in (run.aggregate_metrics or {}).items():
            retrieval = block.get("retrieval", {})
            generation = block.get("generation", {})
            print(f"\n[{strategy}]")
            print(f"  retrieval:  {_fmt(retrieval)}")
            if generation:
                print(f"  generation: {_fmt(generation)}")

        json_path = export_json(run, db)
        html_path = export_html(run, db)
        print(f"\nreports:\n  {json_path}\n  {html_path}")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
