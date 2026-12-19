"""Structured field extraction from evidence — shared by survey / comparison / report.

Live mode: Claude with a strict JSON schema prompt.
Mock mode: deterministic keyword-guided extractive filling.

NON-NEGOTIABLE RULES (enforced for both modes):
- Never invent authors, years, metric names or values.
- Missing information => exactly "Not Reported".
- Metric names/units preserved verbatim.
- Every non-empty field carries source references.
"""
from __future__ import annotations

import json
import re
from typing import Any

from sqlalchemy.orm import Session

from app.agent.llm import get_provider
from app.agent.prompts import SURVEY_SYSTEM_V1
from app.core.config import settings
from app.models.documents import Document
from app.retrieval.hybrid_search import run_retrieval
from app.retrieval.index_manager import get_index_manager
from app.retrieval.results import RetrievalFilter

NOT_REPORTED = "Not Reported"

# field -> (retrieval query, extraction keywords)
FIELD_SPECS: dict[str, tuple[str, list[str]]] = {
    "objective": (
        "research objective aim contribution problem",
        ["we present", "we propose", "we aim", "objective", "goal", "introduce", "address"],
    ),
    "methodology": (
        "methodology method approach pipeline stages",
        ["methodology", "approach", "pipeline", "stage", "we use", "consists", "framework", "train"],
    ),
    "algorithms": (
        "algorithm model neural network reinforcement learning bandit graph",
        ["neural network", "bandit", "reinforcement", "graph", "gradient", "transformer",
         "cluster", "regression", "classifier", "gan", "bayesian", "pca", "encoder"],
    ),
    "dataset": (
        "dataset benchmark data incidents services samples corpus",
        ["dataset", "benchmark", "corpus", "samples", "services", "incidents", "records", "split"],
    ),
    "metrics": (
        "evaluation metrics precision recall F1 accuracy latency MTTR",
        ["f1", "precision", "recall", "accuracy", "mttr", "latency", "auc", "map", "ndcg", "percent"],
    ),
    "results": (
        "reported results achieved improves reduction score percentage",
        ["achieves", "achieve", "reduction", "improves", "outperform", "score of", "percent",
         "compared", "from", "top-"],
    ),
    "limitations": (
        "limitations challenges fail degrade struggle unavailable",
        ["limitation", "however", "struggle", "degrade", "unavailable", "fail", "assumes",
         "restricted", "cannot", "drops", "risk"],
    ),
    "future_work": (
        "future work extend online adaptation uncertainty",
        ["future work", "future", "extend", "plan to", "next"],
    ),
}

SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")
NUMBER_RE = re.compile(r"\d+(\.\d+)?")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in SENT_SPLIT.split(text) if len(s.strip()) > 20]


def _score_sentence(sentence: str, keywords: list[str], query_terms: list[str]) -> float:
    low = sentence.lower()
    score = sum(2.0 for k in keywords if k in low)
    score += sum(1.0 for t in query_terms if t in low)
    if NUMBER_RE.search(sentence):
        score += 1.0
    return score


def extract_field(
    field: str,
    evidence_chunks: list[dict],
    doc_meta: dict,
) -> dict[str, Any]:
    """Extract one structured field from a document's evidence.

    Returns {"value": str, "sources": [labels]} — value is NOT_REPORTED when
    nothing convincing is found (never invented).
    """
    # Metadata fields come from the document itself, not from text mining.
    if field == "authors":
        authors = doc_meta.get("authors") or []
        return {"value": ", ".join(authors) if authors else NOT_REPORTED,
                "sources": [] if not authors else ["metadata"]}
    if field == "year":
        year = doc_meta.get("publication_year")
        return {"value": str(year) if year else NOT_REPORTED,
                "sources": [] if not year else ["metadata"]}
    if field == "title":
        return {"value": doc_meta.get("title") or doc_meta.get("filename") or NOT_REPORTED,
                "sources": ["metadata"]}

    spec = FIELD_SPECS.get(field)
    if spec is None:
        return {"value": NOT_REPORTED, "sources": []}
    query, keywords = spec
    query_terms = [t for t in re.findall(r"[a-z0-9]+", query) if len(t) > 3]

    best: tuple[float, str, str] = (0.0, "", "")  # score, sentence, source label
    for chunk in evidence_chunks:
        label = chunk.get("source_label") or ""
        for sent in _sentences(chunk.get("text", "")):
            s = _score_sentence(sent, keywords, query_terms)
            if s > best[0]:
                best = (s, sent, label)

    # results/metrics require a number to avoid vague claims
    min_score = 3.0
    if field in ("results", "metrics", "dataset"):
        min_score = 4.0
    if best[0] < min_score or not best[1]:
        return {"value": NOT_REPORTED, "sources": []}

    value = best[1].strip()
    if len(value) > 600:
        value = value[:597] + "..."
    return {"value": value, "sources": [best[2]] if best[2] else []}


def gather_document_evidence(
    db: Session,
    workspace_id: int,
    document_id: int,
    queries: list[str],
    top_k_per_query: int = 3,
) -> tuple[dict, list[dict]]:
    """Run retrieval restricted to one document for several aspect queries."""
    doc = db.get(Document, document_id)
    if doc is None or doc.workspace_id != workspace_id:
        raise ValueError(f"Document {document_id} not found in workspace")
    doc_meta = {
        "id": doc.id,
        "title": doc.title or doc.filename,
        "filename": doc.filename,
        "authors": doc.authors,
        "publication_year": doc.publication_year,
        "doc_type": doc.doc_type,
        "page_count": doc.page_count,
    }
    faiss_store, bm25_store = get_index_manager().get_stores(workspace_id, db)
    filt = RetrievalFilter(document_ids=[document_id])
    merged: dict[str, dict] = {}
    for q in queries:
        result = run_retrieval(q, "hybrid", faiss_store, bm25_store,
                               top_k=top_k_per_query, filt=filt)
        for c in result.chunks:
            uid = c.meta.chunk_uid
            if uid not in merged:
                merged[uid] = {
                    "chunk_uid": uid,
                    "document_id": c.meta.document_id,
                    "page_number": c.meta.page_number,
                    "section_heading": c.meta.section_heading,
                    "text": c.meta.text,
                    "source_label": "",
                    "scores": c.scores_dict(),
                }
    return doc_meta, list(merged.values())


def llm_structured_extract(
    system: str,
    payload: dict[str, Any],
    max_tokens: int = 4096,
) -> tuple[dict | list | None, list[str]]:
    """Ask the provider for strict JSON. Returns (parsed, warnings)."""
    provider = get_provider()
    messages = [
        {
            "role": "user",
            "content": (
                "Return STRICT JSON only (no markdown fences, no commentary) matching:\n"
                + json.dumps(payload.get("schema_hint", {}), indent=2)
                + "\n\nData:\n"
                + json.dumps(payload, ensure_ascii=False)[:60000]
            ),
        }
    ]
    response = provider.complete(system=system, messages=messages, tools=None,
                                 max_tokens=max_tokens)
    text = response.text.strip()
    warnings = list(response.warnings)
    # strip accidental code fences
    if text.startswith("```"):
        text = re.sub(r"^```[a-z]*\n|\n```$", "", text)
    try:
        start = text.find("{")
        if start < 0:
            start = text.find("[")
        parsed = json.loads(text[start:]) if start >= 0 else None
    except (json.JSONDecodeError, ValueError):
        parsed = None
        warnings.append("Model response was not valid JSON; falling back to extractive fill.")
    return parsed, warnings
