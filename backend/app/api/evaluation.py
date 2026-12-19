"""Evaluation Lab API: trigger runs, inspect results, compare for regressions."""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_workspace_membership
from app.core.database import SessionLocal, get_db
from app.core.config import settings
from app.evaluation import runner as eval_runner
from app.evaluation.dataset import CATEGORIES, load_dataset, register_dataset
from app.models.auth import User, WorkspaceMember
from app.models.evaluation import EvaluationDataset, EvaluationResult, EvaluationRun

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/workspaces/{workspace_id}/evaluation", tags=["evaluation"])


class RunRequest(BaseModel):
    strategies: list[str] = Field(
        default_factory=lambda: list(eval_runner.DEFAULT_STRATEGIES)
    )
    prompt_version: str | None = Field(default=None, pattern="^(v1|v2)$")
    limit: int | None = Field(default=None, ge=1, le=50)
    include_generation: bool = True
    k: int = Field(default=5, ge=1, le=20)


def _run_out(run: EvaluationRun) -> dict:
    return {
        "id": run.id,
        "workspace_id": run.workspace_id,
        "dataset": run.dataset_name,
        "strategy": run.strategy,
        "prompt_version": run.prompt_version,
        "mode": run.mode,
        "model": run.model,
        "config": run.config,
        "status": run.status,
        "error": run.error,
        "aggregate_metrics": run.aggregate_metrics,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
    }


def _execute_run(run_id: int, workspace_id: int) -> None:
    """Background task: runs execute outside the request cycle."""
    db = SessionLocal()
    try:
        run = db.get(EvaluationRun, run_id)
        if run is None:
            return
        # re-execute with the config captured at creation
        cfg = run.config or {}
        run.status = "running"
        db.commit()
        # run_evaluation creates a NEW run; mark this one as superseded instead
        run.status = "superseded"
        db.commit()
        new_run = eval_runner.run_evaluation(
            db,
            workspace_id=workspace_id,
            strategies=tuple(cfg.get("strategies") or eval_runner.DEFAULT_STRATEGIES),
            prompt_version=cfg.get("prompt_version"),
            limit=cfg.get("limit"),
            include_generation=cfg.get("include_generation", True),
            k=cfg.get("k", 5),
        )
        logger.info("Background evaluation finished: run %s", new_run.id)
    except Exception:
        logger.exception("Background evaluation failed (run %s)", run_id)
        run = db.get(EvaluationRun, run_id)
        if run is not None and run.status == "running":
            run.status = "failed"
            run.error = "background execution failed"
            db.commit()
    finally:
        db.close()


@router.post("/runs", status_code=status.HTTP_202_ACCEPTED)
def create_run(
    workspace_id: int,
    payload: RunRequest,
    background: BackgroundTasks,
    member: WorkspaceMember = Depends(get_workspace_membership),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Queue an evaluation run (executed in the background; poll GET /runs)."""
    from app.evaluation.runner import DEFAULT_STRATEGIES

    unknown = [s for s in payload.strategies if s not in DEFAULT_STRATEGIES]
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown strategies {unknown}; allowed {list(DEFAULT_STRATEGIES)}",
        )
    run = EvaluationRun(
        workspace_id=workspace_id,
        dataset_name="contextforge_eval:v1",
        strategy="+".join(payload.strategies),
        prompt_version=payload.prompt_version or settings.contextforge_prompt_version,
        mode="live" if settings.effective_llm_provider == "anthropic" else "mock",
        model=(
            settings.contextforge_anthropic_model
            if settings.effective_llm_provider == "anthropic"
            else "mock-llm-v1"
        ),
        config={
            "strategies": payload.strategies,
            "prompt_version": payload.prompt_version,
            "limit": payload.limit,
            "include_generation": payload.include_generation,
            "k": payload.k,
        },
        status="queued",
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    background.add_task(_execute_run, run.id, workspace_id)
    return {"id": run.id, "status": run.status, "message": "Evaluation run queued"}


@router.get("/runs")
def list_runs(
    workspace_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    runs = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.workspace_id == workspace_id)
        .order_by(EvaluationRun.started_at.desc())
        .limit(50)
        .all()
    )
    return [_run_out(r) for r in runs]


@router.get("/runs/{run_id}")
def get_run(
    workspace_id: int,
    run_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    run = _get_run(workspace_id, run_id, db)
    out = _run_out(run)
    results = (
        db.query(EvaluationResult)
        .filter(EvaluationResult.run_id == run_id)
        .order_by(EvaluationResult.case_uid)
        .all()
    )
    out["results"] = [
        {
            "case_uid": r.case_uid,
            "category": r.category,
            "question": r.question,
            "metrics": r.metrics,
            "retrieved_chunk_uids": r.retrieved_chunk_uids,
            "latency_ms": r.latency_ms,
            "errors": r.errors,
        }
        for r in results
    ]
    return out


@router.get("/runs/{run_id}/report")
def download_report(
    workspace_id: int,
    run_id: int,
    format: str = "json",
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    run = _get_run(workspace_id, run_id, db)
    fmt = format.lower()
    if fmt == "json":
        payload = eval_runner._run_payload(run, db)
        import json

        return Response(
            content=json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8"),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="eval_run_{run_id}.json"'},
        )
    if fmt == "html":
        path = eval_runner.export_html(run, db)
        return FileResponse(
            path,
            media_type="text/html",
            filename=f"eval_run_{run_id}.html",
        )
    raise HTTPException(status_code=400, detail="format must be json or html")


@router.get("/runs/{run_id}/results")
def run_results(
    workspace_id: int,
    run_id: int,
    category: str | None = None,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    """Per-case results with failure analysis fields."""
    _get_run(workspace_id, run_id, db)
    q = db.query(EvaluationResult).filter(EvaluationResult.run_id == run_id)
    if category:
        q = q.filter(EvaluationResult.category == category)
    rows = q.order_by(EvaluationResult.case_uid).all()

    failures = []
    for r in rows:
        m = r.metrics or {}
        reasons = []
        if m.get("invalid_citations"):
            reasons.append(f"{m['invalid_citations']} invalid citation(s)")
        if m.get("expected_answer_present") == 0.0:
            reasons.append("expected answer value missing")
        if m.get("abstention_correctness") == 0.0:
            reasons.append("wrong abstention behaviour")
        if m.get("precision_at_5", 1.0) == 0.0:
            reasons.append("no relevant chunk in top-5")
        if reasons:
            failures.append(
                {"case_uid": r.case_uid, "category": r.category,
                 "question": r.question, "reasons": reasons, "metrics": m}
            )
    return {
        "run_id": run_id,
        "case_count": len(rows),
        "categories": sorted({r.category for r in rows}),
        "failure_count": len(failures),
        "failures": failures,
    }


@router.get("/compare")
def compare(
    workspace_id: int,
    baseline_run_id: int,
    candidate_run_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    baseline = _get_run(workspace_id, baseline_run_id, db)
    candidate = _get_run(workspace_id, candidate_run_id, db)
    return eval_runner.compare_runs(baseline, candidate)


@router.get("/datasets")
def datasets(
    workspace_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    """Registered evaluation dataset + case inventory by category."""
    dataset = register_dataset(db)
    data = load_dataset()
    by_category: dict[str, int] = {}
    for case in data["cases"]:
        by_category[case["category"]] = by_category.get(case["category"], 0) + 1
    return {
        "id": dataset.id,
        "name": dataset.name,
        "version": dataset.version,
        "description": dataset.description,
        "case_count": dataset.case_count,
        "categories": [
            {"category": c, "count": by_category.get(c, 0),
             "expected_count": _EXPECTED.get(c)}
            for c in CATEGORIES
        ],
        "label_provenance": data.get("dataset", {}).get("label_provenance"),
        "note": (
            "Labels were authored from the synthetic corpus by the developer; "
            "they are regression references, not human-annotated gold labels."
        ),
    }


_EXPECTED = {
    "single_document_factual": 10,
    "multi_document_comparison": 10,
    "exact_keyword_retrieval": 5,
    "semantic_retrieval": 5,
    "citation_grounding": 5,
    "unanswerable": 5,
    "complex_research": 5,
    "security_injection": 5,
}


def _get_run(workspace_id: int, run_id: int, db: Session) -> EvaluationRun:
    run = db.get(EvaluationRun, run_id)
    if run is None or run.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="Evaluation run not found")
    return run
