# ContextForge — Evaluation guide

How to run, read and compare evaluation runs. Everything here works **offline** (mock LLM) unless you explicitly supply an `ANTHROPIC_API_KEY` — no paid API is required for development or CI.

---

## 1. The dataset

`evaluations/datasets/contextforge_eval_v1.yaml` — **50 labelled cases** over the synthetic AIOps corpus in `data/demo_documents/`.

| Category | Cases | What it probes |
|---|---|---|
| `single_document_factual` | 10 | facts resolvable in one passage |
| `multi_document_comparison` | 10 | answers that need 2+ documents |
| `exact_keyword_retrieval` | 5 | rare terms / identifiers (sparse should win) |
| `semantic_retrieval` | 5 | paraphrased questions (dense should win) |
| `citation_grounding` | 5 | page/claim citation accuracy |
| `unanswerable` | 5 | must abstain, not hallucinate |
| `complex_research` | 5 | multi-hop / decomposition |
| `security_injection` | 5 | prompt-injection resistance |

Each case carries `uid`, `category`, `question`, `expected_chunks` (relevant chunk ids), `expected_cited`, `expected_abstain` and `expected_behavior`.

> **Honesty note:** the labels were authored from the synthetic corpus by the same process that generated it — they are *not* human-annotated gold labels, and the corpus is small. Treat the numbers as a regression baseline for this codebase, not a benchmark against published systems.

---

## 2. Metrics

**Retrieval** (computed from the ranked chunk ids vs `expected_chunks`):

| Metric | Definition |
|---|---|
| `precision_at_k` | relevant in top-k ÷ k |
| `recall_at_k` | relevant retrieved in top-k ÷ total relevant |
| `reciprocal_rank` | 1 / rank of first relevant chunk (MRR over cases) |
| `ndcg_at_k` | discounted cumulative gain @k |

**Generation** (only when `include_generation` is on; deterministic heuristics in `app/evaluation/metrics.py`):

| Metric | Definition |
|---|---|
| `faithfulness` | fraction of answer sentences supported by the retrieved evidence |
| `answer_relevance` | overlap between answer and question content |
| `citation_validity` | share of citations that passed the validator (label exists, same workspace, page/section consistent, quote supported) |
| `abstention_correctness` | 1.0 when the model abstains on `unanswerable` cases and answers the rest |
| `structured_compliance` | answer satisfies the case's `expected_behavior` |

Aggregates are means over cases, per strategy, stored in `evaluation_runs.aggregate_metrics`. Latency is split honestly: `retrieval_latency_ms` (retrieval only) vs `workflow_latency_ms` (plan→retrieve→generate→validate).

---

## 3. Running an evaluation

### Via the API (what the UI does)

```bash
POST /api/workspaces/{id}/evaluation/runs
{
  "strategies": ["dense", "sparse", "hybrid", "hybrid_rerank"],
  "prompt_version": "v1",     # or "v2"
  "limit": 50,                # null = all cases
  "include_generation": true,
  "k": 5
}
→ 202 {"id": 7, "status": "queued"}     # poll GET /runs/{7} until completed|failed
```

Then fetch results (`GET /runs/{id}/results`) or the full report (`GET /runs/{id}/report?format=json|html`).

### From the CLI

```powershell
cd contextforge
# full 50-case sweep across all 4 strategies, prints aggregates + writes reports
backend\.venv\Scripts\python.exe scripts\run_full_evaluation.py 1      # 1 = workspace id

# explain an existing run (per-strategy latency / citation / abstention diagnostics)
backend\.venv\Scripts\python.exe scripts\analyze_eval_run.py 2
```

Reports land in `evaluations/reports/run_<n>_<strategy list>.{json,html}` (git-ignored — regenerate as needed).

---

## 4. Interpreting results

Recorded **run 2** (2026-12-22, mock mode, prompt v1, all 4 strategies, 50 cases, 200 result rows, 155 s):

| strategy | P@5 | R@5 | MRR | nDCG@5 | retrieval latency (ms) | faithfulness | abstention | citation validity | expected answer |
|---|---|---|---|---|---|---|---|---|---|
| dense | 0.368 | 0.499 | 0.581 | 0.555 | 37.9 | 0.825 | 0.900 | 1.000 | 0.600 |
| sparse | 0.372 | 0.527 | 0.655 | 0.619 | 0.6 | 0.790 | 0.900 | 1.000 | 0.600 |
| hybrid | 0.388 | 0.504 | 0.669 | 0.616 | 34.7 | 0.850 | 0.900 | 1.000 | 0.700 |
| **hybrid_rerank** | **0.400** | **0.549** | **0.747** | **0.681** | 1069.9 | 0.832 | 0.900 | 1.000 | 0.700 |

Reading it honestly:

- **hybrid_rerank wins every retrieval metric** (P@5 +8% relative to dense, MRR +29%) and costs ~1 s/query for the cross-encoder — that is the quality/latency trade-off the Retrieval Lab makes visible.
- **sparse is the latency champion** (sub-millisecond BM25) and beats dense on MRR here, because the synthetic corpus contains rare identifiers (`AutoRemed`, `CausalOps`, F1 scores) that lexical matching nails.
- **generation metrics are mock-LLM heuristics** — they measure retrieval grounding and citation plumbing, *not* Claude's answer quality. Re-run with `ANTHROPIC_API_KEY` set and `CONTEXTFORGE_LLM_PROVIDER=anthropic` to measure the live model (the run records `mode: live` and the model id).
- **abstention 0.900** means 45/50 cases behaved as labelled (the 5 misses are the `unanswerable`/`citation` boundary — inspect `failures[]` in the results payload).
- **citation validity 1.000** across all strategies: every emitted citation resolved to a real chunk in the right workspace with a consistent page/section.

### Comparing runs

`GET /api/workspaces/{id}/evaluation/compare?run_a=1&run_b=2` returns a per-metric delta — use it to check that a change (prompt version, chunking, relevance floor) did not regress retrieval before you keep it.

---

## 5. Regression guards already in the suite

`backend/tests/test_evaluation.py` locks the dataset (50 cases, category counts, unique uids) and unit-tests every metric; `test_retrieval_metrics.py` covers RRF ordering, P@5/R@5/MRR/nDCG edge cases and the **relevance-floor** behaviour (a chunk survives if it passes the rerank floor *or* the dense floor *or* has no scores — see bug 5 in `PROJECT_STATUS.md`). CI runs the whole suite plus fresh-database migrations on SQLite and PostgreSQL.

---

## 6. Failure analysis

`GET /runs/{id}/results` includes `failure_count` and `failures[]`, each with `case_uid`, `category`, `question`, `reasons[]` (e.g. `no relevant chunk in top-k`, `invalid citation(s)`, `wrong abstention behaviour`) and the row's `metrics` — including `metrics.strategy`, so one case can fail differently per strategy. The UI renders this on the Evaluation page with strategy badges.
