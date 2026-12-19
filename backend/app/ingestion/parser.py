"""Structure-aware document parsing.

PDF  → per-page sections with heuristic heading detection (page numbers kept)
DOCX → heading/paragraph groups with paragraph references (NO page numbers)
TXT  → paragraph sections
MD   → markdown heading sections

Metadata is only populated when the file actually contains it — never invented.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

MIN_TEXT_PER_PAGE = 40  # below this we consider extraction insufficient (scan?)


@dataclass
class Section:
    heading: str | None = None
    page_number: int | None = None
    paragraph_ref: str | None = None
    text: str = ""
    position: int = 0


@dataclass
class ParsedDocument:
    title: str | None = None
    authors: list[str] | None = None
    publication_year: int | None = None
    doc_type: str = "document"
    page_count: int | None = None
    sections: list[Section] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n\n".join(s.text for s in self.sections)


# --------------------------------------------------------------------------- helpers

_WS_RE = re.compile(r"[ \t]+")
_YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")
_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_NUM_HEADING_RE = re.compile(r"^(\d+(\.\d+)*)[\s.)]+\S")


def clean_text(text: str) -> str:
    text = text.replace("\x00", " ").replace("\u00a0", " ")
    text = _WS_RE.sub(" ", text)
    # collapse 3+ blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_paragraphs(text: str) -> list[str]:
    parts = [clean_text(p) for p in re.split(r"\n\s*\n", text)]
    return [p for p in parts if len(p) >= 20]


def estimate_tokens(text: str) -> int:
    """Cheap token approximation (~4 chars/token for English technical text)."""
    return max(1, (len(text) + 3) // 4)


def _split_authors(raw: str) -> list[str] | None:
    raw = raw.strip()
    if not raw:
        return None
    parts = re.split(r"\s+and\s+|,\s*|;\s*|\s*\|\s*", raw)
    authors = [p.strip(" .") for p in parts if p.strip(" .")]
    return authors or None


# --------------------------------------------------------------------------- PDF

def _pdf_headings(page, font_sizes: list[float]) -> list[tuple[str, int]]:
    """Return (text, block_index) for lines that look like headings."""
    try:
        d = page.get_text("dict")
    except Exception:
        return []
    if not d.get("blocks"):
        return []
    sizes = [sp["size"] for b in d["blocks"] if b.get("type") == 0 for sp in b.get("spans", []) if sp.get("text", "").strip()]
    if not sizes:
        return []
    sizes.sort()
    body_size = sizes[len(sizes) // 2]
    out = []
    for i, block in enumerate(d["blocks"]):
        if block.get("type") != 0:
            continue
        spans = [sp for sp in block.get("spans", []) if sp.get("text", "").strip()]
        if not spans:
            continue
        text = "".join(sp["text"] for sp in spans).strip()
        max_size = max(sp["size"] for sp in spans)
        is_short = len(text) <= 120 and "\n" not in text
        is_big = max_size >= body_size + 1.5
        is_numbered = bool(_NUM_HEADING_RE.match(text)) and len(text) <= 120
        if text and is_short and (is_big or is_numbered):
            out.append((text, i))
    return out


def parse_pdf(path: Path, filename: str | None = None) -> ParsedDocument:
    import pymupdf

    parsed = ParsedDocument(doc_type="paper")
    try:
        doc = pymupdf.open(str(path))
    except Exception as exc:  # corrupted file
        parsed.warnings.append(f"PDF could not be opened: {exc}")
        return parsed

    meta = doc.metadata or {}
    title = (meta.get("title") or "").strip() or None
    authors = _split_authors(meta.get("author") or "")
    year = None
    for key in ("creationDate", "modDate"):
        m = _YEAR_RE.search(meta.get(key) or "")
        if m:
            year = int(m.group(0))
            break
    parsed.title = title
    parsed.authors = authors
    parsed.publication_year = year
    parsed.page_count = doc.page_count

    empty_pages = 0
    pos = 0
    total_pages = doc.page_count
    for pno in range(total_pages):
        page = doc.load_page(pno)
        text = clean_text(page.get_text("text") or "")
        if len(text) < MIN_TEXT_PER_PAGE:
            empty_pages += 1
        if not text:
            continue
        heading = None
        for htext, _ in _pdf_headings(page, []):
            if htext.lower() != (title or "").lower():
                heading = htext
                break
        paras = split_paragraphs(text)
        if paras:
            for pidx, para in enumerate(paras):
                parsed.sections.append(
                    Section(
                        heading=heading,
                        page_number=pno + 1,
                        paragraph_ref=f"p{pno + 1}.{pidx}",
                        text=para,
                        position=pos,
                    )
                )
                pos += 1
        else:
            parsed.sections.append(
                Section(heading=heading, page_number=pno + 1, paragraph_ref=f"p{pno + 1}", text=text, position=pos)
            )
            pos += 1
    doc.close()

    if empty_pages and empty_pages == total_pages:
        parsed.warnings.append(
            "No extractable text found — this looks like a scanned PDF. "
            "OCR fallback is unavailable in this environment; document content may be empty."
        )
    elif empty_pages > total_pages * 0.5:
        parsed.warnings.append(
            f"{empty_pages}/{total_pages} pages had little or no extractable text "
            "(possible scanned pages); OCR fallback unavailable."
        )

    if not parsed.title:
        stem = Path(filename or path.name).stem
        parsed.title = stem.replace("_", " ").replace("-", " ").strip() or None
    if parsed.doc_type == "paper" and not _looks_like_paper(parsed.full_text):
        parsed.doc_type = "document"
    return parsed


def _looks_like_paper(text: str) -> bool:
    low = text[:6000].lower()
    return any(k in low for k in ("abstract", "keywords", "references", "introduction", "et al"))


# --------------------------------------------------------------------------- DOCX

def parse_docx(path: Path, filename: str | None = None) -> ParsedDocument:
    from docx import Document as DocxDocument

    parsed = ParsedDocument(doc_type="document")
    try:
        doc = DocxDocument(str(path))
    except Exception as exc:
        parsed.warnings.append(f"DOCX could not be opened: {exc}")
        return parsed

    cp = doc.core_properties
    parsed.title = (cp.title or "").strip() or None
    parsed.authors = _split_authors(cp.author or "")
    if cp.created:
        parsed.publication_year = cp.created.year
    parsed.page_count = None  # DOCX has no reliable page count — never invent one

    heading_stack: list[tuple[int, str]] = []
    pos = 0
    para_index = 0
    for para in doc.paragraphs:
        para_index += 1
        text = clean_text(para.text or "")
        style = (para.style.name or "") if para.style is not None else ""
        if not text:
            continue
        if style.lower().startswith("heading") or style.lower() == "title":
            level = 1
            m = re.search(r"(\d+)", style)
            if m:
                level = int(m.group(1))
            heading_stack = [(l, h) for l, h in heading_stack if l < level]
            heading_stack.append((level, text))
            continue
        heading = heading_stack[-1][1] if heading_stack else None
        for pidx, chunk_para in enumerate(split_paragraphs(text) or [text]):
            parsed.sections.append(
                Section(
                    heading=heading,
                    page_number=None,  # DOCX: paragraph refs instead of pages
                    paragraph_ref=f"para{para_index}" + (f".{pidx}" if pidx else ""),
                    text=chunk_para,
                    position=pos,
                )
            )
            pos += 1

    if not parsed.title:
        stem = Path(filename or path.name).stem
        parsed.title = stem.replace("_", " ").strip() or None
    if not parsed.sections:
        parsed.warnings.append("No paragraphs with extractable text were found in this DOCX file.")
    return parsed


# --------------------------------------------------------------------------- TXT / MD

def parse_text(path: Path, markdown: bool = False, filename: str | None = None) -> ParsedDocument:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1", errors="replace")
    parsed = ParsedDocument(doc_type="document" if not markdown else "document")
    text = clean_text(text)
    if not text:
        parsed.warnings.append("File is empty or has no readable text.")
        return parsed

    title = None
    if markdown:
        for line in text.splitlines():
            m = _MD_HEADING_RE.match(line.strip())
            if m and len(m.group(1)) == 1:
                title = m.group(2).strip()
                break

    if markdown:
        pos = 0
        current_heading = None
        buf: list[str] = []

        def flush(ref: str):
            nonlocal pos
            body = "\n\n".join(x for x in buf if x).strip()
            if body:
                for pidx, para in enumerate(split_paragraphs(body) or [body]):
                    parsed.sections.append(
                        Section(
                            heading=current_heading,
                            paragraph_ref=f"{ref}.{pidx}",
                            text=para,
                            position=pos,
                        )
                    )
                    pos += 1
            buf.clear()

        ref_i = 0
        for line in text.splitlines():
            m = _MD_HEADING_RE.match(line.strip())
            if m:
                ref_i += 1
                flush(f"sec{ref_i}")
                if len(m.group(1)) <= 2:
                    current_heading = m.group(2).strip()
                buf.append(line)
            else:
                buf.append(line)
        ref_i += 1
        flush(f"sec{ref_i}")
    else:
        pos = 0
        for pidx, para in enumerate(split_paragraphs(text) or [text]):
            parsed.sections.append(
                Section(paragraph_ref=f"para{pidx}", text=para, position=pos)
            )
            pos += 1

    stem = Path(filename or path.name).stem
    parsed.title = title or stem.replace("_", " ").replace("-", " ").strip()
    return parsed


# --------------------------------------------------------------------------- entry point

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".markdown"}


def parse_file(path: Path, filename: str | None = None) -> ParsedDocument:
    name = filename or path.name
    ext = Path(name).suffix.lower()
    if ext == ".pdf":
        return parse_pdf(path, filename=name)
    if ext == ".docx":
        return parse_docx(path, filename=name)
    if ext in (".md", ".markdown"):
        return parse_text(path, markdown=True, filename=name)
    if ext == ".txt":
        return parse_text(path, markdown=False, filename=name)
    parsed = ParsedDocument()
    parsed.warnings.append(f"Unsupported file type '{ext}'. Supported: PDF, DOCX, TXT, Markdown.")
    return parsed
