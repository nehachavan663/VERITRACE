"""Unit tests for the SSRF-pinned asynchronous fetcher."""

from __future__ import annotations

import httpx2
import pytest

from app.core.config import Settings
from app.models.source import SourceStatus
from app.services.fetcher import FetchError, fetch_source
from app.services.source_url import normalize_source_url
from app.services.url_guard import URLResolutionError, URLSecurityError

PUBLIC_IP = "93.184.216.34"
SECOND_IP = "93.184.216.35"


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "jwt_secret_key": "fetcher-test-secret-0123456789abcdef0123456789abcdef",
        "source_fetch_total_timeout_seconds": 5.0,
        "source_fetch_connect_timeout_seconds": 1.0,
        "source_fetch_read_timeout_seconds": 1.0,
        "source_max_response_bytes": 1_024,
        "source_max_redirects": 2,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


async def public_resolver(host: str, port: int) -> tuple[str, ...]:
    if host == "example.com":
        return (PUBLIC_IP,)
    if host == "other.example":
        return (SECOND_IP,)
    raise URLResolutionError("The website address could not be resolved.")


async def test_fetches_successfully_by_pinned_ip_with_host_header_and_sni() -> None:
    captured: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.append(request)
        return httpx2.Response(
            200,
            headers={"Content-Type": "text/html; charset=utf-8"},
            content=b"<html><body>Readable</body></html>",
        )

    url = normalize_source_url("https://example.com/article?utm_source=test")
    document = await fetch_source(
        url,
        make_settings(),
        resolver=public_resolver,
        transport=httpx2.MockTransport(handler),
    )

    assert document.requested_url == "https://example.com/article"
    assert document.final_url == "https://example.com/article"
    assert document.content_type == "text/html"
    assert document.charset == "utf-8"
    assert document.body == b"<html><body>Readable</body></html>"
    assert len(captured) == 1
    request = captured[0]
    assert request.url.host == PUBLIC_IP
    assert request.url.scheme == "https"
    assert request.headers["host"] == "example.com"
    assert "VERITRACE" in request.headers["user-agent"]
    assert request.headers["accept"].startswith("text/html")
    assert request.extensions.get("sni_hostname") == "example.com"


async def test_preserves_non_default_port_in_pinned_url_and_host_header() -> None:
    captured: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.append(request)
        return httpx2.Response(200, headers={"Content-Type": "text/html"}, content=b"ok")

    await fetch_source(
        normalize_source_url("http://example.com:8080/path"),
        make_settings(),
        resolver=public_resolver,
        transport=httpx2.MockTransport(handler),
    )

    assert captured[0].url.host == PUBLIC_IP
    assert captured[0].url.port == 8080
    assert captured[0].headers["host"] == "example.com:8080"
    assert "sni_hostname" not in captured[0].extensions


async def test_follows_redirects_and_revalidates_each_hop() -> None:
    captured: list[httpx2.Request] = []
    resolver_calls: list[str] = []

    async def resolver(host: str, port: int) -> tuple[str, ...]:
        resolver_calls.append(host)
        return await public_resolver(host, port)

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.append(request)
        if request.url.path == "/start":
            return httpx2.Response(
                301,
                headers={"Location": "https://other.example/final?utm_source=tracking"},
            )
        return httpx2.Response(200, headers={"Content-Type": "application/pdf"}, content=b"%PDF-")

    document = await fetch_source(
        normalize_source_url("https://example.com/start"),
        make_settings(),
        resolver=resolver,
        transport=httpx2.MockTransport(handler),
    )

    assert document.final_url == "https://other.example/final"
    assert document.requested_url == "https://example.com/start"
    assert [call for call in resolver_calls] == ["example.com", "other.example"]
    assert [request.url.host for request in captured] == [PUBLIC_IP, SECOND_IP]
    assert captured[1].headers["host"] == "other.example"


async def test_redirect_chain_limit_returns_clear_failure() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(302, headers={"Location": "https://example.com/loop"})

    with pytest.raises(FetchError) as caught:
        await fetch_source(
            normalize_source_url("https://example.com/loop"),
            make_settings(source_max_redirects=2),
            resolver=public_resolver,
            transport=httpx2.MockTransport(handler),
        )

    assert caught.value.status is SourceStatus.FAILED
    assert caught.value.code == "too_many_redirects"


async def test_redirect_to_metadata_ip_is_blocked_before_second_request() -> None:
    calls = 0

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal calls
        calls += 1
        return httpx2.Response(
            302,
            headers={"Location": "http://169.254.169.254/latest/meta-data/"},
        )

    with pytest.raises(FetchError) as caught:
        await fetch_source(
            normalize_source_url("https://example.com/start"),
            make_settings(),
            transport=httpx2.MockTransport(handler),
        )

    assert calls == 1
    assert caught.value.status is SourceStatus.BLOCKED
    assert caught.value.code == "security_rejected"


async def test_redirect_to_private_hostname_and_unsupported_scheme_are_blocked() -> None:
    async def resolver(host: str, port: int) -> tuple[str, ...]:
        if host == "internal.example":
            raise URLSecurityError(
                "This URL resolves to a private, local, or reserved network address."
            )
        return await public_resolver(host, port)

    def private_handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(302, headers={"Location": "https://internal.example/admin"})

    with pytest.raises(FetchError) as private_error:
        await fetch_source(
            normalize_source_url("https://example.com/start"),
            make_settings(),
            resolver=resolver,
            transport=httpx2.MockTransport(private_handler),
        )
    assert private_error.value.status is SourceStatus.BLOCKED
    assert private_error.value.code == "security_rejected"

    def scheme_handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(302, headers={"Location": "ftp://example.com/file"})

    with pytest.raises(FetchError) as scheme_error:
        await fetch_source(
            normalize_source_url("https://example.com/start"),
            make_settings(),
            resolver=public_resolver,
            transport=httpx2.MockTransport(scheme_handler),
        )
    assert scheme_error.value.status is SourceStatus.BLOCKED
    assert scheme_error.value.code == "security_rejected"


async def test_redirect_without_location_fails_safely() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(302)

    with pytest.raises(FetchError) as caught:
        await fetch_source(
            normalize_source_url("https://example.com/start"),
            make_settings(),
            resolver=public_resolver,
            transport=httpx2.MockTransport(handler),
        )
    assert caught.value.code == "website_unavailable"


@pytest.mark.parametrize(
    ("status_code", "code"),
    [
        (401, "login_required"),
        (402, "paywall_required"),
        (403, "access_forbidden"),
        (407, "login_required"),
        (404, "website_unavailable"),
        (410, "website_unavailable"),
        (429, "rate_limited"),
        (451, "access_forbidden"),
        (500, "website_unavailable"),
        (503, "website_unavailable"),
        (418, "http_error"),
    ],
)
async def test_http_errors_map_to_specific_failure_codes(status_code: int, code: str) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(status_code, content=b"error")

    with pytest.raises(FetchError) as caught:
        await fetch_source(
            normalize_source_url("https://example.com/page"),
            make_settings(),
            resolver=public_resolver,
            transport=httpx2.MockTransport(handler),
        )

    assert caught.value.status is SourceStatus.FAILED
    assert caught.value.code == code
    assert caught.value.message
    assert "Traceback" not in caught.value.message


async def test_response_size_limit_applies_to_declared_and_streamed_bytes() -> None:
    def declared_handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            headers={"Content-Type": "text/html", "Content-Length": "5000"},
            content=b"short",
        )

    with pytest.raises(FetchError) as declared:
        await fetch_source(
            normalize_source_url("https://example.com/big"),
            make_settings(source_max_response_bytes=1024),
            resolver=public_resolver,
            transport=httpx2.MockTransport(declared_handler),
        )
    assert declared.value.code == "response_too_large"

    def streamed_handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            headers={"Content-Type": "text/html"},
            content=b"a" * 1025,
        )

    with pytest.raises(FetchError) as streamed:
        await fetch_source(
            normalize_source_url("https://example.com/big"),
            make_settings(source_max_response_bytes=1024),
            resolver=public_resolver,
            transport=httpx2.MockTransport(streamed_handler),
        )
    assert streamed.value.code == "response_too_large"


async def test_timeout_and_connection_errors_are_reported_clearly() -> None:
    def timeout_handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("timed out")

    with pytest.raises(FetchError) as timeout:
        await fetch_source(
            normalize_source_url("https://example.com/slow"),
            make_settings(),
            resolver=public_resolver,
            transport=httpx2.MockTransport(timeout_handler),
        )
    assert timeout.value.code == "timeout"

    def refused_handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("connection refused")

    with pytest.raises(FetchError) as refused:
        await fetch_source(
            normalize_source_url("https://example.com/down"),
            make_settings(),
            resolver=public_resolver,
            transport=httpx2.MockTransport(refused_handler),
        )
    assert refused.value.code == "website_unavailable"


async def test_resolver_failures_distinguish_safety_from_unavailability() -> None:
    async def blocked(host: str, port: int) -> tuple[str, ...]:
        raise URLSecurityError("blocked address")

    async def missing(host: str, port: int) -> tuple[str, ...]:
        raise URLResolutionError("not found")

    for resolver, status, code in (
        (blocked, SourceStatus.BLOCKED, "security_rejected"),
        (missing, SourceStatus.FAILED, "website_unavailable"),
    ):
        with pytest.raises(FetchError) as caught:
            await fetch_source(
                normalize_source_url("https://example.com/"),
                make_settings(),
                resolver=resolver,
                transport=httpx2.MockTransport(lambda request: httpx2.Response(200)),
            )
        assert caught.value.status is status
        assert caught.value.code == code


async def test_connection_falls_back_to_next_validated_address() -> None:
    attempts: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        attempts.append(request.url.host or "")
        if request.url.host == PUBLIC_IP:
            raise httpx2.ConnectError("first address unavailable")
        return httpx2.Response(200, headers={"Content-Type": "text/html"}, content=b"ok")

    async def resolver(host: str, port: int) -> tuple[str, ...]:
        return (PUBLIC_IP, SECOND_IP)

    document = await fetch_source(
        normalize_source_url("https://example.com/"),
        make_settings(),
        resolver=resolver,
        transport=httpx2.MockTransport(handler),
    )
    assert document.body == b"ok"
    assert attempts == [PUBLIC_IP, SECOND_IP]


async def test_fetches_when_dns_returns_nat64_public_and_ipv4() -> None:
    captured: list[httpx2.Request] = []

    async def resolver(host: str, port: int) -> tuple[str, ...]:
        return ("64:ff9b::c000:42a1", PUBLIC_IP)

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.append(request)
        return httpx2.Response(
            200,
            headers={"Content-Type": "text/html; charset=utf-8"},
            content=b"<html><body>NASA</body></html>",
        )

    document = await fetch_source(
        normalize_source_url("https://science.nasa.gov/solar-system/jupiter/"),
        make_settings(),
        resolver=resolver,
        transport=httpx2.MockTransport(handler),
    )

    assert document.final_url == "https://science.nasa.gov/solar-system/jupiter/"
    assert document.body == b"<html><body>NASA</body></html>"
    # Fetcher tries validated addresses in order; first is NAT64.
    assert captured[0].url.host == "64:ff9b::c000:42a1"
