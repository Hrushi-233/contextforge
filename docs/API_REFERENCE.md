# ContextForge — API reference

Base URL: `http://localhost:8000` (local) · OpenAPI UI at `/docs` · schema at `/openapi.json`

**Authentication:** `Authorization: Bearer <access_token>` on every route except `/api/auth/register`, `/api/auth/login` and `/api/health`.
Tokens come from `POST /api/auth/login` (`access_token`, `token_type: "bearer"`, `expires_in` seconds).

**Workspace scoping:** every `/api/workspaces/{workspace_id}/…` route requires membership. Non-members get **403** without leaking whether the workspace exists. `{workspace_id}` in this document is an integer.

**Errors:** `{"detail": "<message>"}` (string or a Pydantic validation array). Common codes: `401` bad/expired token, `403` not a member, `404` not found, `409` duplicate, `413` too large, `422` validation.

**Providers:** responses that involve an LLM include a `provider` object — `{"effective_provider": "mock"|"anthropic", "model": "...", "mocked": true|false}`. Mock mode is automatic when `ANTHROPIC_API_KEY` is unset.

---

## System

| Method | Path | Notes |
|---|---|---|
| GET | `/api/health` | No auth. `{status, env, llm_provider:{...mocked...}, embedding_model, ...}` |

---

## Auth — `/api/auth`

| Method | Path | Body | Response |
|---|---|---|---|
| POST | `/register` | `{email, password, full_name?}` | `201` `UserOut` |
| POST | `/login` | `{email, password}` | `TokenResponse {access_token, token_type, expires_in}` |
| POST | `/logout` | — | `OkResponse {ok: true}` |
| GET | `/me` | — | `UserOut {id, email, full_name, role, created_at}` |

Emails must be valid addresses (`.local` is rejected by validation — use `.dev`, `.test`, …). Passwords are bcrypt-hashed; login is rate-limited per IP.

---

## Workspaces — `/api/workspaces`

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `` | — | `Workspace[]` (workspaces you belong to, each with your `role`) |
| POST | `` | `{name, description?}` | `201` `Workspace` |
| GET | `/{id}` | — | `Workspace` |
| PATCH | `/{id}` | `{name?, description?}` | `Workspace` |
| DELETE | `/{id}` | — | `{ok: true}` (owner only) |
| GET | `/{id}/members` | — | `Member[] {id, user_id, email, full_name, role, created_at}` |
| POST | `/{id}/members` | `{email, role: "member"\|"owner"}` | `201` `Member` |
| DELETE | `/{id}/members/{user_id}` | — | `{ok: true}` |

`Workspace = {id, name, description, created_by, created_at, role}`.

### Dashboard (inside the research router)

| Method | Path | Response |
|---|---|---|
| GET | `/api/workspaces/{id}/dashboard` | `Dashboard {total_documents, processed_documents, indexed_chunks, research_conversations, assistant_messages, generated_surveys, generated_reports, evaluation_runs, recent_activity[]}` |

---

## Documents — `/api/workspaces/{id}/documents`

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `` | `q`, `status_filter`, `page`, `page_size` | `Page<DocumentSummary> {items, total, page, page_size}` |
| POST | `` | `multipart/form-data`: `files` (repeatable) | `UploadResult {ok, document?, error?}` per file |
| GET | `/{doc_id}` | — | `DocumentSummary` |
| PATCH | `/{doc_id}` | `{title?, authors?, publication_year?, doc_type?}` | `DocumentSummary` |
| POST | `/{doc_id}/reprocess` | — | `{ok, document}` (re-chunk + re-embed + rebuild index) |
| DELETE | `/{doc_id}` | — | `{ok: true}` (chunks + index entries removed) |
| GET | `/{doc_id}/sections` | — | `[{section_heading, paragraph_ref, page_number, text}]` |
| GET | `/{doc_id}/page-text` | `page` | `{page_number, text}` |
| GET | `/{doc_id}/file` | — | original file bytes (`Content-Disposition: attachment`) |

`DocumentSummary = {id, workspace_id, filename, title, authors, publication_year, doc_type, page_count, file_size, status: pending|processing|processed|error, chunk_count, embedding_model, processing_warning, error_message, created_at, updated_at}`.

Supported formats: **PDF** (PyMuPDF, structure-aware), **DOCX** (python-docx), **TXT**, **MD**. Size limit `CONTEXTFORGE_MAX_UPLOAD_MB` (413 above it); identical content is rejected as a duplicate (`409`).

---

## Research — `/api/workspaces/{id}`

| Method | Path | Body | Response |
|---|---|---|---|
| POST | `/query` | `{query, conversation_id?, retrieval_strategy?, top_k?}` | `QueryResponse` (below) |
| POST | `/retrieval` | `{query, strategy?, top_k?}` | `RetrievalResponse` (below) |
| GET | `/retrieval/strategies` | — | `StrategyInfo[] {id, label, description}` |
| POST | `/conversations` | `{title?}` | `201` `Conversation` |
| GET | `/conversations` | — | `Conversation[]` (newest first) |
| GET | `/conversations/{cid}/messages` | — | `Message[]` (each with `citations[]`) |
| DELETE | `/conversations/{cid}` | — | `{ok: true}` |

### `QueryResponse`

```jsonc
{
  "conversation": {"id": 1, "title": "…"},
  "message": {
    "role": "assistant", "content": "…",
    "provider": "mock", "model": "mock-llm-v1", "prompt_version": "v1",
    "workflow": "…", "retrieval_strategy": "hybrid_rerank",
    "retrieved_count": 4, "context_size": 1832,
    "latency_ms": 11112, "token_usage": {"input": 614, "output": 159},
    "cost_estimate_usd": 0.0, "abstained": false, "trace_id": "…",
    "citations": [{"source_label": "Source 1", "document_id": 3, "chunk_id": 41,
                   "page_number": 2, "section_heading": "…", "quote": "…",
                   "is_valid": 1, "validation_notes": null}]
  },
  "intent": "…", "plan_notes": ["…"],
  "retrieval": { /* strategy, timings, candidate counts */ },
  "context_notes": ["…"], "sufficiency_notes": ["…"],
  "citation_report": {"valid_count": 4, "invalid_count": 0, "checks": [...]},
  "tool_calls": [{"name": "…", "ok": true, "latency_ms": 12}],
  "generation_warnings": [], "evidence": [ /* chunk + scores */ ],
  "abstained": false,
  "workflow_latency_ms": 11112,
  "provider": {"effective_provider": "mock", "mocked": true}
}
```

Strategies: `dense`, `sparse`, `hybrid` (RRF), `hybrid_rerank` (default). The agent may abstain (`abstained: true`) when evidence is insufficient — that is a designed outcome, not an error.

### `RetrievalResponse` (Retrieval Lab)

```jsonc
{
  "strategy": "hybrid_rerank",
  "chunks": [{"chunk_uid": "…", "chunk_id": 1, "document_id": 3,
              "doc_title": "paper causalops", "text": "…",
              "page_number": 2, "section_heading": "1. Introduction",
              "dense_score": 0.497, "sparse_score": 12.1,
              "rrf_score": 0.0164, "rerank_score": 6.21, "rank": 1}],
  "dense_latency_ms": 111.0, "sparse_latency_ms": 2.0,
  "fusion_latency_ms": 0.1, "rerank_latency_ms": 1300.0, "total_latency_ms": 1413.0,
  "candidate_counts": {"dense": 20, "sparse": 20, "fused": 20},
  "notes": ["…"], "index_stats": {"chunks": 53, "embedding_model": "…"},
  "provider": {"effective_provider": "mock", "mocked": true}
}
```

A missing score is `null` (shown as “—” in the UI) — scores are never invented.

---

## Compare — `/api/workspaces/{id}/compare`

| Method | Path | Body | Response |
|---|---|---|---|
| POST | `` | `{document_ids: number[], dimensions?: string[], query?: string}` | `ComparisonResult` |
| POST | `/export` | `{…ComparisonResult, format: "csv"\|"md"\|"pdf", title?}` | file bytes + `Content-Disposition` |

`ComparisonResult = {documents:[{id,title}], dimension_titles, matrix, rows, warnings}`. Missing values are the literal `"Not Reported"`; metric types are never merged across documents.

---

## Surveys — `/api/workspaces/{id}/surveys`

| Method | Path | Body / query | Response |
|---|---|---|---|
| POST | `` | `{title, document_ids: number[]}` | `201` `Survey` (built synchronously; `status: generating → ready \| failed`) |
| GET | `` | — | `Survey[]` |
| GET | `/{sid}` | — | `Survey` |
| PATCH | `/{sid}` | `{title?, status?, rows?}` | `Survey` |
| DELETE | `/{sid}` | — | `{ok: true}` |
| POST | `/{sid}/export?format=csv\|md\|pdf` | `{}` | file bytes + `Content-Disposition` |

`Survey = {id, title, status, rows: Record<string,unknown>[], field_titles, warnings, error, created_at, updated_at}`. Rows carry one entry per source document with `sources[]` back-references.

---

## Reports — `/api/workspaces/{id}/reports`

| Method | Path | Body | Response |
|---|---|---|---|
| POST | `` | `{title, document_ids: number[]}` | `201` `Report` (`status: generating → ready \| failed`) |
| GET | `` | — | `Report[]` |
| GET | `/{rid}` | — | `Report` |
| PATCH | `/{rid}` | `{content_md}` (also `{title?}`) | `Report` — edits persist |
| DELETE | `/{rid}` | — | `{ok: true}` |
| POST | `/{rid}/export?format=md\|pdf` | `{}` | file bytes + `Content-Disposition` |

`Report = {id, title, status, content_md, document_ids[], warnings, error, created_at, updated_at}`. Generated Markdown labels unverified synthesis as *Interpretation*.

---

## Evaluation — `/api/workspaces/{id}/evaluation`

| Method | Path | Body / query | Response |
|---|---|---|---|
| POST | `/runs` | `{strategies: string[], prompt_version?, limit?, include_generation?, k?}` | `202 {id, status}` — runs in the background |
| GET | `/runs` | — | `EvalRun[]` |
| GET | `/runs/{run_id}` | — | `EvalRun` (poll until `status: completed \| failed`) |
| GET | `/runs/{run_id}/results` | — | `{run, results[], failure_count, failures[]}` |
| GET | `/runs/{run_id}/report?format=json\|html` | — | full report file |
| GET | `/compare` | `run_a`, `run_b` (ids) | regression comparison between two runs |
| GET | `/datasets` | — | dataset catalogue + case counts |

`EvalRun = {id, dataset, strategy, prompt_version, mode, model, config, status, error, aggregate_metrics, started_at, finished_at}`. Every result row persists its `metrics.strategy`.

---

## Monitoring — `/api/workspaces/{id}`

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `/dashboard` | — | `Dashboard` (see Workspaces) |
| GET | `/traces` | `page`, `page_size`, `status?`, `window_days?` | `Page<Trace>` |
| GET | `/monitoring/summary` | `window_days` (1/7/30) | `{requests, errors, avg_latency_ms, p95_latency_ms, tokens_in, tokens_out, citation_failures, cost_estimate_usd, by_strategy[]}` |
| POST | `/feedback` | `{category, answer_usefulness?, citation_usefulness?, retrieval_relevance?, ease_of_use?, survey_quality?, comment?, missing_features?, reported_errors?}` | `201` `Feedback` |
| GET | `/feedback` | — | `Feedback[]` |

Costs are estimates from configured provider list prices — never a bill.

---

## MCP server (separate process)

`mcp_server/server.py` exposes a **read-only, workspace-scoped** tool set over stdio using the official Python MCP SDK: `workspace_info`, `list_documents`, `get_document_metadata`, `search_documents`, `get_source_passage`, `get_page_text`, `compare_document_evidence`. See `docs/MCP_GUIDE.md`.

---

## Typical flow

```bash
# 1. sign in
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"demo@contextforge.dev","password":"DemoPass123!"}' | jq -r .access_token)

# 2. pick a workspace
curl -s localhost:8000/api/workspaces -H "Authorization: Bearer $TOKEN"

# 3. ask a question
curl -s -X POST localhost:8000/api/workspaces/1/query \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"query":"What open problems are reported in the AIOps survey?","retrieval_strategy":"hybrid_rerank","top_k":5}'
```
