"""Chunk metadata shared by all retrieval stores."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ChunkMeta:
    chunk_uid: str
    chunk_id: int
    document_id: int
    workspace_id: int
    doc_title: str
    filename: str
    text: str
    page_number: int | None = None
    section_heading: str | None = None
    paragraph_ref: str | None = None
    publication_year: int | None = None
    doc_type: str = "document"
    position: int = 0

    def to_dict(self) -> dict:
        return {
            "chunk_uid": self.chunk_uid,
            "chunk_id": self.chunk_id,
            "document_id": self.document_id,
            "workspace_id": self.workspace_id,
            "doc_title": self.doc_title,
            "filename": self.filename,
            "text": self.text,
            "page_number": self.page_number,
            "section_heading": self.section_heading,
            "paragraph_ref": self.paragraph_ref,
            "publication_year": self.publication_year,
            "doc_type": self.doc_type,
            "position": self.position,
        }


@dataclass
class RetrievedChunk:
    """A candidate with per-stage scores (all optional — absent stages stay None)."""

    meta: ChunkMeta
    final_rank: int = 0
    dense_rank: int | None = None
    dense_score: float | None = None
    sparse_rank: int | None = None
    sparse_score: float | None = None
    rrf_score: float | None = None
    rerank_score: float | None = None

    @property
    def text(self) -> str:
        return self.meta.text

    def scores_dict(self) -> dict:
        return {
            "dense_rank": self.dense_rank,
            "dense_score": self.dense_score,
            "sparse_rank": self.sparse_rank,
            "sparse_score": self.sparse_score,
            "rrf_score": self.rrf_score,
            "rerank_score": self.rerank_score,
        }


@dataclass
class RetrievalFilter:
    document_ids: list[int] | None = None
    year_from: int | None = None
    year_to: int | None = None
    doc_types: list[str] | None = None
    collection_id: str | None = None  # named collection, resolved by caller to document_ids

    def matches(self, meta: ChunkMeta) -> bool:
        if self.document_ids and meta.document_id not in self.document_ids:
            return False
        if self.year_from is not None and (meta.publication_year or 0) < self.year_from:
            return False
        if self.year_to is not None and (meta.publication_year or 9999) > self.year_to:
            return False
        if self.doc_types and meta.doc_type not in self.doc_types:
            return False
        return True


@dataclass
class RetrievalResult:
    strategy: str
    chunks: list[RetrievedChunk] = field(default_factory=list)
    dense_latency_ms: float = 0.0
    sparse_latency_ms: float = 0.0
    fusion_latency_ms: float = 0.0
    rerank_latency_ms: float = 0.0
    total_latency_ms: float = 0.0
    candidate_counts: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "strategy": self.strategy,
            "total_latency_ms": round(self.total_latency_ms, 2),
            "dense_latency_ms": round(self.dense_latency_ms, 2),
            "sparse_latency_ms": round(self.sparse_latency_ms, 2),
            "fusion_latency_ms": round(self.fusion_latency_ms, 2),
            "rerank_latency_ms": round(self.rerank_latency_ms, 2),
            "candidate_counts": self.candidate_counts,
            "notes": self.notes,
            "chunks": [
                {
                    **c.meta.to_dict(),
                    "final_rank": c.final_rank,
                    **c.scores_dict(),
                }
                for c in self.chunks
            ],
        }
