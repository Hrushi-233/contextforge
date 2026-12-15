"""Document lifecycle: validation, storage, parsing, chunking, indexing."""
from __future__ import annotations

import hashlib
import logging
import re
import time
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.ingestion.chunker import build_chunks
from app.ingestion.ocr import OCR_UNAVAILABLE_MESSAGE
from app.ingestion.parser import SUPPORTED_EXTENSIONS, ParsedDocument, parse_file
from app.models.documents import (
    Document,
    DocumentChunk,
    DocumentSection,
    DocumentStatus,
)
from app.retrieval.index_manager import get_index_manager

logger = logging.getLogger(__name__)

CONTENT_HASH_CHUNK = 1024 * 1024  # 1 MiB blocks


def _sha256_stream(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            block = f.read(CONTENT_HASH_CHUNK)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def _safe_stem(filename: str) -> str:
    stem = Path(filename).stem
    stem = re.sub(r"[^\w\-. ]+", "_", stem).strip(" ._")
    return stem[:100] or "document"


def validate_upload(upload: UploadFile) -> str:
    """Validate extension + declared mime. Returns lowercased extension."""
    name = upload.filename or ""
    ext = Path(name).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file type '{ext or 'unknown'}'. "
            f"Allowed: {', '.join(sorted(SUPPORTED_EXTENSIONS))}",
        )
    max_bytes = settings.contextforge_max_upload_mb * 1024 * 1024
    # Size is enforced while streaming; also guard declared header.
    if upload.size is not None and upload.size > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds {settings.contextforge_max_upload_mb} MB limit",
        )
    return ext


async def save_upload(upload: UploadFile, workspace_id: int, user_id: int, db: Session) -> Document:
    """Stream to disk with size enforcement + duplicate detection (content hash)."""
    ext = validate_upload(upload)
    ws_dir = settings.uploads_dir / str(workspace_id)
    ws_dir.mkdir(parents=True, exist_ok=True)

    temp_path = ws_dir / f".tmp_{uuid.uuid4().hex}"
    h = hashlib.sha256()
    size = 0
    max_bytes = settings.contextforge_max_upload_mb * 1024 * 1024
    try:
        with temp_path.open("wb") as out:
            while True:
                block = await upload.read(1024 * 1024)
                if not block:
                    break
                size += len(block)
                if size > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"File exceeds {settings.contextforge_max_upload_mb} MB limit",
                    )
                h.update(block)
                out.write(block)
        if size == 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty file")

        content_hash = h.hexdigest()
        existing = (
            db.query(Document)
            .filter(
                Document.workspace_id == workspace_id,
                Document.content_hash == content_hash,
            )
            .first()
        )
        if existing is not None:
            temp_path.unlink(missing_ok=True)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "message": "Duplicate document",
                    "existing_document_id": existing.id,
                    "filename": existing.filename,
                },
            )

        safe_name = _safe_stem(upload.filename or "document") + ext
        final_path = ws_dir / f"{uuid.uuid4().hex}_{safe_name}"
        temp_path.replace(final_path)

        doc = Document(
            workspace_id=workspace_id,
            uploaded_by=user_id,
            filename=upload.filename or safe_name,
            stored_path=str(final_path),
            file_size=size,
            content_hash=content_hash,
            mime_type=upload.content_type or "",
            title=None,
            status=DocumentStatus.pending,
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
        return doc
    finally:
        temp_path.unlink(missing_ok=True)


def process_document(doc_id: int, db: Session, rebuild_index: bool = True) -> Document:
    """Synchronous ingestion: parse → sections → chunks → index rebuild."""
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    doc.status = DocumentStatus.processing
    doc.error_message = None
    doc.processing_warning = None
    db.commit()

    t0 = time.perf_counter()
    try:
        parsed: ParsedDocument = parse_file(Path(doc.stored_path), doc.filename)

        # --- metadata (only what the file really contains) ---
        doc.title = parsed.title or doc.title
        doc.authors = parsed.authors
        doc.publication_year = parsed.publication_year
        doc.doc_type = parsed.doc_type
        doc.page_count = parsed.page_count

        warnings = list(parsed.warnings)
        if not parsed.sections:
            # OCR fallback attempt for PDFs with no text
            if Path(doc.stored_path).suffix.lower() == ".pdf":
                from app.ingestion.ocr import ocr_available, ocr_pdf_page

                if ocr_available():
                    text = _try_ocr(doc, db, parsed)
                    if text:
                        warnings.append("Content recovered via OCR fallback.")
                else:
                    warnings.append(OCR_UNAVAILABLE_MESSAGE)
            if not parsed.sections:
                warnings.append(
                    "No extractable text found — document indexed with empty content."
                )
        doc.processing_warning = "\n".join(warnings) if warnings else None

        # --- sections ---
        db.query(DocumentSection).filter(DocumentSection.document_id == doc.id).delete()
        for section in parsed.sections:
            db.add(
                DocumentSection(
                    document_id=doc.id,
                    workspace_id=doc.workspace_id,
                    section_index=section.position,
                    heading=section.heading,
                    page_number=section.page_number,
                    paragraph_ref=section.paragraph_ref,
                    text=section.text,
                    position=section.position,
                )
            )
        db.flush()

        # --- chunks ---
        db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()
        drafts = build_chunks(
            parsed.sections,
            chunk_size_tokens=settings.contextforge_chunk_size_tokens,
            overlap_tokens=settings.contextforge_chunk_overlap_tokens,
        )
        for i, draft in enumerate(drafts):
            db.add(
                DocumentChunk(
                    document_id=doc.id,
                    workspace_id=doc.workspace_id,
                    chunk_index=i,
                    chunk_uid=f"d{doc.id}c{i}",
                    text=draft.text,
                    content_hash=draft.content_hash,
                    page_number=draft.page_number,
                    section_heading=draft.section_heading,
                    paragraph_ref=draft.paragraph_ref,
                    token_count=draft.token_count,
                    position=draft.position,
                    embedding_model=None,  # set after embedding
                )
            )
        doc.chunk_count = len(drafts)
        doc.status = DocumentStatus.processed
        doc.error_message = None
        db.commit()

        # --- index rebuild (embeddings + FAISS + BM25) ---
        if rebuild_index:
            manager = get_index_manager()
            manager.rebuild(doc.workspace_id, db)
            from app.retrieval.embedder import embedding_model_id

            db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).update(
                {"embedding_model": embedding_model_id()}
            )
            doc.embedding_model = embedding_model_id()
        doc.chunk_config = {
            "chunk_size_tokens": settings.contextforge_chunk_size_tokens,
            "chunk_overlap_tokens": settings.contextforge_chunk_overlap_tokens,
        }
        db.commit()
        db.refresh(doc)
        logger.info(
            "Processed document %s (%s chunks) in %.2fs",
            doc.id,
            doc.chunk_count,
            time.perf_counter() - t0,
        )
        return doc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Processing failed for document %s", doc_id)
        doc.status = DocumentStatus.failed
        doc.error_message = str(exc)[:2000]
        db.commit()
        db.refresh(doc)
        return doc


def finalize_workspace_index(workspace_id: int, db: Session) -> None:
    """Rebuild all indexes for a workspace once and stamp the embedding model.

    Used by batch uploads so N documents cost one rebuild instead of N.
    """
    from app.retrieval.embedder import embedding_model_id

    manager = get_index_manager()
    manager.rebuild(workspace_id, db)
    model_id = embedding_model_id()
    db.query(DocumentChunk).filter(DocumentChunk.workspace_id == workspace_id).update(
        {"embedding_model": model_id}
    )
    db.query(Document).filter(
        Document.workspace_id == workspace_id, Document.status == DocumentStatus.processed
    ).update({"embedding_model": model_id})
    db.commit()


def _try_ocr(doc: Document, db: Session, parsed: ParsedDocument) -> str:
    from app.ingestion.ocr import ocr_pdf_page
    from app.ingestion.parser import Section, clean_text, split_paragraphs

    path = Path(doc.stored_path)
    recovered = []
    page_count = doc.page_count or 0
    for pno in range(page_count):
        text = clean_text(ocr_pdf_page(path, pno) or "")
        if len(text) >= 40:
            recovered.append((pno + 1, text))
    if not recovered:
        return ""
    for pno, text in recovered:
        for pidx, para in enumerate(split_paragraphs(text) or [text]):
            parsed.sections.append(
                Section(
                    heading=None,
                    page_number=pno,
                    paragraph_ref=f"ocr-p{pno}.{pidx}",
                    text=para,
                    position=len(parsed.sections),
                )
            )
    return "\n".join(t for _, t in recovered)


def delete_document(doc_id: int, db: Session) -> None:
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    workspace_id = doc.workspace_id
    path = Path(doc.stored_path)
    db.delete(doc)  # cascades sections + chunks
    db.commit()
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("Could not delete file %s", path)
    manager = get_index_manager()
    manager.mark_dirty(workspace_id)
    # Rebuild immediately so deleted docs vanish from retrieval right away.
    manager.rebuild(workspace_id, db)
