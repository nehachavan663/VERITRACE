"""Unit tests for URL validation and normalization."""

import pytest

from app.services.source_url import (
    SourceURLValidationError,
    normalize_source_url,
    url_domain,
)


def test_normalizes_host_case_default_port_tracking_and_fragment() -> None:
    result = normalize_source_url(
        "  HTTPS://Example.COM:443/a/b?utm_source=news&b=2&a=1&fbclid=xyz#section  "
    )

    assert (
        result.original == "HTTPS://Example.COM:443/a/b?utm_source=news&b=2&a=1&fbclid=xyz#section"
    )
    assert result.normalized == "https://example.com/a/b?a=1&b=2"
    assert result.hostname == "example.com"
    assert result.domain == "example.com"
    assert result.port == 443
    assert result.is_https is True


def test_keeps_non_default_port_and_path() -> None:
    result = normalize_source_url("http://example.com:8080/report?id=7")

    assert result.normalized == "http://example.com:8080/report?id=7"
    assert result.port == 8080
    assert result.domain == "example.com"


def test_empty_path_becomes_slash_and_default_http_port_is_implicit() -> None:
    result = normalize_source_url("http://example.com:80")

    assert result.normalized == "http://example.com/"
    assert result.port == 80
    assert result.is_https is False


def test_bare_domain_defaults_to_https() -> None:
    result = normalize_source_url("example.com/research")

    assert result.normalized == "https://example.com/research"
    assert result.original == "example.com/research"


def test_strips_www_for_display_domain_but_keeps_hostname() -> None:
    result = normalize_source_url("https://www.example.co.uk/story")

    assert result.hostname == "www.example.co.uk"
    assert result.domain == "example.co.uk"


def test_idna_hostname_is_punycoded() -> None:
    result = normalize_source_url("https://bücher.example/artikel")

    assert result.normalized == "https://xn--bcher-kva.example/artikel"
    assert result.hostname == "xn--bcher-kva.example"


def test_ipv6_literal_is_bracketed() -> None:
    result = normalize_source_url("https://[2606:4700:4700::1111]:443/dns")

    assert result.normalized == "https://[2606:4700:4700::1111]/dns"
    assert result.domain == "2606:4700:4700::1111"


def test_tracking_parameters_are_removed_but_meaningful_parameters_remain() -> None:
    result = normalize_source_url(
        "https://example.com/page?UTM_Campaign=x&ref=paper&_hsenc=abc&page=2&gclid=z"
    )

    assert result.normalized == "https://example.com/page?page=2&ref=paper"


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("", "Enter a URL to fetch."),
        ("   ", "Enter a URL to fetch."),
        ("ftp://example.com/file", "Only http:// and https:// URLs are supported."),
        ("javascript:alert(1)", "Only http:// and https:// URLs are supported."),
        ("file:///etc/passwd", "Only http:// and https:// URLs are supported."),
        ("data:text/html,hello", "Only http:// and https:// URLs are supported."),
        ("https://user:pass@example.com/", "URLs containing credentials are not supported."),
        ("https:///missing-host", "Enter a URL with a hostname."),
        ("https://example.com:99999/", "The URL port is not valid."),
        ("https://bad host.com/", "The URL hostname is not valid."),
        ("https://exa\nmple.com/", "The URL contains invalid control characters."),
    ],
)
def test_rejects_invalid_and_unsupported_urls(raw: str, message: str) -> None:
    with pytest.raises(SourceURLValidationError, match=message):
        normalize_source_url(raw)


def test_rejects_overlong_url() -> None:
    with pytest.raises(SourceURLValidationError, match="2048"):
        normalize_source_url("https://example.com/" + "a" * 2100)


def test_rejects_invalid_hostname_labels() -> None:
    with pytest.raises(SourceURLValidationError, match="hostname is not valid"):
        normalize_source_url("https://-bad.example.com/")


def test_url_domain_returns_fallback_for_invalid_url() -> None:
    assert url_domain("https://www.example.com/a", fallback="fallback.example") == "example.com"
    assert url_domain("ftp://bad.example", fallback="fallback.example") == "fallback.example"
