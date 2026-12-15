"""Document management endpoints (workspace-scoped)."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_workspace_membership
from app.core.database import get_db
from app.models.auth import User, WorkspaceMember
from app.models.documents import Document, DocumentChunk, DocumentSection, DocumentStatus
from app.schemas.common import OkResponse, Page
from app.services import document_service
from app.services.audit import record_audit
from app.services.ratelimit import rate_limit

router = APIRouter(prefix="/api/workspaces/{workspace_id}/documents", tags=["documents"])


def _doc_summary(doc: Document) -> dict:
    return {
        "id": doc.id,
        "workspace_id": doc.workspace_id,
        "filename": doc.filename,
        "title": doc.title,
        "authors": doc.authors,
        "publication_year": doc.publication_year,
        "doc_type": doc.doc_type,
        "page_count": doc.page_count,
        "file_size": doc.file_size,
        "status": doc.status.value if hasattr(doc.status, "value") else str(doc.status),
        "processing_warning": doc.processing_warning,
        "error_message": doc.error_message,
        "chunk_count": doc.chunk_count,
        "embedding_model": doc.embedding_model,
        "created_at": doc.created_at.isoformat() if doc.created_at else None,
        "updated_at": doc.updated_at.isoformat() if doc.updated_at else None,
    }


@router.get("")
def list_documents(
    workspace_id: int,
    q: str | None = None,
    status_filter: str | None = None,
    doc_type: str | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    page_no: int = 1,
    page_size: int = 50,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    query = db.query(Document).filter(Document.workspace_id == workspace_id)
    if q:
        like = f"%{q.lower()}%"
        query = query.filter(
            or_(
                func.lower(Document.title).like(like),
                func.lower(Document.filename).like(like),
            )
        )
    if status_filter:
        query = query.filter(Document.status == DocumentStatus(status_filter))
    if doc_type:
        query = query.filter(Document.doc_type == doc_type)
    if year_from is not None:
        query = query.filter(Document.publication_year >= year_from)
    if year_to is not None:
        query = query.filter(Document.publication_year <= year_to)
    total = query.count()
    page_no = max(1, page_no)
    docs = (
        query.order_by(Document.created_at.desc())
        .offset((page_no - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return Page(
        items=[_doc_summary(d) for d in docs],
        total=total,
        page=page_no,
        page_size=page_size,
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def upload_documents(
    workspace_id: int,
    request: Request,
    files: list[UploadFile] = File(...),
    member: WorkspaceMember = Depends(get_workspace_membership),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Multi-file upload. Each file is validated, stored, parsed, chunked and indexed."""
    rate_limit(request, bucket="upload", limit=30)
    results = []
    any_success = False
    for upload in files:
        try:
            doc = await document_service.save_upload(upload, workspace_id, user.id, db)
            doc = document_service.process_document(doc.id, db, rebuild_index=False)
            any_success = True
            results.append({"ok": True, "document": _doc_summary(doc)})
        except HTTPException as exc:
            detail = exc.detail
            results.append(
                {
                    "ok": False,
                    "filename": upload.filename,
                    "error": detail if isinstance(detail, str) else detail,
                }
            )
    if any_success:
        # single index rebuild for the whole batch
        document_service.finalize_workspace_index(workspace_id, db)
        for r in results:
            if r.get("ok"):
                fresh = db.get(Document, r["document"]["id"])
                if fresh is not None:
                    r["document"] = _doc_summary(fresh)
    record_audit(
        db,
        action="document.upload",
        user_id=user.id,
        workspace_id=workspace_id,
        resource_type="document",
        resource_id=",".join(
            str(r["document"]["id"]) for r in results if r.get("ok")
        ),
    )
    db.commit()
    return {"results": results}


@router.get("/{document_id}")
def get_document(
    workspace_id: int,
    document_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    doc = _get_scoped_doc(workspace_id, document_id, db)
    return _doc_summary(doc)


@router.patch("/{document_id}")
def update_document_metadata(
    workspace_id: int,
    document_id: int,
    payload: dict,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    """Users may correct extracted metadata (title/authors/year/doc_type)."""
    doc = _get_scoped_doc(workspace_id, document_id, db)
    allowed = {"title", "authors", "publication_year", "doc_type"}
    unknown = set(payload) - allowed
    if unknown:
        raise HTTPException(
            status_code=400, detail=f"Editable fields: {sorted(allowed)}; got {sorted(unknown)}"
        )
    for key, value in payload.items():
        if key == "publication_year" and value is not None:
            if not isinstance(value, int) or not (1000 <= value <= 2100):
                raise HTTPException(status_code=400, detail="publication_year must be a year")
        if key == "authors" and value is not None:
            if not isinstance(value, list) or not all(isinstance(a, str) for a in value):
                raise HTTPException(status_code=400, detail="authors must be a list of strings")
        setattr(doc, key, value)
    db.commit()
    db.refresh(doc)
    return _doc_summary(doc)


@router.post("/{document_id}/reprocess")
def reprocess_document(
    workspace_id: int,
    document_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    doc = _get_scoped_doc(workspace_id, document_id, db)
    if not Path(doc.stored_path).exists():
        raise HTTPException(status_code=410, detail="Stored file no longer exists")
    doc = document_service.process_document(doc.id, db)
    return _doc_summary(doc)


@router.delete("/{document_id}", response_model=OkResponse)
def delete_document(
    workspace_id: int,
    document_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_scoped_doc(workspace_id, document_id, db)
    document_service.delete_document(document_id, db)
    record_audit(
        db,
        action="document.delete",
        user_id=user.id,
        workspace_id=workspace_id,
        resource_type="document",
        resource_id=str(document_id),
    )
    db.commit()
    return OkResponse(message="Document deleted and indexes updated")


@router.get("/{document_id}/sections")
def get_sections(
    workspace_id: int,
    document_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    _get_scoped_doc(workspace_id, document_id, db)
    sections = (
        db.query(DocumentSection)
        .filter(DocumentSection.document_id == document_id)
        .order_by(DocumentSection.position)
        .all()
    )
    return {
        "items": [
            {
                "id": s.id,
                "section_index": s.section_index,
                "heading": s.heading,
                "page_number": s.page_number,
                "paragraph_ref": s.paragraph_ref,
                "position": s.position,
                "text": s.text,
            }
            for s in sections
        ],
        "total": len(sections),
    }


@router.get("/{document_id}/page-text")
def get_page_text(
    workspace_id: int,
    document_id: int,
    page: int | None = None,
    paragraph_ref: str | None = None,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    """Text for a specific page (PDF) or paragraph reference (DOCX/TXT/MD)."""
    _get_scoped_doc(workspace_id, document_id, db)
    query = db.query(DocumentSection).filter(DocumentSection.document_id == document_id)
    if page is not None:
        query = query.filter(DocumentSection.page_number == page)
    elif paragraph_ref:
        query = query.filter(DocumentSection.paragraph_ref == paragraph_ref)
    else:
        raise HTTPException(status_code=400, detail="Provide page or paragraph_ref")
    rows = query.order_by(DocumentSection.position).all()
    if not rows:
        raise HTTPException(status_code=404, detail="No text found for that reference")
    return {
        "document_id": document_id,
        "page": page,
        "paragraph_ref": paragraph_ref,
        "text": "\n\n".join(r.text for r in rows),
        "sections": [
            {
                "heading": r.heading,
                "page_number": r.page_number,
                "paragraph_ref": r.paragraph_ref,
            }
            for r in rows
        ],
    }


@router.get("/{document_id}/file")
def download_original(
    workspace_id: int,
    document_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    doc = _get_scoped_doc(workspace_id, document_id, db)
    path = Path(doc.stored_path)
    if not path.exists():
        raise HTTPException(status_code=410, detail="Stored file no longer exists")
    return FileResponse(path, filename=doc.filename)


def _get_scoped_doc(workspace_id: int, document_id: int, db: Session) -> Document:
    doc = db.get(Document, document_id)
    if doc is None or doc.workspace_id != workspace_id:
        # Never leak existence across workspaces.
        raise HTTPException(status_code=404, detail="Document not found")
    return doc
