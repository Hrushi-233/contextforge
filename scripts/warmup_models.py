"""Download (or verify) the embedding + reranker models into the HF cache.

Used by the Docker build and CI so that runtime and pytest — both of which set
HF_HUB_OFFLINE=1 — can run fully offline.

Usage:  python scripts/warmup_models.py
Exit code 0 when both models are available locally, 1 otherwise.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

# Allow network on first run; the loaders still prefer a warm local cache.
os.environ.pop("HF_HUB_OFFLINE", None)
os.environ.pop("TRANSFORMERS_OFFLINE", None)


def main() -> int:
    from app.core.config import settings
    from app.retrieval.embedder import _load_embedder, _load_reranker

    started = time.time()

    print(f"embedding model : {settings.contextforge_embedding_model}")
    embedder = _load_embedder()
    if embedder is None:
        print("FAIL: embedding model unavailable")
        return 1
    dim = embedder.encode(["warmup probe"]).shape
    print(f"  ok — encoding shape {dim}")

    print(f"reranker model  : {settings.contextforge_reranker_model}")
    reranker = _load_reranker()
    if reranker is None:
        print("FAIL: reranker unavailable")
        return 1
    score = reranker.predict([("warmup query", "warmup passage")])
    print(f"  ok — probe score {float(score[0]):.4f}")

    print(f"warmup complete in {time.time() - started:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
