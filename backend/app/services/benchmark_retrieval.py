"""Benchmark retrieval engine for /find, /inspect, and /open.

This module reuses existing URL normalization, SSRF-safe fetching, extraction,
and chunking services. It keeps benchmark-specific behavior isolated from the
authenticated product API.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal, cast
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
                    tokens=_estimate_tokens(piece),
                    content=piece,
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
    try:
        document = await fetch_source(
            normalize_source_url(normalized),
            settings,
        )
    except FetchError as exc:
        if exc.status == SourceStatus.BLOCKED:
            raise BenchmarkEngineError("blocked", exc.message) from exc
        if exc.code in {"website_unavailable", "http_error"} and "404" in exc.message:
            raise BenchmarkEngineError("not_found", exc.message) from exc
        # Return a page-level warning path for inspect/open callers by raising; caller maps.
        raise BenchmarkEngineError("internal", exc.message) from exc
    except Exception as exc:
        logger.warning("benchmark.fetch_failed", error_type=type(exc).__name__)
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
    return LoadedPage(
        normalized_url=normalized,
        final_url=document.final_url,
        title=extracted.title,
        date=page_date,
        content_type=extracted.content_type,
        text=extracted.text,
        slices=slices,
        warnings=tuple(warnings),
    )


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


async def _search_via_provider(
    request: FindRequest,
    settings: Settings,
    provider: SearchProvider | None,
) -> list[FindResult]:
    if provider is None:
        return []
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
        logger.warning("benchmark.search_provider_error", code=exc.code)
        return []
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

    # Do not forward account credentials by default; benchmark spec is undocumented.
    # We only keep them isolated and unused to avoid leaking to unrelated domains.
    last_error: Exception | None = None
    for candidate_url in candidates:
        try:
            normalized = normalize_source_url(candidate_url)
            doc = await fetch_source(normalized, settings)
            body_text = doc.body.decode(doc.charset or "utf-8", errors="replace")
        except Exception as exc:
            last_error = exc
            continue

        # JSON path
        try:
            payload = json.loads(body_text)
        except Exception:
            payload = None
        if payload is not None:
            parsed = _parse_search_payload(payload, base_url=doc.final_url)
            if parsed:
                return _dedupe_results(parsed, settings.benchmark_max_find_results)

        # HTML path
        parsed_html = _parse_search_html(body_text, base_url=doc.final_url)
        if parsed_html:
            return _dedupe_results(parsed_html, settings.benchmark_max_find_results)

    if last_error is not None:
        logger.warning("benchmark.search_url_failed", error_type=type(last_error).__name__)
    return []


def _parse_search_payload(payload: Any, *, base_url: str) -> list[FindResult]:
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
        return []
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
    cutoff = datetime.now(UTC).date().toordinal() - max_age_days
    filtered: list[FindResult] = []
    for item in results:
        if item.date is None:
            filtered.append(item)
            continue
        try:
            d = datetime.fromisoformat(item.date).date().toordinal()
        except ValueError:
            filtered.append(item)
            continue
        if d >= cutoff:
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

    results = await _search_via_provider(request, settings, provider)

    # General fallback: if the query is a URL, return it directly (useful for smoke checks).
    if not results and _is_url_query(request.query):
        try:
            normalized = normalize_source_url(request.query).normalized
        except SourceURLValidationError:
            normalized = None
        if normalized:
            results = [
                FindResult(
                    url=normalized,
                    title=_title_from_url(normalized),
                    date=None,
                    trust=0.5,
                    why=_trim_why(f"Direct URL query: {normalized}", 300),
                )
            ]

    # If no provider configured and query is not a URL, try to return empty rather than error.
    results = _apply_freshness_filter(
        results,
        request.freshness.max_age_days if request.freshness else None,
    )
    return FindResponse(results=_dedupe_results(results, settings.benchmark_max_find_results))
