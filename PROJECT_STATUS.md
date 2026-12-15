# PROJECT_STATUS — ContextForge

**Tagline:** Retrieve. Reason. Verify.
**Root directory:** `contextforge/`
**Last updated:** 2026-12-15

This file is the hand-off document for any coding agent. Read it before doing anything.

---

## 1. Current implementation phase

**Phase 4 — Agentic research (in progress)** · Phases 1–3 essentially complete.

Progress (2026-12-15):
1. ✅ Workspace audit, repo init, `PROJECT_STATUS.md`, deps installed & locked.
2. ✅ Backend config, SQLAlchemy models, JWT auth, workspaces, RBAC, rate limit, audit logs.
3. ✅ Document ingestion: PDF/DOCX/TXT/MD parsing, structure-aware chunking, embeddings, per-workspace FAISS + BM25 persistent indexes, duplicate detection, reprocess/delete.
4. ✅ Advanced retrieval: dense / sparse / hybrid RRF / hybrid+cross-encoder rerank, filters, relevance floors, context engineering (dedupe, doc balancing, token budget, trusted/untrusted separation).
5. ✅ LangGraph research agent (plan → retrieve → generate w/ bounded native tool loop → citation validation → 1 retry → abstain), mock + Anthropic providers, prompt v1/v2.
6. ✅ Citation validation module.
7. ✅ **Vertical slice verified end-to-end** by `scripts/smoke_e2e.py` (all PASS).
8. ⬜ Remaining APIs: comparison, literature survey (+exports), reports, evaluation, monitoring.
9. ⬜ MCP server + client demo.
10. ⬜ Pytest suite, frontend, evaluation dataset/runner, docs, Docker/CI.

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

- Project skeleton and foundation config.

---

## 5. Pending features

Everything not listed under "Completed".

---

## 6. Known bugs

- None recorded yet.

---

## 7. Test results

- Not yet run.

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

# MCP server demo (stdio, scoped demo workspace)
python ..\mcp_server\server.py
python ..\mcp_server\client_demo.py

# Evaluation (deterministic, no LLM key needed)
python ..\evaluations\runner.py --mode mock
```

---

## 10. Next recommended action

Continue Phase 1: backend config/core (settings, security, DB session), SQLAlchemy models, auth + workspace APIs, then run the first pytest smoke tests.
