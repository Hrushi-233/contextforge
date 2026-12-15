"""Per-workspace BM25 sparse index (persistent, workspace-isolated).

Serialization is plain JSON (corpus + tokenized docs) — no pickle, so a tampered
index file cannot execute code on load. The BM25Okapi object is rebuilt from the
tokenized corpus at load time (cheap at our corpus sizes).
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from rank_bm25 import BM25Okapi

from app.retrieval.results import ChunkMeta, RetrievalFilter

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[._-][a-z0-9]+)*", re.IGNORECASE)
STOPWORDS = {
    "the", "a", "an", "of", "and", "or", "in", "on", "for", "to", "is", "are",
    "was", "were", "be", "been", "with", "that", "this", "these", "those", "as",
    "by", "at", "from", "it", "its", "we", "our", "can", "may", "not", "but",
    "which", "who", "whom", "what", "when", "where", "how", "why", "do", "does",
    "did", "has", "have", "had", "if", "then", "than", "into", "also",
}


def tokenize(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN_RE.findall(text) if t.lower() not in STOPWORDS]


class Bm25Store:
    def __init__(self, workspace_id: int):
        self.workspace_id = workspace_id
        self.lock = threading.RLock()
        self.uids: list[str] = []
        self.tokenized: list[list[str]] = []
        self.metas: dict[str, ChunkMeta] = {}
        self._bm25: BM25Okapi | None = None

    # ------------------------------------------------------------------ build

    def rebuild(self, metas: list[ChunkMeta]) -> None:
        with self.lock:
            self.uids = [m.chunk_uid for m in metas]
            self.metas = {m.chunk_uid: m for m in metas}
            self.tokenized = [
                tokenize(
                    (m.section_heading or "")
                    + " "
                    + (m.doc_title or "")
                    + " "
                    + m.text
                )
                for m in metas
            ]
            self._invalidate()

    def _invalidate(self) -> None:
        self._bm25 = None

    @property
    def bm25(self) -> BM25Okapi | None:
        with self.lock:
            if self._bm25 is None:
                if not self.tokenized:
                    return None
                self._bm25 = BM25Okapi(self.tokenized)
            return self._bm25

    # ------------------------------------------------------------------ query

    def search(
        self, query: str, k: int, filt: RetrievalFilter | None = None
    ) -> list[tuple[ChunkMeta, float]]:
        with self.lock:
            engine = self.bm25
            if engine is None:
                return []
            scores = engine.get_scores(tokenize(query))
            ranked = sorted(enumerate(scores), key=lambda x: -x[1])
            out: list[tuple[ChunkMeta, float]] = []
            examined = 0
            for idx, score in ranked:
                if score <= 0:
                    break
                examined += 1
                uid = self.uids[idx]
                meta = self.metas.get(uid)
                if meta is None:
                    continue
                if filt is not None and not filt.matches(meta):
                    continue
                out.append((meta, float(score)))
                if len(out) >= k:
                    break
                if examined >= max(k * 20, 500):
                    break
            return out

    # ------------------------------------------------------------------ persist

    def save(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        with self.lock:
            payload = {
                "uids": self.uids,
                "tokenized": self.tokenized,
                "metas": {uid: m.to_dict() | {"text": m.text} for uid, m in self.metas.items()},
            }
            (directory / "bm25.json").write_text(json.dumps(payload), encoding="utf-8")

    @classmethod
    def load(cls, directory: Path, workspace_id: int) -> "Bm25Store | None":
        path = directory / "bm25.json"
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            store = cls(workspace_id)
            store.uids = payload["uids"]
            store.tokenized = payload["tokenized"]
            for uid, d in payload["metas"].items():
                d = dict(d)
                text = d.pop("text", "")
                store.metas[uid] = ChunkMeta(text=text, **d)
            return store
        except Exception:
            return None
