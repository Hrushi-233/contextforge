"""Structure-aware chunking.

Defaults (configurable): ~500 token target, ~80 token overlap.
Chunking prefers natural section/paragraph boundaries and only hard-splits
oversized paragraphs on sentence boundaries.

IMPORTANT: these defaults are initial values, not claimed-optimal —
they must be validated by the evaluation harness (see docs/EVALUATION_GUIDE.md).
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from app.ingestion.parser import Section, estimate_tokens

DEFAULT_CHUNK_SIZE_TOKENS = 500
DEFAULT_OVERLAP_TOKENS = 80

_SENT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\[])")


@dataclass
class ChunkDraft:
    text: str
    page_number: int | None
    section_heading: str | None
    paragraph_ref: str | None
    position: int
    token_count: int
    content_hash: str


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]


def _split_sentences(text: str) -> list[str]:
    parts = _SENT_RE.split(text)
    return [p.strip() for p in parts if p.strip()] or [text]


def _pack_paragraphs(
    paragraphs: list[str],
    target: int,
    overlap: int,
) -> list[str]:
    """Greedy pack paragraphs into chunks of ~target tokens with ~overlap tokens.

    Oversized paragraphs are split on sentence boundaries first.
    """
    # 1) normalize paragraph sizes
    normalized: list[str] = []
    for p in paragraphs:
        if estimate_tokens(p) <= target * 1.5:
            normalized.append(p)
            continue
        buf: list[str] = []
        buf_tokens = 0
        for sent in _split_sentences(p):
            st = estimate_tokens(sent)
            if buf_tokens + st > target and buf:
                normalized.append(" ".join(buf))
                buf, buf_tokens = [sent], st
            else:
                buf.append(sent)
                buf_tokens += st
        if buf:
            normalized.append(" ".join(buf))

    # 2) greedy packing with overlap carried from the tail of the previous chunk
    chunks: list[str] = []
    current: list[str] = []
    current_tokens = 0

    def tail_overlap_tokens(items: list[str]) -> int:
        total = 0
        for item in reversed(items):
            total += estimate_tokens(item)
            if total >= overlap:
                break
        return total

    for para in normalized:
        pt = estimate_tokens(para)
        if current and current_tokens + pt > target:
            chunks.append("\n\n".join(current))
            # carry overlap paragraphs
            carried: list[str] = []
            carried_tokens = 0
            for item in reversed(current):
                it = estimate_tokens(item)
                if carried_tokens + it > overlap:
                    break
                carried.insert(0, item)
                carried_tokens += it
            current = carried
            current_tokens = carried_tokens
        current.append(para)
        current_tokens += pt
        # pathological single paragraph longer than target: emit alone
        if pt > target and len(current) == 1:
            chunks.append(current.pop())
            current_tokens = 0
    if current:
        chunks.append("\n\n".join(current))
    return [c for c in chunks if c.strip()]


def build_chunks(
    sections: list[Section],
    chunk_size_tokens: int = DEFAULT_CHUNK_SIZE_TOKENS,
    overlap_tokens: int = DEFAULT_OVERLAP_TOKENS,
) -> list[ChunkDraft]:
    """Turn parsed sections into overlapping chunks that keep provenance metadata."""
    drafts: list[ChunkDraft] = []
    position = 0
    for section in sections:
        paragraphs = [p for p in re.split(r"\n\s*\n", section.text) if p.strip()]
        if not paragraphs:
            continue
        pieces = _pack_paragraphs(paragraphs, chunk_size_tokens, overlap_tokens)
        for piece in pieces:
            drafts.append(
                ChunkDraft(
                    text=piece,
                    page_number=section.page_number,
                    section_heading=section.heading,
                    paragraph_ref=section.paragraph_ref,
                    position=position,
                    token_count=estimate_tokens(piece),
                    content_hash=_hash(piece),
                )
            )
            position += 1
    return drafts
