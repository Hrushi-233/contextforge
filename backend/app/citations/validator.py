"""Citation validation & hallucination handling.

Checks performed for every citation marker found in a generated answer:
  1. source_label exists among the evidence blocks given to the generator
  2. document_id exists and belongs to the authorized workspace
  3. chunk (when referenced) exists and belongs to that workspace
  4. page / section reference matches stored chunk metadata
  5. quoted text (when the answer quotes) appears in the source passage

Distinction preserved in the results:
  citation_valid   — the reference points at real, in-scope, consistent metadata
  evidence_support — the claim's quoted material actually appears in that evidence
  factual_correctness — NOT checked here; a valid citation does not prove the
  claim is correct (documented in docs/ARCHITECTURE.md).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.models.documents import Document, DocumentChunk
from app.retrieval.context_builder import ContextBundle, EvidenceBlock

# [Source 2] | [Source 2, Page 8] | [Source 3, Section "Methods"]
_CITE_RE = re.compile(
    r"\[(Source\s+(\d+))(?:,\s*(?:Page\s+(\d+)|Section\s+\"([^\"]+)\"|paragraph\s+([^\s\]]+)))?\]",
    re.IGNORECASE,
)


@dataclass
class CitationCheck:
    marker: str
    source_label: str | None
    valid: bool
    document_id: int | None = None
    chunk_uid: str | None = None
    page_claimed: int | None = None
    page_actual: int | None = None
    evidence_support: bool | None = None
    notes: list[str] = field(default_factory=list)


@dataclass
class ValidationReport:
    checks: list[CitationCheck] = field(default_factory=list)
    invalid_count: int = 0
    unchecked_count: int = 0

    @property
    def all_valid(self) -> bool:
        return self.invalid_count == 0

    def to_dict(self) -> dict:
        return {
            "all_valid": self.all_valid,
            "invalid_count": self.invalid_count,
            "unchecked_count": self.unchecked_count,
            "total": len(self.checks),
            "checks": [
                {
                    "marker": c.marker,
                    "source_label": c.source_label,
                    "valid": c.valid,
                    "document_id": c.document_id,
                    "chunk_uid": c.chunk_uid,
                    "page_claimed": c.page_claimed,
                    "page_actual": c.page_actual,
                    "evidence_support": c.evidence_support,
                    "notes": c.notes,
                }
                for c in self.checks
            ],
        }


def _find_evidence(label: str, bundle: ContextBundle) -> EvidenceBlock | None:
    target = label.lower().replace(" ", "")
    for ev in bundle.evidence:
        if ev.source_label.lower().replace(" ", "") == target:
            return ev
    return None


def validate_citations(
    answer: str,
    bundle: ContextBundle,
    db: Session,
    workspace_id: int,
) -> ValidationReport:
    report = ValidationReport()
    matches = list(_CITE_RE.finditer(answer or ""))
    if not matches:
        report.unchecked_count = 0
        return report

    for m in matches:
        marker = m.group(0)
        label = m.group(1)
        claimed_page = int(m.group(3)) if m.group(3) else None
        claimed_section = m.group(4)
        check = CitationCheck(marker=marker, source_label=label, valid=True)

        ev = _find_evidence(label, bundle)
        if ev is None:
            check.valid = False
            check.notes.append(
                f"'{label}' was not among the evidence blocks provided to the generator "
                "(unsupported citation — likely hallucinated)."
            )
            report.checks.append(check)
            report.invalid_count += 1
            continue

        check.document_id = ev.document_id
        check.chunk_uid = ev.chunk_uid

        # document exists + workspace scope
        doc = db.get(Document, ev.document_id)
        if doc is None:
            check.valid = False
            check.notes.append("Referenced document no longer exists.")
        elif doc.workspace_id != workspace_id:
            check.valid = False
            check.notes.append("Referenced document belongs to a different workspace.")

        # chunk exists + workspace scope
        chunk = db.get(DocumentChunk, ev.chunk_id) if ev.chunk_id else None
        if ev.chunk_id and (chunk is None or chunk.workspace_id != workspace_id):
            check.valid = False
            check.notes.append("Referenced passage no longer exists in this workspace.")

        # page / section consistency with stored metadata
        if claimed_page is not None:
            check.page_claimed = claimed_page
            check.page_actual = ev.page_number
            if ev.page_number is None:
                check.valid = False
                check.notes.append(
                    "Citation claims a page number but this document has no page "
                    "metadata (DOCX/TXT/MD use paragraph references)."
                )
            elif claimed_page != ev.page_number:
                check.valid = False
                check.notes.append(
                    f"Claimed page {claimed_page} does not match evidence page {ev.page_number}."
                )
        if claimed_section:
            if (ev.section_heading or "").strip().lower() != claimed_section.strip().lower():
                check.valid = False
                check.notes.append(
                    f"Claimed section '{claimed_section}' does not match evidence section "
                    f"'{ev.section_heading}'."
                )

        # quoted text support: sentences the answer quotes should exist in evidence
        check.evidence_support = _quote_supported(answer, ev)

        if not check.valid:
            report.invalid_count += 1
        elif not check.notes:
            check.notes.append("Citation resolves to in-scope evidence with consistent metadata.")
        report.checks.append(check)

    return report


def _quote_supported(answer: str, ev: EvidenceBlock) -> bool | None:
    """Best-effort check that quoted phrases appear in the evidence passage.

    Returns None when the answer contains no long quoted phrase to check.
    """
    quotes = re.findall(r'"([^"]{40,})"', answer) or re.findall(r"'([^']{40,})'", answer)
    if not quotes:
        return None
    ev_text = ev.text.lower()
    for q in quotes:
        if q.lower().strip() not in ev_text:
            return False
    return True


def extract_citation_labels(answer: str) -> list[str]:
    seen: list[str] = []
    for m in _CITE_RE.finditer(answer or ""):
        label = m.group(1)
        if label not in seen:
            seen.append(label)
    return seen
