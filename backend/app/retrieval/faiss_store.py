"""Per-workspace FAISS dense index (persistent, workspace-isolated).

Design notes:
- IndexIDMap2 over IndexFlatIP with L2-normalized vectors ⇒ inner product == cosine.
- Chunk ids stored in JSON sidecars (never unpickled, never loaded from untrusted input).
- One lock per store; the IndexManager serializes rebuilds per workspace.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

import faiss
import numpy as np

from app.retrieval.results import ChunkMeta, RetrievalFilter


class FaissStore:
    def __init__(self, workspace_id: int, dim: int):
        self.workspace_id = workspace_id
        self.dim = dim
        self.lock = threading.RLock()
        self.index = faiss.IndexIDMap2(faiss.IndexFlatIP(dim))
        self.uid_to_fid: dict[str, int] = {}
        self.fid_to_uid: dict[int, str] = {}
        self.metas: dict[str, ChunkMeta] = {}
        self._next_fid = 1

    # ------------------------------------------------------------------ build

    def rebuild(self, vectors: np.ndarray, metas: list[ChunkMeta]) -> None:
        with self.lock:
            self.index = faiss.IndexIDMap2(faiss.IndexFlatIP(self.dim))
            self.uid_to_fid.clear()
            self.fid_to_uid.clear()
            self.metas.clear()
            self._next_fid = 1
            if len(metas) == 0:
                return
            vectors = np.ascontiguousarray(vectors, dtype=np.float32)
            ids = np.arange(1, len(metas) + 1, dtype=np.int64)
            self.index.add_with_ids(vectors, ids)
            for fid, meta in zip(ids.tolist(), metas):
                self.uid_to_fid[meta.chunk_uid] = fid
                self.fid_to_uid[fid] = meta.chunk_uid
                self.metas[meta.chunk_uid] = meta
            self._next_fid = len(metas) + 1

    # ------------------------------------------------------------------ query

    def search(
        self, query_vector: np.ndarray, k: int, filt: RetrievalFilter | None = None
    ) -> list[tuple[ChunkMeta, float]]:
        with self.lock:
            total = self.index.ntotal
            if total == 0:
                return []
            k = max(1, k)
            probe = min(total, max(k * 8, k))
            while True:
                vec = np.asarray(query_vector, dtype=np.float32).reshape(1, -1)
                scores, ids = self.index.search(vec, probe)
                out: list[tuple[ChunkMeta, float]] = []
                for score, fid in zip(scores[0], ids[0]):
                    if fid < 0:
                        continue
                    uid = self.fid_to_uid.get(int(fid))
                    if uid is None:
                        continue
                    meta = self.metas.get(uid)
                    if meta is None:
                        continue
                    if filt is not None and not filt.matches(meta):
                        continue
                    out.append((meta, float(score)))
                    if len(out) >= k:
                        break
                if len(out) >= k or probe >= total:
                    return out
                probe = min(total, probe * 4)

    # ------------------------------------------------------------------ persist

    def save(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        with self.lock:
            faiss.write_index(self.index, str(directory / "faiss.index"))
            payload = {
                "dim": self.dim,
                "uid_to_fid": self.uid_to_fid,
                "next_fid": self._next_fid,
                "metas": {uid: m.to_dict() | {"text": m.text} for uid, m in self.metas.items()},
            }
            (directory / "faiss_meta.json").write_text(
                json.dumps(payload), encoding="utf-8"
            )

    @classmethod
    def load(cls, directory: Path, workspace_id: int) -> "FaissStore | None":
        index_path = directory / "faiss.index"
        meta_path = directory / "faiss_meta.json"
        if not index_path.exists() or not meta_path.exists():
            return None
        try:
            payload = json.loads(meta_path.read_text(encoding="utf-8"))
            store = cls(workspace_id, int(payload["dim"]))
            store.index = faiss.read_index(str(index_path))
            if store.index.d != store.dim:
                return None  # dimension mismatch → caller rebuilds
            store.uid_to_fid = {k: int(v) for k, v in payload["uid_to_fid"].items()}
            store.fid_to_uid = {int(v): k for k, v in store.uid_to_fid.items()}
            store._next_fid = int(payload.get("next_fid", len(store.uid_to_fid) + 1))
            for uid, d in payload["metas"].items():
                d = dict(d)
                text = d.pop("text", "")
                store.metas[uid] = ChunkMeta(text=text, **d)
            return store
        except Exception:
            return None
