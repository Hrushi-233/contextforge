"""Evaluation dataset loading, registration and relevance-label resolution."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from sqlalchemy.orm import Session

from app.models.documents import Document, DocumentChunk
from app.models.evaluation import EvaluationCase, EvaluationDataset

DEFAULT_DATASET = (
    Path(__file__).resolve().parents[3] / "evaluations" / "datasets" / "contextforge_eval_v1.yaml"
)

CATEGORIES = (
    "single_document_factual",
    "multi_document_comparison",
    "exact_keyword_retrieval",
    "semantic_retrieval",
    "citation_grounding",
    "unanswerable",
    "complex_research",
    "security_injection",
)


def load_dataset(path: Path | str | None = None) -> dict[str, Any]:
    path = Path(path) if path else DEFAULT_DATASET
    if not path.exists():
        raise FileNotFoundError(f"Evaluation dataset not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict) or "cases" not in data:
        raise ValueError("Dataset YAML must contain a top-level 'cases' list")
    return data


def register_dataset(db: Session, path: Path | str | None = None) -> EvaluationDataset:
    """Upsert dataset metadata + cases into the SQL database."""
    data = load_dataset(path)
    meta = data.get("dataset", {})
    name = meta.get("name", "contextforge_eval")
    version = meta.get("version", "v1")
    existing = (
        db.query(EvaluationDataset)
        .filter(EvaluationDataset.name == name, EvaluationDataset.version == version)
        .first()
    )
    if existing is None:
        existing = EvaluationDataset(
            name=name,
            version=version,
            description=meta.get("description", ""),
            source_file=str(path or DEFAULT_DATASET),
        )
        db.add(existing)
        db.flush()

    # refresh cases
    db.query(EvaluationCase).filter(EvaluationCase.dataset_id == existing.id).delete()
    for case in data["cases"]:
        db.add(
            EvaluationCase(
                dataset_id=existing.id,
                case_uid=case["uid"],
                category=case["category"],
                question=case["question"],
                expected_behavior=case.get("expected_behavior", ""),
                expected_answer=case.get("expected_answer"),
                relevant_document_ids=None,  # resolved per workspace at run time
                relevant_chunk_uids=None,
                expected_citation=case.get("expected_citation"),
                criteria=case.get("criteria"),
                label_provenance=meta.get("label_provenance", "unknown"),
            )
        )
    existing.case_count = len(data["cases"])
    db.commit()
    db.refresh(existing)
    return existing


def resolve_relevance(
    db: Session, workspace_id: int, case: dict[str, Any]
) -> tuple[set[str], set[str], list[int]]:
    """Resolve filename references → document ids and chunk-level relevance.

    Chunk-level relevance:
      - if the case declares relevant_text_snippets → chunks containing a snippet
      - otherwise → ALL chunks of the relevant documents (document-level labels)
    """
    filenames = case.get("relevant_documents") or []
    docs = (
        db.query(Document)
        .filter(Document.workspace_id == workspace_id, Document.filename.in_(filenames))
        .all()
    )
    doc_ids = {d.id for d in docs}
    relevant_chunks: set[str] = set()
    snippets = [s.lower() for s in (case.get("relevant_text_snippets") or [])]
    if snippets:
        rows = (
            db.query(DocumentChunk)
            .filter(DocumentChunk.workspace_id == workspace_id, DocumentChunk.document_id.in_(doc_ids))
            .all()
        ) if doc_ids else []
        for chunk in rows:
            low = chunk.text.lower()
            if any(s in low for s in snippets):
                relevant_chunks.add(chunk.chunk_uid)
    if not relevant_chunks and doc_ids:
        rows = (
            db.query(DocumentChunk.chunk_uid)
            .filter(DocumentChunk.workspace_id == workspace_id, DocumentChunk.document_id.in_(doc_ids))
            .all()
        )
        relevant_chunks = {r[0] for r in rows}
    return relevant_chunks, doc_ids, sorted(doc_ids)
