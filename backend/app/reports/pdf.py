"""PDF rendering for surveys, comparisons and reports (PyMuPDF only).

No headless-browser dependency: tables are drawn with text boxes and rules.
Layout is intentionally simple and readable — not a typesetting engine.
"""
from __future__ import annotations

import re
import textwrap
from typing import Sequence

import pymupdf

PAGE_W, PAGE_H = pymupdf.paper_size("a4")
MARGIN = 40
LINE_H = 11
FONT_BODY = "helv"
FONT_BOLD = "hebo"


def _ascii(text: str) -> str:
    return (
        str(text)
        .replace("\u2014", "-")
        .replace("\u2013", "-")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .encode("latin-1", errors="replace")
        .decode("latin-1")
    )


def _wrap(text: str, width_chars: int) -> list[str]:
    out: list[str] = []
    for para in _ascii(text).split("\n"):
        para = para.strip()
        if not para:
            out.append("")
            continue
        out.extend(textwrap.wrap(para, width=width_chars) or [""])
    return out


class _PdfBuilder:
    def __init__(self, title: str, subtitle: str = ""):
        self.doc = pymupdf.open()
        self.page = None
        self.y = 0.0
        self._new_page()
        self._title(title, subtitle)

    def _new_page(self):
        self.page = self.doc.new_page(width=PAGE_W, height=PAGE_H)
        self.y = MARGIN

    def _ensure(self, height: float):
        if self.y + height > PAGE_H - MARGIN:
            self._new_page()

    def _title(self, title: str, subtitle: str):
        self.page.insert_text((MARGIN, self.y + 14), _ascii(title)[:110],
                              fontsize=16, fontname=FONT_BOLD)
        self.y += 26
        if subtitle:
            for line in _wrap(subtitle, 110)[:3]:
                self.page.insert_text((MARGIN, self.y + 9), line, fontsize=9, fontname=FONT_BODY)
                self.y += 12
        self.y += 6
        self.page.draw_line((MARGIN, self.y), (PAGE_W - MARGIN, self.y), width=0.8)
        self.y += 10

    def paragraph(self, text: str, size: int = 10, bold: bool = False):
        width_chars = int((PAGE_W - 2 * MARGIN) / (size * 0.5))
        lines = _wrap(text, width_chars)
        font = FONT_BOLD if bold else FONT_BODY
        for line in lines:
            self._ensure(LINE_H)
            self.page.insert_text((MARGIN, self.y + size), line, fontsize=size, fontname=font)
            self.y += LINE_H
        self.y += 4

    def heading(self, text: str, size: int = 13):
        self._ensure(LINE_H * 2)
        self.y += 6
        self.page.insert_text((MARGIN, self.y + size), _ascii(text)[:110],
                              fontsize=size, fontname=FONT_BOLD)
        self.y += LINE_H + 4

    def table(self, headers: Sequence[str], rows: Sequence[Sequence[str]],
              col_weights: Sequence[float] | None = None):
        n = len(headers)
        usable = PAGE_W - 2 * MARGIN
        if col_weights is None:
            col_weights = [1.0] * n
        total_w = sum(col_weights)
        widths = [usable * w / total_w for w in col_weights]
        # character budget per column (approx 0.5 * fontsize per char at size 8)
        char_budgets = [max(6, int(w / 4.2)) for w in widths]

        def draw_header():
            h = 16
            self._ensure(h + 20)
            x = MARGIN
            self.page.draw_rect(pymupdf.Rect(MARGIN, self.y, PAGE_W - MARGIN, self.y + h),
                                color=None, fill=(0.15, 0.16, 0.30))
            for i, head in enumerate(headers):
                text = _wrap(head, char_budgets[i] - 1)[0][: char_budgets[i] - 1]
                self.page.insert_text((x + 3, self.y + 11), text, fontsize=8,
                                      fontname=FONT_BOLD, color=(1, 1, 1))
                x += widths[i]
            self.y += h

        draw_header()
        for r_i, row in enumerate(rows):
            cells = [_wrap(str(c), char_budgets[i]) for i, c in enumerate(row)]
            max_lines = max((len(c) for c in cells), default=1)
            row_h = max_lines * 10 + 6
            if self.y + row_h > PAGE_H - MARGIN:
                self._new_page()
                draw_header()
            fill = (0.96, 0.96, 0.98) if r_i % 2 == 0 else (1, 1, 1)
            self.page.draw_rect(
                pymupdf.Rect(MARGIN, self.y, PAGE_W - MARGIN, self.y + row_h),
                color=(0.8, 0.8, 0.85), fill=fill, width=0.4,
            )
            x = MARGIN
            for i, lines in enumerate(cells):
                yy = self.y + 9
                for line in lines:
                    self.page.insert_text((x + 3, yy), line, fontsize=7.5,
                                          fontname=FONT_BODY)
                    yy += 10
                x += widths[i]
                if i < n - 1:
                    self.page.draw_line((x, self.y), (x, self.y + row_h),
                                        color=(0.8, 0.8, 0.85), width=0.4)
            self.y += row_h
        self.y += 8

    def footer_note(self, text: str):
        self._ensure(LINE_H * 2)
        for line in _wrap(text, 120)[:2]:
            self.page.insert_text((MARGIN, self.y + 8), line, fontsize=7.5,
                                  fontname=FONT_BODY, color=(0.4, 0.4, 0.4))
            self.y += 10

    def bytes(self) -> bytes:
        return self.doc.tobytes()


def survey_to_pdf(
    title: str,
    rows: list[dict],
    headers: list[str],
    fields: list[str],
) -> bytes:
    builder = _PdfBuilder(
        title,
        "Generated by ContextForge — Retrieve. Reason. Verify. "
        "Missing fields are marked 'Not Reported'.",
    )
    table_rows = []
    for row in rows:
        table_rows.append(
            [str(row.get("serial", ""))]
            + [str(row.get(f, "Not Reported")) for f in fields]
            + ["; ".join(row.get("sources") or []) or "Not Reported"]
        )
    builder.table(["#"] + headers + ["Sources"], table_rows,
                  col_weights=[0.4] + [1.0] * len(headers) + [0.8])
    builder.footer_note(
        "All values were extracted from indexed document evidence; ContextForge does not "
        "invent authors, years or metric values."
    )
    return builder.bytes()


def comparison_to_pdf(title: str, headers: list[str], rows: list[list[str]]) -> bytes:
    builder = _PdfBuilder(title, "Multi-document comparison generated by ContextForge.")
    builder.table(headers, rows)
    builder.footer_note("Cells marked 'Not Reported' were not found in the source documents.")
    return builder.bytes()


def report_to_pdf(title: str, markdown_text: str) -> bytes:
    """Render simple Markdown (headings, bullets, paragraphs) to PDF."""
    builder = _PdfBuilder(title, "Generated by ContextForge — Retrieve. Reason. Verify.")
    for raw in markdown_text.splitlines():
        line = raw.rstrip()
        if not line:
            builder.y += 4
            continue
        if line.startswith("# "):
            builder.paragraph(line[2:], size=15, bold=True)
        elif line.startswith("## "):
            builder.heading(line[3:], size=13)
        elif line.startswith("### "):
            builder.heading(line[4:], size=11)
        elif line.lstrip().startswith(("- ", "* ")):
            builder.paragraph("  - " + line.lstrip()[2:], size=10)
        elif re.match(r"^\d+\.\s", line.strip()):
            builder.paragraph("  " + line.strip(), size=10)
        else:
            # strip markdown emphasis for clean PDF text
            clean = re.sub(r"\*{1,2}([^*]+)\*{1,2}", r"\1", line)
            clean = re.sub(r"`([^`]+)`", r"\1", clean)
            builder.paragraph(clean, size=10)
    builder.footer_note("Statements are grounded in cited document evidence unless labelled "
                        "'Interpretation' or 'Suggested research direction'.")
    return builder.bytes()
