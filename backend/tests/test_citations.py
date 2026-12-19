"""Citation validator tests: label existence, workspace scope, page consistency."""
from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.citations.validator import extract_citation_labels, validate_citations  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.models.documents import Document, DocumentChunk  # noqa: E402
from app.retrieval.context_builder import ContextBundle, EvidenceBlock  # noqa: E402

TEXT = "AutoRemed achieves an F1 score of 0.87 for remediation action selection."


def _seed_doc(workspace_id: int) -> tuple[int, int]:
    """Create a document + chunk row directly (returns ids)."""
    db = SessionLocal()
    try:
        doc = Document(
            workspace_id=workspace_id,
            filename="cite_test.pdf",
            stored_path="unused",
            content_hash=f"cite-{workspace_id}-hash",
            title="Cite Test",
            page_count=3,
        )
        db.add(doc)
        db.flush()
        chunk = DocumentChunk(
            document_id=doc.id,
            workspace_id=workspace_id,
            chunk_uid=f"d{doc.id}c0",
            text=TEXT,
            content_hash=f"cite-{workspace_id}-chunk",
            page_number=2,
            section_heading="Results",
            token_count=20,
            position=0,
        )
        db.add(chunk)
        db.commit()
        return doc.id, chunk.id
    finally:
        db.close()


def _bundle(doc_id: int, chunk_id: int, chunk_uid: str) -> ContextBundle:
    ev = EvidenceBlock(
        source_label="Source 1",
        chunk_uid=chunk_uid,
        chunk_id=chunk_id,
        document_id=doc_id,
        doc_title="Cite Test",
        page_number=2,
        section_heading="Results",
        paragraph_ref=None,
        text=TEXT,
        score=0.9,
        tokens=20,
    )
    return ContextBundle(evidence=[ev], context_text="[Source 1] " + TEXT, token_count=30)


def test_no_citations_is_clean():
    db = SessionLocal()
    try:
        report = validate_citations("No sources cited here.", ContextBundle(), db, 1)
        assert report.checks == []
        assert report.invalid_count == 0
        assert report.all_valid
    finally:
        db.close()


def test_extract_labels():
    answer = "Claim one [Source 1]. Claim two [Source 2, Page 8]."
    assert extract_citation_labels(answer) == ["Source 1", "Source 2"]


def test_unknown_label_is_invalid(workspace):
    ws_id, _headers = workspace
    db = SessionLocal()
    try:
        bundle = ContextBundle()  # no evidence blocks at all
        # label not among evidence blocks -> unsupported citation
        report = validate_citations("Claim [Source 7].", bundle, db, ws_id)
        assert report.invalid_count == 1
        assert not report.checks[0].valid
        assert "unsupported" in " ".join(report.checks[0].notes).lower()
    finally:
        db.close()


def test_valid_citation_passes(workspace):
    ws_id, _headers = workspace
    doc_id, chunk_id = _seed_doc(ws_id)
    bundle = _bundle(doc_id, chunk_id, f"d{doc_id}c0")
    db = SessionLocal()
    try:
        report = validate_citations(
            f"AutoRemed reaches 0.87 F1 [Source 1].", bundle, db, ws_id
        )
        assert report.invalid_count == 0, [c.notes for c in report.checks]
        assert report.checks[0].valid
        assert report.checks[0].document_id == doc_id
    finally:
        db.close()


def test_page_mismatch_is_invalid(workspace):
    ws_id, _headers = workspace
    doc_id, chunk_id = _seed_doc(ws_id)
    bundle = _bundle(doc_id, chunk_id, f"d{doc_id}c0")  # actual page = 2
    db = SessionLocal()
    try:
        report = validate_citations("Claim [Source 1, Page 9].", bundle, db, ws_id)
        assert report.invalid_count == 1
        assert report.checks[0].page_claimed == 9
        assert report.checks[0].page_actual == 2
        # correct page claim is valid
        report = validate_citations("Claim [Source 1, Page 2].", bundle, db, ws_id)
        assert report.invalid_count == 0, [c.notes for c in report.checks]
    finally:
        db.close()


def test_foreign_workspace_document_is_invalid(workspace):
    """Evidence pointing outside the authorized workspace must fail validation."""
    ws_id, _headers = workspace
    doc_id, chunk_id = _seed_doc(ws_id)
    bundle = _bundle(doc_id, chunk_id, f"d{doc_id}c0")
    db = SessionLocal()
    try:
        # validate as if authorized for a different workspace id
        report = validate_citations("Claim [Source 1].", bundle, db, 999999)
        assert report.invalid_count == 1
        assert any("different workspace" in n for n in report.checks[0].notes)
    finally:
        db.close()
