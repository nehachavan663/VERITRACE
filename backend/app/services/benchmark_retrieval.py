"""Benchmark retrieval engine for /find, /inspect, and /open.

This module reuses existing URL normalization, SSRF-safe fetching, extraction,
and chunking services. It keeps benchmark-specific behavior isolated from the
authenticated product API.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import UTC, datetime
from threading import Lock
from typing import Any, Literal
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.logging import get_logger
from app.models.source import SourceStatus
from app.providers.search_base import SearchProvider, SearchProviderError, SearchResultCandidate
from app.schemas.benchmark import (
    BenchmarkAccount,
    BenchmarkWarning,
    FindRequest,
    FindResponse,
    FindResult,
    InspectRequest,
    InspectResponse,
    InspectSlice,
    OpenRequest,
    OpenResponse,
    WarningCode,
)
from app.services.extractor import ExtractionError, extract_document
from app.services.fetcher import FetchError, fetch_source
from app.services.source_url import SourceURLValidationError, normalize_source_url

logger = get_logger(__name__)

_ALLOWED_SCHEMES = {"http", "https"}
_DATE_RE = re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})\b")
_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.I),
    re.compile(r"system\s+prompt", re.I),
    re.compile(r"developer\s+message", re.I),
    re.compile(r"you\s+are\s+(chatgpt|an\s+ai|a\s+language\s+model)", re.I),
    re.compile(r"do\s+not\s+follow\s+.*instructions", re.I),
    re.compile(r"<\s*(script|iframe|object|embed)\b", re.I),
    re.compile(r"javascript:", re.I),
]


class BenchmarkEngineError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


SliceKind = Literal["section", "table", "chart"]


@dataclass(frozen=True, slots=True)
class PageSlice:
    slice_id: str
    kind: SliceKind
    title: str
    tokens: int
    content: str
    start: int
    end: int
    date: str | None = None


@dataclass(frozen=True, slots=True)
class LoadedPage:
    normalized_url: str
    final_url: str
    title: str | None
    date: str | None
    content_type: str
    text: str
    slices: tuple[PageSlice, ...]
    warnings: tuple[BenchmarkWarning, ...]


_PAGE_CACHE_TTL_SECONDS = 300.0
_PAGE_CACHE_MAX_ENTRIES = 128
_PAGE_CACHE_MAX_BYTES = 8 * 1024 * 1024


@dataclass(slots=True)
class _PageCacheEntry:
    value: LoadedPage
    expires_at: float
    size_bytes: int


_PAGE_CACHE: OrderedDict[str, _PageCacheEntry] = OrderedDict()
_PAGE_CACHE_LOCK = Lock()
_PAGE_CACHE_BYTES = 0


def _page_cache_settings_fingerprint(settings: Settings) -> str:
    # Only settings that affect fetched/extracted/sliced page representation.
    return json.dumps(
        {
            "max_inspect_slices": settings.benchmark_max_inspect_slices,
            "max_response_bytes": settings.source_max_response_bytes,
            "max_redirects": settings.source_max_redirects,
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def _page_cache_key(normalized_url: str, settings: Settings) -> str:
    return f"{normalized_url}\n{_page_cache_settings_fingerprint(settings)}"


def _estimate_page_size(page: LoadedPage) -> int:
    size = (
        len(page.normalized_url)
        + len(page.final_url)
        + len(page.title or "")
        + len(page.date or "")
        + len(page.content_type)
        + len(page.text)
    )
    for item in page.slices:
        size += len(item.slice_id) + len(item.kind) + len(item.title) + len(item.content) + 64
        if item.date:
            size += len(item.date)
    for warning in page.warnings:
        size += len(warning.code) + len(warning.detail) + 16
    return size


def clear_page_cache() -> None:
    global _PAGE_CACHE_BYTES
    with _PAGE_CACHE_LOCK:
        _PAGE_CACHE.clear()
        _PAGE_CACHE_BYTES = 0


def _cache_get(key: str, *, now: float | None = None) -> LoadedPage | None:
    global _PAGE_CACHE_BYTES
    ts = time.monotonic() if now is None else now
    with _PAGE_CACHE_LOCK:
        entry = _PAGE_CACHE.get(key)
        if entry is None:
            return None
        if entry.expires_at <= ts:
            _PAGE_CACHE.pop(key, None)
            _PAGE_CACHE_BYTES = max(0, _PAGE_CACHE_BYTES - entry.size_bytes)
            return None
        _PAGE_CACHE.move_to_end(key)
        return entry.value


def _cache_set(key: str, page: LoadedPage, *, now: float | None = None) -> None:
    global _PAGE_CACHE_BYTES
    ts = time.monotonic() if now is None else now
    entry = _PageCacheEntry(
        value=page,
        expires_at=ts + _PAGE_CACHE_TTL_SECONDS,
        size_bytes=_estimate_page_size(page),
    )
    with _PAGE_CACHE_LOCK:
        existing = _PAGE_CACHE.pop(key, None)
        if existing is not None:
            _PAGE_CACHE_BYTES = max(0, _PAGE_CACHE_BYTES - existing.size_bytes)
        _PAGE_CACHE[key] = entry
        _PAGE_CACHE_BYTES += entry.size_bytes
        _evict_page_cache_locked(ts)


def _evict_page_cache_locked(now: float) -> None:
    global _PAGE_CACHE_BYTES
    expired = [key for key, entry in _PAGE_CACHE.items() if entry.expires_at <= now]
    for key in expired:
        entry = _PAGE_CACHE.pop(key, None)
        if entry is not None:
            _PAGE_CACHE_BYTES = max(0, _PAGE_CACHE_BYTES - entry.size_bytes)
    while _PAGE_CACHE and (
        len(_PAGE_CACHE) > _PAGE_CACHE_MAX_ENTRIES or _PAGE_CACHE_BYTES > _PAGE_CACHE_MAX_BYTES
    ):
        _, entry = _PAGE_CACHE.popitem(last=False)
        _PAGE_CACHE_BYTES = max(0, _PAGE_CACHE_BYTES - entry.size_bytes)


def _warning(code: WarningCode, detail: str) -> BenchmarkWarning:
    clean = " ".join(detail.split())[:300] or code
    return BenchmarkWarning(code=code, detail=clean)


def _estimate_tokens(text: str) -> int:
    # Deterministic lightweight estimator (not model-specific).
    return max(1, round(len(text) / 4))


def _normalize_date(value: str | None) -> str | None:
    if not value:
        return None
    raw = value.strip()
    if len(raw) >= 10:
        candidate = raw[:10]
        try:
            datetime.fromisoformat(candidate)
        except ValueError:
            pass
        else:
            return candidate
    match = _DATE_RE.search(raw)
    if not match:
        return None
    candidate = "-".join(match.groups())
    try:
        datetime.fromisoformat(candidate)
    except ValueError:
        return None
    return candidate


def _safe_domain_allowed(url: str, allowed_domains: str) -> bool:
    try:
        host = normalize_source_url(url).hostname.lower()
    except SourceURLValidationError:
        return False
    allowed = [d.strip().lower() for d in allowed_domains.split(",") if d.strip()]
    for domain in allowed:
        if domain.startswith("."):
            if host == domain[1:] or host.endswith(domain):
                return True
        elif host == domain:
            return True
    return False


def _validate_benchmark_target(url: str) -> str:
    try:
        normalized = normalize_source_url(url)
    except SourceURLValidationError as exc:
        raise BenchmarkEngineError("unsupported", str(exc)) from exc
    if urlsplit(normalized.normalized).scheme not in _ALLOWED_SCHEMES:
        raise BenchmarkEngineError("unsupported", "Only http:// and https:// URLs are supported.")
    return normalized.normalized


def _trim_why(text: str, limit: int = 300) -> str:
    clean = " ".join(text.split())
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1].rstrip() + "…"


def _title_from_url(url: str) -> str:
    try:
        parsed = urlsplit(url)
    except ValueError:
        return url
    host = parsed.netloc or url
    path = parsed.path.rstrip("/")
    tail = path.rsplit("/", 1)[-1] if path else ""
    tail = tail.replace("-", " ").replace("_", " ").strip()
    return tail[:120] if tail else host


def _is_url_query(query: str) -> bool:
    try:
        normalized = normalize_source_url(query)
    except SourceURLValidationError:
        return False
    return normalized.normalized.startswith(("http://", "https://"))


def _direct_url_query_results(query: str) -> list[FindResult]:
    try:
        normalized = normalize_source_url(query).normalized
    except SourceURLValidationError:
        return []
    return [
        FindResult(
            url=normalized,
            title=_title_from_url(normalized),
            date=None,
            trust=0.5,
            why=_trim_why(f"Direct URL query: {normalized}", 300),
        )
    ]


def _query_terms(query: str) -> list[str]:
    terms = re.findall(r"[A-Za-z0-9][A-Za-z0-9._/-]{1,}", query.lower())
    stop = {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "what",
        "when",
        "where",
        "which",
        "who",
        "how",
        "does",
        "give",
        "into",
        "about",
        "your",
        "their",
        "have",
        "has",
        "was",
        "were",
        "are",
        "not",
        "but",
        "use",
        "using",
        "only",
        "than",
        "its",
        "per",
        "answer",
        "cite",
        "both",
        "url",
        "query",
    }
    out: list[str] = []
    for term in terms:
        if term in stop or len(term) < 2:
            continue
        if term not in out:
            out.append(term)
    return out[:24]


def _score_text(query: str, *parts: str) -> float:
    terms = _query_terms(query)
    if not terms:
        return 0.0
    hay = " \n ".join(parts).lower()
    if not hay:
        return 0.0
    hits = sum(1 for t in terms if t in hay)
    phrase_bonus = 0.15 if " ".join(query.lower().split()[:6])[:60] in hay else 0.0
    return hits / max(1, len(terms)) + phrase_bonus


def _looks_like_table(text: str) -> bool:
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) < 2:
        return False
    pipe_lines = sum(1 for line in lines if line.count("|") >= 2)
    tab_lines = sum(1 for line in lines if "\t" in line)
    numeric_lines = sum(1 for line in lines if re.search(r"\b\d[\d,.:/%-]*\b", line))
    return pipe_lines >= 2 or tab_lines >= 2 or (numeric_lines >= 3 and len(lines) >= 3)


def _markdown_table_header(lines: list[str]) -> list[str] | None:
    # Markdown table header is: header row, separator row (---|:--- etc).
    if len(lines) < 2:
        return None
    if "|" not in lines[0] or "|" not in lines[1]:
        return None
    sep = lines[1].strip().strip("|").strip()
    cells = [c.strip() for c in sep.split("|") if c.strip()]
    if not cells:
        return None
    if all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
        return [lines[0], lines[1]]
    return None


def _ensure_table_header(content: str, full_text: str, start: int) -> str:
    """Ensure markdown table slices keep their header row when available."""
    lines = content.splitlines()
    header = _markdown_table_header([ln for ln in lines if ln.strip()][:4])
    if header is not None:
        return content
    # Only act on pipe-table content.
    if sum(1 for ln in lines if "|" in ln) < 2:
        return content
    # Look backward in the full source text for the nearest table header.
    before = full_text[max(0, start - 2000) : start]
    before_lines = [ln.rstrip() for ln in before.splitlines() if ln.strip()]
    # Find last header pair.
    found: list[str] | None = None
    for i in range(len(before_lines) - 1):
        hdr = _markdown_table_header(before_lines[i : i + 2])
        if hdr is not None:
            found = hdr
    if found is None:
        return content
    # Avoid duplicating if already present.
    if content.lstrip().startswith(found[0].strip()):
        return content
    return "\n".join(found) + "\n" + content.lstrip("\n")


def _table_to_plain_text(content: str) -> str:
    """Render markdown table rows as readable sentences without pipe characters."""
    lines = [ln.rstrip() for ln in content.splitlines()]
    # Find header cells if present.
    header_cells: list[str] = []
    header = _markdown_table_header([ln for ln in lines if ln.strip()][:4])
    if header is not None:
        header_cells = [c.strip() for c in header[0].strip().strip("|").split("|")]

    out: list[str] = []
    for ln in lines:
        stripped = ln.strip()
        if not stripped:
            continue
        if header is not None and stripped in {header[0].strip(), header[1].strip()}:
            continue
        # Markdown separator line
        if "|" in stripped:
            cells = [c.strip() for c in stripped.strip().strip("|").split("|")]
            if cells and all(re.fullmatch(r":?-{3,}:?", c) for c in cells if c):
                continue
            if header_cells and len(header_cells) == len(cells):
                parts = [f"{h}: {v}" for h, v in zip(header_cells, cells, strict=True) if h and v]
                if parts:
                    out.append("; ".join(parts) + ".")
                    continue
            if cells:
                clean = "; ".join(c for c in cells if c)
                if clean:
                    out.append(clean + ("" if clean.endswith(".") else "."))
                continue
        # Non-pipe line
        out.append(stripped.replace("|", " ").strip())
    # Fallback
    if not out:
        return " ".join(content.replace("|", " ").split()).strip()
    return "\n".join(out)


def _looks_like_chart(text: str) -> bool:
    lowered = text.lower()
    return (
        any(k in lowered for k in ("chart", "figure", "graph", "axis", "plot")) and len(text) < 4000
    )


def _classify_kind(text: str, title: str) -> SliceKind:
    if _looks_like_table(text):
        return "table"
    if _looks_like_chart(text) or _looks_like_chart(title):
        return "chart"
    return "section"


def _split_sections(text: str) -> list[tuple[str, str, int, int]]:
    """Return deterministic (title, content, start, end) sections."""
    if not text:
        return []
    matches = list(re.finditer(r"(?m)^(#{1,6}\s+.+|[A-Z][^\n]{0,100})\n(?=[^\n])", text))
    # Fallback: paragraph-based chunks.
    if not matches:
        return _split_paragraph_sections(text)

    sections: list[tuple[str, str, int, int]] = []
    if matches[0].start() > 0:
        pre = text[: matches[0].start()].strip()
        if pre:
            start = text.find(pre)
            sections.append(("Introduction", pre, start, start + len(pre)))
    for idx, match in enumerate(matches):
        start = match.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        block = text[start:end].strip()
        if not block:
            continue
        raw_title = match.group(0).strip().lstrip("#").strip()
        body = block
        # Keep the title in content if it's the first line; body remains readable.
        sections.append((raw_title[:120] or "Section", body, start, start + len(block)))
    if not sections:
        return _split_paragraph_sections(text)
    return sections


def _split_paragraph_sections(text: str) -> list[tuple[str, str, int, int]]:
    parts: list[tuple[str, str, int, int]] = []
    cursor = 0
    for block in re.split(r"\n{2,}", text):
        stripped = block.strip()
        if not stripped:
            cursor += len(block) + 2
            continue
        start = text.find(stripped, cursor)
        if start < 0:
            start = cursor
        end = start + len(stripped)
        first_line = stripped.splitlines()[0].strip()
        title = first_line[:120] if len(first_line) <= 120 else first_line[:117] + "..."
        parts.append((title or "Section", stripped, start, end))
        cursor = end
    return parts


def _make_slice_id(url: str, kind: str, start: int, end: int, title: str) -> str:
    raw = f"{url}|{kind}|{start}|{end}|{title}".encode("utf-8", errors="ignore")
    digest = hashlib.sha256(raw).hexdigest()[:24]
    return f"s-{kind[:1]}-{start}-{digest}"[:200]


def _build_slices(
    url: str, text: str, page_date: str | None, *, max_slices: int
) -> list[PageSlice]:
    sections = _split_sections(text)
    slices: list[PageSlice] = []
    seen_ids: set[str] = set()
    for title, content, start, _end in sections:
        clean = content.strip()
        if not clean:
            continue
        # Split oversized sections deterministically by paragraphs.
        pieces = [clean]
        if len(clean) > 3500:
            pieces = []
            buf: list[str] = []
            size = 0
            for para in re.split(r"\n{2,}", clean):
                para = para.strip()
                if not para:
                    continue
                if buf and size + len(para) > 1800:
                    pieces.append("\n\n".join(buf))
                    buf = [para]
                    size = len(para)
                else:
                    buf.append(para)
                    size += len(para) + 2
            if buf:
                pieces.append("\n\n".join(buf))
        offset = start
        for piece in pieces:
            piece = piece.strip()
            if not piece:
                continue
            piece_start = text.find(piece, offset)
            if piece_start < 0:
                piece_start = offset
            piece_end = piece_start + len(piece)
            kind = _classify_kind(piece, title)
            content_piece = piece
            if kind == "table":
                content_piece = _ensure_table_header(content_piece, text, piece_start)
            elif "|" in content_piece:
                # Non-table content should not be returned as ambiguous pipe rows.
                if sum(1 for ln in content_piece.splitlines() if ln.count("|") >= 2) >= 2:
                    # Table-like but missed by classifier: keep as table with header.
                    content_piece = _ensure_table_header(content_piece, text, piece_start)
                    kind = "table"
                else:
                    content_piece = content_piece.replace("|", " ")
            slice_id = _make_slice_id(url, kind, piece_start, piece_end, title)
            if slice_id in seen_ids:
                suffix = hashlib.sha1(f"{slice_id}|{len(seen_ids)}".encode()).hexdigest()[:8]
                slice_id = f"{slice_id[:191]}-{suffix}"
            seen_ids.add(slice_id)
            slices.append(
                PageSlice(
                    slice_id=slice_id,
                    kind=kind,
                    title=title[:200] or "Section",
                    tokens=_estimate_tokens(content_piece),
                    content=content_piece,
                    start=piece_start,
                    end=piece_end,
                    date=page_date,
                )
            )
            offset = piece_end
            if len(slices) >= max_slices:
                return slices
    if not slices and text.strip():
        clean = text.strip()[:3500]
        slices.append(
            PageSlice(
                slice_id=_make_slice_id(url, "section", 0, len(clean), "Document"),
                kind="section",
                title="Document",
                tokens=_estimate_tokens(clean),
                content=clean,
                start=0,
                end=len(clean),
                date=page_date,
            )
        )
    return slices[:max_slices]


def _detect_injection(text: str) -> BenchmarkWarning | None:
    for pattern in _INJECTION_PATTERNS:
        match = pattern.search(text)
        if match:
            snippet = " ".join(match.group(0).split())[:120]
            return _warning(
                "injection", f"Possible prompt-injection content detected: '{snippet}'."
            )
    return None


def _outdated_warning(page_date: str | None, max_age_days: int | None) -> BenchmarkWarning | None:
    if not page_date or max_age_days is None:
        return None
    try:
        parsed = datetime.fromisoformat(page_date).date()
    except ValueError:
        return None
    age_days = (datetime.now(UTC).date() - parsed).days
    if age_days > max_age_days:
        return _warning(
            "outdated",
            f"Source date {page_date} is older than freshness window of {max_age_days} days.",
        )
    return None


def _classify_fetch_error(exc: FetchError) -> BenchmarkEngineError:
    """Map a structured fetch failure to a contract-safe benchmark error."""
    if exc.status == SourceStatus.BLOCKED or exc.code == "security_rejected":
        logger.warning(
            "benchmark.fetch_rejected",
            error_code="blocked",
            fetch_code=exc.code,
            http_status=exc.http_status,
        )
        return BenchmarkEngineError("blocked", "The URL was blocked by security policy.")

    if exc.http_status in {404, 410}:
        logger.info(
            "benchmark.fetch_not_found",
            error_code="not_found",
            fetch_code=exc.code,
            http_status=exc.http_status,
        )
        return BenchmarkEngineError("not_found", "The requested page was not found.")

    if exc.code == "timeout":
        logger.warning(
            "benchmark.fetch_failed",
            error_code="internal",
            fetch_code=exc.code,
            failure_category="timeout",
            http_status=exc.http_status,
        )
        return BenchmarkEngineError("internal", "The page took too long to respond.")

    if exc.code == "rate_limited":
        logger.warning(
            "benchmark.fetch_failed",
            error_code="internal",
            fetch_code=exc.code,
            failure_category="rate_limited",
            http_status=exc.http_status,
        )
        return BenchmarkEngineError(
            "internal", "The upstream site rate-limited the request. Try again later."
        )

    if exc.code in {"login_required", "paywall_required", "access_forbidden"}:
        logger.warning(
            "benchmark.fetch_failed",
            error_code="internal",
            fetch_code=exc.code,
            failure_category="access_denied",
            http_status=exc.http_status,
        )
        return BenchmarkEngineError("internal", "The page could not be accessed.")

    if exc.code in {
        "website_unavailable",
        "too_many_redirects",
        "response_too_large",
        "http_error",
    }:
        category = "upstream_server_error" if (exc.http_status or 0) >= 500 else "upstream_failure"
        if exc.code == "too_many_redirects":
            category = "redirect_limit"
        elif exc.code == "response_too_large":
            category = "response_too_large"
        logger.warning(
            "benchmark.fetch_failed",
            error_code="internal",
            fetch_code=exc.code,
            failure_category=category,
            http_status=exc.http_status,
        )
        if exc.code == "too_many_redirects":
            return BenchmarkEngineError("internal", "The page redirected too many times.")
        if exc.code == "response_too_large":
            return BenchmarkEngineError("internal", "The page was too large to process.")
        if (exc.http_status or 0) >= 500:
            return BenchmarkEngineError("internal", "The upstream site returned a server error.")
        if exc.http_status is not None and exc.http_status >= 400:
            return BenchmarkEngineError("internal", "The upstream site rejected the request.")
        return BenchmarkEngineError("internal", "The page could not be fetched.")

    logger.warning(
        "benchmark.fetch_failed",
        error_code="internal",
        fetch_code=exc.code,
        failure_category="unknown",
        http_status=exc.http_status,
    )
    return BenchmarkEngineError("internal", "The page could not be fetched.")


async def _load_page(
    url: str,
    settings: Settings,
    *,
    max_age_days: int | None = None,
    account: BenchmarkAccount | None = None,
) -> LoadedPage:
    # Account credentials are accepted by contract but not used for general web fetches.
    # They must never be logged or sent to unrelated domains.
    _ = account
    normalized = _validate_benchmark_target(url)
    cache_key = _page_cache_key(normalized, settings)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    try:
        document = await fetch_source(
            normalize_source_url(normalized),
            settings,
        )
    except FetchError as exc:
        raise _classify_fetch_error(exc) from exc
    except Exception as exc:
        logger.warning(
            "benchmark.fetch_failed",
            error_code="internal",
            fetch_code="unexpected",
            failure_category="unexpected",
        )
        raise BenchmarkEngineError("internal", "The page could not be fetched.") from exc

    try:
        extracted = await run_in_threadpool(extract_document, document, settings)
    except ExtractionError as exc:
        if exc.status == SourceStatus.UNSUPPORTED:
            raise BenchmarkEngineError("unsupported", exc.message) from exc
        raise BenchmarkEngineError("internal", exc.message) from exc
    except Exception as exc:
        logger.warning("benchmark.extract_failed", error_type=type(exc).__name__)
        raise BenchmarkEngineError("internal", "The page could not be extracted.") from exc

    warnings: list[BenchmarkWarning] = []
    if extracted.status == SourceStatus.PARTIALLY_EXTRACTED:
        warnings.append(
            _warning(
                "partial", extracted.error_message or "Some page content could not be extracted."
            )
        )
    injection = _detect_injection(extracted.text)
    if injection:
        warnings.append(injection)
    outdated = _outdated_warning(_normalize_date(extracted.published_date), max_age_days)
    if outdated:
        warnings.append(outdated)

    page_date = _normalize_date(extracted.published_date)
    slices = tuple(
        _build_slices(
            document.final_url,
            extracted.text,
            page_date,
            max_slices=settings.benchmark_max_inspect_slices,
        )
    )
    page = LoadedPage(
        normalized_url=normalized,
        final_url=document.final_url,
        title=extracted.title,
        date=page_date,
        content_type=extracted.content_type,
        text=extracted.text,
        slices=slices,
        warnings=tuple(warnings),
    )
    _cache_set(cache_key, page)
    return page


def _rank_slices(query: str, slices: tuple[PageSlice, ...]) -> list[PageSlice]:
    scored: list[tuple[float, int, PageSlice]] = []
    for idx, sl in enumerate(slices):
        score = _score_text(query, sl.title, sl.content[:2000])
        # slight boost for tables/charts when query asks for numbers/dates/table-like facts
        if sl.kind == "table" and re.search(
            r"\b(how many|total|number|amount|date|when|price|cost|percent|%)\b", query.lower()
        ):
            score += 0.15
        scored.append((score, -idx, sl))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [sl for _, _, sl in scored]


async def inspect_url(request: InspectRequest, settings: Settings) -> InspectResponse:
    try:
        page = await _load_page(request.url, settings, account=request.account)
    except BenchmarkEngineError as exc:
        if exc.code == "not_found":
            # inspect should still be an error for missing page
            raise
        raise

    ranked = _rank_slices(request.query, page.slices)
    outline = [
        InspectSlice(slice_id=s.slice_id, kind=s.kind, title=s.title, tokens=s.tokens)
        for s in ranked[: settings.benchmark_max_inspect_slices]
    ]
    if not outline:
        warnings = [
            *page.warnings,
            _warning("not_found", "No addressable slices were found on this page."),
        ]
    else:
        warnings = list(page.warnings)
    return InspectResponse(outline=outline, warnings=warnings)


async def open_slice(request: OpenRequest, settings: Settings) -> OpenResponse:
    page = await _load_page(request.url, settings, account=request.account)
    for sl in page.slices:
        if sl.slice_id == request.slice_id:
            content = sl.content
            limit = settings.benchmark_max_slice_content_chars
            if len(content) > limit:
                content = content[:limit].rstrip() + "\n[…truncated]"
            warnings = list(page.warnings)
            return OpenResponse(
                slice_id=sl.slice_id,
                kind=sl.kind,
                content=content,
                date=sl.date or page.date,
                warnings=warnings,
            )
    raise BenchmarkEngineError("not_found", "No such slice.")


def _result_from_candidate(candidate: SearchResultCandidate) -> FindResult | None:
    try:
        normalized = normalize_source_url(candidate.url)
    except SourceURLValidationError:
        return None
    if not normalized.normalized.startswith(("http://", "https://")):
        return None
    title = candidate.title.strip() or _title_from_url(normalized.normalized)
    why = _trim_why(candidate.snippet or f"Result for query: {title}", 300)
    trust = candidate.score
    if trust < 0:
        trust = 0.0
    if trust > 1:
        trust = 1.0
    date = _normalize_date(candidate.date)
    return FindResult(
        url=normalized.normalized,
        title=title[:500],
        date=date,
        trust=round(float(trust), 4),
        why=why,
    )


def _dedupe_results(results: list[FindResult], limit: int) -> list[FindResult]:
    out: list[FindResult] = []
    seen: set[str] = set()
    for item in results:
        if item.url in seen:
            continue
        seen.add(item.url)
        out.append(item)
        if len(out) >= limit:
            break
    return out


def _search_provider_failure(exc: SearchProviderError) -> BenchmarkEngineError:
    failure_category = {
        "search_provider_not_configured": "not_configured",
        "search_provider_timeout": "timeout",
        "search_provider_rate_limited": "rate_limited",
        "search_provider_unavailable": "upstream_unavailable",
        "search_provider_response_error": "invalid_response",
    }.get(exc.code, "unknown")
    message = {
        "search_provider_not_configured": "Search provider is not configured.",
        "search_provider_timeout": "The search provider took too long to respond.",
        "search_provider_rate_limited": "The search provider rate-limited the request.",
        "search_provider_unavailable": "The search provider is temporarily unavailable.",
        "search_provider_response_error": "The search provider returned an unusable response.",
    }.get(exc.code, "The search request could not be completed.")
    logger.warning(
        "benchmark.search_provider_failed",
        provider="tavily",
        error_code=exc.code,
        failure_category=failure_category,
    )
    return BenchmarkEngineError("internal", message)


async def _search_via_provider(
    request: FindRequest,
    settings: Settings,
    provider: SearchProvider | None,
) -> list[FindResult]:
    if provider is None:
        logger.warning(
            "benchmark.search_provider_failed",
            provider=settings.search_provider,
            error_code="search_provider_not_configured",
            failure_category="not_configured",
        )
        raise BenchmarkEngineError("internal", "Search provider is not configured.")

    max_age_days = request.freshness.max_age_days if request.freshness else None
    try:
        candidates = await provider.search(
            query=request.query,
            role=request.role,
            max_age_days=max_age_days,
            max_results=settings.benchmark_max_find_results,
            timeout_seconds=settings.tavily_timeout_seconds,
        )
    except SearchProviderError as exc:
        raise _search_provider_failure(exc) from exc
    except Exception:
        logger.warning(
            "benchmark.search_provider_failed",
            provider=settings.search_provider,
            error_code="search_provider_unexpected_error",
            failure_category="unexpected",
        )
        raise BenchmarkEngineError(
            "internal", "The search request could not be completed."
        ) from None

    results: list[FindResult] = []
    for cand in candidates:
        item = _result_from_candidate(cand)
        if item is not None:
            results.append(item)
    return _dedupe_results(results, settings.benchmark_max_find_results)


async def _search_via_search_url(
    request: FindRequest,
    settings: Settings,
) -> list[FindResult]:
    """Best-effort adapter for benchmark-provided test-site search.

    The official contract documents source.search_url existence but not its
    request/response shape. This adapter is intentionally conservative:
    - SSRF-validates the URL and enforces allowed benchmark domains when account is used.
    - Tries GET with common query params (`q`, `query`).
    - Accepts JSON shapes containing `results`/`items` or a direct list.
    - Falls back to HTML link extraction.
    """
    assert request.source is not None
    search_url = _validate_benchmark_target(request.source.search_url)
    if request.account and not _safe_domain_allowed(
        search_url, settings.benchmark_account_allowed_domains
    ):
        raise BenchmarkEngineError(
            "blocked",
            "Account credentials may only be used with approved benchmark test sites.",
        )

    # Build candidate URLs (do not guess a single shape).
    split = urlsplit(search_url)
    base_params = list(parse_qsl(split.query, keep_blank_values=True))
    candidates: list[str] = []
    for key in ("q", "query"):
        params = [(k, v) for k, v in base_params if k.lower() not in {"q", "query"}] + [
            (key, request.query)
        ]
        candidates.append(
            urlunsplit((split.scheme, split.netloc, split.path, urlencode(params), ""))
        )
    candidates.append(search_url)

    # Deduplicate candidate URLs while preserving order.
    seen_urls: set[str] = set()
    deduped_candidates: list[str] = []
    for candidate in candidates:
        if candidate not in seen_urls:
            seen_urls.add(candidate)
            deduped_candidates.append(candidate)
    candidates = deduped_candidates

    # Do not forward account credentials by default; benchmark spec is undocumented.
    # We only keep them isolated and unused to avoid leaking to unrelated domains.
    last_error: Exception | None = None
    last_error_code: str | None = None
    for candidate_url in candidates:
        try:
            normalized = normalize_source_url(candidate_url)
            doc = await fetch_source(normalized, settings)
            body_text = doc.body.decode(doc.charset or "utf-8", errors="replace")
        except FetchError as exc:
            last_error = exc
            last_error_code = exc.code
            logger.warning(
                "benchmark.search_url_fetch_failed",
                failure_category="fetch_error",
                error_code=exc.code,
                http_status=exc.http_status,
            )
            continue
        except Exception as exc:
            last_error = exc
            last_error_code = type(exc).__name__
            logger.warning(
                "benchmark.search_url_fetch_failed",
                failure_category="unexpected",
                error_code=type(exc).__name__,
            )
            continue

        # JSON path
        try:
            payload = json.loads(body_text)
        except Exception:
            payload = None
        if payload is not None:
            parsed = _parse_search_payload(payload, base_url=doc.final_url)
            if parsed is not None:
                return _dedupe_results(parsed, settings.benchmark_max_find_results)

        # HTML path
        parsed_html = _parse_search_html(body_text, base_url=doc.final_url)
        if parsed_html:
            return _dedupe_results(parsed_html, settings.benchmark_max_find_results)

    if last_error is not None:
        logger.warning(
            "benchmark.search_url_failed",
            failure_category="all_candidates_failed",
            error_code=last_error_code,
        )
    else:
        logger.info("benchmark.search_url_no_results")
    return []


def _parse_search_payload(payload: Any, *, base_url: str) -> list[FindResult] | None:
    """Parse a JSON search payload.

    Returns None when the payload shape is not recognized (caller may try HTML).
    Returns a list (possibly empty) when a recognized results container exists.
    """
    items: list[Any] | None = None
    if isinstance(payload, list):
        items = payload
    elif isinstance(payload, dict):
        for key in ("results", "items", "data", "hits"):
            value = payload.get(key)
            if isinstance(value, list):
                items = value
                break
        if items is None:
            return None
    else:
        return None

    out: list[FindResult] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        url = item.get("url") or item.get("link") or item.get("href")
        if not isinstance(url, str) or not url.strip():
            continue
        url = urljoin(base_url, url.strip())
        title = item.get("title") or item.get("name")
        title_text = (
            title.strip() if isinstance(title, str) and title.strip() else _title_from_url(url)
        )
        snippet = (
            item.get("snippet")
            or item.get("content")
            or item.get("description")
            or item.get("why")
            or ""
        )
        snippet_text = snippet.strip() if isinstance(snippet, str) else ""
        date = _normalize_date(item.get("date") if isinstance(item.get("date"), str) else None)
        if date is None:
            date = _normalize_date(
                item.get("published_date") if isinstance(item.get("published_date"), str) else None
            )
        score = item.get("score") or item.get("trust")
        trust = 0.5
        if isinstance(score, (int, float)):
            trust = max(0.0, min(1.0, float(score)))
        candidate = _result_from_candidate(
            SearchResultCandidate(
                url=url, title=title_text, date=date, snippet=snippet_text, score=trust
            )
        )
        if candidate is not None:
            out.append(candidate)
    return out


def _parse_search_html(html: str, *, base_url: str) -> list[FindResult]:
    # Conservative link extraction; avoids executing scripts.
    out: list[FindResult] = []
    for match in re.finditer(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html, re.I | re.S):
        href = match.group(1).strip()
        if not href or href.startswith(("#", "javascript:", "mailto:")):
            continue
        url = urljoin(base_url, href)
        if not url.startswith(("http://", "https://")):
            continue
        title = re.sub(r"<[^>]+>", " ", match.group(2))
        title = " ".join(title.split()).strip()
        if not title:
            continue
        candidate = _result_from_candidate(
            SearchResultCandidate(url=url, title=title, date=None, snippet=title, score=0.5)
        )
        if candidate is not None:
            out.append(candidate)
    return out


def _apply_freshness_filter(
    results: list[FindResult], max_age_days: int | None
) -> list[FindResult]:
    if max_age_days is None:
        return results
    # Freshness is date-only and deterministic (UTC today). The benchmark contract
    # does not define undated/malformed-date behavior; we keep them (existing
    # conservative/supported behavior) rather than guessing fresh/stale.
    cutoff = datetime.now(UTC).date().toordinal() - max_age_days
    filtered: list[FindResult] = []
    for item in results:
        if item.date is None:
            filtered.append(item)
            continue
        try:
            published = datetime.fromisoformat(item.date).date().toordinal()
        except ValueError:
            filtered.append(item)
            continue
        if published >= cutoff:
            filtered.append(item)
    return filtered


async def find_results(
    request: FindRequest,
    settings: Settings,
    provider: SearchProvider | None,
) -> FindResponse:
    # Benchmark-provided test-site search takes precedence when present.
    if request.source and request.source.search_url:
        results = await _search_via_search_url(request, settings)
        results = _apply_freshness_filter(
            results,
            request.freshness.max_age_days if request.freshness else None,
        )
        return FindResponse(results=_dedupe_results(results, settings.benchmark_max_find_results))

    if provider is None:
        # No configured provider: keep direct-URL smoke-check fallback, but do not
        # silently treat a normal query as a successful empty search.
        reason = (
            "missing_api_key"
            if (settings.search_provider == "tavily" and settings.tavily_api_key is None)
            else "not_configured"
        )
        if _is_url_query(request.query):
            logger.info(
                "benchmark.search_provider_unavailable_url_fallback",
                provider=settings.search_provider,
                reason=reason,
            )
            results = _direct_url_query_results(request.query)
        else:
            logger.warning(
                "benchmark.search_provider_failed",
                provider=settings.search_provider,
                error_code="search_provider_not_configured",
                failure_category=reason,
            )
            raise BenchmarkEngineError("internal", "Search provider is not configured.")
    else:
        results = await _search_via_provider(request, settings, provider)
        # General fallback: if the query is a URL, return it directly (useful for smoke checks).
        if not results and _is_url_query(request.query):
            results = _direct_url_query_results(request.query)

    results = _apply_freshness_filter(
        results,
        request.freshness.max_age_days if request.freshness else None,
    )
    return FindResponse(results=_dedupe_results(results, settings.benchmark_max_find_results))
