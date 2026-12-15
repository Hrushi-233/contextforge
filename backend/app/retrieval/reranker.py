"""Cross-encoder reranking wrapper (thin layer over retrieval.embedder.rerank)."""
from __future__ import annotations

from app.retrieval import embedder
from app.retrieval.results import RetrievedChunk


def rerank_chunks(
    query: str, chunks: list[RetrievedChunk]
) -> tuple[list[RetrievedChunk], bool]:
    """Returns (chunks with rerank_score set, applied).

    `applied=False` means the cross-encoder was unavailable — scores stay None
    and the caller must surface that instead of pretending reranking happened.
    """
    if not chunks:
        return [], True
    scores = embedder.rerank(query, [c.meta.text for c in chunks])
    if scores is None:
        return chunks, False
    for c, s in zip(chunks, scores):
        c.rerank_score = s
    ordered = sorted(chunks, key=lambda c: -(c.rerank_score or 0.0))
    for rank, c in enumerate(ordered, start=1):
        c.final_rank = rank
    return ordered, True
