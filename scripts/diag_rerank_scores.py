"""Print actual rerank scores for eval queries — is the 0.0 floor rejecting
legitimate evidence?"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

from app.core.database import SessionLocal  # noqa: E402
from app.retrieval.hybrid_search import run_retrieval  # noqa: E402
from app.retrieval.index_manager import get_index_manager  # noqa: E402
from app.evaluation.dataset import load_dataset  # noqa: E402

QUERIES = [
    "comp-04",  # abstained under hybrid_rerank
    "sem-01",
    "cite-02",
    "fact-01",  # answered
]


def main() -> int:
    db = SessionLocal()
    try:
        data = load_dataset()
        by_uid = {c["uid"]: c for c in data["cases"]}
        faiss_store, bm25_store = get_index_manager().get_stores(1, db)
        for uid in QUERIES:
            case = by_uid.get(uid)
            if not case:
                print(f"{uid}: not found")
                continue
            q = case.get("query") or case.get("question")
            res = run_retrieval(q, "hybrid_rerank", faiss_store, bm25_store, top_k=5)
            rows = [
                (
                    c.meta.chunk_uid,
                    round(c.scores_dict().get("rerank_score") or 0, 3),
                    round(c.scores_dict().get("dense_score") or 0, 3),
                )
                for c in res.chunks
            ]
            kept = sum(
                1
                for c in res.chunks
                if (c.scores_dict().get("rerank_score") is not None
                    and c.scores_dict().get("rerank_score") >= 0.0)
                or (c.scores_dict().get("dense_score") is not None
                    and c.scores_dict().get("dense_score") >= 0.20)
            )
            print(f"{uid}: kept_by_or_floor={kept}/5  (uid, rerank, dense)={rows}")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
