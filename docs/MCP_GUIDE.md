# ContextForge — MCP guide

ContextForge ships an **MCP (Model Context Protocol) server** built on the official Python SDK (`mcp` 1.30.0, FastMCP). It exposes the same retrieval/tool registry the HTTP API and the LangGraph agent use, so a chat client gets *identical* evidence with source metadata.

**Read-only. No uploads, no deletes, no SQL, no filesystem access.** The workspace scope is fixed when the process starts — one server process = one workspace.

---

## Tools (7)

| Tool | Arguments | Returns |
|---|---|---|
| `workspace_info` | — | workspace id/name/description, tool list, `mode: read-only` |
| `list_documents` | `status?`, `limit?` | documents in scope with status/chunk counts |
| `get_document_metadata` | `document_id` | title, authors, year, pages, type |
| `search_documents` | `query`, `top_k?`, `strategy?`, `document_ids?` | hybrid-retrieved chunks with `dense/sparse/rrf/rerank` scores, page + section + quote |
| `get_source_passage` | `chunk_uid?` or `chunk_id?` | the full passage behind a citation |
| `get_page_text` | `document_id`, `page_number?`, `paragraph_ref?` | raw page/paragraph text |
| `compare_document_evidence` | `query`, `document_ids` (comma list), `top_k_per_document?` | per-document evidence for a comparison question |

Every response is structured JSON: `{"ok": true, "result": {...}}` on success, `{"ok": false, "error": "..."}` on bad input. Missing information is reported as `"Not Reported"` — never invented.

---

## Run it

```powershell
cd contextforge

# standalone (stdio) — scope by workspace NAME, or set CONTEXTFORGE_MCP_WORKSPACE_ID
$env:PYTHONPATH = "$PWD\backend"
$env:CONTEXTFORGE_MCP_DEMO_WORKSPACE = "AIOps Research"
backend\.venv\Scripts\python.exe mcp_server\server.py
```

### Verify with the bundled client demo

```powershell
backend\.venv\Scripts\python.exe scripts\mcp_client_demo.py
```

It launches the server as a subprocess over stdio, lists the tools, then exercises `workspace_info → list_documents → search_documents → get_source_passage → get_page_text` (plus invalid-argument handling) and prints structured results. Exit code `0` = PASS.

> **Startup takes ~20 s the first time.** The server calls `_warmup()` at boot to import numpy/faiss/sentence-transformers and load the embedding + cross-encoder weights *before* serving. This is deliberate: doing those imports lazily inside a tool call stalled for minutes over stdio (see bug 4 in `PROJECT_STATUS.md`). Warm up once, then tool calls are milliseconds.

### Client configuration (Claude Desktop / any MCP host)

```json
{
  "mcpServers": {
    "contextforge": {
      "command": "C:/path/to/contextforge/backend/.venv/Scripts/python.exe",
      "args": ["C:/path/to/contextforge/mcp_server/server.py"],
      "env": {
        "PYTHONPATH": "C:/path/to/contextforge/backend",
        "CONTEXTFORGE_MCP_WORKSPACE_ID": "1",
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1"
      }
    }
  }
}
```

`PYTHONPATH` must point at `backend/` — the server imports `app.*` from there. Scope is resolved at startup: `CONTEXTFORGE_MCP_WORKSPACE_ID` wins if set, otherwise the server looks up the workspace named by `CONTEXTFORGE_MCP_DEMO_WORKSPACE` (default `demo`). If neither matches, it **exits immediately** with an error listing the available workspace names — start it with `scripts/seed_demo_workspace.py` run first, or point it at an existing workspace.

---

## Diagnostics

| Env var | Effect |
|---|---|
| `CONTEXTFORGE_MCP_STACKDUMP=<file>` | dump all thread stacks every 45 s (`CONTEXTFORGE_MCP_STACKDUMP_SECS` to change) — use when a tool call appears to block |
| `HF_HUB_OFFLINE=1` (default in the server) | never hit the HuggingFace hub; a cache miss fails fast instead of retrying for minutes |

Logs go to **stderr** (stdio carries the protocol on stdout), level INFO, tagged `contextforge.mcp` with per-tool timing.

---

## Design notes

- The MCP tools are thin adapters over `mcp_server/tools.py`, which calls the **same service layer** as the FastAPI routes and the agent's tools — retrieval logic and workspace authorization exist in one place.
- Results carry source metadata (document, page, section, scores) so any client can render verifiable evidence and a human can check the claim against the original file.
- Server scope is enforced at resolve time: a tool asking for a document outside the scoped workspace gets an error, not data.
