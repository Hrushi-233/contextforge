"""Optional OCR fallback for scanned PDFs.

Uses Tesseract via pytesseract when BOTH are available on the machine.
Otherwise `ocr_available()` returns False and the caller must surface a
meaningful processing warning instead of silently producing an empty document.
"""
from __future__ import annotations

import shutil
from pathlib import Path


def ocr_available() -> bool:
    if shutil.which("tesseract") is None:
        return False
    try:
        import pytesseract  # noqa: F401
        import PIL  # noqa: F401
    except ImportError:
        return False
    return True


def ocr_pdf_page(pdf_path: Path, page_index: int, dpi: int = 200) -> str | None:
    """Render page `page_index` to an image and OCR it. Returns None if unavailable."""
    if not ocr_available():
        return None
    try:
        import pymupdf
        import pytesseract
        from PIL import Image
    except ImportError:
        return None
    try:
        with pymupdf.open(str(pdf_path)) as doc:
            if page_index >= doc.page_count:
                return None
            pix = doc.load_page(page_index).get_pixmap(dpi=dpi)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        return pytesseract.image_to_string(img) or None
    except Exception:
        return None


OCR_UNAVAILABLE_MESSAGE = (
    "This PDF appears to contain little extractable text (likely a scanned document) "
    "and OCR fallback is unavailable: install Tesseract OCR and `pip install pytesseract pillow` "
    "to enable it. The document may have been indexed with partial or empty content."
)
