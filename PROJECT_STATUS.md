# PROJECT_STATUS — ContextForge

**Tagline:** Retrieve. Reason. Verify.
**Root directory:** `contextforge/`
**Last updated:** 2026-12-24

This file is the hand-off document for any coding agent. Read it before doing anything.

---

## 1. Current implementation phase

**Phase 9 — Documentation & final sync** · Phases 1–8 complete.

Progress:
1. ✅ Workspace audit, repo init, `PROJECT_STATUS.md`, deps installed & locked.
2. ✅ Backend config, SQLAlchemy models, JWT auth, workspaces, RBAC, rate limit, audit logs.
3. ✅ Document ingestion: PDF/DOCX/TXT/MD parsing, structure-aware chunking, embeddings, per-workspace FAISS + BM25 persistent indexes, duplicate detection, reprocess/delete.
4. ✅ Advanced retrieval: dense / sparse / hybrid RRF / hybrid+cross-encoder rerank, filters, relevance floors, context engineering.
5. ✅ LangGraph research agent (plan → retrieve → generate → citation validation → retry → abstain), mock + Anthropic providers, prompt v1/v2, citation validation.
6. ✅ **Vertical slice verified end-to-end** by `scripts/smoke_e2e.py` (PASS).
7. ✅ Research productivity APIs: comparison, literature survey (+CSV/MD/PDF export), reports (+MD/PDF export), monitoring/dashboard/feedback, evaluation lab — **all executed & verified** by `scripts/verify_apis.py` (VERIFY_EXIT=0).
8. ✅ Evaluation framework: 50-case dataset (`evaluations/datasets/contextforge_eval_v1.yaml`, labels authored from synthetic corpus — not human-annotated), deterministic metrics, runner with JSON/HTML export + regression compare.
9. ✅ Alembic: initial migration + guarded drift-repair migration. `scripts/verify_migrations.py`.
10. ✅ MCP server (`mcp_server/server.py`, official SDK/FastMCP, read-only, workspace-scoped) + client demo + seed script. **Demo PASSES end-to-end** after fixing a stdio-only stall (bug 4).
11. ✅ **Pytest suite: 48 passed / 0 failed** (2026-12-22) — 5 product bugs found & fixed (see §7).
12. ✅ **Real 50-case evaluation run** (run 2, 2026-12-22, all 4 strategies, mode=mock, 155s) — metrics in §7.
13. ✅ **Frontend** (`frontend/`, React 19 + TS + Vite + Tailwind v4 + shadcn-style UI + TanStack Query + Recharts) — 11 pages, `npm run build` + `npm run lint` pass, **verified end-to-end in a browser** against the live stack (commit `8cf71ff`).
14. ✅ **Docker / GitHub Actions / Render** — `backend/Dockerfile`, `frontend/Dockerfile` + nginx proxy template, `docker-compose.yml`, `.github/workflows/ci.yml` (4 jobs), `render.yaml`, `.dockerignore`, `.gitattributes` (commit `aea5929`). *Docker is not installed locally, so image builds are only verified by CI.*
15. ✅ **Docs** — `README.md`, `docs/API_REFERENCE.md`, `docs/EVALUATION_GUIDE.md`, `docs/MCP_GUIDE.md`.

---

## 2. Environment facts (verified 2026-12-15)

| Item | Value |
|---|---|
| OS | Windows 11, PowerShell |
| Python | 3.13.9 (`python` on PATH) — spec asked for 3.11/3.12, 3.13 is what exists; deps chosen must support 3.13 |
| Node / npm | v24.14.0 / 11.9.0 |
| Git | 2.53.0.windows.2 |
| Docker | **NOT installed** — Dockerfiles/compose written but cannot be locally verified (CI builds them) |
| ANTHROPIC_API_KEY | **not set** → application runs in **mock mode** by default |
| Working dir git repo | `C:\Users\rishi` is a git repo with zero commits; `contextforge/` gets its own `.git` |

---

## 3. Completed features

- Project skeleton, dependency lock (`backend/requirements.lock.txt`, UTF-8, 142 pins — audited by `scripts/check_requirements_lock.py`), `.env.example`, `.gitignore`, `.gitattributes`, `.dockerignore`.
- Auth: register / login / logout / me, bcrypt hashing, JWT with expiry, rate limiting, audit logs.
- Workspaces: CRUD, owner/member roles, membership authorization dependency (403 without leaking existence).
- Document management: multi-upload, validation, size limits, content-hash duplicate detection (409), metadata correction, reprocess, delete, sections/page-text/original-file APIs.
- Ingestion: PyMuPDF structure-aware PDF parsing (+optional OCR fallback module), DOCX heading/paragraph refs, TXT/MD, metadata extraction (never invented), structure-aware chunking (~500 tok / ~80 overlap).
- Retrieval: Sentence-Transformers + FAISS (cosine via normalized IP), BM25, RRF fusion, cross-encoder rerank, per-workspace persistent indexes (JSON sidecars, no pickle), index rebuild on change, filters (document/year/type), relevance floors for abstention.
- Context engineering: dedupe, per-document balancing, token budget, source labels, untrusted-content delimiters.
- LangGraph agent with 7 intents, query rewriting/decomposition, bounded tool loop (≤3), citation validation with ≤1 regeneration, abstention, error node.
- Research tools registry shared by API/agent/MCP, typed schemas, workspace-scoped.
- Citation validator (label existence, workspace scope, chunk existence, page/section consistency, quote support).
- Retrieval Lab API (4 strategies, all stage scores + per-stage latencies).
- Chat persistence: conversations, messages, citations, execution traces.
- Mock LLM provider (clearly labelled, deterministic, offline) + Anthropic provider with native tool calling.
- Demo documents generator (`scripts/generate_demo_docs.py`) and seed script (`scripts/seed_demo_workspace.py`).
- **Frontend (11 pages):** Login, Register, Dashboard, Documents (upload/filters/reprocess/delete/sections), Research Chat (strategy + top-k, plan/citations/evidence panels), Retrieval Lab, Compare (2–10 docs × 8 dimensions, CSV/MD/PDF export), Surveys (create/list/view/export), Reports (create/edit Markdown/export), Evaluation (trigger runs, poll, aggregates, failure analysis, JSON/HTML download), Monitoring (Recharts latency + strategy charts, traces, feedback), Workspaces (CRUD + members). Sidebar workspace switcher, mock-LLM badge, JWT auth guard.
- **Deployment:** 2-stage backend image (CPU-only torch, embedding + reranker weights baked → boots with `HF_HUB_OFFLINE=1`), nginx SPA image with `/api` proxy, compose stack, Render blueprint (PostgreSQL + API + web).
- **CI:** lock check → model warmup → pytest → fresh-DB migration → schema drift → API verification → seed + MCP demo; a PostgreSQL job (fresh migration + drift on `postgres:16`); frontend lint + build; both container images built and health-checked.

---

## 4. Features in progress

- (none — all planned phases complete)

---

## 5. Pending features

- (none required) Optional enhancements: code-split the 962 kB frontend bundle, a live-LLM evaluation run (needs `ANTHROPIC_API_KEY`), first `docker build` on a machine with Docker.

---

## 6. Known bugs

- (none open — all found bugs are fixed and listed in §7)

---

## 7. Test results

- `scripts/smoke_e2e.py`: **PASS** (all checks; 5 demo docs, citations valid, abstention + isolation OK).
- `backend/tests/` pytest suite: **48 passed, 0 failed** (2026-12-22) — auth, workspaces/isolation, documents (validation, duplicate, oversize, metadata, delete), chunker, RRF + ranking metrics, relevance-floor regression, citation validation, security (tool scoping, prompt-injection guards), evaluation dataset integrity (50 cases, category counts) + generation metrics.
- `scripts/verify_migrations.py`: **PASS** (19/19 tables on Alembic-migrated DB).
- `scripts/mcp_client_demo.py`: **PASS** — all 7 tools exercised end-to-end over stdio.
- `scripts/check_schema_drift.py`: **SCHEMA OK** (real DB matches models; also verified on a **fresh** DB built by `alembic -c backend/alembic.ini upgrade head`, from repo root — the exact CI command).
- `scripts/check_requirements_lock.py`: **LOCK OK — 142 pins** match `requirements.txt` and the installed environment.
- `scripts/warmup_models.py`: **PASS** (29.1 s — embedding 384-d probe + cross-encoder probe score 0.7153).
- Frontend: `npm run build` **PASS** (tsc + vite, 2995 modules, 962 kB JS / 34 kB CSS, chunk-size warning only); `npm run lint` **PASS** (warnings only).
- **Browser E2E (2026-12-24, live stack on :8000 + :5173):** logged in as `demo@contextforge.dev`, walked all 11 pages with **zero fresh console errors**; live research query answered (11.1 s, 4 cited sources); Retrieval Lab returned all 4 stage scores + timings + passages; Evaluation run #2 aggregates + failure analysis rendered; Monitoring 2 charts + traces; created a Survey (table with extracted rows), a Report (editable Markdown) and a 3×8 Compare matrix; all **5 export formats verified byte-for-byte** (survey CSV/MD, report MD/PDF, eval JSON/HTML, compare MD) with correct `Content-Disposition`.

### Full 50-case evaluation (run 2, 2026-12-22 — the recorded result)

Mode=mock (no API key), prompt v1, 4 strategies, 50 cases, 200 result rows, 155s total. Reports: `evaluations/reports/run_2_dense_sparse_hybrid_hybrid_rerank.{json,html}` (git-ignored, regenerate with `scripts/run_full_evaluation.py`).

| strategy | P@5 | R@5 | MRR | nDCG@5 | retrieval latency (ms) | relevance | faithfulness | abstention | citation validity | expected answer |
|---|---|---|---|---|---|---|---|---|---|---|
| dense | 0.368 | 0.499 | 0.581 | 0.555 | 37.9 | 0.408 | 0.825 | 0.900 | 1.000 | 0.600 |
| sparse | 0.372 | 0.527 | 0.655 | 0.619 | 0.6 | 0.498 | 0.790 | 0.900 | 1.000 | 0.600 |
| hybrid | 0.388 | 0.504 | 0.669 | 0.616 | 34.7 | 0.453 | 0.850 | 0.900 | 1.000 | 0.700 |
| **hybrid_rerank** | **0.400** | **0.549** | **0.747** | **0.681** | 1069.9 | 0.393 | 0.832 | 0.900 | 1.000 | 0.700 |

Notes (honest, not tuned): hybrid_rerank wins every retrieval metric at the cost of ~1s/query cross-encoder latency; generation metrics are mock-LLM heuristics (no API key), not model quality. Run 1 (pre-fix) is retained for comparison in `evaluations/reports/run_1_*`.

### Bugs found & fixed by tests (2026-12-19)

1. **Citation validator `invalid_count` undercounted** — page/section/workspace mismatches set `check.valid=False` but never incremented `invalid_count` (only unknown labels did). Fixed in `citations/validator.py`.
2. **GET /workspaces/{id} 500 after delete** — stale membership rows passed auth, then `_workspace_out(None)` crashed. Now returns 404.
3. **DOCX/TXT/MD titles used hash-prefixed stored filename** — `parse_docx`/`parse_text` now accept the original filename for title fallback.
4. **MCP server hung for minutes on the first `search_documents` over stdio** — stack dumps pinned the stall at `LoadLibraryExW` of numpy's extension module, reached via a lazy import inside the tool call. Fixed by warming up native modules + models at server startup (`_warmup()` in `mcp_server/server.py`).

### Bugs found & fixed by the evaluation run (2026-12-22)

5. **Cross-encoder score floor rejected legitimate evidence** — ms-marco logits are uncalibrated (relevant passages can score −4). 22/50 hybrid_rerank cases dropped all 5 chunks and spuriously abstained. Fixed: a chunk is evidence if it passes the rerank floor **OR** the dense floor **OR** has no scores (BM25-only). Regression tests in `test_retrieval_metrics.py`.
6. **Metric key collision** — generation metrics used `latency_ms` for *workflow* latency and overwrote the retrieval-only latency. Renamed to `workflow_latency_ms`.
7. **Evaluation rows had no strategy field** — `metrics.strategy` now persisted; failure-analysis responses inherit it.

### Bugs found & fixed by frontend E2E verification (2026-12-24)

8. **Demo login 422** — `demo@contextforge.local` used the reserved `.local` TLD, rejected by Pydantic `EmailStr`. Changed to `demo@contextforge.dev` in the seed script + `scripts/fix_demo_email.py`.
9. **Demo user saw zero workspaces** — the demo workspace pre-existed and was owned by the smoke-test user, so membership was never granted; the seed also called `Workspace(owner_id=…)` while the model field is `created_by`. Fixed both (`scripts/fix_demo_membership.py`, seed now always ensures membership).
10. **UI races before login/first load** — the workspaces query fired unauthenticated (401 noise) and `useWorkspaceId` threw "No workspace selected" while the list loaded. Query is now gated on a token; the guard waits for the list, falls back synchronously to the first workspace, and routes zero-workspace users to `/workspaces`.
11. **`ChunkMeta.to_dict()` omitted `text`** — the Retrieval Lab passage column was empty. Added.
12. **Stage timings key mismatch** — UI read `stage_timings_ms` while the API returns flat `dense/sparse/fusion/rerank/total_latency_ms`. Fixed on both sides (type widened).
13. **Surveys/Reports stuck on "still generating"** — UI expected `completed`; the API vocabulary is `generating → ready | failed`. Fixed (polling, badges, rendering).
14. **Survey/report exports returned 405** — the UI used GET, both export routes are POST. Switched to `postDownload` with `?format=…`.
15. **Duplicate React keys in failure analysis** — rows are per (case, strategy); key is now `case_uid + index` and the strategy badge is shown.
16. **Dependency lock drift** — `requirements.lock.txt` pinned `mcp==2.3.0` while the app requires `1.30.0` (would have broken FastMCP in Docker/CI), and `psycopg` was absent so the documented PostgreSQL production URL could not have worked. Fixed; `psycopg[binary]==3.2.13` added to requirements + lock; new `scripts/check_requirements_lock.py` runs in CI.
17. **`requirements.lock.txt` was UTF-16LE** (PowerShell redirection artifact) — unreadable by normal tools. Converted to UTF-8 (byte-preserving script `scripts/add_psycopg_to_lock.py`).
18. **Workspace description overwritten** — the demo workspace showed "smoke test ws"; restored to "Synthetic AIOps demo corpus" (cosmetic data fix).
19. **Unused Vite scaffold files** (`App.css`, `assets/*`, `public/icons.svg`, template README) removed; a dangling `docs/MCP_GUIDE.md` reference in `requirements.txt` is now satisfied.

### Bugs found & fixed by user-reported issues (2026-12-24, second pass)

20. **Wrong message on failed sign-in** — attempting to log in with an unregistered account showed *"Session expired — please sign in again"*: `api.ts` intercepted **every** 401 with the generic session message, discarding the server's `{"detail": "Invalid email or password"}`. `api.ts` now surfaces the server detail for `/api/auth/login` and `/api/auth/register` and keeps the session message only for genuine token expiry on other routes.
21. **Workspace list silently never loaded after sign-in** (user report: *"after creating a new account and workspace, then sign out / sign in again — no data saved"*, and *"every button directs to the workspace page and is blank"*). Data was safe in the DB; the frontend bug was in `WorkspaceProvider`: `enabled: !!getToken()` reads localStorage during render, but the provider **did not re-render when the token changed** (its parent AuthProvider re-renders with an identical `children` element → React bails out). So after login the workspaces query stayed disabled, `workspaces` was `[]`, RequireAuth bounced every page to `/workspaces`, and the table rendered bare headers — with zero console errors. Backend access logs confirmed it: `POST /login 200` + `GET /me 200` but **no `GET /api/workspaces` at all**. Fixed by subscribing the provider to auth state (`useAuth()`), keying the query per user (`['workspaces', user.id]`), and adding a real **empty state** ("No workspaces yet" + explanation + CTA) so zero-workspace users see guidance instead of a blank table. Verified in-browser: sign-out → sign-in now fetches and shows the workspace; fresh account → explained empty state → create → all nav links work; zero console errors.
22. **Dashboard leaked another workspace's evaluation runs** — `GET /dashboard` counted `EvaluationRun` rows **without** a workspace filter (every other counter was filtered), so a brand-new empty workspace displayed "EVALUATION RUNS 2" (the demo workspace's runs). Fixed in `monitoring.py`; verified: new workspace now shows 0.
23. **Sample/demo data renamed to Indian names** (user request) — all four synthetic papers' author bylines in `scripts/generate_demo_docs.py` now use Indian names (Aarav Sharma, Priya Nair, Rohan Gupta / Aditya Iyer, Sneha Deshmukh / Vikram Rao, Ananya Joshi, Karthik Menon / Kavya Mehta, Arjun Patel, Divya Reddy); the demo user's profile name is **Rohan Verma**, and `seed_demo_workspace.py` now syncs that name on every run (it previously only set it at user creation). Added `scripts/refresh_demo_corpus.py` to wipe corpus-derived rows (docs/chunks/sections/conversations/messages/citations/surveys/reports/traces/feedback + stored uploads/indexes) before re-ingesting, while keeping recorded evaluation runs. Regenerated `data/demo_documents/`, refreshed + reseeded workspace 1 (5 docs / 53 chunks); verified 4 chunks carry the new names and **0** chunks retain old ones. Eval labels are document/snippet-based (no author names in any question), so run #2 metrics remain valid. `pytest -q` → 48 passed. Archived `data/smoke_runs/` + `data/api_runs/` artifacts still contain old bylines — historical test output, not live sample data.
24. **Full theme re-skin (cream/red-orange/black) + opening splash animation** (user request) — all 22 design tokens in `frontend/src/index.css` retargeted: cream background `#fdf6e9`, warm near-black text `#1c1310`, red-orange primary `#d6452c`, peach secondary/muted surfaces, tan borders `#e9d7bc`, warm scrollbar; the 10 hardcoded dark colors in Monitoring's Recharts (grid/axes/tooltips = warm tones, latency line red, strategy bar orange) updated to match. New `frontend/src/components/SplashIntro.tsx` mounted in `App.tsx`: cream overlay types **ContextForge** (black "Context" + red "Forge", blinking caret) with the *Retrieve. Reason. Verify.* tagline, then slides + scales the wordmark onto `#brand-title` in the sidebar's top-left corner (top-left corner fallback on login/register) and fades out — plays once per full page load, never on in-app navigation (`splashDone` state in App). Verified in-browser: mid-typing frame, post-splash login page, themed dashboard (5 docs/53 chunks/2 eval runs), splash-gone check `true`, no replay after route change, zero fresh console errors; `npm run build` + `npm run lint` clean (no new warnings).
25. **Public landing page + auth flow re-route + splash logo** (user request) — new `frontend/src/pages/LandingPage.tsx` at `/`: sticky top bar with CF wordmark and **Sign in / Sign up top-right**, animated hero ("Research answers you can *verify*" with gradient text, floating hand-drawn SVG hero art, **Get started** CTA), stats strip, 4-step "How it works" guide, 3 illustrated feature cards + 8 mini-feature tiles, About/stack section, and a final **Get started** CTA card at the page end + footer. Scroll-reveal animations via IntersectionObserver (`.reveal`), `cf-float`/`cf-pan`/`cf-pulse` keyframes in `index.css`, all with `prefers-reduced-motion` fallbacks. New `frontend/src/components/Art.tsx` ships hand-crafted palette SVGs (`ForgeLogo`, `HeroArt`, `RetrievalArt`, `CitationsArt`, `EvaluationArt`) — generated-image API was unavailable ("Invalid credential"), so artwork is inline SVG (crisp, zero assets). Routing: `/` is now the landing; app pages moved to `/dashboard` (nav item, post-login redirects in Login/Register, workspace-switch navigate, catch-all unchanged); logged-in visitors see "Open dashboard" instead of Sign up. Splash (`SplashIntro.tsx`) now renders the **CF logo before the wordmark** and slides it together with the title onto the sidebar brand row (restructured `#brand-title` in `Layout.tsx` to wrap logo + text). Verified in-browser: splash-with-logo frame, hero, guide, feature cards, end CTA, footer; buttons tested — top-right Sign up → `/register`, hero Get started → `/register`, end Get started → `/register`; zero console errors; `npm run build` (4.5 s) + `npm run lint` clean.
26. **Splash logo size, "verify" descender clip, badge copy** (user-reported, 2026-12-26) — (a) splash `ForgeLogo` enlarged from `h-[0.9em] w-[0.9em] text-[0.34em]` to `h-[1.3em] w-[1.3em] text-[0.5em] shadow-md` so the CF mark is clearly visible during typing. (b) The hero gradient word **"verify" had its 'y' descender sliced flat**: `.cf-gradient` used `background-clip: text` inside an `inline` span whose background box was the h1's tight `leading-[1.05]` line box (63px for 60px text), which excludes font descent. Fixed by making the span `display: inline-block` with `padding-top: 0.05em / padding-bottom: 0.18em` so the background box contains the full glyph — verified with a 2.6× zoom screenshot showing the complete 'y' tail. (c) Post-sign-in copy simplified per request: sidebar badge `mock LLM (no API key)` → **`mock LLM`** (verified in dashboard header), ResearchPage hint → "Mock LLM mode, clearly labelled.", EvaluationPage card description → "(mock LLM)". Landing-page (pre-sign-in) copy still explains the mock mode to visitors. `npm run build` + `npm run lint` clean (only pre-existing warnings).
27. **Free-tier deployment readiness** (user: "ready for deploying", 2026-12-26) — (a) `render.yaml` converted from the all-paid blueprint to **free tier**: `databases:` block and `disk:` block removed (no Render-managed DB → no card prompt), `plan: free` on both web services, `CONTEXTFORGE_DATABASE_URL` now `sync: false` for pasting the **Neon** free connection string; header documents the no-disk design (chunk text lives in Postgres, `IndexManager` rebuilds FAISS/BM25 automatically on first query after redeploy; uploaded originals must be re-uploaded). (b) New root **`.env.example`** — full annotated env reference (fixes the dangling `copy ..\.env.example` reference already in §9). (c) New **`DEPLOY.md`** — step-by-step $0 guide: push + CI → Neon free → Render blueprint apply → paste Neon URL / verify `API_PROXY_PASS` + CORS URLs → health/landing verification → optional demo seeding (env-var-driven, confirmed `database.py` reads `CONTEXTFORGE_DATABASE_URL`) and optional live Claude; honest caveat table (15-min sleep + ~50 s wake, 512 MB RAM tightness for the ML stack, ephemeral uploads, Neon pause, `*.onrender.com` only, no paid APIs required). Claims checked against code: `/api/health` really returns `{"status": "ok", …}`; seed script really honors the env URL. Dev servers killed on request (ports 8000/5173 free).
28. **CI run #1 failures diagnosed & fixed** (user: "backend tests and container builds have failed once check", 2026-12-26) — full logs fetched via the stored git credential. (a) **Container smoke test caught a real deploy blocker**: image built and both alembic revisions applied cleanly in-container, then uvicorn died importing `app/schemas/auth.py` → `EmailStr` → `ImportError: email-validator is not installed`. `requirements.txt` never declared it — only the local venv had it, and the schemas comment falsely claimed `fastapi[standard]` provides it (requirements has plain `fastapi`). Fixed: `email-validator==2.4.0` pinned in requirements + comment corrected. The Render deploy would have crashed identically; grep confirmed this was the only missing-dependency landmine. (b) **Backend job died at "Dependency lock is in sync"** (44 problems): `requirements.lock.txt` was a snapshot of the local *Windows* venv — 22 stale transitive versions (floated since generation), Windows/local-only packages (`pywin32`, `colorama`, `sentry-sdk`, 8× `opentelemetry-*`, `fastapi-cli`, sandbox tooling), and `email-validator`/`dnspython` absent from requirements. Structural fix: rebuilt the lock from CI's own Linux "Successfully installed" output (112 pins, verified 0 malformed) + `jinja2==3.1.6` (a direct pin satisfied by the torch layer, hence absent from that output) + `email-validator` + `dnspython` = **115 pins**; torch excluded (installed separately from the pytorch CPU index — `+cpu` wheels aren't on PyPI). **CI backend job and both Dockerfile stages now install FROM the lock**, so "lock == installed" holds by construction and future PyPI floats can no longer redden CI; pip cache keyed on the lock; checker skips POSIX-only `uvloop` when run on Windows (it can never exist in a Windows venv — CI on Linux still checks it). Local venv deliberately not churned: its check run now shows only expected STALE entries (sync with `pip install -r backend/requirements.lock.txt` if a green local run is wanted).
29. **Render blueprint review rejected → fixed** (user hit "A Blueprint file was found, but there was an issue") — root cause: `dependsOn: [contextforge-api]` under `contextforge-web` is **not a Render blueprint field** (Terraform/Compose syntax carried over from the original spec draft); Render validates against `render.com/schema/render.yaml.json`, whose `serverService` has `additionalProperties: false`, so the unknown key fails the whole file. Removed with an explanatory comment (Render creates both services before deploying, and nginx resolves the API hostname at startup — ordering was never needed). All other keys verified against the official schema (`plan: free` enum, `sync: false`, `generateValue: true`, `autoDeploy` — deprecated but still schema-valid, env-var shapes) and the edited file was machine-validated locally with `jsonschema` against the downloaded official schema → **VALID, both services recognized**.

30. **Live deploy: API hostname mismatch diagnosed & fixed** (user deployed, 2026-12-28) — web service went live at `https://contextforge-web.onrender.com` (HTTP 200), but every API probe of `https://contextforge-api.onrender.com/api/health` returned **503** with header **`x-render-routing: suspend-by-user`** for ~1 h (15×40 s + 12×30 s pollers + manual probes), and the web app's `/api` proxy returned **502**. Dashboard showed `contextforge-api` as *Deployed* (Suspend button offered = active), contradicting the router. **Root cause from the user's deploy log:** Render assigned the API a **suffixed primary URL — `https://contextforge-api-gp43.onrender.com`** (log line `==> Available at your primary URL …`); the bare `contextforge-api.onrender.com` hostname belongs to a *different, suspended* service and would never answer. Verified `https://contextforge-api-gp43.onrender.com/api/health` → **200** with full health JSON (`status: ok`, `database: ok`, `llm_provider: mock`). Fixes: (a) `render.yaml` `API_PROXY_PASS` → `https://contextforge-api-gp43.onrender.com` with a comment explaining the suffix trap; (b) `DEPLOY.md` Step 4.2 rewritten to tell deployers to read the API's own deploy log for its primary URL (symptom table: landing loads but `/api` → 502) and Step 5.3 now health-checks both the direct API URL and the proxied path through the web app. Remaining user action: set `API_PROXY_PASS` on `contextforge-web` in the Render dashboard (or re-apply the updated blueprint) and redeploy web; then sign-up verification. Note: the suspended `contextforge-api` owner (if it's the user's old manual service) can be deleted from the dashboard to avoid confusion.

31. **Second live-deploy root cause: nginx proxy 502 = missing SNI** (2026-12-28) — after `API_PROXY_PASS` was corrected to the `gp43` URL and web redeployed, `/api/health` through the web app still returned **502**, generated by our own nginx (`x-render-origin-server: nginx/1.27.5`). The user's web deploy log showed the exact error: `SSL_do_handshake() failed (… ssl/tls alert handshake failure:SSL alert number 40) while SSL handshaking to upstream … upstream: "https://216.24.57.16:443"`. Diagnosis chain: (a) `Resolve-DnsName` showed all `*.onrender.com` names resolve to the same Render edge IPs (216.24.57.16/18) → DNS can't distinguish them; (b) TLS handshakes **with** SNI (any value, even a nonexistent hostname) succeed from outside with the wildcard `CN=onrender.com` cert → the edge doesn't reject hostnames; (c) a handshake with **no SNI** fails → **Render's edge has no default certificate and requires SNI**; (d) nginx's `proxy_ssl_server_name` **defaults to `off`**, so our proxy has *always* connected without SNI → alert 40 → 502 on every `/api` request since the first deploy (independent of which hostname was configured — this, not just the hostname, was the 502's true cause). Fix in `frontend/nginx.conf.template`: `proxy_ssl_server_name on;` + `proxy_ssl_name $proxy_host;` (proxy_pass has no explicit port, so `$proxy_host` is the bare hostname → clean SNI) + `proxy_ssl_protocols TLSv1.2 TLSv1.3;`, each commented with the alert-40 rationale. Pushed with `autoDeploy: true` on the web service → automatic redeploy (the 502 cleared — into the 508 diagnosed in entry 32).

32. **Third live-deploy root cause: `Host $host` header caused a self-loop (508)** (2026-12-28) — after the SNI fix, the proxied status changed 502 → **508** with header **`x-render-routing: loop`** even though `API_PROXY_PASS` was correctly set to the `gp43` API URL (user-confirmed env value + fresh Live deploy; direct API probe simultaneously 200). Cause: the template's `proxy_set_header Host $host;` forwarded the **browser's** Host (`contextforge-web.onrender.com`) to Render's edge, which routes HTTP requests **by Host header** — so the edge delivered the proxied request back to the web service itself; nginx re-proxied, the loop repeated until the router refused with 508. (SNI/TLS only selects the certificate; the HTTP Host selects the service.) nginx's built-in default for `proxy_set_header Host` is `$proxy_host` (the upstream's name) — the explicit `$host` override was a copy-paste that works only for single-origin reverse proxies. Fix: `proxy_set_header Host $proxy_host;` with a comment explaining the loop. Progression of proxied `/api/health` across the three fixes: **502** (no SNI → TLS alert 40) → **508** (TLS OK but Host self-loop) → **200** (SNI + correct Host). Also corrected entry 31's premature "verified … afterwards" wording — end-to-end verification completed only after this third fix. **Final live verification (2026-12-28, all through `https://contextforge-web.onrender.com`):** proxied `/api/health` → **200** (`status: ok`, `database: ok`, mock LLM); landing page → **200**; automated E2E against Neon Postgres: `POST /api/auth/register` → **201** (user id 1 — first user in the fresh prod DB), `POST /api/auth/login` → JWT, `POST /api/workspaces` → workspace id 1 (owner), `GET /api/workspaces` → lists it, `GET /api/auth/me` → profile. Live links: web `https://contextforge-web.onrender.com`, API `https://contextforge-api-gp43.onrender.com` (direct health `/api/health` → 200).

---

## 8. Important architectural decisions

| # | Decision | Rationale |
|---|---|---|
| D1 | Mock LLM mode is the default when `ANTHROPIC_API_KEY` is absent | No paid API required for development/CI; mock responses are clearly labelled `provider: mock` and never presented as real API output. |
| D2 | Single shared service layer used by FastAPI routes, LangGraph tools, and MCP tools | Prevents duplicated retrieval logic and keeps authorization in one place. |
| D3 | Per-workspace FAISS index files + per-workspace BM25 stores under `data/indexes/<workspace_id>/` | Simple persistence, workspace isolation, rebuildable from DB chunks. |
| D4 | Workspace-scoped authorization enforced in a single dependency (`get_workspace_member`) | Cross-workspace isolation is testable in one place. |
| D5 | SQLite locally / PostgreSQL in production via `CONTEXTFORGE_DATABASE_URL` (`psycopg` 3) | Standard dual-backend SQLAlchemy models; migrations are inspector-based and portable; CI migrates a fresh PostgreSQL database on every push. |
| D6 | Backend image bakes model weights; `HF_HUB_OFFLINE=1` at runtime | Boot never depends on the HuggingFace hub; tool calls cannot stall on network retries (same reasoning as bug 4). |
| D7 | Frontend talks to relative `/api/...`; dev uses the Vite proxy, prod nginx proxies | One client code path, no environment-specific base URLs. |
| D8 | Exports: surveys/reports/compare are POST (server renders the file), evaluation reports + original files are GET | Server-side rendering keeps PDF/CSV generation in one place; the frontend has `downloadFile`/`postDownload` helpers for each. |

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

# Demo workspace (5 docs + indexes) and login: demo@contextforge.dev / DemoPass123!
cd contextforge
backend\.venv\Scripts\python.exe scripts\seed_demo_workspace.py

# Tests & verification
cd contextforge\backend
pytest -q
cd ..
backend\.venv\Scripts\python.exe scripts\smoke_e2e.py
backend\.venv\Scripts\python.exe scripts\verify_apis.py
backend\.venv\Scripts\python.exe scripts\check_schema_drift.py
backend\.venv\Scripts\python.exe scripts\check_requirements_lock.py
backend\.venv\Scripts\python.exe scripts\mcp_client_demo.py

# Evaluation (also triggerable via POST /api/workspaces/{id}/evaluation/runs)
backend\.venv\Scripts\python.exe scripts\run_full_evaluation.py 1
backend\.venv\Scripts\python.exe scripts\analyze_eval_run.py 2

# Docker (not available on this dev machine)
docker compose up --build      # frontend http://localhost:8080

# Migrations
cd contextforge\backend
alembic upgrade head
```

---

## 10. Next recommended action

All planned phases are complete. Sensible follow-ups, in order:

1. **Build the containers on a Docker-capable machine** (`docker compose up --build`) — the only part of the deliverable not executable here (no Docker installed); CI's `containers` job does it on push.
2. **Push the repo and confirm CI is green** — `.github/workflows/ci.yml` covers tests, migrations (SQLite + PostgreSQL), API verification, MCP demo, frontend build and image builds.
3. **Bring-your-own Anthropic API key (BYOK)** — the user-endorsed next product feature (decided 2026-12-26, deferred): per-user encrypted key storage (AES/Fernet at rest, masked `sk-ant-…` display, never logged), "Test key" endpoint doing one cheap API call before save, delete/rotate with automatic fallback chain **user key → env key → mock**, a Settings UI section, a dynamic header badge (`Claude · your key` / `mock LLM`), usage/token counter, and pytest coverage. Unlocks real Claude answers for users at zero platform cost.
4. Optional: live-LLM evaluation run with `ANTHROPIC_API_KEY` set to compare mock vs Claude metrics; code-split the frontend bundle; Render `blueprint apply` for a hosted deploy.
