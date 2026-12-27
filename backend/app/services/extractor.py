"""Readable-text extraction for HTML pages and public PDFs."""

from __future__ import annotations

import codecs
import contextlib
import hashlib
import html as html_module
import io
import re
from dataclasses import dataclass
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urljoin

import trafilatura
from pypdf import PdfReader

from app.core.config import Settings
from app.models.source import SourceStatus
from app.services.chunking import (
    ChunkDraft,
    PageRange,
    chunk_text,
    normalize_extracted_text,
)
from app.services.fetcher import FetchedDocument
from app.services.source_url import SourceURLValidationError, normalize_source_url

_META_CHARSET_RE = re.compile(rb"charset\s*=\s*[\"']?([A-Za-z0-9._-]+)", re.IGNORECASE)
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_MD_H1_RE = re.compile(r"^#\s+(.+?)\s*$")
_HTML_TYPES = {"text/html", "application/xhtml+xml"}
_PDF_TYPES = {"application/pdf", "application/x-pdf"}
_MARKDOWN_TYPES = {"text/markdown", "text/x-markdown"}


@dataclass(frozen=True, slots=True)
class ExtractedDocument:
    """Metadata, readable text, and chunks produced from one fetched document."""

    status: SourceStatus
    content_type: str
    title: str | None
    author: str | None
    published_date: str | None
    language: str | None
    canonical_url: str | None
    site_name: str | None
    text: str
    content_hash: str
    page_count: int | None
    chunks: tuple[ChunkDraft, ...]
    error_code: str | None = None
    error_message: str | None = None


class ExtractionError(Exception):
    """A document extraction failure with a persisted status and message."""

    def __init__(self, status: SourceStatus, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _clean_optional(value: object, max_length: int) -> str | None:
    if value is None:
        return None
    text = " ".join(str(value).split())
    if not text:
        return None
    return text[:max_length]


def _decode_html(body: bytes, header_charset: str | None) -> str:
    if body.startswith(codecs.BOM_UTF8):
        return body.decode("utf-8-sig", errors="replace")
    if body.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return body.decode("utf-16", errors="replace")

    candidates: list[str] = []
    if header_charset:
        candidates.append(header_charset)
    match = _META_CHARSET_RE.search(body[:4096])
    if match:
        with contextlib.suppress(UnicodeDecodeError):
            candidates.append(match.group(1).decode("ascii").lower())
    candidates.append("utf-8")

    seen: set[str] = set()
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        try:
            codecs.lookup(candidate)
        except LookupError:
            continue
        try:
            return body.decode(candidate)
        except (UnicodeDecodeError, LookupError):
            continue
    return body.decode("utf-8", errors="replace")


def _sanitize_canonical(value: object, base_url: str) -> str | None:
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    try:
        absolute = urljoin(base_url, raw)
        normalized = normalize_source_url(absolute)
    except (SourceURLValidationError, ValueError):
        return None
    return normalized.normalized


def _fallback_title(html_text: str) -> str | None:
    match = _TITLE_RE.search(html_text)
    if not match:
        return None
    return _clean_optional(html_module.unescape(match.group(1)), 1000)


def _looks_like_html(body: bytes) -> bool:
    head = body[:2048].lstrip().lower()
    return (
        head.startswith(b"<!doctype html")
        or head.startswith(b"<html")
        or head.startswith(b"<head")
        or b"<html" in head
        or b"<body" in head
    )


def _cell_text(value: str) -> str:
    text = " ".join(html_module.unescape(value).split())
    return text.strip()


def _is_layout_table(
    rows: list[list[str]], headers: list[str], *, has_caption: bool = False
) -> bool:
    # Heuristic: layout tables usually have no headers, very few columns, or mostly empty.
    if not rows:
        return True
    col_count = max((len(r) for r in rows), default=0)
    if col_count == 0:
        return True
    non_empty = sum(1 for row in rows for cell in row if cell.strip())
    total = sum(len(row) for row in rows)
    if total == 0 or non_empty == 0:
        return True
    has_header_text = any(h.strip() for h in headers)
    generated_headers = has_header_text and all(
        bool(re.fullmatch(r"Column \d+", h.strip())) for h in headers if h.strip()
    )
    real_headers = has_header_text and not generated_headers
    # Single-column/single-row tiny tables are often layout.
    if col_count == 1 and len(rows) <= 2 and len(" ".join(rows[0]).split()) > 20:
        return True
    # No real headers/caption and few rows with prose-like cells are often layout.
    if not real_headers and not has_caption and len(rows) <= 2:
        longish = sum(1 for row in rows for cell in row if len(cell.split()) >= 6)
        if longish >= 1 and col_count <= 3:
            return True
    # No real headers and very unstructured content with long prose blocks.
    if not real_headers and not has_caption:
        long_cells = sum(1 for row in rows for cell in row if len(cell) > 120)
        if long_cells >= max(2, non_empty // 2) and col_count <= 2:
            return True
    return False


def _table_to_markdown(
    headers: list[str], rows: list[list[str]], caption: str | None, context: str | None
) -> str:
    width = max([len(headers)] + [len(r) for r in rows] or [0])
    if width <= 0:
        return ""
    hdr = headers + [""] * (width - len(headers))
    if not any(cell.strip() for cell in hdr):
        hdr = [f"Column {i + 1}" for i in range(width)]
    norm_rows = [row + [""] * (width - len(row)) for row in rows]
    lines: list[str] = []
    if context:
        lines.append(f"Context: {context}")
    if caption:
        lines.append(f"Table: {caption}")
    lines.append("| " + " | ".join(cell.replace("|", " ") or " " for cell in hdr) + " |")
    lines.append("| " + " | ".join("---" for _ in hdr) + " |")
    for row in norm_rows:
        if not any(cell.strip() for cell in row):
            continue
        lines.append("| " + " | ".join(cell.replace("|", " ") or " " for cell in row) + " |")
    return "\n".join(lines).strip()


class _HTMLStructureParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[dict[str, object]] = []
        self.charts: list[str] = []
        self._table_depth = 0
        self._in_caption = False
        self._in_cell = False
        self._in_svg = False
        self._in_svg_text_tag = False
        self._in_chart_label = False
        self._cell_tag = ""
        self._cell_buf: list[str] = []
        self._caption_buf: list[str] = []
        self._svg_buf: list[str] = []
        self._chart_label_buf: list[str] = []
        self._current_table: dict[str, object] | None = None
        self._current_row: list[tuple[str, str]] = []
        self._last_heading = ""
        self._heading_buf: list[str] = []
        self._in_heading = False
        self._heading_tag = ""
        self._nearby_chart_buf: list[str] = []
        self._in_figcaption = False
        self._figcaption_buf: list[str] = []
        self._figure_has_chart = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {k.lower(): (v or "") for k, v in attrs}
        classes = attrs_dict.get("class", "").lower()
        aria = attrs_dict.get("aria-label", "")
        label = attrs_dict.get("aria-description", "") or attrs_dict.get("title", "")
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self._in_heading = True
            self._heading_tag = tag
            self._heading_buf = []
        if tag == "table":
            if self._table_depth == 0:
                self._current_table = {
                    "caption": "",
                    "context": self._last_heading,
                    "rows": [],  # list[list[tuple[kind,text]]]
                }
            self._table_depth += 1
        if tag == "caption" and self._table_depth == 1:
            self._in_caption = True
            self._caption_buf = []
        if tag in {"td", "th"} and self._table_depth == 1:
            self._in_cell = True
            self._cell_tag = tag
            self._cell_buf = []
        if tag == "br" and self._in_cell:
            self._cell_buf.append(" ")
        if tag == "svg":
            self._in_svg = True
            self._svg_buf = []
            if aria:
                self._svg_buf.append(aria)
            if label:
                self._svg_buf.append(label)
        if self._in_svg and tag in {"title", "desc", "text"}:
            self._in_svg_text_tag = True
        if tag == "figcaption":
            self._in_figcaption = True
            self._figcaption_buf = []
        if any(k in classes for k in ("chart", "legend", "axis", "tick", "x-axis", "y-axis")):
            self._in_chart_label = True
            self._chart_label_buf = []
            if aria:
                self._chart_label_buf.append(aria)
        if tag == "img":
            alt = attrs_dict.get("alt", "").strip()
            if alt and any(
                k in (alt.lower() + " " + classes) for k in ("chart", "graph", "plot", "diagram")
            ):
                self.charts.append(f"Chart image description: {alt}")

    def handle_endtag(self, tag: str) -> None:
        if (
            tag in {"h1", "h2", "h3", "h4", "h5", "h6"}
            and self._in_heading
            and tag == self._heading_tag
        ):
            heading = _cell_text(" ".join(self._heading_buf))
            if heading:
                self._last_heading = heading
            self._in_heading = False
            self._heading_buf = []
        if tag == "caption" and self._in_caption:
            if self._current_table is not None:
                self._current_table["caption"] = _cell_text(" ".join(self._caption_buf))
            self._in_caption = False
        if tag in {"td", "th"} and self._in_cell and tag == self._cell_tag:
            self._current_row.append((tag, _cell_text(" ".join(self._cell_buf))))
            self._in_cell = False
            self._cell_buf = []
        if (
            tag == "tr"
            and self._table_depth == 1
            and self._current_table is not None
            and self._current_row
        ):
            rows = self._current_table.setdefault("rows", [])
            assert isinstance(rows, list)
            rows.append(list(self._current_row))
            self._current_row = []
        if tag == "table" and self._table_depth == 1:
            if self._current_table is not None:
                self.tables.append(self._current_table)
            self._current_table = None
            self._table_depth = 0
            self._current_row = []
            return
        if tag == "table" and self._table_depth > 1:
            self._table_depth -= 1
        if self._in_svg and tag in {"title", "desc", "text"}:
            self._in_svg_text_tag = False
        if tag == "svg" and self._in_svg:
            text = _cell_text(" ".join(self._svg_buf))
            if text:
                self.charts.append(f"Chart text: {text}")
            self._in_svg = False
            self._svg_buf = []
        if tag == "figcaption" and self._in_figcaption:
            text = _cell_text(" ".join(self._figcaption_buf))
            if text:
                # Keep as chart context when nearby chart/svg markers exist.
                self._nearby_chart_buf.append(text)
                self.charts.append(f"Figure caption: {text}")
            self._in_figcaption = False
        if self._in_chart_label and tag in {"div", "span", "p", "li", "g", "text"}:
            text = _cell_text(" ".join(self._chart_label_buf))
            if text:
                self.charts.append(f"Chart label: {text}")
            self._in_chart_label = False
            self._chart_label_buf = []

    def handle_data(self, data: str) -> None:
        if not data:
            return
        if self._in_heading:
            self._heading_buf.append(data)
        if self._in_caption:
            self._caption_buf.append(data)
        if self._in_cell:
            self._cell_buf.append(data)
        if self._in_svg and self._in_svg_text_tag:
            self._svg_buf.append(data)
        if self._in_chart_label:
            self._chart_label_buf.append(data)
        if self._in_figcaption:
            self._figcaption_buf.append(data)


def _extract_structured_html_blocks(html_text: str) -> tuple[list[str], list[str]]:
    parser = _HTMLStructureParser()
    try:
        parser.feed(html_text)
        parser.close()
    except Exception:
        # Malformed HTML should not crash extraction.
        return [], []

    table_blocks: list[str] = []
    seen_tables: set[str] = set()
    for table in parser.tables:
        raw_rows = table.get("rows", [])
        caption = str(table.get("caption") or "").strip() or None
        context = str(table.get("context") or "").strip() or None
        if not isinstance(raw_rows, list) or not raw_rows:
            continue
        rows_typed: list[list[tuple[str, str]]] = [r for r in raw_rows if isinstance(r, list)]
        if not rows_typed:
            continue
        # Determine headers: first row with th cells, else first row if it looks header-like.
        header_row: list[str] | None = None
        body_rows: list[list[str]] = []
        first = rows_typed[0]
        if any(kind == "th" for kind, _ in first):
            header_row = [text for _, text in first]
            data_rows = rows_typed[1:]
        else:
            # No explicit th: if all rows are td, keep first row as columns only when short labels.
            if len(rows_typed) > 1:
                first_texts = [text for _, text in first]
                looks_header = (
                    all(len(t) <= 60 for t in first_texts)
                    and sum(bool(t) for t in first_texts) >= 2
                )
                if looks_header:
                    header_row = first_texts
                    data_rows = rows_typed[1:]
                else:
                    data_rows = rows_typed
            else:
                data_rows = rows_typed
        for row in data_rows:
            body_rows.append([text for _, text in row])
        if header_row is None:
            width = max((len(r) for r in body_rows), default=0)
            header_row = [f"Column {i + 1}" for i in range(width)] if width else []
        if _is_layout_table(body_rows, header_row, has_caption=bool(caption)):
            continue
        block = _table_to_markdown(header_row, body_rows, caption, context)
        if not block:
            continue
        key = "\n".join(line for line in block.splitlines() if not line.startswith("Context:"))
        if key in seen_tables:
            continue
        seen_tables.add(key)
        table_blocks.append(block)

    # Chart blocks: keep unique, short, textual-only.
    chart_blocks: list[str] = []
    seen_chart: set[str] = set()
    for item in parser.charts:
        cleaned = _cell_text(item)
        if not cleaned or len(cleaned) < 4:
            continue
        if cleaned.lower() in seen_chart:
            continue
        seen_chart.add(cleaned.lower())
        chart_blocks.append(cleaned)
    return table_blocks, chart_blocks[:40]


def _merge_structured_html_text(main_text: str, html_text: str) -> str:
    table_blocks, chart_blocks = _extract_structured_html_blocks(html_text)
    extras: list[str] = []
    if table_blocks:
        missing_tables = []
        for block in table_blocks:
            # Use data row presence heuristic.
            data_lines = [
                ln for ln in block.splitlines() if ln.startswith("|") and not ln.startswith("| ---")
            ]
            data_lines = data_lines[1:] if len(data_lines) > 1 else data_lines
            probe = " ".join(data_lines[:2])
            if probe and probe in main_text:
                continue
            missing_tables.append(block)
        if missing_tables:
            extras.append("Structured table data:\n\n" + "\n\n".join(missing_tables))
    if chart_blocks:
        missing_charts = [c for c in chart_blocks if c not in main_text]
        if missing_charts:
            extras.append("Chart descriptions:\n\n" + "\n".join(f"- {c}" for c in missing_charts))
    if not extras:
        return main_text
    return (main_text.rstrip() + "\n\n" + "\n\n".join(extras)).strip()


def _extract_html(
    document: FetchedDocument,
    html_text: str,
    settings: Settings,
) -> ExtractedDocument:
    try:
        metadata = trafilatura.extract_metadata(html_text, default_url=document.final_url)
    except Exception:
        metadata = None
    try:
        raw_text = trafilatura.extract(
            html_text,
            url=document.final_url,
            output_format="txt",
            include_comments=False,
            include_tables=True,
            include_formatting=False,
            include_links=False,
            favor_precision=True,
            deduplicate=False,
        )
    except Exception:
        raw_text = None

    text = normalize_extracted_text(raw_text or "")
    text = _merge_structured_html_text(text, html_text)
    text = normalize_extracted_text(text)
    if not text:
        raise ExtractionError(
            SourceStatus.FAILED,
            "empty_extraction",
            "No readable article text was found. The page may be empty, script-rendered, "
            "or contain only navigation.",
        )

    title = _clean_optional(getattr(metadata, "title", None), 1000) or _fallback_title(html_text)
    author = _clean_optional(getattr(metadata, "author", None), 500)
    published_date = _clean_optional(getattr(metadata, "date", None), 64)
    language = _clean_optional(getattr(metadata, "language", None), 32)
    site_name = _clean_optional(getattr(metadata, "sitename", None), 255)
    canonical_url = _sanitize_canonical(
        getattr(metadata, "url", None) if metadata is not None else None,
        document.final_url,
    )
    if canonical_url is None:
        canonical_url = document.final_url

    chunks = chunk_text(
        text,
        chunk_size=settings.source_chunk_size_chars,
        overlap=settings.source_chunk_overlap_chars,
    )
    if not chunks:
        raise ExtractionError(
            SourceStatus.FAILED,
            "empty_extraction",
            "No readable article text was found on this page.",
        )

    return ExtractedDocument(
        status=SourceStatus.EXTRACTED,
        content_type="text/html",
        title=title,
        author=author,
        published_date=published_date,
        language=language,
        canonical_url=canonical_url,
        site_name=site_name,
        text=text,
        content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        page_count=None,
        chunks=tuple(chunks),
    )


def _pdf_metadata(reader: PdfReader) -> tuple[str | None, str | None, str | None]:
    try:
        info = reader.metadata
    except Exception:
        return None, None, None
    if info is None:
        return None, None, None

    title = _clean_optional(getattr(info, "title", None), 1000)
    author = _clean_optional(getattr(info, "author", None), 500)
    raw_date = getattr(info, "creation_date", None)
    published_date: str | None
    if isinstance(raw_date, datetime):
        published_date = raw_date.date().isoformat()
    else:
        published_date = _clean_optional(raw_date, 64)
    return title, author, published_date


def _extract_pdf(body: bytes, settings: Settings) -> ExtractedDocument:
    try:
        reader = PdfReader(io.BytesIO(body), strict=False)
    except Exception as exc:
        raise ExtractionError(
            SourceStatus.FAILED,
            "pdf_corrupted",
            "The PDF file is corrupted or could not be read.",
        ) from exc

    if reader.is_encrypted:
        try:
            unlocked = bool(reader.decrypt(""))
        except Exception:
            unlocked = False
        if not unlocked:
            raise ExtractionError(
                SourceStatus.UNSUPPORTED,
                "pdf_password_protected",
                "This PDF is password protected and cannot be read publicly.",
            )

    try:
        total_pages = len(reader.pages)
    except Exception as exc:
        raise ExtractionError(
            SourceStatus.FAILED,
            "pdf_corrupted",
            "The PDF file is corrupted or could not be read.",
        ) from exc
    if total_pages == 0:
        raise ExtractionError(
            SourceStatus.FAILED,
            "empty_extraction",
            "The PDF does not contain any pages.",
        )

    limit = min(total_pages, settings.source_max_pdf_pages)
    page_texts: list[tuple[int, str]] = []
    unreadable_pages = False
    blank_pages = 0

    for index in range(limit):
        try:
            page = reader.pages[index]
            raw_page_text = page.extract_text() or ""
        except Exception:
            unreadable_pages = True
            raw_page_text = ""
        text = normalize_extracted_text(raw_page_text)
        if not text:
            blank_pages += 1
        page_texts.append((index + 1, text))

    parts: list[str] = []
    page_ranges: list[PageRange] = []
    offset = 0
    for page_number, page_text in page_texts:
        if not page_text:
            continue
        if parts:
            separator = "\n\n"
            parts.append(separator)
            offset += len(separator)
        start = offset
        parts.append(page_text)
        offset += len(page_text)
        page_ranges.append(PageRange(page_number=page_number, start=start, end=offset))

    combined_text = "".join(parts)
    if not combined_text:
        if unreadable_pages:
            raise ExtractionError(
                SourceStatus.FAILED,
                "pdf_corrupted",
                "The PDF pages could not be read.",
            )
        raise ExtractionError(
            SourceStatus.UNSUPPORTED,
            "ocr_not_supported",
            "This PDF appears to be scanned images with no readable text. OCR is not supported.",
        )

    truncated = total_pages > limit
    partial = blank_pages > 0 or unreadable_pages or truncated
    status = SourceStatus.PARTIALLY_EXTRACTED if partial else SourceStatus.EXTRACTED
    error_code: str | None = None
    error_message: str | None = None
    if partial:
        error_code = "partial_extraction"
        if truncated:
            error_message = f"Only the first {limit} of {total_pages} PDF pages were extracted."
        elif unreadable_pages:
            error_message = "Some PDF pages could not be read; the rest were extracted."
        else:
            error_message = (
                f"{blank_pages} of {total_pages} PDF pages contained no extractable text."
            )

    chunks = chunk_text(
        combined_text,
        chunk_size=settings.source_chunk_size_chars,
        overlap=settings.source_chunk_overlap_chars,
        page_ranges=tuple(page_ranges),
    )
    if not chunks:
        raise ExtractionError(
            SourceStatus.FAILED,
            "empty_extraction",
            "No readable text could be extracted from this PDF.",
        )

    title, author, published_date = _pdf_metadata(reader)
    return ExtractedDocument(
        status=status,
        content_type="application/pdf",
        title=title,
        author=author,
        published_date=published_date,
        language=None,
        canonical_url=None,
        site_name=None,
        text=combined_text,
        content_hash=hashlib.sha256(combined_text.encode("utf-8")).hexdigest(),
        page_count=total_pages,
        chunks=tuple(chunks),
        error_code=error_code,
        error_message=error_message,
    )


def _looks_like_markdown_url(url: str) -> bool:
    path = url.split("?", 1)[0].split("#", 1)[0].lower()
    return path.endswith(".md")


def _decode_markdown_text(body: bytes) -> str | None:
    if not body or b"\x00" in body:
        return None
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if not text.strip():
        return None
    # Reject binary-ish payloads with excessive control characters.
    sample = text[:4000]
    controls = sum(1 for ch in sample if ord(ch) < 32 and ch not in "\n\r\t\f")
    if controls > max(1, len(sample) // 20):
        return None
    return text


def _markdown_title(text: str) -> str | None:
    for line in text.splitlines():
        match = _MD_H1_RE.match(line.strip())
        if match:
            return _clean_optional(match.group(1), 1000)
    return None


def _extract_markdown(
    document: FetchedDocument, markdown_text: str, settings: Settings
) -> ExtractedDocument:
    text = normalize_extracted_text(markdown_text)
    if not text:
        raise ExtractionError(
            SourceStatus.FAILED,
            "empty_extraction",
            "No readable Markdown text was found in this document.",
        )

    chunks = chunk_text(
        text,
        chunk_size=settings.source_chunk_size_chars,
        overlap=settings.source_chunk_overlap_chars,
    )
    if not chunks:
        raise ExtractionError(
            SourceStatus.FAILED,
            "empty_extraction",
            "No readable Markdown text was found in this document.",
        )

    return ExtractedDocument(
        status=SourceStatus.EXTRACTED,
        content_type="text/markdown",
        title=_markdown_title(markdown_text),
        author=None,
        published_date=None,
        language=None,
        canonical_url=document.final_url,
        site_name=None,
        text=text,
        content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        page_count=None,
        chunks=tuple(chunks),
    )


def extract_document(document: FetchedDocument, settings: Settings) -> ExtractedDocument:
    """Extract main content, metadata, and chunks from a fetched document."""
    content_type = document.content_type
    is_pdf = content_type in _PDF_TYPES or document.body.startswith(b"%PDF-")
    if is_pdf:
        return _extract_pdf(document.body, settings)

    if content_type in _MARKDOWN_TYPES:
        markdown_text = _decode_markdown_text(document.body)
        if markdown_text is None:
            raise ExtractionError(
                SourceStatus.FAILED,
                "empty_extraction",
                "No readable Markdown text was found in this document.",
            )
        return _extract_markdown(document, markdown_text, settings)

    if content_type in _HTML_TYPES or (
        content_type in {"", "application/octet-stream"} and _looks_like_html(document.body)
    ):
        html_text = _decode_html(document.body, document.charset)
        return _extract_html(document, html_text, settings)

    if content_type == "application/octet-stream" and _looks_like_markdown_url(document.final_url):
        markdown_text = _decode_markdown_text(document.body)
        if markdown_text is not None:
            return _extract_markdown(document, markdown_text, settings)

    shown_type = content_type or "unknown"
    raise ExtractionError(
        SourceStatus.UNSUPPORTED,
        "unsupported_content_type",
        f"This content type ({shown_type}) is not supported. Only HTML webpages, PDFs, "
        "and Markdown documents can be extracted.",
    )
