"""Validation and normalization of user-submitted source URLs."""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

MAX_URL_LENGTH = 2048

_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_HOST_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")

_TRACKING_PARAMS = {
    "fbclid",
    "gclid",
    "gclsrc",
    "dclid",
    "gbraid",
    "wbraid",
    "msclkid",
    "twclid",
    "igshid",
    "mc_cid",
    "mc_eid",
    "mkt_tok",
    "vero_id",
    "oly_anon_id",
    "oly_enc_id",
    "_hsenc",
    "_hsmi",
    "_ga",
    "_gl",
    "yclid",
    "srsltid",
}
_TRACKING_PREFIXES = ("utm_",)


class SourceURLValidationError(ValueError):
    """Raised when a submitted URL is malformed or not an http(s) URL."""


@dataclass(frozen=True, slots=True)
class NormalizedSourceURL:
    """A validated URL in both its submitted and canonical forms."""

    original: str
    normalized: str
    hostname: str
    port: int
    domain: str
    is_https: bool


def _is_tracking_param(name: str) -> bool:
    lowered = name.lower()
    return lowered in _TRACKING_PARAMS or lowered.startswith(_TRACKING_PREFIXES)


def _normalize_host(raw_host: str) -> tuple[str, bool]:
    host = raw_host.strip().rstrip(".").lower()
    if not host:
        raise SourceURLValidationError("Enter a URL with a hostname.")

    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        return host, True

    try:
        ascii_host = host.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise SourceURLValidationError("The URL hostname is not valid.") from exc

    if len(ascii_host) > 253:
        raise SourceURLValidationError("The URL hostname is too long.")
    labels = ascii_host.split(".")
    if any(not _HOST_LABEL_RE.fullmatch(label) for label in labels):
        raise SourceURLValidationError("The URL hostname is not valid.")
    return ascii_host, False


def _display_domain(hostname: str, is_ip: bool) -> str:
    if is_ip:
        return hostname
    if hostname.startswith("www.") and hostname.count(".") >= 2:
        return hostname[4:]
    return hostname


def normalize_source_url(raw_url: str) -> NormalizedSourceURL:
    """Validate an http(s) URL and return its normalized, dedupe-safe form.

    The URL is not fetched here and DNS is not consulted. This function only
    performs pure syntax normalization, removing fragments and common tracking
    parameters and sorting query parameters for deterministic duplicate checks.
    """
    if not isinstance(raw_url, str):
        raise SourceURLValidationError("Enter a URL as text.")
    submitted = raw_url.strip()
    if not submitted:
        raise SourceURLValidationError("Enter a URL to fetch.")
    if len(submitted) > MAX_URL_LENGTH:
        raise SourceURLValidationError(f"URLs must be {MAX_URL_LENGTH} characters or fewer.")
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in submitted):
        raise SourceURLValidationError("The URL contains invalid control characters.")

    candidate = submitted
    if not _SCHEME_RE.match(candidate):
        if " " in candidate:
            raise SourceURLValidationError("Enter a valid URL, including https://.")
        candidate = f"https://{candidate}"

    try:
        parts = urlsplit(candidate)
    except ValueError as exc:
        raise SourceURLValidationError("Enter a valid URL.") from exc

    scheme = parts.scheme.lower()
    if scheme not in {"http", "https"}:
        raise SourceURLValidationError("Only http:// and https:// URLs are supported.")
    if not parts.netloc or not parts.hostname:
        raise SourceURLValidationError("Enter a URL with a hostname.")
    if parts.username is not None or parts.password is not None:
        raise SourceURLValidationError("URLs containing credentials are not supported.")

    try:
        port = parts.port
    except ValueError as exc:
        raise SourceURLValidationError("The URL port is not valid.") from exc
    if port is not None and not 1 <= port <= 65535:
        raise SourceURLValidationError("The URL port is not valid.")
    default_port = 443 if scheme == "https" else 80
    effective_port = port or default_port

    hostname, is_ip = _normalize_host(parts.hostname)
    netloc = f"[{hostname}]" if ":" in hostname else hostname
    if port is not None and port != default_port:
        netloc = f"{netloc}:{port}"

    path = parts.path or "/"
    if not path.startswith("/"):
        path = f"/{path}"

    query_items = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not _is_tracking_param(key)
    ]
    query = urlencode(sorted(query_items))

    normalized = urlunsplit((scheme, netloc, path, query, ""))
    if len(normalized) > MAX_URL_LENGTH:
        raise SourceURLValidationError(f"URLs must be {MAX_URL_LENGTH} characters or fewer.")

    return NormalizedSourceURL(
        original=submitted,
        normalized=normalized,
        hostname=hostname,
        port=effective_port,
        domain=_display_domain(hostname, is_ip),
        is_https=scheme == "https",
    )


def url_domain(url: str, *, fallback: str) -> str:
    """Return a display domain for an already-normalized URL, or ``fallback``."""
    try:
        return normalize_source_url(url).domain
    except SourceURLValidationError:
        return fallback
