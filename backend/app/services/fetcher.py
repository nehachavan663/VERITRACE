"""SSRF-safe asynchronous fetching of public webpages and PDFs."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from email.message import Message
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx2

from app.core.config import Settings
from app.models.source import SourceStatus
from app.services.source_url import (
    NormalizedSourceURL,
    SourceURLValidationError,
    normalize_source_url,
)
from app.services.url_guard import (
    URLResolutionError,
    URLSecurityError,
    resolve_public_addresses,
)

USER_AGENT = "VERITRACE-SourceFetcher/0.1 (citation verification; +https://veritrace.app)"

Resolver = Callable[[str, int], Awaitable[tuple[str, ...]]]
_REDIRECT_STATUSES = {301, 302, 303, 307, 308}


@dataclass(frozen=True, slots=True)
class FetchedDocument:
    """Raw response bytes from a validated, SSRF-safe fetch."""

    requested_url: str
    final_url: str
    content_type: str
    charset: str | None
    body: bytes


@dataclass(frozen=True, slots=True)
class _HopResponse:
    status_code: int
    headers: httpx2.Headers
    body: bytes


class FetchError(Exception):
    """A source fetch failure with a persisted status and user-facing message."""

    def __init__(
        self,
        status: SourceStatus,
        code: str,
        message: str,
        *,
        final_url: str | None = None,
        http_status: int | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.final_url = final_url
        self.http_status = http_status


def _host_header(url: NormalizedSourceURL) -> str:
    host = f"[{url.hostname}]" if ":" in url.hostname else url.hostname
    default_port = 443 if url.is_https else 80
    if url.port != default_port:
        return f"{host}:{url.port}"
    return host


def _pinned_url(url: NormalizedSourceURL, address: str) -> str:
    host = f"[{address}]" if ":" in address else address
    default_port = 443 if url.is_https else 80
    netloc = host if url.port == default_port else f"{host}:{url.port}"
    parts = urlsplit(url.normalized)
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, ""))


def _parse_content_type(header_value: str | None) -> tuple[str, str | None]:
    if not header_value:
        return "", None
    message = Message()
    message["content-type"] = header_value
    media_type = message.get_content_type().strip().lower()
    charset = message.get_content_charset()
    return media_type, charset.lower() if charset else None


def _http_error(status_code: int) -> FetchError:
    if status_code in (401, 407):
        return FetchError(
            SourceStatus.FAILED,
            "login_required",
            "This page requires a login and cannot be read publicly.",
            http_status=status_code,
        )
    if status_code == 402:
        return FetchError(
            SourceStatus.FAILED,
            "paywall_required",
            "This page is behind a paywall and cannot be read publicly.",
            http_status=status_code,
        )
    if status_code in (403, 451):
        return FetchError(
            SourceStatus.FAILED,
            "access_forbidden",
            f"The website refused access to this page (HTTP {status_code}).",
            http_status=status_code,
        )
    if status_code == 429:
        return FetchError(
            SourceStatus.FAILED,
            "rate_limited",
            "The website is rate limiting requests right now. Try again later.",
            http_status=status_code,
        )
    if status_code in (404, 410):
        return FetchError(
            SourceStatus.FAILED,
            "website_unavailable",
            f"The page could not be found (HTTP {status_code}).",
            http_status=status_code,
        )
    if status_code >= 500:
        return FetchError(
            SourceStatus.FAILED,
            "website_unavailable",
            f"The website returned a server error (HTTP {status_code}).",
            http_status=status_code,
        )
    return FetchError(
        SourceStatus.FAILED,
        "http_error",
        f"The website rejected the request (HTTP {status_code}).",
        http_status=status_code,
    )


async def _request_with_transport(
    *,
    url: NormalizedSourceURL,
    address: str,
    settings: Settings,
    transport: httpx2.AsyncBaseTransport | None,
) -> _HopResponse:
    timeout = httpx2.Timeout(
        connect=settings.source_fetch_connect_timeout_seconds,
        read=settings.source_fetch_read_timeout_seconds,
        write=settings.source_fetch_connect_timeout_seconds,
        pool=settings.source_fetch_connect_timeout_seconds,
    )
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.1",
        "Accept-Language": "en;q=0.8",
        "Host": _host_header(url),
    }
    extensions: dict[str, object] = {}
    if url.is_https:
        # TLS verification and SNI use the real hostname even though the socket
        # connects to the pre-validated IP literal.
        extensions["sni_hostname"] = url.hostname

    owned_transport: httpx2.AsyncHTTPTransport | None = None
    if transport is None:
        owned_transport = httpx2.AsyncHTTPTransport(
            verify=True,
            trust_env=False,
            retries=0,
            http2=False,
        )
    active_transport = transport or owned_transport
    assert active_transport is not None

    async with (
        httpx2.AsyncClient(
            transport=active_transport,
            follow_redirects=False,
            trust_env=False,
            timeout=timeout,
        ) as client,
        client.stream(
            "GET",
            _pinned_url(url, address),
            headers=headers,
            extensions=extensions,
        ) as response,
    ):
        status_code = response.status_code
        response_headers = response.headers
        if status_code in _REDIRECT_STATUSES or not 200 <= status_code < 300:
            return _HopResponse(status_code, response_headers, b"")

        raw_length = response_headers.get("content-length")
        if raw_length:
            try:
                declared_length = int(raw_length)
            except ValueError:
                declared_length = 0
            if declared_length > settings.source_max_response_bytes:
                raise FetchError(
                    SourceStatus.FAILED,
                    "response_too_large",
                    "The source is larger than the maximum size VERITRACE will fetch.",
                )

        body = bytearray()
        async for chunk in response.aiter_bytes():
            body.extend(chunk)
            if len(body) > settings.source_max_response_bytes:
                raise FetchError(
                    SourceStatus.FAILED,
                    "response_too_large",
                    "The source is larger than the maximum size VERITRACE will fetch.",
                )
        return _HopResponse(status_code, response_headers, bytes(body))


async def fetch_source(
    url: NormalizedSourceURL,
    settings: Settings,
    *,
    resolver: Resolver = resolve_public_addresses,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> FetchedDocument:
    """Fetch a normalized URL, validating DNS and every redirect hop.

    The client never follows redirects automatically. Each hop is normalized,
    re-resolved, checked against the SSRF block-list, and connected to by IP
    literal. Total time, response size, and redirect count are bounded.
    """
    try:
        async with asyncio.timeout(settings.source_fetch_total_timeout_seconds):
            current = url
            redirects = 0
            while True:
                try:
                    addresses = await resolver(current.hostname, current.port)
                except URLSecurityError as exc:
                    raise FetchError(
                        SourceStatus.BLOCKED,
                        "security_rejected",
                        exc.message,
                        final_url=current.normalized,
                    ) from exc
                except URLResolutionError as exc:
                    raise FetchError(
                        SourceStatus.FAILED,
                        "website_unavailable",
                        exc.message,
                        final_url=current.normalized,
                    ) from exc

                response: _HopResponse | None = None
                last_error: httpx2.TransportError | None = None
                for address in addresses:
                    try:
                        response = await _request_with_transport(
                            url=current,
                            address=address,
                            settings=settings,
                            transport=transport,
                        )
                        break
                    except httpx2.TimeoutException:
                        raise FetchError(
                            SourceStatus.FAILED,
                            "timeout",
                            "The website took too long to respond.",
                            final_url=current.normalized,
                        ) from None
                    except httpx2.TransportError as exc:
                        last_error = exc
                        continue
                if response is None:
                    raise FetchError(
                        SourceStatus.FAILED,
                        "website_unavailable",
                        "The website could not be reached.",
                        final_url=current.normalized,
                    ) from last_error

                if response.status_code in _REDIRECT_STATUSES:
                    location = response.headers.get("location")
                    if not location:
                        raise FetchError(
                            SourceStatus.FAILED,
                            "website_unavailable",
                            "The website sent an incomplete redirect.",
                            final_url=current.normalized,
                        )
                    if redirects >= settings.source_max_redirects:
                        raise FetchError(
                            SourceStatus.FAILED,
                            "too_many_redirects",
                            "The website redirected too many times.",
                            final_url=current.normalized,
                        )
                    redirects += 1
                    target_raw = urljoin(current.normalized, location.strip())
                    try:
                        current = normalize_source_url(target_raw)
                    except SourceURLValidationError as exc:
                        raise FetchError(
                            SourceStatus.BLOCKED,
                            "security_rejected",
                            "The redirect target is not a supported http(s) URL.",
                            final_url=current.normalized,
                        ) from exc
                    continue

                if not 200 <= response.status_code < 300:
                    error = _http_error(response.status_code)
                    error.final_url = current.normalized
                    raise error

                content_type, charset = _parse_content_type(response.headers.get("content-type"))
                return FetchedDocument(
                    requested_url=url.normalized,
                    final_url=current.normalized,
                    content_type=content_type,
                    charset=charset,
                    body=response.body,
                )
    except TimeoutError:
        raise FetchError(
            SourceStatus.FAILED,
            "timeout",
            "The website took too long to respond.",
            final_url=url.normalized,
        ) from None
