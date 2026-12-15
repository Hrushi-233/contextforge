"""Validated research tools shared by FastAPI routes, the LangGraph agent and MCP.

Every tool:
- has a clear description and a typed JSON input schema (provider tool format),
- validates arguments itself (works with or without pydantic coercion),
- is hard-scoped to one workspace_id via ToolContext (no cross-workspace access),
- returns structured JSON-serialisable evidence with source metadata,
- raises ToolError with a meaningful message on failure.

Read-only tools (MCP-exposed): list_documents, get_document_metadata,
search_documents, get_page_text, get_source_passage, compare_document_evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from sqlalchemy.orm import Session

from app.models.documents import Document, DocumentChunk, DocumentSection, DocumentStatus


class ToolError(Exception):
    """Meaningful, non-leaking tool failure."""


@dataclass
class ToolContext:
    db: Session
    workspace_id: int
    user_id: int | None = None


@dataclass
class ResearchTool:
    name: str
    description: str
    input_schema: dict[str, Any]
    handler: Callable[[ToolContext, dict[str, Any]], dict[str, Any]]
    read_only: bool = True

    def openai_schema(self) -> dict[str, Any]:
        """Anthropic/OpenAI-compatible tool schema."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
        args = validate_args(self.input_schema, args)
        try:
            return self.handler(ctx, args)
        except ToolError:
            raise
        except Exception as exc:  # pragma: no cover - defensive
            raise ToolError(f"{self.name} failed: {exc}") from exc


def validate_args(schema: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(args, dict):
        raise ToolError("Tool arguments must be an object")
    props = schema.get("properties", {})
    required = schema.get("required", [])
    out: dict[str, Any] = {}
    for key in required:
        if key not in args:
            raise ToolError(f"Missing required argument '{key}'")
    for key, value in args.items():
        if key not in props:
            continue  # ignore unknown args rather than fail the whole call
        expected = props[key].get("type")
        if expected == "string" and not isinstance(value, str):
            raise ToolError(f"Argument '{key}' must be a string")
        elif expected == "integer" and not isinstance(value, int):
            raise ToolError(f"Argument '{key}' must be an integer")
        elif expected == "number" and not isinstance(value, (int, float)):
            raise ToolError(f"Argument '{key}' must be a number")
        elif expected == "array" and not isinstance(value, list):
            raise ToolError(f"Argument '{key}' must be an array")
        elif expected == "boolean" and not isinstance(value, bool):
            raise ToolError(f"Argument '{key}' must be a boolean")
        out[key] = value
    for key in required:
        if key not in out:
            out[key] = args[key]
    return out


# --------------------------------------------------------------------------- helpers


def _get_document(ctx: ToolContext, document_id: int) -> Document:
    doc = ctx.db.get(Document, document_id)
    if doc is None or doc.workspace_id != ctx.workspace_id:
        raise ToolError(f"Document {document_id} not found in this workspace")
    return doc


def _chunk_payload(chunk: DocumentChunk, doc: Document, label: str | None = None) -> dict:
    return {
        "chunk_uid": chunk.chunk_uid,
        "chunk_id": chunk.id,
        "document_id": doc.id,
        "document_title": doc.title or doc.filename,
        "page_number": chunk.page_number,
        "section_heading": chunk.section_heading,
        "paragraph_ref": chunk.paragraph_ref,
        "text": chunk.text,
        "source_label": label,
    }


def _search_impl(
    ctx: ToolContext, query: str, top_k: int, strategy: str, document_ids: list[int] | None
) -> dict:
    from app.retrieval.hybrid_search import STRATEGIES, run_retrieval
    from app.retrieval.index_manager import get_index_manager
    from app.retrieval.results import RetrievalFilter

    if strategy not in STRATEGIES:
        raise ToolError(f"strategy must be one of {list(STRATEGIES)}")
    faiss_store, bm25_store = get_index_manager().get_stores(ctx.workspace_id, ctx.db)
    filt = RetrievalFilter(document_ids=document_ids) if document_ids else None
    result = run_retrieval(
        query, strategy, faiss_store, bm25_store, top_k=top_k, filt=filt
    )
    doc_ids = {c.meta.document_id for c in result.chunks}
    docs = {
        d.id: d
        for d in ctx.db.query(Document).filter(Document.id.in_(doc_ids)).all()
    } if doc_ids else {}
    return {
        "query": query,
        "strategy": strategy,
        "count": len(result.chunks),
        "latency_ms": round(result.total_latency_ms, 2),
        "candidates": result.candidate_counts,
        "notes": result.notes,
        "results": [
            {
                **_chunk_payload(
                    # chunk meta → look up live DB row when possible
                    _db_chunk(ctx, c.meta.chunk_uid) or _FakeChunk(c.meta),
                    docs.get(c.meta.document_id, _FakeDoc(c.meta)),
                    label=f"Source {i}",
                ),
                "rank": c.final_rank,
                "scores": c.scores_dict(),
            }
            for i, c in enumerate(result.chunks, start=1)
        ],
    }


class _FakeChunk:
    """Adapter so chunk payloads work from index metas without a DB hit."""

    def __init__(self, meta):
        self.chunk_uid = meta.chunk_uid
        self.id = meta.chunk_id
        self.page_number = meta.page_number
        self.section_heading = meta.section_heading
        self.paragraph_ref = meta.paragraph_ref
        self.text = meta.text


class _FakeDoc:
    def __init__(self, meta):
        self.id = meta.document_id
        self.title = meta.doc_title
        self.filename = meta.filename


def _db_chunk(ctx: ToolContext, chunk_uid: str) -> DocumentChunk | None:
    return (
        ctx.db.query(DocumentChunk).filter(DocumentChunk.chunk_uid == chunk_uid).first()
    )


# --------------------------------------------------------------------------- tools


def _list_documents(ctx: ToolContext, args: dict) -> dict:
    query = ctx.db.query(Document).filter(Document.workspace_id == ctx.workspace_id)
    status_filter = args.get("status")
    if status_filter:
        try:
            query = query.filter(Document.status == DocumentStatus(status_filter))
        except ValueError:
            raise ToolError(f"Invalid status '{status_filter}'")
    docs = query.order_by(Document.id).limit(int(args.get("limit", 100))).all()
    return {
        "workspace_id": ctx.workspace_id,
        "count": len(docs),
        "documents": [
            {
                "id": d.id,
                "title": d.title or d.filename,
                "filename": d.filename,
                "authors": d.authors,
                "publication_year": d.publication_year,
                "doc_type": d.doc_type,
                "page_count": d.page_count,
                "chunk_count": d.chunk_count,
                "status": d.status.value if hasattr(d.status, "value") else str(d.status),
            }
            for d in docs
        ],
    }


def _get_document_metadata(ctx: ToolContext, args: dict) -> dict:
    doc = _get_document(ctx, int(args["document_id"]))
    return {
        "id": doc.id,
        "title": doc.title,
        "filename": doc.filename,
        "authors": doc.authors,
        "publication_year": doc.publication_year,
        "doc_type": doc.doc_type,
        "page_count": doc.page_count,
        "chunk_count": doc.chunk_count,
        "file_size": doc.file_size,
        "status": doc.status.value if hasattr(doc.status, "value") else str(doc.status),
        "processing_warning": doc.processing_warning,
        "created_at": doc.created_at.isoformat() if doc.created_at else None,
    }


def _search_documents(ctx: ToolContext, args: dict) -> dict:
    return _search_impl(
        ctx,
        query=str(args["query"]),
        top_k=int(args.get("top_k", 5)),
        strategy=str(args.get("strategy", "hybrid_rerank")),
        document_ids=[int(x) for x in args["document_ids"]] if args.get("document_ids") else None,
    )


def _get_page_text(ctx: ToolContext, args: dict) -> dict:
    doc = _get_document(ctx, int(args["document_id"]))
    query = ctx.db.query(DocumentSection).filter(DocumentSection.document_id == doc.id)
    if args.get("page_number") is not None:
        query = query.filter(DocumentSection.page_number == int(args["page_number"]))
    elif args.get("paragraph_ref"):
        query = query.filter(DocumentSection.paragraph_ref == str(args["paragraph_ref"]))
    else:
        raise ToolError("Provide page_number (PDF) or paragraph_ref (DOCX/TXT/MD)")
    rows = query.order_by(DocumentSection.position).all()
    if not rows:
        raise ToolError("No text found for that reference")
    return {
        "document_id": doc.id,
        "document_title": doc.title or doc.filename,
        "page_number": args.get("page_number"),
        "paragraph_ref": args.get("paragraph_ref"),
        "sections": [
            {
                "heading": r.heading,
                "page_number": r.page_number,
                "paragraph_ref": r.paragraph_ref,
                "text": r.text,
            }
            for r in rows
        ],
    }


def _get_source_passage(ctx: ToolContext, args: dict) -> dict:
    chunk_uid = args.get("chunk_uid")
    chunk = None
    if chunk_uid:
        chunk = (
            ctx.db.query(DocumentChunk)
            .filter(DocumentChunk.chunk_uid == chunk_uid, DocumentChunk.workspace_id == ctx.workspace_id)
            .first()
        )
    elif args.get("chunk_id") is not None:
        chunk = ctx.db.get(DocumentChunk, int(args["chunk_id"]))
    if chunk is None or chunk.workspace_id != ctx.workspace_id:
        raise ToolError("Passage not found in this workspace")
    doc = _get_document(ctx, chunk.document_id)
    return _chunk_payload(chunk, doc)


def _compare_document_evidence(ctx: ToolContext, args: dict) -> dict:
    document_ids = [int(x) for x in args["document_ids"]]
    if len(document_ids) < 2:
        raise ToolError("Provide at least two document_ids to compare")
    query = str(args["query"])
    per_doc = {}
    for doc_id in document_ids:
        doc = _get_document(ctx, doc_id)
        res = _search_impl(ctx, query, int(args.get("top_k_per_document", 3)), "hybrid", [doc_id])
        per_doc[doc_id] = {
            "document": {
                "id": doc.id,
                "title": doc.title or doc.filename,
                "authors": doc.authors,
                "publication_year": doc.publication_year,
            },
            "evidence": res["results"],
        }
    return {"query": query, "documents": list(per_doc.values())}


def _retrieve_related_passages(ctx: ToolContext, args: dict) -> dict:
    seed_uid = str(args["chunk_uid"])
    seed = (
        ctx.db.query(DocumentChunk)
        .filter(DocumentChunk.chunk_uid == seed_uid, DocumentChunk.workspace_id == ctx.workspace_id)
        .first()
    )
    if seed is None:
        raise ToolError("Seed passage not found")
    res = _search_impl(
        ctx, seed.text, int(args.get("top_k", 5)), "hybrid", None
    )
    res["results"] = [r for r in res["results"] if r["chunk_uid"] != seed_uid][: int(args.get("top_k", 5))]
    res["seed_chunk_uid"] = seed_uid
    return res


# Registry -------------------------------------------------------------------

RESEARCH_TOOLS: dict[str, ResearchTool] = {
    t.name: t
    for t in [
        ResearchTool(
            name="list_documents",
            description=(
                "List documents in the current research workspace with metadata "
                "(title, authors, year, type, chunk count, processing status)."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "status": {
                        "type": "string",
                        "description": "Optional filter: pending | processing | processed | failed",
                    },
                    "limit": {"type": "integer", "description": "Max documents to return (default 100)"},
                },
                "required": [],
            },
            handler=_list_documents,
        ),
        ResearchTool(
            name="get_document_metadata",
            description="Fetch metadata for one document by id (title, authors, year, pages, status).",
            input_schema={
                "type": "object",
                "properties": {"document_id": {"type": "integer", "description": "Document id"}},
                "required": ["document_id"],
            },
            handler=_get_document_metadata,
        ),
        ResearchTool(
            name="search_documents",
            description=(
                "Hybrid retrieval over the workspace corpus. Returns evidence passages with "
                "source metadata (document, page/section), ranks and per-stage scores "
                "(dense, sparse, RRF, rerank)."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Natural language search query"},
                    "top_k": {"type": "integer", "description": "Passages to return (default 5)"},
                    "strategy": {
                        "type": "string",
                        "description": "dense | sparse | hybrid | hybrid_rerank (default hybrid_rerank)",
                    },
                    "document_ids": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "Optional restriction to specific documents",
                    },
                },
                "required": ["query"],
            },
            handler=_search_documents,
        ),
        ResearchTool(
            name="get_page_text",
            description=(
                "Get the text of a specific page (PDF documents) or paragraph reference "
                "(DOCX/TXT/Markdown documents)."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "document_id": {"type": "integer"},
                    "page_number": {"type": "integer", "description": "1-based page number (PDF)"},
                    "paragraph_ref": {"type": "string", "description": 'e.g. "para12" or "sec3.1"'},
                },
                "required": ["document_id"],
            },
            handler=_get_page_text,
        ),
        ResearchTool(
            name="get_source_passage",
            description="Fetch the full text and source metadata of one evidence passage by chunk id.",
            input_schema={
                "type": "object",
                "properties": {
                    "chunk_uid": {"type": "string", "description": "Stable chunk uid, e.g. 'd12c3'"},
                    "chunk_id": {"type": "integer", "description": "Numeric chunk id"},
                },
                "required": [],
            },
            handler=_get_source_passage,
        ),
        ResearchTool(
            name="compare_document_evidence",
            description=(
                "Retrieve top supporting evidence for the same query separately for each of "
                "several documents — the building block for multi-document comparison."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Aspect to compare, e.g. 'evaluation metrics'"},
                    "document_ids": {"type": "array", "items": {"type": "integer"}},
                    "top_k_per_document": {"type": "integer", "description": "Default 3"},
                },
                "required": ["query", "document_ids"],
            },
            handler=_compare_document_evidence,
        ),
        ResearchTool(
            name="retrieve_related_passages",
            description="Find passages semantically related to a given seed passage (chunk_uid).",
            input_schema={
                "type": "object",
                "properties": {
                    "chunk_uid": {"type": "string"},
                    "top_k": {"type": "integer", "description": "Default 5"},
                },
                "required": ["chunk_uid"],
            },
            handler=_retrieve_related_passages,
            read_only=True,
        ),
    ]
}


def tool_schemas(read_only_only: bool = False) -> list[dict]:
    return [
        t.openai_schema()
        for t in RESEARCH_TOOLS.values()
        if not read_only_only or t.read_only
    ]


def run_tool(ctx: ToolContext, name: str, args: dict) -> dict:
    tool = RESEARCH_TOOLS.get(name)
    if tool is None:
        raise ToolError(f"Unknown tool '{name}'")
    return tool.run(ctx, args)
