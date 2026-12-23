"""Evaluation runner: retrieval strategies × prompt versions over the dataset.

- Deterministic metrics only in `mode=mock` (offline, CI-safe).
- `mode=live` additionally records provider-reported token usage/cost and is
  run separately when credentials exist (never mixed into mock results).
- Exports: JSON + HTML per run, plus a regression comparison between runs.
"""
from __future__ import annotations

import html
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.agent.graph import run_research
from app.core.config import settings
from app.evaluation import metrics as M
from app.evaluation.dataset import load_dataset, register_dataset, resolve_relevance
from app.models.evaluation import EvaluationResult, EvaluationRun
from app.retrieval.hybrid_search import run_retrieval
from app.retrieval.index_manager import get_index_manager
from app.retrieval.results import RetrievalFilter

logger = logging.getLogger(__name__)

REPORTS_DIR = Path(__file__).resolve().parents[3] / "evaluations" / "reports"
DEFAULT_STRATEGIES = ("dense", "sparse", "hybrid", "hybrid_rerank")


def run_evaluation(
    db: Session,
    *,
    workspace_id: int,
    strategies: tuple[str, ...] | list[str] = DEFAULT_STRATEGIES,
    prompt_version: str | None = None,
    mode: str | None = None,
    limit: int | None = None,
    include_generation: bool = True,
    k: int = 5,
    dataset_path: str | None = None,
    run_id: int | None = None,
) -> EvaluationRun:
    """Execute an evaluation run and persist every per-case result.

    When ``run_id`` is given (queued run from the API), that existing row is
    executed in place so clients can poll the id they were handed.
    """
    mode = mode or ("live" if settings.effective_llm_provider == "anthropic" else "mock")
    data = load_dataset(dataset_path)
    dataset = register_dataset(db, dataset_path)
    cases = data["cases"][: limit] if limit else data["cases"]

    previous_prompt = settings.contextforge_prompt_version
    if prompt_version:
        settings.contextforge_prompt_version = prompt_version

    config = {
        "k": k,
        "limit": limit,
        "include_generation": include_generation,
        "strategies": list(strategies),
        "embedding_model": settings.contextforge_embedding_model,
        "reranker_model": settings.contextforge_reranker_model,
    }
    if run_id is not None:
        run = db.get(EvaluationRun, run_id)
        if run is None:
            raise ValueError(f"Evaluation run {run_id} not found")
        run.workspace_id = workspace_id
        run.dataset_id = dataset.id
        run.dataset_name = f"{dataset.name}:{dataset.version}"
        run.strategy = "+".join(strategies)
        run.prompt_version = settings.contextforge_prompt_version
        run.mode = mode
        run.model = (
            settings.contextforge_anthropic_model if mode == "live" else "mock-llm-v1"
        )
        run.config = config
        run.status = "running"
        run.error = None
        db.commit()
        db.refresh(run)
    else:
        run = EvaluationRun(
            workspace_id=workspace_id,
            dataset_id=dataset.id,
            dataset_name=f"{dataset.name}:{dataset.version}",
            strategy="+".join(strategies),
            prompt_version=settings.contextforge_prompt_version,
            mode=mode,
            model=(
                settings.contextforge_anthropic_model
                if mode == "live"
                else "mock-llm-v1"
            ),
            config=config,
            status="running",
        )
        db.add(run)
        db.commit()
        db.refresh(run)

    try:
        faiss_store, bm25_store = get_index_manager().get_stores(workspace_id, db)
        strategy_results: dict[str, list[dict]] = {s: [] for s in strategies}

        for case in cases:
            relevant_chunks, doc_ids, _ = resolve_relevance(db, workspace_id, case)
            for strategy in strategies:
                t0 = time.perf_counter()
                result = run_retrieval(
                    case["query"] if "query" in case else case["question"],
                    strategy,
                    faiss_store,
                    bm25_store,
                    top_k=k,
                )
                retrieval_ms = (time.perf_counter() - t0) * 1000
                retrieved_uids = [c.meta.chunk_uid for c in result.chunks]
                r_metrics = M.retrieval_metrics(
                    retrieved_uids, relevant_chunks, k, retrieval_ms
                )

                g_metrics: dict[str, Any] = {}
                answer = None
                if include_generation:
                    final = run_research(
                        query=case["question"],
                        workspace_id=workspace_id,
                        retrieval_strategy=strategy,
                        top_k=k,
                    )
                    answer = final.get("answer", "")
                    evidence_texts = [e.get("text", "") for e in (final.get("evidence") or [])]
                    g_metrics = M.evaluate_generation_case(
                        answer=answer,
                        question=case["question"],
                        expected_behavior=case.get("expected_behavior", ""),
                        expected_answer=case.get("expected_answer"),
                        citation_report=final.get("citation_report") or {},
                        abstained=bool(final.get("abstained")),
                        evidence_texts=evidence_texts,
                        latency_ms=final.get("workflow_latency_ms") or 0.0,
                        token_usage=final.get("token_usage") or {},
                        cost_estimate_usd=final.get("cost_estimate_usd"),
                    )

                combined = {**r_metrics, **g_metrics, "strategy": strategy}
                db.add(
                    EvaluationResult(
                        run_id=run.id,
                        case_uid=case["uid"],
                        category=case["category"],
                        question=case["question"],
                        metrics=combined,
                        retrieved_chunk_uids=retrieved_uids,
                        answer=(answer or "")[:8000] if include_generation else None,
                        latency_ms=int(retrieval_ms),
                        errors=None,
                    )
                )
                strategy_results[strategy].append(combined)
                db.flush()
        db.flush()

        aggregate: dict[str, Any] = {}
        for strategy, rows in strategy_results.items():
            gen_rows = [r for r in rows if "faithfulness" in r]
            aggregate[strategy] = {
                "retrieval": M.aggregate_retrieval(rows, k),
                "generation": M.aggregate_generation(gen_rows) if gen_rows else {},
            }
        run.aggregate_metrics = aggregate
        run.status = "completed"
        run.finished_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(run)
        export_json(run, db)
        export_html(run, db)
        logger.info("Evaluation run %s completed (%s cases × %s strategies)",
                    run.id, len(cases), len(strategies))
    except Exception as exc:
        logger.exception("Evaluation run failed")
        run.status = "failed"
        run.error = str(exc)[:2000]
        run.finished_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(run)
    finally:
        settings.contextforge_prompt_version = previous_prompt
    return run


# --------------------------------------------------------------------------- exports


def _run_payload(run: EvaluationRun, db: Session) -> dict:
    results = (
        db.query(EvaluationResult)
        .filter(EvaluationResult.run_id == run.id)
        .all()
    )
    return {
        "run": {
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
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        },
        "aggregate_metrics": run.aggregate_metrics or {},
        "results": [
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
        ],
    }


def export_json(run: EvaluationRun, db: Session) -> Path:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORTS_DIR / f"run_{run.id}_{run.strategy.replace('+', '_')}.json"
    path.write_text(
        json.dumps(_run_payload(run, db), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return path


def export_html(run: EvaluationRun, db: Session) -> Path:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    payload = _run_payload(run, db)
    agg = payload["aggregate_metrics"]
    path = REPORTS_DIR / f"run_{run.id}_{run.strategy.replace('+', '_')}.html"

    rows_html = []
    for r in payload["results"]:
        m = r["metrics"] or {}
        cells = "".join(
            f"<td>{html.escape(str(m.get(key, '')))}</td>"
            for key in ("precision_at_5", "recall_at_5", "mrr", "ndcg_at_5",
                        "citation_validity", "faithfulness", "abstention_correctness",
                        "latency_ms")
        )
        rows_html.append(
            f"<tr><td>{html.escape(r['case_uid'])}</td>"
            f"<td>{html.escape(r['category'])}</td>"
            f"<td class='q'>{html.escape(r['question'][:120])}</td>{cells}</tr>"
        )

    agg_html = []
    for strategy, block in agg.items():
        r = block.get("retrieval", {})
        g = block.get("generation", {})
        agg_html.append(
            f"<tr><td>{html.escape(strategy)}</td>"
            + "".join(
                f"<td>{r.get(key, '')}</td>"
                for key in ("precision_at_5", "recall_at_5", "mrr", "ndcg_at_5", "latency_ms")
            )
            + "".join(
                f"<td>{g.get(key, '')}</td>"
                for key in ("citation_validity", "faithfulness", "abstention_correctness",
                            "answer_relevance", "latency_ms")
            )
            + "</tr>"
        )

    doc = f"""<!doctype html><html><head><meta charset="utf-8">
<title>ContextForge Evaluation Run {run.id}</title>
<style>
 body{{font-family:Inter,Segoe UI,sans-serif;margin:24px;color:#0f172a;background:#f8fafc}}
 h1{{font-size:20px}} table{{border-collapse:collapse;width:100%;background:#fff;font-size:12px}}
 th,td{{border:1px solid #e2e8f0;padding:6px;text-align:left}} th{{background:#312e81;color:#fff}}
 .q{{max-width:340px}} .badge{{display:inline-block;background:#e0e7ff;padding:3px 8px;border-radius:6px;margin-right:6px}}
</style></head><body>
<h1>ContextForge Evaluation Report — Run {run.id}</h1>
<p><span class="badge">dataset: {html.escape(payload['run']['dataset'])}</span>
<span class="badge">mode: {html.escape(payload['run']['mode'])}</span>
<span class="badge">prompt: {html.escape(payload['run']['prompt_version'])}</span>
<span class="badge">model: {html.escape(payload['run']['model'])}</span>
<span class="badge">status: {html.escape(payload['run']['status'])}</span></p>
<h2>Aggregate metrics by retrieval strategy</h2>
<table><tr><th>Strategy</th><th>P@5</th><th>R@5</th><th>MRR</th><th>nDCG@5</th><th>Retr. latency ms</th>
<th>Citation validity</th><th>Faithfulness</th><th>Abstention acc.</th><th>Answer relevance</th><th>Gen. latency ms</th></tr>
{''.join(agg_html)}</table>
<h2>Per-case results</h2>
<table><tr><th>Case</th><th>Category</th><th>Question</th><th>P@5</th><th>R@5</th><th>MRR</th>
<th>nDCG@5</th><th>Cit. validity</th><th>Faithfulness</th><th>Abstention</th><th>Latency</th></tr>
{''.join(rows_html)}</table>
<p style="color:#64748b;font-size:11px">Deterministic metrics only. Metrics requiring an
LLM judge are excluded from this report and documented in docs/EVALUATION_GUIDE.md.
Cost figures are estimates with published list-price assumptions.</p>
</body></html>"""
    path.write_text(doc, encoding="utf-8")
    return path


# --------------------------------------------------------------------------- regression


def compare_runs(baseline: EvaluationRun, candidate: EvaluationRun) -> dict:
    """Detect metric regressions between two runs (same dataset assumed)."""
    threshold = 0.02
    b = baseline.aggregate_metrics or {}
    c = candidate.aggregate_metrics or {}
    comparisons: list[dict] = []
    regressions: list[dict] = []
    improvements: list[dict] = []

    for strategy in sorted(set(b) | set(c)):
        b_block = b.get(strategy, {})
        c_block = c.get(strategy, {})
        for section in ("retrieval", "generation"):
            b_metrics = b_block.get(section, {}) or {}
            c_metrics = c_block.get(section, {}) or {}
            for metric in sorted(set(b_metrics) | set(c_metrics)):
                bv, cv = b_metrics.get(metric), c_metrics.get(metric)
                if not isinstance(bv, (int, float)) or not isinstance(cv, (int, float)):
                    continue
                delta = round(cv - bv, 4)
                entry = {
                    "strategy": strategy,
                    "section": section,
                    "metric": metric,
                    "baseline": bv,
                    "candidate": cv,
                    "delta": delta,
                }
                comparisons.append(entry)
                # latency/token metrics: increase is a regression
                lower_is_better = metric.endswith("latency_ms") or metric.endswith("tokens")
                if lower_is_better:
                    if delta > threshold * 100:
                        regressions.append(entry)
                    elif delta < -threshold * 100:
                        improvements.append(entry)
                else:
                    if delta < -threshold:
                        regressions.append(entry)
                    elif delta > threshold:
                        improvements.append(entry)

    return {
        "baseline_run_id": baseline.id,
        "candidate_run_id": candidate.id,
        "baseline_prompt": baseline.prompt_version,
        "candidate_prompt": candidate.prompt_version,
        "threshold_note": (
            "Regression = metric drop > 0.02 (or latency/token increase > 2% of baseline)."
        ),
        "regressions": regressions,
        "improvements": improvements,
        "comparisons": comparisons,
        "has_regression": bool(regressions),
    }
