"""Retrieval math unit tests: RRF fusion and ranking metrics."""
from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agent.nodes import _drop_low_relevance  # noqa: E402
from app.evaluation.metrics import (  # noqa: E402
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from app.retrieval.hybrid_search import reciprocal_rank_fusion  # noqa: E402


class _Chunk:
    """Minimal chunk stand-in for the relevance-floor test."""

    def __init__(self, rerank_score=None, dense_score=None):
        self.rerank_score = rerank_score
        self.dense_score = dense_score


def test_relevance_floor_keeps_dense_vouched_negative_rerank():
    # Cross-encoder logits are query-relative: a genuinely relevant passage
    # can score negative. Dense >= 0.20 must still vouch for it.
    kept, dropped = _drop_low_relevance(
        [
            _Chunk(rerank_score=-4.0, dense_score=0.36),   # relevant, bad logit
            _Chunk(rerank_score=2.5, dense_score=0.10),    # relevant via rerank
            _Chunk(rerank_score=-6.0, dense_score=0.05),   # irrelevant -> drop
            _Chunk(rerank_score=None, dense_score=None),   # sparse-only -> keep
        ]
    )
    assert len(kept) == 3
    assert dropped == 1


def test_relevance_floor_dense_mode_unchanged():
    # dense-only chunks (no rerank score) still use the 0.20 cosine floor
    kept, dropped = _drop_low_relevance(
        [
            _Chunk(rerank_score=None, dense_score=0.45),
            _Chunk(rerank_score=None, dense_score=0.05),
        ]
    )
    assert len(kept) == 1
    assert dropped == 1


def test_rrf_favors_items_in_both_lists():
    fused = reciprocal_rank_fusion([["a", "b", "c"], ["c", "a", "d"]])
    order = [uid for uid, _ in fused]
    # 'a' and 'c' appear in both lists -> should outrank single-list items
    assert order[0] in ("a", "c")
    assert order[1] in ("a", "c")
    assert set(order[-2:]) <= {"b", "d"}
    # scores strictly descending
    scores = [s for _, s in fused]
    assert scores == sorted(scores, reverse=True)


def test_rrf_scores_are_positive_and_bounded():
    fused = reciprocal_rank_fusion([["x"]])
    assert len(fused) == 1
    uid, score = fused[0]
    assert uid == "x"
    assert 0 < score < 1 / 60 + 1e-9  # k=60, rank=1


def test_precision_recall_mrr_ndcg():
    retrieved = ["r1", "r2", "r3", "r4", "r5"]
    relevant = {"r2", "r5", "r9"}

    assert precision_at_k(retrieved, relevant, 5) == 2 / 5
    assert recall_at_k(retrieved, relevant, 3) == 1 / 3  # only r2 in top-3
    assert recall_at_k(retrieved, relevant, 5) == 2 / 3
    assert reciprocal_rank(retrieved, relevant) == 0.5  # first hit at rank 2

    # perfect ranking = 1.0
    assert ndcg_at_k(["r9", "r2", "r5"], relevant, 3) == 1.0
    # worst ranking < perfect
    assert ndcg_at_k(retrieved, relevant, 5) < 1.0


def test_metrics_on_empty_and_no_relevant():
    assert precision_at_k([], set(), 5) == 0.0
    assert recall_at_k(["a"], set(), 5) == 0.0
    assert ndcg_at_k(["a"], set(), 5) == 0.0
    assert reciprocal_rank(["a"], set()) == 0.0


def test_rrf_handles_empty_lists():
    assert reciprocal_rank_fusion([]) == []
    assert reciprocal_rank_fusion([[], []]) == []
