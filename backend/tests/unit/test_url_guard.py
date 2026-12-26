"""Unit tests for SSRF host and IP validation."""

import socket

import pytest

from app.services.url_guard import (
    URLResolutionError,
    URLSecurityError,
    is_forbidden_ip,
    resolve_public_addresses,
    validate_hostname,
)


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "127.1.2.3",
        "10.0.0.5",
        "172.16.4.2",
        "192.168.1.10",
        "169.254.169.254",
        "169.254.170.2",
        "100.64.0.1",
        "100.100.100.200",
        "0.0.0.0",
        "224.0.0.1",
        "198.18.0.1",
        "::1",
        "::",
        "fc00::1",
        "fd00:ec2::254",
        "fe80::1",
        "::ffff:127.0.0.1",
        "::ffff:10.0.0.1",
        "2001:db8::1",
    ],
)
def test_forbidden_ip_blocks_local_private_reserved_and_metadata(address: str) -> None:
    assert is_forbidden_ip(address) is True


@pytest.mark.parametrize(
    "address",
    [
        "93.184.216.34",
        "8.8.8.8",
        "1.1.1.1",
        "2606:4700:4700::1111",
    ],
)
def test_public_addresses_are_allowed(address: str) -> None:
    assert is_forbidden_ip(address) is False


@pytest.mark.parametrize(
    "hostname",
    [
        "localhost",
        "LOCALHOST.",
        "api.localhost",
        "service.local",
        "metadata.google.internal",
        "printer.internal",
        "router.lan",
        "intranet",
        "127.0.0.1",
        "10.0.0.1",
        "169.254.169.254",
        "::1",
        "fd00:ec2::254",
    ],
)
def test_validate_hostname_rejects_internal_targets(hostname: str) -> None:
    with pytest.raises(URLSecurityError):
        validate_hostname(hostname)


@pytest.mark.parametrize("hostname", ["example.com", "www.bbc.co.uk", "93.184.216.34"])
def test_validate_hostname_accepts_public_targets(hostname: str) -> None:
    validate_hostname(hostname)


def _record(address: str) -> tuple[int, int, int, str, tuple[object, ...]]:
    return (socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443))


async def test_resolve_public_addresses_returns_deduplicated_validated_ips() -> None:
    async def lookup(host: str, port: int) -> list[tuple[int, int, int, str, tuple[object, ...]]]:
        return [_record("93.184.216.34"), _record("93.184.216.34")]

    assert await resolve_public_addresses("example.com", 443, lookup=lookup) == ("93.184.216.34",)


async def test_resolve_rejects_mixed_private_and_public_answers() -> None:
    async def lookup(host: str, port: int) -> list[tuple[int, int, int, str, tuple[object, ...]]]:
        return [_record("93.184.216.34"), _record("10.0.0.8")]

    with pytest.raises(URLSecurityError, match="private"):
        await resolve_public_addresses("rebind.example", 443, lookup=lookup)


async def test_resolve_rejects_resolution_failures_and_empty_answers() -> None:
    async def failing(host: str, port: int) -> list[tuple[int, int, int, str, tuple[object, ...]]]:
        raise OSError("NXDOMAIN")

    async def empty(host: str, port: int) -> list[tuple[int, int, int, str, tuple[object, ...]]]:
        return []

    with pytest.raises(URLResolutionError):
        await resolve_public_addresses("missing.example", 443, lookup=failing)
    with pytest.raises(URLResolutionError):
        await resolve_public_addresses("empty.example", 443, lookup=empty)


async def test_ip_literals_do_not_require_dns() -> None:
    assert await resolve_public_addresses("93.184.216.34", 443) == ("93.184.216.34",)
    with pytest.raises(URLSecurityError):
        await resolve_public_addresses("169.254.169.254", 80)


def test_nat64_public_embedded_ipv4_is_allowed() -> None:
    # RFC 6052 well-known prefix embedding a public IPv4 (NASA case).
    assert is_forbidden_ip("64:ff9b::c000:42a1") is False


@pytest.mark.parametrize(
    "address",
    [
        "64:ff9b::7f00:1",  # 127.0.0.1
        "64:ff9b::a00:1",  # 10.0.0.1
        "64:ff9b::c0a8:1",  # 192.168.0.1
        "64:ff9b::a9fe:a9fe",  # 169.254.169.254 metadata
        "64:ff9b::6440:1",  # 100.64.0.1
        "64:ff9b::e000:1",  # 224.0.0.1 multicast
        "64:ff9b::0",  # 0.0.0.0 unspecified
    ],
)
def test_nat64_forbidden_embedded_ipv4_is_blocked(address: str) -> None:
    assert is_forbidden_ip(address) is True


async def test_resolve_accepts_nat64_public_plus_public_ipv4() -> None:
    async def lookup(host: str, port: int) -> list[tuple[int, int, int, str, tuple[object, ...]]]:
        return [
            (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("64:ff9b::c000:42a1", 443, 0, 0)),
            _record("192.0.66.161"),
        ]

    assert await resolve_public_addresses("science.nasa.gov", 443, lookup=lookup) == (
        "64:ff9b::c000:42a1",
        "192.0.66.161",
    )


async def test_resolve_rejects_nat64_with_private_embedded_ipv4() -> None:
    async def lookup(host: str, port: int) -> list[tuple[int, int, int, str, tuple[object, ...]]]:
        return [
            (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("64:ff9b::7f00:1", 443, 0, 0)),
            _record("93.184.216.34"),
        ]

    with pytest.raises(URLSecurityError, match="private"):
        await resolve_public_addresses("evil.example", 443, lookup=lookup)
