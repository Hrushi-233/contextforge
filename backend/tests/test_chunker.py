"""Chunker unit tests: size limits, overlap, structure preservation, hashing."""
from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ingestion.chunker import build_chunks  # noqa: E402
from app.ingestion.parser import Section  # noqa: E402


def _long_paragraph(n_sentences: int = 40) -> str:
    return " ".join(
        f"Sentence number {i} adds words to the paragraph so the chunker must split it."
        for i in range(n_sentences)
    )


def test_respects_token_budget():
    sections = [Section(heading="H", text=_long_paragraph(60), position=0)]
    chunks = build_chunks(sections, chunk_size_tokens=100, overlap_tokens=20)
    assert len(chunks) >= 2
    for c in chunks:
        # allow small tokenizer slack
        assert c.token_count <= 130, f"chunk too big: {c.token_count}"


def test_overlap_exists_between_chunks():
    sections = [Section(text=_long_paragraph(60), position=0)]
    chunks = build_chunks(sections, chunk_size_tokens=80, overlap_tokens=20)
    assert len(chunks) >= 2
    # consecutive chunks should share some words (overlap)
    a = set(chunks[0].text.split())
    b = set(chunks[1].text.split())
    assert len(a & b) >= 3, "expected overlap between consecutive chunks"


def test_section_heading_and_position_preserved():
    sections = [
        Section(heading="Intro", text=_long_paragraph(5), position=0),
        Section(heading="Method", text=_long_paragraph(5), position=1),
    ]
    chunks = build_chunks(sections, chunk_size_tokens=500, overlap_tokens=50)
    headings = {c.section_heading for c in chunks}
    assert "Intro" in headings and "Method" in headings
    positions = [c.position for c in chunks]
    assert positions == sorted(positions)


def test_chunk_uid_and_hash_stable():
    sections = [Section(text="Stable text for hashing. " * 30, position=0)]
    c1 = build_chunks(sections, chunk_size_tokens=200, overlap_tokens=20)
    c2 = build_chunks(sections, chunk_size_tokens=200, overlap_tokens=20)
    assert c1[0].content_hash == c2[0].content_hash
    assert c1[0].text == c2[0].text
    # drafts are deterministic; chunk_uid is assigned at DB insert (d{doc}c{i})


def test_empty_sections_no_crash():
    chunks = build_chunks([], chunk_size_tokens=100, overlap_tokens=10)
    assert chunks == []
