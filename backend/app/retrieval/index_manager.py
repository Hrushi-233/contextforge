"""Workspace index lifecycle: build / load / persist / invalidate.

One manager instance per process keeps in-memory FAISS + BM25 stores per
workspace, isolates them on disk under data/indexes/<workspace_id>/, and
rebuilds from the SQL database whenever chunks change (dirty flag) or when
the embedding model / chunking configuration changed.
"""
from __future__ import annotations

import logging
import threading
import time

import numpy as np
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.documents import Document, DocumentChunk, IndexMetadata
from app.retrieval.bm25_store import Bm25Store
from app.retrieval.embedder import embed_texts, embedding_model_id
from app.retrieval.faiss_store import FaissStore
from app.retrieval.results import ChunkMeta

logger = logging.getLogger(__name__)


class IndexManager:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._stores: dict[int, tuple[FaissStore, Bm25Store]] = {}
        self._dirty: dict[int, bool] = {}
        self._build_locks: dict[int, threading.Lock] = {}

    # ------------------------------------------------------------------ public

    def mark_dirty(self, workspace_id: int) -> None:
        with self._lock:
            self._dirty[workspace_id] = True

    def invalidate_all(self) -> None:
        with self._lock:
            self._dirty.update({wid: True for wid in self._stores})

    def get_stores(self, workspace_id: int, db: Session) -> tuple[FaissStore, Bm25Store]:
        """Return ready-to-query stores, rebuilding if needed."""
        with self._lock:
            dirty = self._dirty.get(workspace_id, True)
            cached = self._stores.get(workspace_id)
        if cached is not None and not dirty:
            return cached

        build_lock = self._build_locks.setdefault(workspace_id, threading.Lock())
        with build_lock:
            with self._lock:
                cached = self._stores.get(workspace_id)
                dirty = self._dirty.get(workspace_id, True)
            if cached is not None and not dirty:
                return cached
            stores = self._try_load_from_disk(workspace_id)
            if stores is not None and not self._model_mismatch(workspace_id, db):
                with self._lock:
                    self._stores[workspace_id] = stores
                    self._dirty[workspace_id] = False
                return stores
            return self.rebuild(workspace_id, db)

    def rebuild(self, workspace_id: int, db: Session) -> tuple[FaissStore, Bm25Store]:
        """Full rebuild from SQL chunks + fresh embeddings."""
        t0 = time.perf_counter()
        rows = (
            db.query(DocumentChunk, Document)
            .join(Document, Document.id == DocumentChunk.document_id)
            .filter(DocumentChunk.workspace_id == workspace_id)
            .order_by(DocumentChunk.document_id, DocumentChunk.chunk_index)
            .all()
        )
        metas = [
            ChunkMeta(
                chunk_uid=c.chunk_uid,
                chunk_id=c.id,
                document_id=c.document_id,
                workspace_id=c.workspace_id,
                doc_title=d.title or d.filename,
                filename=d.filename,
                text=c.text,
                page_number=c.page_number,
                section_heading=c.section_heading,
                paragraph_ref=c.paragraph_ref,
                publication_year=d.publication_year,
                doc_type=d.doc_type or "document",
                position=c.position,
            )
            for c, d in rows
        ]
        dim = _current_dim()
        faiss_store = FaissStore(workspace_id, dim)
        bm25_store = Bm25Store(workspace_id)
        bm25_store.rebuild(metas)
        if metas:
            vectors = embed_texts([m.text for m in metas])
            if vectors.shape[1] != dim:  # model changed mid-flight → new dim
                dim = vectors.shape[1]
                faiss_store = FaissStore(workspace_id, dim)
            faiss_store.rebuild(vectors, metas)
        faiss_store.save(settings.indexes_dir / str(workspace_id))
        bm25_store.save(settings.indexes_dir / str(workspace_id))
        self._write_index_metadata(db, workspace_id, len(metas))
        with self._lock:
            self._stores[workspace_id] = (faiss_store, bm25_store)
            self._dirty[workspace_id] = False
        logger.info(
            "Rebuilt indexes for workspace %s: %s chunks in %.2fs",
            workspace_id,
            len(metas),
            time.perf_counter() - t0,
        )
        return faiss_store, bm25_store

    def stats(self, workspace_id: int, db: Session) -> dict:
        stores = None
        with self._lock:
            stores = self._stores.get(workspace_id)
            dirty = self._dirty.get(workspace_id, True)
        if stores is None:
            meta_rows = (
                db.query(IndexMetadata).filter(IndexMetadata.workspace_id == workspace_id).all()
            )
            return {
                "loaded": False,
                "dirty": dirty,
                "indexes": [
                    {
                        "type": m.index_type,
                        "chunk_count": m.chunk_count,
                        "embedding_model": m.embedding_model,
                        "status": m.status,
                        "updated_at": m.updated_at.isoformat() if m.updated_at else None,
                    }
                    for m in meta_rows
                ],
            }
        faiss_store, bm25_store = stores
        return {
            "loaded": True,
            "dirty": dirty,
            "embedding_model": embedding_model_id(),
            "chunks_indexed": len(faiss_store.metas),
            "faiss_vectors": faiss_store.index.ntotal,
            "bm25_documents": len(bm25_store.uids),
        }

    # ------------------------------------------------------------------ internal

    def _try_load_from_disk(self, workspace_id: int) -> tuple[FaissStore, Bm25Store] | None:
        directory = settings.indexes_dir / str(workspace_id)
        if not directory.exists():
            return None
        faiss_store = FaissStore.load(directory, workspace_id)
        bm25_store = Bm25Store.load(directory, workspace_id)
        if faiss_store is None or bm25_store is None:
            return None
        if set(faiss_store.metas) != set(bm25_store.metas):
            return None  # inconsistent sidecars → rebuild
        return faiss_store, bm25_store

    def _model_mismatch(self, workspace_id: int, db: Session) -> bool:
        rows = (
            db.query(IndexMetadata)
            .filter(IndexMetadata.workspace_id == workspace_id, IndexMetadata.index_type == "faiss")
            .first()
        )
        if rows is None:
            return True
        return (rows.embedding_model or "") != embedding_model_id()

    def _write_index_metadata(self, db: Session, workspace_id: int, chunk_count: int) -> None:
        current = embedding_model_id()
        config = {
            "chunk_size_tokens": settings.contextforge_chunk_size_tokens,
            "chunk_overlap_tokens": settings.contextforge_chunk_overlap_tokens,
        }
        for index_type in ("faiss", "bm25"):
            row = (
                db.query(IndexMetadata)
                .filter(
                    IndexMetadata.workspace_id == workspace_id,
                    IndexMetadata.index_type == index_type,
                )
                .first()
            )
            if row is None:
                row = IndexMetadata(workspace_id=workspace_id, index_type=index_type)
                db.add(row)
            row.embedding_model = current if index_type == "faiss" else None
            row.config = config
            row.chunk_count = chunk_count
            row.status = "ready"
            row.error = None
        db.commit()


_manager: IndexManager | None = None


def get_index_manager() -> IndexManager:
    global _manager
    if _manager is None:
        _manager = IndexManager()
    return _manager


def reset_index_manager() -> None:
    """Tests: drop in-memory state."""
    global _manager
    _manager = None


def _current_dim() -> int:
    from app.retrieval.embedder import dimension

    return dimension()
