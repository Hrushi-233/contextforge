# PROJECT_STATUS — ContextForge

**Tagline:** Retrieve. Reason. Verify.
**Root directory:** `contextforge/`
**Last updated:** 2026-12-22

This file is the hand-off document for any coding agent. Read it before doing anything.

---

## 1. Current implementation phase

**Phase 6 — Tests & verification (in progress)** · Phases 1–5 essentially complete.

Progress:
1. ✅ Workspace audit, repo init, `PROJECT_STATUS.md`, deps installed & locked.
2. ✅ Backend config, SQLAlchemy models, JWT auth, workspaces, RBAC, rate limit, audit logs.
3. ✅ Document ingestion: PDF/DOCX/TXT/MD parsing, structure-aware chunking, embeddings, per-workspace FAISS + BM25 persistent indexes, duplicate detection, reprocess/delete.
4. ✅ Advanced retrieval: dense / sparse / hybrid RRF / hybrid+cross-encoder rerank, filters, relevance floors, context engineering.
5. ✅ LangGraph research agent (plan → retrieve → generate → citation validation → retry → abstain), mock + Anthropic providers, prompt v1/v2, citation validation.
6. ✅ **Vertical slice verified end-to-end** by `scripts/smoke_e2e.py` (PASS, re-run 2026-12-19 after test-phase changes).
7. ✅ Research productivity APIs: comparison, literature survey (+CSV/MD/PDF export), reports (+MD/PDF export), monitoring/dashboard/feedback, evaluation lab — **all executed & verified** by `scripts/verify_apis.py` (VERIFY_EXIT=0).
8. ✅ Evaluation framework: 50-case dataset (`evaluations/datasets/contextforge_eval_v1.yaml`, labels authored from synthetic corpus — not human-annotated), deterministic metrics (P@K/R@K/MRR/nDCG, citation validity, faithfulness, abstention), runner with JSON/HTML export + regression compare.
9. ✅ Alembic: initial migration generated & verified (19/19 tables on fresh DB; existing DB stamped `head`). `scripts/verify_migrations.py`.
10. ✅ MCP server (`mcp_server/server.py`, official SDK/FastMCP, read-only, workspace-scoped) + client demo (`scripts/mcp_client_demo.py`) + seed script (`scripts/seed_demo_workspace.py`, all 5 demo docs ingested). **Demo PASSES end-to-end (2026-12-21)** after fixing a stdio-only stall (see bug 4).
11. ✅ **Pytest suite: 48 passed / 0 failed** (2026-12-22) — 5 product bugs found & fixed (see §7).
12. ✅ **Real 50-case evaluation run** (run 2, 2026-12-22, all 4 strategies, mode=mock, 155s) — metrics recorded in §7; JSON/HTML reports in `evaluations/reports/`.
13. ⬜ Frontend (entire React/TS/Vite/Tailwind app) — largest remaining item.
14. ⬜ Dockerfile / GitHub Actions / Render config (Docker not installed locally).
15. ⬜ Docs (README, EVALUATION_GUIDE, API reference).

---

## 2. Environment facts (verified 2026-12-15)

| Item | Value |
|---|---|
| OS | Windows 11, PowerShell |
| Python | 3.13.9 (`python` on PATH) — spec asked for 3.11/3.12, 3.13 is what exists; deps chosen must support 3.13 |
| Node / npm | v24.14.0 / 11.9.0 |
| Git | 2.53.0.windows.2 |
| Docker | **NOT installed** — Dockerfiles/compose written but cannot be locally verified |
| ANTHROPIC_API_KEY | **not set** → application runs in **mock mode** by default |
| Working dir git repo | `C:\Users\rishi` is a git repo with zero commits; `contextforge/` gets its own `.git` |

---

## 3. Completed features

- Project skeleton, dependency lock (`backend/requirements.lock.txt`), `.env.example`, `.gitignore`.
- Auth: register / login / logout / me, bcrypt hashing, JWT with expiry, rate limiting, audit logs.
- Workspaces: CRUD, owner/member roles, membership authorization dependency (403 without leaking existence).
- Document management: multi-upload, validation, size limits, content-hash duplicate detection (409), metadata correction, reprocess, delete, sections/page-text APIs.
- Ingestion: PyMuPDF structure-aware PDF parsing (+optional OCR fallback module), DOCX heading/paragraph refs, TXT/MD, metadata extraction (never invented), structure-aware chunking (~500 tok / ~80 overlap).
- Retrieval: Sentence-Transformers + FAISS (cosine via normalized IP), BM25, RRF fusion, cross-encoder rerank, per-workspace persistent indexes (JSON sidecars, no pickle), index rebuild on change, filters (document/year/type), relevance floors for abstention.
- Context engineering: dedupe, per-document balancing, token budget, source labels, untrusted-content delimiters.
- LangGraph agent with 7 intents, query rewriting/decomposition, bounded tool loop (≤3), citation validation with ≤1 regeneration, abstention, error node.
- Research tools registry (7 tools) shared by API/agent/MCP, typed schemas, workspace-scoped.
- Citation validator (label existence, workspace scope, chunk existence, page/section consistency, quote support).
- Retrieval Lab API (4 strategies, all stage scores + latencies).
- Chat persistence: conversations, messages, citations, execution traces.
- Mock LLM provider (clearly labelled, deterministic, offline) + Anthropic provider with native tool calling.
- Demo documents generator (`scripts/generate_demo_docs.py`, 3 synthetic PDFs + 1 MD).
- **`scripts/smoke_e2e.py` — PASSES: upload→ingest→index→retrieve→answer→citations→abstention→isolation.**

---

## 4. Features in progress

- (none — backend phases 1–6 complete and verified)

---

## 5. Pending features

- Frontend (React/TS/Vite/Tailwind/shadcn/Recharts — not started, `frontend/` empty).
- Docker / GitHub Actions / Render config (`.github/workflows/` exists but is empty).
- Docs (README, EVALUATION_GUIDE, API reference).

---

## 6. Known bugs

- (none open — all found bugs are fixed and listed in §7)

---

## 7. Test results

- `scripts/smoke_e2e.py`: **PASS** (all checks; last run 2026-12-19, 5 demo docs, citations valid, abstention + isolation OK).
- `backend/tests/` pytest suite: **48 passed, 0 failed** (2026-12-22) — auth, workspaces/isolation, documents (validation, duplicate, oversize, metadata, delete), chunker, RRF + ranking metrics, relevance-floor regression, citation validation, security (tool scoping, prompt-injection guards), evaluation dataset integrity (50 cases, category counts) + generation metrics.
- `scripts/verify_migrations.py`: **PASS** (19/19 tables on Alembic-migrated DB).
- `scripts/mcp_client_demo.py`: **PASS** (2026-12-21/22) — all 7 tools exercised end-to-end over stdio subprocess: workspace_info, list_documents, search_documents (1.1s), get_source_passage, get_page_text, compare_document_evidence, invalid-args handling. Warmup at startup ~21s (torch import); tool calls in ms afterwards.
- `scripts/check_schema_drift.py`: **SCHEMA OK** (2026-12-22) — real DB schema matches SQLAlchemy models after the guarded repair migration `f3a91c7d2e58`.

### Full 50-case evaluation (run 2, 2026-12-22 — the recorded result)

Mode=mock (no API key), prompt v1, 4 strategies, 50 cases, 200 result rows, 155s total. Reports: `evaluations/reports/run_2_dense_sparse_hybrid_hybrid_rerank.{json,html}`.

| strategy | P@5 | R@5 | MRR | nDCG@5 | retrieval latency (ms) | relevance | faithfulness | abstention | citation validity | expected answer |
|---|---|---|---|---|---|---|---|---|---|---|
| dense | 0.368 | 0.499 | 0.581 | 0.555 | 37.9 | 0.408 | 0.825 | 0.900 | 1.000 | 0.600 |
| sparse | 0.372 | 0.527 | 0.655 | 0.619 | 0.6 | 0.498 | 0.790 | 0.900 | 1.000 | 0.600 |
| hybrid | 0.388 | 0.504 | 0.669 | 0.616 | 34.7 | 0.453 | 0.850 | 0.900 | 1.000 | 0.700 |
| **hybrid_rerank** | **0.400** | **0.549** | **0.747** | **0.681** | **1069.9** | 0.393 | 0.832 | 0.900 | 1.000 | 0.700 |

Notes (honest, not tuned): hybrid_rerank wins every retrieval metric at the cost of ~1s/query cross-encoder latency; generation metrics are mock-LLM heuristics (no API key), not model quality. Run 1 (pre-fix) is retained for comparison in `evaluations/reports/run_1_*`.

### Bugs found & fixed by tests (2026-12-19)

1. **Citation validator `invalid_count` undercounted** — page/section/workspace mismatches set `check.valid=False` but never incremented `invalid_count` (only unknown labels did). Fixed in `citations/validator.py`.
2. **GET /workspaces/{id} 500 after delete** — stale membership rows passed auth, then `_workspace_out(None)` crashed. Now returns 404.
3. **DOCX/TXT/MD titles used hash-prefixed stored filename** (`34791e32... notice prompt...`) — `parse_docx`/`parse_text` now accept the original filename for title fallback.
4. **MCP server hung for minutes on the first `search_documents` over stdio** — faulthandler stack dumps pinned the stall at `LoadLibraryExW` of numpy's extension module (`_imp.create_dynamic`), reached via a lazy `hybrid_search` import inside the tool call. A 6-way spawn bisect (`scripts/diag_numpy_spawn.py`) ruled out creation flags, env, pipes and anyio as causes; the same imports finish in <1s at process start. Fixed by warming up native modules + embedding/reranker models at server startup (`_warmup()` in `mcp_server/server.py`, per-stage logged). Debug prints replaced by `contextforge.mcp.tool` INFO timing logs; optional stack-dump diagnostics remain behind `CONTEXTFORGE_MCP_STACKDUMP=<file>`.

### Bugs found & fixed by the evaluation run (2026-12-22)

5. **Cross-encoder score floor rejected legitimate evidence** — `_drop_low_relevance` kept a chunk only if `rerank_score >= 0.0`, but ms-marco logits are uncalibrated (relevant passages can score −4 or lower; `fact-01` scored +9.3, `sem-01` top hit −4.0). Result: 22/50 hybrid_rerank cases dropped all 5 chunks and spuriously abstained (run 1 faithfulness 0.388 / citation validity 0.640). Fixed: a chunk is evidence if it passes the rerank floor **OR** the dense floor **OR** has no scores (BM25-only). Verified: all failing queries keep 5/5 chunks; regression tests in `test_retrieval_metrics.py`.
6. **Metric key collision** — generation metrics used key `latency_ms` for *workflow* latency; `{**retrieval, **generation}` overwrote the retrieval-only latency, so aggregates reported workflow time as retrieval latency (run 1 showed an impossible 7968ms "retrieval" mean). Fixed: renamed to `workflow_latency_ms`; retrieval latency now honest (0.6–1070ms by strategy).
7. **Evaluation rows had no strategy field** — `EvaluationResult.metrics` didn't record which strategy produced it, so per-strategy analysis relied on fragile insertion-order grouping. Fixed: `combined` metrics now persist `"strategy"`; failure-analysis API responses inherit it.

---

## 8. Important architectural decisions

| # | Decision | Rationale |
|---|---|---|
| D1 | Mock LLM mode is the default when `ANTHROPIC_API_KEY` is absent | No paid API required for development/CI; mock responses are clearly labelled `provider: mock` and never presented as real API output. |
| D2 | Single shared service layer used by FastAPI routes, LangGraph tools, and MCP tools | Prevents duplicated retrieval logic and keeps authorization in one place (D2 also satisfies §7 modular boundaries). |
| D3 | Per-workspace FAISS index files + per-workspace BM25 pickles under `data/indexes/<workspace_id>/` | Simple persistence, workspace isolation, rebuildable from DB chunks. |
| D4 | Workspace-scoped authorization enforced in a single dependency (`get_workspace_member`) | Cross-workspace isolation is testable in one place. |
| D5 | SQLite locally / PostgreSQL in production via `DATABASE_URL` | Standard dual-backend SQLAlchemy models. |

---

## 9. Setup commands

```powershell
# Backend
cd contextforge\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy ..\.env.example ..\.env   # edit as needed
uvicorn app.main:app --reload --port 8000

# Frontend
cd contextforge\frontend
npm install
npm run dev        # http://localhost:5173, proxies /api -> :8000

# Tests
cd contextforge\backend
pytest

# Demo workspace seed (uploads data/demo_documents into workspace 'AIOps Research')
python ..\scripts\seed_demo_workspace.py

# MCP server demo (stdio, scoped demo workspace)
python ..\scripts\mcp_client_demo.py

# Evaluation: triggered via API (POST /api/workspaces/{id}/evaluation/runs)
# or programmatically: app.evaluation.runner.run_evaluation(db, workspace_id=...)

# Verify Alembic migration state
python ..\scripts\verify_migrations.py
```

---

## 10. Next recommended action

1. ~~Finish + run the pytest suite~~ — done (48 passed).
2. ~~Run `scripts/mcp_client_demo.py`~~ — done (PASS).
3. ~~End-to-end verify the new APIs~~ — done (`scripts/verify_apis.py` VERIFY_EXIT=0).
4. ~~Run the 50-case evaluation, record real metrics~~ — done (run 2, §7).
5. **Frontend (largest item, `frontend/` is empty)** — React/TS/Vite/Tailwind/shadcn/Recharts against the verified APIs.
6. Then Docker/GitHub Actions/Render config (`.github/workflows/` is empty), docs (README, EVALUATION_GUIDE, API reference).
