"""ContextForge MCP server — exposes read-only research tools over MCP.

Built on the official Python MCP SDK (FastMCP). Every tool is a thin adapter
over the SAME tool registry the HTTP API and the agent use (spec §7).

Security model:
- Workspace scope is fixed at server start (one workspace per server process).
- Read-only tools only: no uploads, no deletes, no SQL, no filesystem access.
- All results are structured JSON with source metadata (document, page,
  section, scores) so clients can show verifiable evidence.

Run (stdio):   python mcp_server/server.py
Env:           CONTEXTFORGE_MCP_DEMO_WORKSPACE=<workspace name>
               CONTEXTFORGE_MCP_WORKSPACE_ID=<workspace id>   (optional, explicit)
"""
from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

# Offline-first: the MCP server must never block on HuggingFace hub network
# retries (they can stall tool calls for minutes). Models come from the local
# cache; a cache miss raises immediately and triggers the documented fallback.
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

# Diagnostic: dump all thread stacks on demand (set env to a file path).
# Used to pinpoint where a tool call blocks when run over stdio.
_dump_path = os.environ.get("CONTEXTFORGE_MCP_STACKDUMP")
if _dump_path:
    import faulthandler

    faulthandler.dump_traceback_later(
        float(os.environ.get("CONTEXTFORGE_MCP_STACKDUMP_SECS", "45")),
        repeat=True,
        file=open(_dump_path, "a", encoding="utf-8"),
    )

from mcp.server.fastmcp import FastMCP

from tools import (  # noqa: E402  (same directory)
    compare_document_evidence,
    get_document_metadata,
    get_page_text,
    get_source_passage,
    list_documents,
    search_documents,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    stream=sys.stderr,
)
# quiet the noisy httpx/urllib3 debug lines but keep mcp + app visible
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)
logger = logging.getLogger("contextforge.mcp")

mcp = FastMCP(
    "contextforge",
    instructions=(
        "ContextForge research tools over a single authorized workspace. "
        "All responses are evidence with source metadata; missing information "
        "is reported as 'Not Reported'. These tools are read-only."
    ),
)

# Tools are registered directly: they already return dicts with structured
# results, and FastMCP serializes dict returns into JSON content itself.
# (Wrapping them in a custom function breaks FastMCP's return validation.)
mcp.tool()(list_documents)
mcp.tool()(get_document_metadata)
mcp.tool()(search_documents)
mcp.tool()(get_page_text)
mcp.tool()(get_source_passage)
mcp.tool()(compare_document_evidence)


@mcp.tool()
def workspace_info() -> str:
    """Describe the workspace this MCP server is scoped to.

    Returns the workspace id/name and the tool list, so a client can verify
    which corpus it is talking to before asking research questions.
    """
    from tools import SCOPE

    workspace_id = SCOPE.resolve()
    from app.core.database import SessionLocal
    from app.models.auth import Workspace

    db = SessionLocal()
    try:
        ws = db.get(Workspace, workspace_id)
        payload = {
            "ok": True,
            "workspace": {
                "id": workspace_id,
                "name": ws.name if ws else None,
                "description": ws.description if ws else None,
            },
            "available_tools": [
                "list_documents",
                "get_document_metadata",
                "search_documents",
                "get_page_text",
                "get_source_passage",
                "compare_document_evidence",
                "workspace_info",
            ],
            "mode": "read-only",
        }
        return json.dumps(payload, ensure_ascii=False, default=str)
    finally:
        db.close()


def _warmup() -> None:
    """Preload native modules and models before serving.

    Loading these lazily *inside a tool call* stalled for minutes when the
    server runs over stdio: stack dumps pinned the stall at LoadLibraryExW
    of numpy's extension module (``_imp.create_dynamic``), while the same
    imports complete in <1s when done at process start (6-way spawn bisect
    ruled out creation flags, env, pipes and anyio). Importing everything
    up front keeps tool calls fast and moves any stall into startup where
    logs and stack dumps make it obvious.
    """
    import time

    stages = [
        ("retrieval modules (numpy/faiss/rank_bm25)", lambda: __import__("app.retrieval.hybrid_search")),
        ("index manager", lambda: __import__("app.retrieval.index_manager")),
        ("sentence-transformers", lambda: __import__("sentence_transformers")),
    ]
    for label, fn in stages:
        t0 = time.perf_counter()
        try:
            fn()
        except Exception:
            logger.exception("warmup stage FAILED: %s", label)
        else:
            logger.info("warmup %s: %.1fs", label, time.perf_counter() - t0)

    try:
        from app.retrieval.embedder import embed_texts, rerank

        t0 = time.perf_counter()
        embed_texts(["warmup"])
        logger.info("warmup embedding model: %.1fs", time.perf_counter() - t0)
        t0 = time.perf_counter()
        rerank("warmup", ["warmup passage"])
        logger.info("warmup reranker model: %.1fs", time.perf_counter() - t0)
    except Exception:
        logger.exception("warmup models FAILED (tools will fall back)")


if __name__ == "__main__":
    # Fail fast with a clear message if the workspace cannot be resolved.
    from tools import SCOPE

    try:
        wid = SCOPE.resolve()
        logger.info("MCP server scoped to workspace_id=%s", wid)
    except Exception as exc:
        logger.error("Cannot start MCP server: %s", exc)
        raise SystemExit(1)
    _warmup()
    mcp.run()
