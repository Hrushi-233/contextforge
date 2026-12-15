"""Embedding backend: Sentence Transformers with a documented offline fallback.

Primary: sentence-transformers/all-MiniLM-L6-v2 (384-d, L2-normalized → cosine == dot).
Fallback: deterministic hashing embedder, clearly labelled `fallback-hash-v1`,
used ONLY when the model cannot be loaded (e.g. no network on first run).
The fallback is surfaced in index metadata so nobody mistakes it for the real model.
"""
from __future__ import annotations

import hashlib
import logging
import threading

import numpy as np

from app.core.config import settings

logger = logging.getLogger(__name__)

FALLBACK_MODEL_ID = "fallback-hash-v1"
_DIM = 384

_lock = threading.Lock()
_model = None
_model_failed = False
_reranker = None
_reranker_failed = False


def _load_embedder():
    global _model, _model_failed
    with _lock:
        if _model is not None:
            return _model
        if _model_failed:
            return None
        try:
            from sentence_transformers import SentenceTransformer

            logger.info("Loading embedding model %s", settings.contextforge_embedding_model)
            # Prefer the local HF cache (offline-first) — avoids slow hub round-trips
            # on every start; fall back to network download when not cached.
            try:
                _model = SentenceTransformer(
                    settings.contextforge_embedding_model, local_files_only=True
                )
            except Exception:
                _model = SentenceTransformer(settings.contextforge_embedding_model)
            return _model
        except Exception as exc:  # network / HF hub / torch failure
            _model_failed = True
            logger.warning(
                "Embedding model unavailable (%s); falling back to %s. "
                "Retrieval quality will be degraded — this is a documented fallback.",
                exc,
                FALLBACK_MODEL_ID,
            )
            return None


def _load_reranker():
    global _reranker, _reranker_failed
    with _lock:
        if _reranker is not None:
            return _reranker
        if _reranker_failed:
            return None
        try:
            from sentence_transformers import CrossEncoder

            try:
                _reranker = CrossEncoder(
                    settings.contextforge_reranker_model, local_files_only=True
                )
            except Exception:
                _reranker = CrossEncoder(settings.contextforge_reranker_model)
            return _reranker
        except Exception as exc:
            _reranker_failed = True
            logger.warning("Cross-encoder reranker unavailable (%s); reranking disabled.", exc)
            return None


def embedding_model_id() -> str:
    """The model id actually in use (real or fallback)."""
    return (
        settings.contextforge_embedding_model
        if _load_embedder() is not None
        else FALLBACK_MODEL_ID
    )


def reranker_available() -> bool:
    return _load_reranker() is not None


def _fallback_embed(texts: list[str]) -> np.ndarray:
    """Deterministic hashing embedder (offline fallback)."""
    out = np.zeros((len(texts), _DIM), dtype=np.float32)
    for i, text in enumerate(texts):
        for token in text.lower().split():
            h = hashlib.md5(token.encode("utf-8")).digest()
            idx = int.from_bytes(h[:4], "little") % _DIM
            sign = 1.0 if h[4] % 2 == 0 else -1.0
            out[i, idx] += sign
        norm = float(np.linalg.norm(out[i]))
        if norm > 0:
            out[i] /= norm
    return out


def embed_texts(texts: list[str], batch_size: int = 32) -> np.ndarray:
    """L2-normalized embeddings, shape (n, dim), float32."""
    if not texts:
        return np.zeros((0, _DIM), dtype=np.float32)
    model = _load_embedder()
    if model is None:
        return _fallback_embed(texts)
    vectors = model.encode(
        texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        show_progress_bar=False,
        convert_to_numpy=True,
    )
    return np.asarray(vectors, dtype=np.float32)


def embed_query(text: str) -> np.ndarray:
    return embed_texts([text])[0]


def dimension() -> int:
    model = _load_embedder()
    if model is None:
        return _DIM
    try:
        return int(model.get_embedding_dimension())
    except AttributeError:
        return int(model.get_sentence_embedding_dimension())


def rerank(query: str, passages: list[str]) -> list[float] | None:
    """Cross-encoder relevance scores; None when reranker unavailable."""
    if not passages:
        return []
    ce = _load_reranker()
    if ce is None:
        return None
    pairs = [(query, p) for p in passages]
    scores = ce.predict(pairs)
    return [float(s) for s in scores]
