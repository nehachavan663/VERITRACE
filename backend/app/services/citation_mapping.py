"""Deterministic sentence splitting and citation mapping for submitted answers.

Citations are never inferred by an LLM. This module parses the original answer
text directly so markers, source URLs, sentence positions, and ambiguity flags
stay grounded in exactly what the user supplied.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
_BRACKET_CITATION_RE = re.compile(r"\[(\d+(?:\s*[,;\u2013-]\s*\d+)*)\]")
_REFERENCE_LINE_RE = re.compile(
    r"^\s*(?:\[(\d{1,4})\]|(\d{1,4})[.)])\s*[:.\-]?\s*(https?://\S+.*)$",
    re.IGNORECASE,
)
_HEADING_LINES = {"references", "sources", "citations", "reference list"}
_TERMINAL_CHARS = {".", "!", "?", "\u3002", "\uff01", "\uff1f"}
_CLOSING_PUNCTUATION = "\"'\u201d\u2019.,;:!?)]}"

MarkerType = Literal["bracketed", "url"]


@dataclass(frozen=True, slots=True)
class ParsedCitation:
    """One citation marker occurrence attached to a sentence."""

    marker: str
    marker_type: MarkerType
    reference_key: str | None
    source_url: str | None
    is_trailing: bool


@dataclass(frozen=True, slots=True)
class AnswerSegment:
    """One sentence-like segment of the original answer with citations."""

    sentence_index: int
    text: str
    model_text: str
    char_start: int
    char_end: int
    citations: tuple[ParsedCitation, ...]

    @property
    def has_inline_citations(self) -> bool:
        return any(not citation.is_trailing for citation in self.citations)


@dataclass(frozen=True, slots=True)
class ParsedAnswer:
    """Deterministic structure extracted from the original answer text."""

    segments: tuple[AnswerSegment, ...]
    references: dict[str, str]


def _trim_url(raw: str) -> str:
    url = raw.strip().strip("<>")
    url = url.rstrip(".,;:!?")
    while url and url[-1] in ")]}":
        close = url[-1]
        opening = {")": "(", "]": "[", "}": "{"}[close]
        if url.count(close) > url.count(opening):
            url = url[:-1]
        else:
            break
    return url.rstrip("\"'")


def _is_valid_reference_url(url: str) -> bool:
    return bool(url) and len(url) <= 2048 and url.lower().startswith(("http://", "https://"))


def _extract_reference_definitions(
    original_text: str,
) -> tuple[dict[str, str], str]:
    """Parse trailing reference-style lines and mask them out of content."""
    lines = original_text.splitlines(keepends=True)
    spans: list[tuple[int, int]] = []
    offset = 0
    for line in lines:
        spans.append((offset, offset + len(line)))
        offset += len(line)

    references: dict[str, str] = {}
    excluded = [False] * len(lines)
    for index, line in enumerate(lines):
        stripped = line.strip()
        match = _REFERENCE_LINE_RE.match(stripped)
        if not match:
            continue
        key = match.group(1) or match.group(2)
        url_match = _URL_RE.search(match.group(3))
        if key is None or not url_match:
            continue
        url = _trim_url(url_match.group(0))
        if not _is_valid_reference_url(url):
            continue
        references.setdefault(key, url)
        excluded[index] = True

    # A "References" / "Sources" heading directly before definitions is not a claim.
    for index in range(1, len(lines)):
        if not excluded[index]:
            continue
        previous = index - 1
        if excluded[previous]:
            continue
        if lines[previous].strip().lower().rstrip(":") in _HEADING_LINES:
            excluded[previous] = True

    masked_chars = list(original_text)
    for index, is_excluded in enumerate(excluded):
        if not is_excluded:
            continue
        start, end = spans[index]
        for position in range(start, end):
            if masked_chars[position] not in "\r\n":
                masked_chars[position] = " "
    return references, "".join(masked_chars)


def _protected_mask(text: str) -> bytearray:
    mask = bytearray(len(text))
    for match in _BRACKET_CITATION_RE.finditer(text):
        start, end = match.span()
        mask[start:end] = b"\x01" * (end - start)
    for match in _URL_RE.finditer(text):
        trimmed = _trim_url(match.group(0))
        if trimmed:
            start = match.start()
            end = start + len(trimmed)
            mask[start:end] = b"\x01" * (end - start)
    return mask


def _citation_match_end(text: str, position: int) -> int | None:
    for pattern in (_BRACKET_CITATION_RE, _URL_RE):
        match = pattern.match(text, position)
        if match:
            return match.end()
    return None


def _is_list_start(text: str, position: int) -> bool:
    return bool(re.match(r"(?:[-*•]|\d+[.)])\s+", text[position:]))


def _sentence_spans(masked_text: str) -> list[tuple[int, int]]:
    length = len(masked_text)
    protected = _protected_mask(masked_text)
    spans: list[tuple[int, int]] = []
    position = 0

    while position < length:
        while position < length and masked_text[position].isspace():
            position += 1
        if position >= length:
            break
        start = position
        end = length
        index = start

        while index < length:
            if protected[index]:
                index += 1
                continue
            char = masked_text[index]
            if char == "\n":
                next_non_space = index + 1
                while next_non_space < length and masked_text[next_non_space] in " \t\r":
                    next_non_space += 1
                blank_line = next_non_space < length and masked_text[next_non_space] == "\n"
                if blank_line or (
                    next_non_space < length and _is_list_start(masked_text, next_non_space)
                ):
                    end = index
                    break
                index += 1
                continue

            if char in _TERMINAL_CHARS:
                if char == ".":
                    previous_is_digit = index > start and masked_text[index - 1].isdigit()
                    next_is_digit = index + 1 < length and masked_text[index + 1].isdigit()
                    if previous_is_digit and next_is_digit:
                        index += 1
                        continue
                    if index + 1 < length and masked_text[index + 1] == ".":
                        # Part of an ellipsis; split after the final dot.
                        index += 1
                        continue
                end = index + 1
                while end < length and (
                    masked_text[end] in _TERMINAL_CHARS or masked_text[end] in "\"'\u201d\u2019)]"
                ):
                    end += 1
                probe = end
                while True:
                    cursor = probe
                    while cursor < length and masked_text[cursor] in " \t\r\n":
                        cursor += 1
                    citation_end = _citation_match_end(masked_text, cursor)
                    if citation_end is None:
                        break
                    probe = citation_end
                    while probe < length and masked_text[probe] in ".,;:!?":
                        probe += 1
                if probe > end:
                    end = probe
                break
            index += 1

        while end > start and masked_text[end - 1].isspace():
            end -= 1
        if end > start and any(char.isalnum() for char in masked_text[start:end]):
            spans.append((start, end))
        position = max(end, start + 1)

    return spans


def _parse_reference_keys(content: str) -> list[str]:
    keys: list[str] = []
    for raw_part in re.split(r"[,;]", content):
        part = raw_part.strip()
        if not part:
            continue
        range_match = re.fullmatch(r"(\d+)\s*[-\u2013]\s*(\d+)", part)
        if range_match:
            first, last = int(range_match.group(1)), int(range_match.group(2))
            if first <= last and last - first <= 20:
                keys.extend(str(number) for number in range(first, last + 1))
            else:
                keys.append(part)
        else:
            keys.append(part)
    return keys


def _extract_segment_citations(
    segment_text: str,
    references: dict[str, str],
) -> tuple[ParsedCitation, ...]:
    matches: list[tuple[int, int, str, MarkerType]] = []
    for match in _BRACKET_CITATION_RE.finditer(segment_text):
        matches.append((match.start(), match.end(), match.group(1), "bracketed"))
    for match in _URL_RE.finditer(segment_text):
        trimmed = _trim_url(match.group(0))
        if _is_valid_reference_url(trimmed):
            matches.append((match.start(), match.start() + len(trimmed), trimmed, "url"))
    matches.sort(key=lambda item: (item[0], item[1]))

    without_citations = list(segment_text)
    for start, end, _value, _kind in matches:
        without_citations[start:end] = " " * (end - start)
    masked_segment = "".join(without_citations)

    citations: list[ParsedCitation] = []
    for start, end, value, kind in matches:
        tail = masked_segment[end:].strip().strip(_CLOSING_PUNCTUATION)
        is_trailing = tail == ""
        marker = segment_text[start:end] if kind == "bracketed" else value
        if len(marker) > 2048:
            continue
        if kind == "bracketed":
            for key in _parse_reference_keys(value):
                citations.append(
                    ParsedCitation(
                        marker=marker,
                        marker_type="bracketed",
                        reference_key=key,
                        source_url=references.get(key),
                        is_trailing=is_trailing,
                    )
                )
        else:
            citations.append(
                ParsedCitation(
                    marker=value,
                    marker_type="url",
                    reference_key=None,
                    source_url=value,
                    is_trailing=is_trailing,
                )
            )
    return tuple(citations)


def _model_text(segment_text: str) -> str:
    chars = list(segment_text)
    matches: list[tuple[int, int]] = []
    for pattern in (_BRACKET_CITATION_RE, _URL_RE):
        for match in pattern.finditer(segment_text):
            matches.append(match.span())
    for start, end in matches:
        chars[start:end] = " " * (end - start)
    cleaned = "".join(chars)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = re.sub(r"\s+([.,;:!?])", r"\1", cleaned)
    return cleaned.strip()


def parse_answer_citations(original_text: str) -> ParsedAnswer:
    """Split an answer into ordered segments and attach original citations."""
    references, masked_text = _extract_reference_definitions(original_text)
    segments: list[AnswerSegment] = []
    for start, end in _sentence_spans(masked_text):
        segment_text = original_text[start:end]
        model_text = _model_text(segment_text)
        if not model_text:
            # Standalone citation markers or URLs carry no claim text to extract.
            continue
        citations = _extract_segment_citations(segment_text, references)
        segments.append(
            AnswerSegment(
                sentence_index=len(segments),
                text=segment_text,
                model_text=model_text,
                char_start=start,
                char_end=end,
                citations=citations,
            )
        )
    return ParsedAnswer(segments=tuple(segments), references=references)
