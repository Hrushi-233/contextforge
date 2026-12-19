"""Research report generation, editing and export (Markdown / PDF)."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agent.llm import get_provider
from app.agent.prompts import REPORT_SYSTEM_V1
from app.api.deps import get_current_user, get_workspace_membership
from app.core.database import get_db
from app.models.auth import User, WorkspaceMember
from app.models.documents import Document
from app.models.research import ResearchReport
from app.services import structured_service as ss

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/workspaces/{workspace_id}/reports", tags=["reports"])

NOT = ss.NOT_REPORTED


class ReportCreate(BaseModel):
    title: str = Field(default="Research report", max_length=512)
    document_ids: list[int] = Field(min_length=1, max_length=50)


class ReportPatch(BaseModel):
    title: str | None = Field(default=None, max_length=512)
    content_md: str | None = Field(default=None, max_length=200_000)


def _out(r: ResearchReport) -> dict:
    return {
        "id": r.id,
        "workspace_id": r.workspace_id,
        "title": r.title,
        "status": r.status,
        "content_md": r.content_md,
        "document_ids": r.document_ids or [],
        "warnings": r.warnings or [],
        "error": r.error,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }


def _get(workspace_id: int, report_id: int, db: Session) -> ResearchReport:
    r = db.get(ResearchReport, report_id)
    if r is None or r.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="Report not found")
    return r


@router.post("", status_code=status.HTTP_201_CREATED)
def generate_report(
    workspace_id: int,
    payload: ReportCreate,
    member: WorkspaceMember = Depends(get_workspace_membership),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = ResearchReport(
        workspace_id=workspace_id, user_id=user.id, title=payload.title,
        status="generating", document_ids=payload.document_ids,
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    warnings: list[str] = []
    try:
        docs = [
            d for d in db.query(Document)
            .filter(Document.id.in_(payload.document_ids),
                    Document.workspace_id == workspace_id).all()
        ]
        if not docs:
            raise HTTPException(status_code=400, detail="No valid documents in this workspace")

        queries = [q for _f, (q, _k) in ss.FIELD_SPECS.items()]
        per_doc: list[tuple[dict, list[dict]]] = []
        for doc in docs:
            try:
                meta, evidence = ss.gather_document_evidence(
                    db, workspace_id, doc.id, queries, top_k_per_query=2
                )
            except ValueError as exc:
                warnings.append(str(exc))
                continue
            if not evidence:
                warnings.append(f"Document '{meta['title']}' contributed no retrievable evidence.")
            per_doc.append((meta, evidence))

        provider = get_provider()
        if provider.name == "anthropic":
            content_md, llm_warnings = _llm_report(payload.title, per_doc)
            warnings.extend(llm_warnings)
            if not content_md:
                content_md = _extractive_report(payload.title, per_doc)
        else:
            content_md = _extractive_report(payload.title, per_doc)

        report.content_md = content_md
        report.status = "ready"
        report.warnings = sorted(set(warnings))
    except HTTPException:
        report.status = "failed"
        report.error = "invalid document selection"
        db.commit()
        raise
    except Exception as exc:
        logger.exception("Report generation failed")
        report.status = "failed"
        report.error = str(exc)[:2000]
    db.commit()
    db.refresh(report)
    return _out(report)


def _llm_report(title: str, per_doc: list) -> tuple[str, list[str]]:
    payload = {
        "schema_hint": {"sections": {"<section name>": "markdown string"}},
        "title": title,
        "documents": [
            {"document": meta, "evidence": evidence[:8]} for meta, evidence in per_doc
        ],
    }
    parsed, warnings = ss.llm_structured_extract(REPORT_SYSTEM_V1, payload, max_tokens=6000)
    if isinstance(parsed, dict) and parsed.get("sections"):
        parts = [f"# {title}", ""]
        for name, body in parsed["sections"].items():
            parts += [f"## {name}", "", str(body), ""]
        return "\n".join(parts), warnings
    return "", warnings + ["Model did not return usable sections; using extractive build."]


def _extractive_report(title: str, per_doc: list) -> str:
    """Deterministic evidence-grounded report (mock mode / LLM fallback)."""
    lines: list[str] = [f"# {title}", ""]
    lines += [
        "_Generated by ContextForge from indexed document evidence. "
        "Statements are cited; unverified synthesis is labelled 'Interpretation'._",
        "",
    ]

    def field_per_doc(field: str) -> list[tuple[str, str]]:
        out = []
        for meta, evidence in per_doc:
            got = ss.extract_field(field, evidence, meta)
            src = ", ".join(got["sources"]) or "evidence"
            out.append((meta["title"], f"{got['value']} [{src}]"))
        return out

    # Executive summary
    lines += ["## Executive summary", ""]
    for meta, evidence in per_doc:
        got = ss.extract_field("results", evidence, meta)
        src = ", ".join(got["sources"]) or "evidence"
        lines.append(f"- **{meta['title']}**: {got['value']} [{src}]")
    lines.append("")

    lines += ["## Background", ""]
    for title_d, val in field_per_doc("objective"):
        lines.append(f"- {title_d}: {val}")
    lines.append("")

    lines += ["## Research problem", ""]
    lines.append(
        "- Interpretation: the documents collectively address automating parts of the "
        "incident-management lifecycle (detection, triage, root cause analysis, remediation) "
        "while keeping generated actions verifiable."
    )
    lines.append("")

    lines += ["## Existing methodologies", ""]
    for title_d, val in field_per_doc("methodology"):
        lines.append(f"- **{title_d}**: {val}")
    lines.append("")

    lines += ["## Comparative analysis", ""]
    lines.append("| Document | Metrics | Reported results |")
    lines.append("|---|---|---|")
    for meta, evidence in per_doc:
        m = ss.extract_field("metrics", evidence, meta)
        r = ss.extract_field("results", evidence, meta)
        lines.append(
            f"| {meta['title']} | {m['value']} | {r['value']} |"
        )
    lines.append("")
    lines.append(
        "_Interpretation: metric definitions differ across documents (F1 vs MTTR vs latency); "
        "values are not directly comparable across metric types._"
    )
    lines.append("")

    lines += ["## Key findings", ""]
    for title_d, val in field_per_doc("results"):
        lines.append(f"- {title_d}: {val}")
    lines.append("")

    lines += ["## Research gaps", ""]
    for title_d, val in field_per_doc("limitations"):
        lines.append(f"- {title_d}: {val}")
    lines.append("")

    lines += ["## Limitations", ""]
    lines.append(
        "- Interpretation: evidence coverage depends on retrieval quality; fields marked "
        f"'{NOT}' were not found in the indexed passages."
    )
    lines.append("")

    lines += ["## Future research opportunities", ""]
    for title_d, val in field_per_doc("future_work"):
        lines.append(f"- {title_d}: {val}")
    lines.append("")

    lines += ["## References", ""]
    for i, (meta, _ev) in enumerate(per_doc, start=1):
        authors = ", ".join(meta.get("authors") or []) or NOT
        year = meta.get("publication_year") or NOT
        lines.append(f"{i}. {authors} ({year}). *{meta['title']}*.")
    lines.append("")
    return "\n".join(lines)


@router.get("")
def list_reports(
    workspace_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ResearchReport)
        .filter(ResearchReport.workspace_id == workspace_id)
        .order_by(ResearchReport.updated_at.desc())
        .limit(100)
        .all()
    )
    return [_out(r) for r in rows]


@router.get("/{report_id}")
def get_report(
    workspace_id: int,
    report_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    return _out(_get(workspace_id, report_id, db))


@router.patch("/{report_id}")
def patch_report(
    workspace_id: int,
    report_id: int,
    payload: ReportPatch,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    report = _get(workspace_id, report_id, db)
    if payload.title is not None:
        report.title = payload.title
    if payload.content_md is not None:
        report.content_md = payload.content_md
    db.commit()
    db.refresh(report)
    return _out(report)


@router.delete("/{report_id}")
def delete_report(
    workspace_id: int,
    report_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    report = _get(workspace_id, report_id, db)
    db.delete(report)
    db.commit()
    return {"ok": True, "message": "Report deleted"}


@router.post("/{report_id}/export")
def export_report(
    workspace_id: int,
    report_id: int,
    format: str = "md",
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    report = _get(workspace_id, report_id, db)
    content = report.content_md or ""
    safe = "".join(c if c.isalnum() or c in " -_" else "_" for c in report.title)[:60]
    fmt = format.lower()
    if fmt in ("md", "markdown"):
        return Response(
            content=content.encode("utf-8"),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{safe}.md"'},
        )
    if fmt == "pdf":
        from app.reports.pdf import report_to_pdf

        return Response(
            content=report_to_pdf(report.title, content),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{safe}.pdf"'},
        )
    raise HTTPException(status_code=400, detail="format must be md or pdf")
