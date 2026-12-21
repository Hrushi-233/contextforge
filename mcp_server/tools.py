"""MCP tool implementations — thin adapters over the shared research services.

Every tool is read-only, workspace-scoped, schema-validated and returns
structured evidence with source metadata. No filesystem or SQL access is
exposed. Authorization is enforced by resolving the workspace at server start
and passing it in ToolContext on every call.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

# Make the backend importable when running as a standalone MCP server process.
BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agent.tools import ToolContext, ToolError, run_tool  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.models.auth import Workspace  # noqa: E402


class WorkspaceScope:
    """Resolves and pins the single workspace this server may read."""

    def __init__(self) -> None:
        self._workspace_id: int | None = None

    def resolve(self) -> int:
        if self._workspace_id is not None:
            return self._workspace_id
        db = SessionLocal()
        try:
            explicit = getattr(settings, "contextforge_mcp_workspace_id", None)
            if explicit:
                ws = db.get(Workspace, int(explicit))
            else:
                name = settings.contextforge_mcp_demo_workspace
                ws = (
                    db.query(Workspace).filter(Workspace.name == name).first()
                    if name
                    else None
                )
            if ws is None:
                available = [w.name for w in db.query(Workspace).limit(20).all()]
                raise RuntimeError(
                    "MCP workspace not found. Set CONTEXTFORGE_MCP_DEMO_WORKSPACE to an "
                    f"existing workspace name (available: {available}) or run "
                    "scripts/seed_demo_workspace.py first."
                )
            self._workspace_id = ws.id
            return ws.id
        finally:
            db.close()

    def context(self) -> ToolContext:
        db = SessionLocal()
        return ToolContext(db=db, workspace_id=self.resolve())


SCOPE = WorkspaceScope()


def _run(name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Execute one shared research tool with workspace scope + error mapping."""
    import logging
    import time

    logger = logging.getLogger("contextforge.mcp.tool")
    t0 = time.perf_counter()
    ctx = SCOPE.context()
    try:
        result = run_tool(ctx, name, args)
        logger.info("%s ok in %.0fms", name, (time.perf_counter() - t0) * 1000)
        return {"ok": True, "workspace_id": ctx.workspace_id, "result": result}
    except ToolError as exc:
        logger.warning("%s failed: %s", name, exc)
        return {"ok": False, "error": str(exc)}
    finally:
        ctx.db.close()


# --------------------------------------------------------------------------- tools


def list_documents(status: str = "", limit: int = 100) -> dict[str, Any]:
    """List documents in the scoped research workspace with metadata.

    Args:
        status: Optional filter: pending, processing, processed or failed.
        limit: Maximum number of documents to return.
    """
    args: dict[str, Any] = {"limit": limit}
    if status:
        args["status"] = status
    return _run("list_documents", args)


def get_document_metadata(document_id: int) -> dict[str, Any]:
    """Fetch metadata for one document (title, authors, year, pages, status).

    Args:
        document_id: Numeric document id from list_documents.
    """
    return _run("get_document_metadata", {"document_id": document_id})


def search_documents(
    query: str,
    top_k: int = 5,
    strategy: str = "hybrid_rerank",
    document_ids: str = "",
) -> dict[str, Any]:
    """Hybrid retrieval over the scoped workspace; returns evidence with scores.

    Args:
        query: Natural language search query.
        top_k: Number of evidence passages to return.
        strategy: dense | sparse | hybrid | hybrid_rerank.
        document_ids: Optional comma-separated document ids to restrict the search.
    """
    args: dict[str, Any] = {"query": query, "top_k": top_k, "strategy": strategy}
    if document_ids.strip():
        try:
            args["document_ids"] = [int(x) for x in document_ids.split(",") if x.strip()]
        except ValueError:
            return {"ok": False, "error": "document_ids must be comma-separated integers"}
    return _run("search_documents", args)


def get_page_text(document_id: int, page_number: int = 0, paragraph_ref: str = "") -> dict[str, Any]:
    """Get text of a specific page (PDF) or paragraph reference (DOCX/TXT/MD).

    Args:
        document_id: Numeric document id.
        page_number: 1-based page number for PDFs (0 to ignore).
        paragraph_ref: Paragraph reference for non-PDF documents (e.g. para12).
    """
    args: dict[str, Any] = {"document_id": document_id}
    if page_number:
        args["page_number"] = page_number
    elif paragraph_ref:
        args["paragraph_ref"] = paragraph_ref
    else:
        return {"ok": False, "error": "Provide page_number (PDF) or paragraph_ref"}
    return _run("get_page_text", args)


def get_source_passage(chunk_uid: str = "", chunk_id: int = 0) -> dict[str, Any]:
    """Fetch full text and source metadata of one evidence passage.

    Args:
        chunk_uid: Stable chunk uid such as 'd12c3' (preferred).
        chunk_id: Numeric chunk id (used when chunk_uid is empty).
    """
    args: dict[str, Any] = {}
    if chunk_uid:
        args["chunk_uid"] = chunk_uid
    elif chunk_id:
        args["chunk_id"] = chunk_id
    else:
        return {"ok": False, "error": "Provide chunk_uid or chunk_id"}
    return _run("get_source_passage", args)


def compare_document_evidence(query: str, document_ids: str, top_k_per_document: int = 3) -> dict[str, Any]:
    """Retrieve per-document evidence for the same query (comparison building block).

    Args:
        query: Aspect to compare, e.g. 'evaluation metrics'.
        document_ids: Comma-separated document ids (at least two).
        top_k_per_document: Passages per document.
    """
    try:
        ids = [int(x) for x in document_ids.split(",") if x.strip()]
    except ValueError:
        return {"ok": False, "error": "document_ids must be comma-separated integers"}
    if len(ids) < 2:
        return {"ok": False, "error": "Provide at least two document_ids"}
    return _run(
        "compare_document_evidence",
        {"query": query, "document_ids": ids, "top_k_per_document": top_k_per_document},
    )


READ_ONLY_TOOLS = [
    list_documents,
    get_document_metadata,
    search_documents,
    get_page_text,
    get_source_passage,
    compare_document_evidence,
]
