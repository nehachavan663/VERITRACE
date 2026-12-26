"""Deterministic, offset-preserving chunking for extracted source text."""

from __future__ import annotations

import re
from dataclasses import dataclass

_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")


@dataclass(frozen=True, slots=True)
class PageRange:
    """Character span of one PDF page inside the combined extracted text."""

    page_number: int
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class ChunkDraft:
    """A chunk ready to persist against a source."""

    text: str
    char_start: int
    char_end: int
    page_start: int | None
    page_end: int | None


def normalize_extracted_text(raw: str) -> str:
    """Normalize whitespace without altering words or sentence boundaries."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    text = _MULTI_NEWLINE_RE.sub("\n\n", text)
    return text.strip()


def _find_split(text: str, start: int, target: int) -> int:
    """Find a sentence/line/word boundary between the chunk midpoint and target."""
    minimum = start + max(1, (target - start) // 2)
    fallback_space: int | None = None
    for index in range(target - 1, minimum - 1, -1):
        char = text[index]
        if char in ".!?" and (index + 1 >= len(text) or text[index + 1].isspace()):
            return index + 1
        if char == "\n":
            return index
        if char.isspace() and fallback_space is None:
            fallback_space = index
    if fallback_space is not None and fallback_space > start:
        return fallback_space
    return target


def _pages_for_range(
    start: int,
    end: int,
    page_ranges: tuple[PageRange, ...],
) -> tuple[int | None, int | None]:
    if not page_ranges:
        return None, None
    touched = [page.page_number for page in page_ranges if page.start < end and page.end > start]
    if not touched:
        return None, None
    return min(touched), max(touched)


def chunk_text(
    text: str,
    *,
    chunk_size: int,
    overlap: int,
    page_ranges: tuple[PageRange, ...] = (),
) -> list[ChunkDraft]:
    """Split text into ordered, overlapping chunks with exact source offsets.

    Chunks prefer sentence boundaries, then newlines, then word boundaries. Hard
    cuts are used only for unbroken runs longer than a chunk. ``char_start`` and
    ``char_end`` always slice the supplied text exactly.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")
    if not text:
        return []

    length = len(text)
    chunks: list[ChunkDraft] = []
    start = 0

    while start < length:
        while start < length and text[start].isspace():
            start += 1
        if start >= length:
            break

        target = min(start + chunk_size, length)
        end = _find_split(text, start, target) if target < length else length
        if end <= start:
            end = min(start + 1, length)

        trimmed_end = end
        while trimmed_end > start and text[trimmed_end - 1].isspace():
            trimmed_end -= 1
        if trimmed_end <= start:
            trimmed_end = end

        page_start, page_end = _pages_for_range(start, trimmed_end, page_ranges)
        chunks.append(
            ChunkDraft(
                text=text[start:trimmed_end],
                char_start=start,
                char_end=trimmed_end,
                page_start=page_start,
                page_end=page_end,
            )
        )

        if end >= length:
            break

        next_start = max(end - overlap, start + 1)
        if (
            next_start < length
            and not text[next_start - 1].isspace()
            and not text[next_start].isspace()
        ):
            # Avoid starting the next chunk in the middle of a word.
            probe = next_start
            while probe < end and not text[probe].isspace():
                probe += 1
            if probe < end:
                next_start = probe
        if next_start <= start:
            next_start = end
        start = next_start

    return chunks
