# ContextForge

**Retrieve. Reason. Verify.** — an advanced RAG research assistant: hybrid retrieval (dense + sparse + RRF + cross-encoder rerank), a LangGraph research agent with citation validation, workspace-isolated document intelligence (surveys, comparison tables, long-form reports), an automated evaluation lab, and an MCP server.

Everything in this repository runs **offline with no paid API**: without an `ANTHROPIC_API_KEY` the app uses a clearly-labelled **mock LLM** (`provider: mock` shown in the UI and stored on every response). Add a key to use Claude for real.

---

## What works today

| Area | Status |
|---|---|
| Auth (register/login/logout/me), JWT, RBAC, workspace isolation | ✅ verified by tests |
| Ingestion — PDF (PyMuPDF), DOCX, TXT/MD, optional OCR hook | ✅ 5 demo documents indexed |
| Hybrid retrieval — FAISS dense + BM25 sparse + RRF + cross-encoder rerank, filters, relevance floors | ✅ 4 strategies in the Retrieval Lab |
| LangGraph agent — plan → retrieve → generate → validate citations → retry → abstain | ✅ live queries answered with cited sources |
| Citations & evidence panels, execution traces | ✅ |
| Surveys / comparison matrix / research reports with CSV·MD·PDF export | ✅ all formats verified |
| Evaluation lab — 50-case dataset, P@5/R@5/MRR/nDCG@5, citation validity, faithfulness, abstention | ✅ run 2 recorded (below) |
| Monitoring — latency, tokens, traces, feedback | ✅ |
| MCP server (stdio, official SDK) + client demo | ✅ 7 tools |
| React frontend — 11 pages | ✅ verified end-to-end in a browser |
| Tests — 48 pytest cases, API verification, schema-drift guard | ✅ all green |
| Docker / GitHub Actions / Render | ✅ written (not build-verified locally — Docker isn't installed here) |

---

## Quick start (local, no API key)

Prerequisites: **Python 3.13**, **Node 24+**.

```powershell
# 1. Backend  → http://localhost:8000
cd contextforge\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# 2. Frontend → http://localhost:5173  (proxies /api to :8000)
cd contextforge\frontend
npm install
npm run dev
```

Seed the demo workspace (5 synthetic AIOps documents, indexes built in ~1 min):

```powershell
cd contextforge
backend\.venv\Scripts\python.exe scripts\seed_demo_workspace.py
```

Then open **http://localhost:5173** and sign in:

| Field | Value |
|---|---|
| Email | `demo@contextforge.dev` |
| Password | `DemoPass123!` |

You land on a workspace called **AIOps Research** with 5 processed documents and 53 indexed chunks. Register your own account instead if you prefer a clean slate.

---

## Quick start (Docker)

```bash
docker compose up --build     # backend :8000, frontend :8080
```

Open **http://localhost:8080** — nginx serves the built SPA and proxies `/api` to the API container. The backend image **bakes the embedding + reranker weights** during build, so it boots with `HF_HUB_OFFLINE=1` (first build is slow, later ones are cached). Data persists in the `contextforge_data` volume.

> Docker is not installed on the machine this repo was developed on, so the images have not been built locally; `.github/workflows/ci.yml` builds both images and health-checks the API on every push.

---

## Configuration

Copy `.env.example` to `.env` and edit. Highlights:

| Variable | Default | Notes |
|---|---|---|
| `CONTEXTFORGE_SECRET_KEY` | `change-me…` | **set a long random value in production** |
| `CONTEXTFORGE_DATABASE_URL` | SQLite (`./data/runtime/contextforge.db`) | prod: `postgresql+psycopg://user:pass@host/db` |
| `CONTEXTFORGE_LLM_PROVIDER` | `mock` | `mock` \| `anthropic` (auto-falls back to mock with no key) |
| `ANTHROPIC_API_KEY` | *(empty)* | optional; mock mode needs nothing |
| `CONTEXTFORGE_CORS_ORIGINS` | `http://localhost:5173,…` | comma separated |
| `CONTEXTFORGE_MAX_UPLOAD_MB` | `50` | per-file upload limit |
| `CONTEXTFORGE_EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | |
| `CONTEXTFORGE_RERANKER_MODEL` | `cross-encoder/ms-marco-MiniLM-L-6-v2` | |

Health check: `GET http://localhost:8000/api/health` → `{"status":"ok","llm_provider":{"mock":true,…}}`.

---

## Testing & verification

```powershell
cd contextforge\backend
pytest -q                    # 48 passed, 0 failed

cd ..
backend\.venv\Scripts\python.exe scripts\smoke_e2e.py        # full vertical slice
backend\.venv\Scripts\python.exe scripts\verify_apis.py      # 54-route API sweep (mock LLM)
backend\.venv\Scripts\python.exe scripts\check_schema_drift.py
backend\.venv\Scripts\python.exe scripts\mcp_client_demo.py  # MCP over stdio
backend\.venv\Scripts\python.exe scripts\check_requirements_lock.py
```

CI runs all of the above plus fresh-database migrations on **SQLite and PostgreSQL** (`postgres:16` service) and builds both container images: `.github/workflows/ci.yml`.

---

## Evaluation

50 labelled cases (`evaluations/datasets/contextforge_eval_v1.yaml`, labels authored from the synthetic corpus — not human-annotated) across 7 categories. Recorded result, **run 2** (mock mode, prompt v1, 4 strategies, 155 s):

| strategy | P@5 | R@5 | MRR | nDCG@5 | retrieval latency (ms) | faithfulness | abstention | citation validity |
|---|---|---|---|---|---|---|---|---|
| dense | 0.368 | 0.499 | 0.581 | 0.555 | 37.9 | 0.825 | 0.900 | 1.000 |
| sparse | 0.372 | 0.527 | 0.655 | 0.619 | 0.6 | 0.790 | 0.900 | 1.000 |
| hybrid | 0.388 | 0.504 | 0.669 | 0.616 | 34.7 | 0.850 | 0.900 | 1.000 |
| **hybrid_rerank** | **0.400** | **0.549** | **0.747** | **0.681** | 1069.9 | 0.832 | 0.900 | 1.000 |

Hybrid+rerank wins every retrieval metric at the cost of ~1 s/query for the cross-encoder. Generation metrics are mock-LLM heuristics, not model quality. See **`docs/EVALUATION_GUIDE.md`** for how to run and interpret your own.

---

## Architecture

```
frontend/   React 19 + TS + Vite + Tailwind v4 + shadcn-style UI + TanStack Query + Recharts
backend/
  app/api/          54 routes (auth, workspaces, documents, research, compare,
                    surveys, reports, evaluation, monitoring)
  app/agent/        LangGraph workflow, intent router, tools registry, LLM providers
  app/retrieval/    embedder, FAISS + BM25 stores, RRF, cross-encoder rerank, filters
  app/citations/    citation validator (labels, scope, page/section, quote support)
  app/evaluation/   dataset loader, metrics, runner, JSON/HTML reports
  app/services/     document_service, survey/report/compare engines
  alembic/          migrations (guarded drift-repair migration included)
mcp_server/         official Python MCP SDK (FastMCP), read-only, workspace-scoped
scripts/            seed, smoke, API verification, evaluation, diagnostics
evaluations/        50-case dataset + generated reports
docs/               API reference, evaluation guide, MCP guide
```

Shared rule: **one service layer** is used by FastAPI routes, LangGraph tools and MCP tools, so retrieval logic and workspace authorization exist in exactly one place.

---

## Documentation

- `docs/API_REFERENCE.md` — every endpoint, request/response shapes, export formats
- `docs/EVALUATION_GUIDE.md` — metrics, strategies, running and comparing runs
- `docs/MCP_GUIDE.md` — running the MCP server and calling its tools
- `PROJECT_STATUS.md` — hand-off document: phase status, decisions, known bugs, test results

---

## Deployment

`render.yaml` is a Render blueprint: managed PostgreSQL → API web service (Docker, disk for indexes/uploads, `alembic upgrade head` on boot) → web service serving the SPA and proxying `/api`. Set `ANTHROPIC_API_KEY` in the dashboard and flip `CONTEXTFORGE_LLM_PROVIDER=anthropic` to leave mock mode.
