"""Literature survey generation, editing and export (CSV / Markdown / PDF)."""
from __future__ import annotations

import csv
import io
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agent.llm import get_provider, provider_status
from app.agent.prompts import SURVEY_SYSTEM_V1
from app.api.deps import get_current_user, get_workspace_membership
from app.core.database import get_db
from app.models.auth import User, WorkspaceMember
from app.models.research import LiteratureSurvey
from app.services import structured_service as ss

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/workspaces/{workspace_id}/surveys", tags=["surveys"])

SURVEY_FIELDS = [
    "authors", "year", "title", "objective", "methodology",
    "algorithms", "dataset", "metrics", "results", "limitations",
]
FIELD_TITLES = {
    "authors": "Authors", "year": "Publication Year", "title": "Paper Title",
    "objective": "Research Objective", "methodology": "Methodology Used",
    "algorithms": "Algorithms", "dataset": "Dataset",
    "metrics": "Evaluation Metrics", "results": "Reported Results",
    "limitations": "Limitations",
}


class SurveyCreate(BaseModel):
    title: str = Field(default="Literature survey", max_length=512)
    document_ids: list[int] = Field(min_length=1, max_length=50)


class SurveyPatch(BaseModel):
    title: str | None = Field(default=None, max_length=512)
    rows: list[dict] | None = None


def _row_out(row: dict) -> dict:
    return row


def _survey_out(s: LiteratureSurvey) -> dict:
    return {
        "id": s.id,
        "workspace_id": s.workspace_id,
        "title": s.title,
        "status": s.status,
        "rows": s.rows or [],
        "warnings": s.warnings or [],
        "error": s.error,
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
        "field_titles": FIELD_TITLES,
    }


def _get_survey(workspace_id: int, survey_id: int, db: Session) -> LiteratureSurvey:
    s = db.get(LiteratureSurvey, survey_id)
    if s is None or s.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="Survey not found")
    return s


@router.post("", status_code=status.HTTP_201_CREATED)
def generate_survey(
    workspace_id: int,
    payload: SurveyCreate,
    member: WorkspaceMember = Depends(get_workspace_membership),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate a structured literature survey for selected documents.

    Extraction is evidence-driven: every field comes from retrieved passages or
    document metadata; missing fields are 'Not Reported'.
    """
    survey = LiteratureSurvey(
        workspace_id=workspace_id, user_id=user.id, title=payload.title, status="generating"
    )
    db.add(survey)
    db.commit()
    db.refresh(survey)

    provider = get_provider()
    warnings: list[str] = []
    rows: list[dict] = []
    try:
        queries = [q for _f, (q, _k) in ss.FIELD_SPECS.items()]
        for serial, doc_id in enumerate(payload.document_ids, start=1):
            try:
                doc_meta, evidence = ss.gather_document_evidence(
                    db, workspace_id, doc_id, queries, top_k_per_query=2
                )
            except ValueError as exc:
                warnings.append(str(exc))
                continue
            if not evidence:
                warnings.append(
                    f"Document {doc_id} had no retrievable evidence; fields marked Not Reported."
                )

            row: dict = {"serial": serial, "document_id": doc_id, "sources": []}
            if provider.name == "anthropic":
                parsed, llm_warnings = ss.llm_structured_extract(
                    SURVEY_SYSTEM_V1,
                    {"schema_hint": _schema_hint(), "document": doc_meta, "evidence": evidence},
                )
                warnings.extend(llm_warnings)
                if isinstance(parsed, dict):
                    row.update(_coerce_row(parsed, serial, doc_id, evidence))
                else:
                    row.update(_extract_row(serial, doc_id, doc_meta, evidence))
            else:
                row.update(_extract_row(serial, doc_id, doc_meta, evidence))
            rows.append(row)

        survey.rows = rows
        survey.status = "ready"
        survey.warnings = sorted(set(warnings))
    except Exception as exc:
        logger.exception("Survey generation failed")
        survey.status = "failed"
        survey.error = str(exc)[:2000]
    db.commit()
    db.refresh(survey)
    return _survey_out(survey)


def _schema_hint() -> dict:
    return {
        "serial": "integer",
        "authors": "string or 'Not Reported'",
        "year": "string or 'Not Reported'",
        "title": "string",
        "objective": "string or 'Not Reported'",
        "methodology": "string or 'Not Reported'",
        "algorithms": "string or 'Not Reported'",
        "dataset": "string or 'Not Reported'",
        "metrics": "string or 'Not Reported'",
        "results": "string or 'Not Reported'",
        "limitations": "string or 'Not Reported'",
        "sources": ["Source N"],
    }


def _extract_row(serial: int, doc_id: int, doc_meta: dict, evidence: list[dict]) -> dict:
    row: dict = {"serial": serial, "document_id": doc_id, "sources": []}
    for field in SURVEY_FIELDS:
        got = ss.extract_field(field, evidence, doc_meta)
        row[field] = got["value"]
        for s in got["sources"]:
            if s not in row["sources"]:
                row["sources"].append(s)
    # attach evidence labels actually present
    labels = [e.get("source_label") for e in evidence if e.get("source_label")]
    row["evidence_refs"] = sorted(set(labels))
    return row


def _coerce_row(parsed: dict, serial: int, doc_id: int, evidence: list[dict]) -> dict:
    row: dict = {"serial": serial, "document_id": doc_id, "sources": []}
    for field in SURVEY_FIELDS:
        value = parsed.get(field)
        row[field] = str(value).strip() if value else ss.NOT_REPORTED
        if not row[field]:
            row[field] = ss.NOT_REPORTED
    srcs = parsed.get("sources")
    if isinstance(srcs, list):
        row["sources"] = [str(s) for s in srcs]
    labels = [e.get("source_label") for e in evidence if e.get("source_label")]
    row["evidence_refs"] = sorted(set(labels))
    return row


@router.get("")
def list_surveys(
    workspace_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(LiteratureSurvey)
        .filter(LiteratureSurvey.workspace_id == workspace_id)
        .order_by(LiteratureSurvey.updated_at.desc())
        .limit(100)
        .all()
    )
    return [_survey_out(s) for s in rows]


@router.get("/{survey_id}")
def get_survey(
    workspace_id: int,
    survey_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    return _survey_out(_get_survey(workspace_id, survey_id, db))


@router.patch("/{survey_id}")
def patch_survey(
    workspace_id: int,
    survey_id: int,
    payload: SurveyPatch,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    """Manual correction of generated rows (spec §20: allow manual correction)."""
    survey = _get_survey(workspace_id, survey_id, db)
    if payload.title is not None:
        survey.title = payload.title
    if payload.rows is not None:
        for i, row in enumerate(payload.rows, start=1):
            row.setdefault("serial", i)
        survey.rows = payload.rows
    db.commit()
    db.refresh(survey)
    return _survey_out(survey)


@router.delete("/{survey_id}")
def delete_survey(
    workspace_id: int,
    survey_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    survey = _get_survey(workspace_id, survey_id, db)
    db.delete(survey)
    db.commit()
    return {"ok": True, "message": "Survey deleted"}


# --------------------------------------------------------------------------- exports


def _survey_to_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    header = ["Serial"] + [FIELD_TITLES[f] for f in SURVEY_FIELDS] + ["Source References"]
    writer.writerow(header)
    for row in rows:
        writer.writerow(
            [row.get("serial", "")]
            + [row.get(f, ss.NOT_REPORTED) for f in SURVEY_FIELDS]
            + ["; ".join(row.get("sources") or []) or ss.NOT_REPORTED]
        )
    return buf.getvalue()


def _survey_to_markdown(survey: LiteratureSurvey, rows: list[dict]) -> str:
    lines = [f"# {survey.title}", ""]
    lines.append("_Generated by ContextForge. Missing fields are marked 'Not Reported'._")
    lines.append("")
    header = ["#"] + [FIELD_TITLES[f] for f in SURVEY_FIELDS] + ["Sources"]
    lines.append("| " + " | ".join(header) + " |")
    lines.append("|" + "---|" * len(header))
    for row in rows:
        cells = [str(row.get("serial", ""))]
        for f in SURVEY_FIELDS:
            val = str(row.get(f, ss.NOT_REPORTED)).replace("|", "/").replace("\n", " ")
            cells.append(val)
        cells.append(", ".join(row.get("sources") or []) or ss.NOT_REPORTED)
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    return "\n".join(lines)


@router.post("/{survey_id}/export")
def export_survey(
    workspace_id: int,
    survey_id: int,
    format: str = "csv",
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    survey = _get_survey(workspace_id, survey_id, db)
    rows = survey.rows or []
    fmt = format.lower()
    safe_title = "".join(c if c.isalnum() or c in " -_" else "_" for c in survey.title)[:60]

    if fmt == "csv":
        content = _survey_to_csv(rows)
        return Response(
            content=content.encode("utf-8-sig"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{safe_title}.csv"'},
        )
    if fmt in ("md", "markdown"):
        content = _survey_to_markdown(survey, rows)
        return Response(
            content=content.encode("utf-8"),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{safe_title}.md"'},
        )
    if fmt == "pdf":
        from app.reports.pdf import survey_to_pdf

        pdf_bytes = survey_to_pdf(
            survey.title,
            rows,
            [FIELD_TITLES[f] for f in SURVEY_FIELDS],
            [f for f in SURVEY_FIELDS],
        )
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{safe_title}.pdf"'},
        )
    raise HTTPException(status_code=400, detail="format must be csv, md or pdf")
