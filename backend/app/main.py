"""ContextForge FastAPI application entry point."""
from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import auth, documents, research, workspaces
from app.core.config import settings
from app.core.database import init_db

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("contextforge")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info(
        "ContextForge starting | env=%s | llm_provider=%s | embedding=%s",
        settings.contextforge_env,
        settings.effective_llm_provider,
        settings.contextforge_embedding_model,
    )
    yield


app = FastAPI(
    title="ContextForge API",
    description=(
        "ContextForge — Retrieve. Reason. Verify. "
        "Advanced RAG research intelligence platform with hybrid retrieval, "
        "MCP integration and automated LLM evaluation."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
            headers={"x-request-id": request_id},
        )
    elapsed = (time.perf_counter() - start) * 1000
    response.headers["x-request-id"] = request_id
    response.headers["x-response-time-ms"] = f"{elapsed:.1f}"
    # Never log query strings that might contain sensitive filters
    logger.info(
        "%s %s -> %s (%.1f ms) request_id=%s",
        request.method,
        request.url.path,
        response.status_code,
        elapsed,
        request_id,
    )
    return response


@app.get("/api/health", tags=["system"])
def health():
    from app.agent.llm import provider_status
    from app.retrieval.embedder import embedding_model_id

    db_status = "ok"
    try:
        from sqlalchemy import text

        from app.core.database import engine

        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:
        db_status = f"error: {exc}"
    return {
        "status": "ok" if db_status == "ok" else "degraded",
        "version": "0.1.0",
        "llm_provider": provider_status(),
        "embedding_model": embedding_model_id(),
        "database": db_status,
    }


@app.get("/api/system/config", tags=["system"])
def public_config():
    """Non-sensitive runtime configuration for the frontend."""
    from app.agent.llm import provider_status

    return {
        "product": "ContextForge",
        "tagline": "Retrieve. Reason. Verify.",
        "max_upload_mb": settings.contextforge_max_upload_mb,
        "chunk_size_tokens": settings.contextforge_chunk_size_tokens,
        "chunk_overlap_tokens": settings.contextforge_chunk_overlap_tokens,
        "context_token_budget": settings.contextforge_context_token_budget,
        "prompt_version": settings.contextforge_prompt_version,
        "llm": provider_status(),
    }


app.include_router(auth.router)
app.include_router(workspaces.router)
app.include_router(documents.router)
app.include_router(research.router)

try:
    from app.api import compare, evaluation, monitoring, reports, surveys

    app.include_router(compare.router)
    app.include_router(surveys.router)
    app.include_router(reports.router)
    app.include_router(evaluation.router)
    app.include_router(monitoring.router)
except ImportError as exc:  # pragma: no cover - incremental development
    logger.warning("Optional routers not yet available: %s", exc)
