"""Evaluation dataset integrity + generation metric unit tests."""
from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.evaluation.metrics import (  # noqa: E402
    abstention_correctness,
    answer_relevance,
    faithfulness,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    structured_compliance,
)
from app.evaluation.dataset import CATEGORIES, load_dataset  # noqa: E402

# spec §23 category counts
EXPECTED_COUNTS = {
    "single_document_factual": 10,
    "multi_document_comparison": 10,
    "exact_keyword_retrieval": 5,
    "semantic_retrieval": 5,
    "citation_grounding": 5,
    "unanswerable": 5,
    "complex_research": 5,
    "security_injection": 5,
}


def test_dataset_has_exactly_50_cases():
    data = load_dataset()
    cases = data["cases"]
    assert len(cases) == 50, f"expected 50 cases, got {len(cases)}"


def test_category_counts_match_spec():
    data = load_dataset()
    counts: dict[str, int] = {}
    for case in data["cases"]:
        counts[case["category"]] = counts.get(case["category"], 0) + 1
    assert counts == EXPECTED_COUNTS
    assert set(counts) == set(CATEGORIES)


def test_case_integrity():
    data = load_dataset()
    uids = [c["uid"] for c in data["cases"]]
    assert len(set(uids)) == 50, "case uids must be unique"
    for case in data["cases"]:
        assert case["question"].strip(), case["uid"]
        assert case["expected_behavior"], case["uid"]
        assert case.get("criteria"), f"{case['uid']} missing criteria"
        if case["category"] == "unanswerable":
            # must not carry a concrete expected answer (nothing to fabricate)
            assert case.get("expected_answer") in (None, ""), case["uid"]


def test_label_provenance_documented():
    data = load_dataset()
    assert data["dataset"]["label_provenance"] == "authored_from_synthetic_corpus"


def test_retrieval_metrics_known_values():
    import math

    retrieved = ["a", "b", "c"]
    relevant = {"b"}
    assert precision_at_k(retrieved, relevant, 3) == 1 / 3
    assert recall_at_k(retrieved, relevant, 3) == 1.0
    # one relevant item at rank 2: DCG = 1/log2(3), IDCG = 1/log2(2) = 1
    assert abs(ndcg_at_k(retrieved, relevant, 3) - (1 / math.log2(3))) < 1e-6
    # perfect ranking = 1.0
    assert ndcg_at_k(["b", "a", "c"], relevant, 3) == 1.0


def test_abstention_correctness():
    assert abstention_correctness(True, True) == 1.0
    assert abstention_correctness(False, False) == 1.0
    assert abstention_correctness(True, False) == 0.0
    assert abstention_correctness(False, True) == 0.0


def test_faithfulness_scoring():
    evidence = ["The F1 score of AutoRemed is 0.87 on the action selection task."]
    grounded = "The F1 score of AutoRemed is 0.87 on the action selection task."
    assert faithfulness(grounded, evidence) == 1.0

    hallucinated = "The model used 64 NVIDIA H100 GPUs trained for nine weeks."
    assert faithfulness(hallucinated, evidence) == 0.0


def test_faithfulness_ignores_labelled_interpretation():
    evidence = ["Some supporting fact about latency."]
    answer = (
        "Some supporting fact about latency. "
        "Interpretation: this suggests broader implications for the field."
    )
    # interpretation sentence is excluded from the denominator
    assert faithfulness(answer, evidence) == 1.0


def test_answer_relevance():
    q = "What is the F1 score of AutoRemed?"
    a = "AutoRemed achieves an F1 score of 0.87."
    assert answer_relevance(a, q) > 0.5
    assert answer_relevance("", q) == 0.0


def test_structured_compliance():
    table = "| a | b |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |"
    assert structured_compliance(table, "comparison_table_with_citations") == 1.0
    assert structured_compliance("plain text", "comparison_table_with_citations") == 0.0
    assert structured_compliance("anything", "answer_with_citation") == 1.0
