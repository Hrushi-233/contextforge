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

from mcp.server.fastmcp import FastMCP

from tools import (  # noqa: E402  (same directory)
    compare_document_evidence,
    get_document_metadata,
    get_page_text,
    get_source_passage,
    list_documents,
    search_documents,
)

logging.basicConfig(level=logging.INFO)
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


if __name__ == "__main__":
    # Fail fast with a clear message if the workspace cannot be resolved.
    from tools import SCOPE

    try:
        wid = SCOPE.resolve()
        logger.info("MCP server scoped to workspace_id=%s", wid)
    except Exception as exc:
        logger.error("Cannot start MCP server: %s", exc)
        raise SystemExit(1)
    mcp.run()
