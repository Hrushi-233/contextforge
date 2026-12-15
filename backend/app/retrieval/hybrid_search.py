"""Hybrid retrieval: dense / sparse / RRF fusion / optional cross-encoder rerank.

Strategies (§12 of the spec):
  A dense          — FAISS cosine only
  B sparse         — BM25 only
  C hybrid         — FAISS + BM25 + Reciprocal Rank Fusion
  D hybrid_rerank  — hybrid + cross-encoder rerank

RRF: score(d) = Σ_rankers 1 / (k + rank), k = 60 (Cormack et al., 2009).
No score is invented: every number returned comes from an actual computation.
"""
from __future__ import annotations

import time

from app.core.config import settings
from app.retrieval.bm25_store import Bm25Store
from app.retrieval.embedder import embed_query, rerank
from app.retrieval.faiss_store import FaissStore
from app.retrieval.results import (
    RetrievedChunk,
    RetrievalFilter,
    RetrievalResult,
)

STRATEGIES = ("dense", "sparse", "hybrid", "hybrid_rerank")
RRF_K = 60


def reciprocal_rank_fusion(
    ranked_lists: list[list[str]], k: int = RRF_K
) -> list[tuple[str, float]]:
    """Merge ranked uid lists into a single RRF-scored list (desc)."""
    scores: dict[str, float] = {}
    for ranked in ranked_lists:
        for rank, uid in enumerate(ranked, start=1):
            scores[uid] = scores.get(uid, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda x: -x[1])


def _select_top_k(
    fused: list[tuple[str, float]],
    metas_lookup: dict,
    k: int,
    filt: RetrievalFilter | None,
) -> list[tuple[str, float]]:
    out = []
    for uid, score in fused:
        meta = metas_lookup.get(uid)
        if meta is None:
            continue
        if filt is not None and not filt.matches(meta):
            continue
        out.append((uid, score))
        if len(out) >= k:
            break
    return out


def run_retrieval(
    query: str,
    strategy: str,
    faiss_store: FaissStore,
    bm25_store: Bm25Store,
    *,
    top_k: int | None = None,
    dense_candidates: int | None = None,
    sparse_candidates: int | None = None,
    fused_candidates: int | None = None,
    filt: RetrievalFilter | None = None,
) -> RetrievalResult:
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown strategy '{strategy}'. Choose from {STRATEGIES}")
    top_k = top_k or settings.contextforge_rerank_top_k
    n_dense = dense_candidates or settings.contextforge_dense_candidates
    n_sparse = sparse_candidates or settings.contextforge_sparse_candidates
    n_fused = fused_candidates or settings.contextforge_fused_candidates

    result = RetrievalResult(strategy=strategy)
    t_start = time.perf_counter()
    notes: list[str] = []

    dense_hits: list[tuple] = []
    sparse_hits: list[tuple] = []

    if strategy in ("dense", "hybrid", "hybrid_rerank"):
        t0 = time.perf_counter()
        qvec = embed_query(query)
        dense_hits = faiss_store.search(qvec, n_dense, filt)
        result.dense_latency_ms = (time.perf_counter() - t0) * 1000
        result.candidate_counts["dense"] = len(dense_hits)

    if strategy in ("sparse", "hybrid", "hybrid_rerank"):
        t0 = time.perf_counter()
        sparse_hits = bm25_store.search(query, n_sparse, filt)
        result.sparse_latency_ms = (time.perf_counter() - t0) * 1000
        result.candidate_counts["sparse"] = len(sparse_hits)

    # ---------------------------------------------------------------- assemble
    t0 = time.perf_counter()
    by_uid: dict[str, RetrievedChunk] = {}

    if strategy == "dense":
        for rank, (meta, score) in enumerate(dense_hits[:top_k], start=1):
            by_uid[meta.chunk_uid] = RetrievedChunk(
                meta=meta, final_rank=rank, dense_rank=rank, dense_score=score
            )
    elif strategy == "sparse":
        for rank, (meta, score) in enumerate(sparse_hits[:top_k], start=1):
            by_uid[meta.chunk_uid] = RetrievedChunk(
                meta=meta, final_rank=rank, sparse_rank=rank, sparse_score=score
            )
    else:  # hybrid / hybrid_rerank
        dense_uids = [m.chunk_uid for m, _ in dense_hits]
        sparse_uids = [m.chunk_uid for m, _ in sparse_hits]
        lookup: dict[str, object] = {}
        for meta, _ in dense_hits:
            lookup[meta.chunk_uid] = meta
        for meta, _ in sparse_hits:
            lookup[meta.chunk_uid] = meta
        for rank, (meta, score) in enumerate(dense_hits, start=1):
            by_uid.setdefault(
                meta.chunk_uid, RetrievedChunk(meta=meta, dense_rank=rank, dense_score=score)
            )
        for rank, (meta, score) in enumerate(sparse_hits, start=1):
            chunk = by_uid.setdefault(
                meta.chunk_uid, RetrievedChunk(meta=meta, sparse_rank=rank, sparse_score=score)
            )
            if chunk.sparse_rank is None:
                chunk.sparse_rank, chunk.sparse_score = rank, score
        fused = reciprocal_rank_fusion([dense_uids, sparse_uids])
        fused = _select_top_k(fused, lookup, n_fused, filt)
        result.candidate_counts["fused"] = len(fused)
        for uid, score in fused:
            if uid in by_uid:
                by_uid[uid].rrf_score = score
        ordered = [by_uid[uid] for uid, _ in fused]
        result.fusion_latency_ms = (time.perf_counter() - t0) * 1000

        if strategy == "hybrid_rerank":
            t1 = time.perf_counter()
            if not ordered:
                notes.append("No candidates to rerank.")
            else:
                scores = rerank(query, [c.meta.text for c in ordered])
                if scores is None:
                    notes.append(
                        "Cross-encoder reranker unavailable — results are RRF-ordered "
                        "(rerank_score is null, not fabricated)."
                    )
                else:
                    for c, s in zip(ordered, scores):
                        c.rerank_score = s
                    ordered.sort(key=lambda c: -(c.rerank_score or 0.0))
            result.rerank_latency_ms = (time.perf_counter() - t1) * 1000

        if strategy == "hybrid":
            pass
        for rank, chunk in enumerate(ordered[:top_k], start=1):
            chunk.final_rank = rank
            by_uid[chunk.meta.chunk_uid] = chunk
        result.chunks = [by_uid[c.meta.chunk_uid] for c in ordered[:top_k]]
        result.total_latency_ms = (time.perf_counter() - t_start) * 1000
        result.notes = notes
        return result

    # dense / sparse path
    for rank, chunk in enumerate(by_uid.values(), start=1):
        chunk.final_rank = rank
    result.chunks = sorted(by_uid.values(), key=lambda c: c.final_rank)
    result.total_latency_ms = (time.perf_counter() - t_start) * 1000
    result.notes = notes
    return result
