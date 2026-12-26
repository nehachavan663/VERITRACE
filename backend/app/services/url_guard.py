"""SSRF protections for outbound source fetching.

Every request target is validated before a socket is opened. DNS is resolved
once per hop, all returned addresses are checked, and the HTTP client connects
to the validated IP literal while sending the original Host header and TLS SNI.
That pins the connection to the checked address and prevents DNS rebinding
between validation and connection.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable

AddressInfo = tuple[int, int, int, str, tuple[object, ...]]
Lookup = Callable[[str, int], Awaitable[list[AddressInfo]]]

_BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "ip6-localhost",
    "metadata",
    "metadata.google.internal",
    "metadata.goog",
    "instance-data",
    "instance-data.ec2.internal",
}
_BLOCKED_SUFFIXES = (
    ".localhost",
    ".local",
    ".localdomain",
    ".internal",
    ".intranet",
    ".corp",
    ".lan",
    ".home.arpa",
)
_BLOCKED_IPS = {
    ipaddress.ip_address("169.254.169.254"),  # AWS/GCP/Azure metadata
    ipaddress.ip_address("169.254.170.2"),  # ECS task metadata
    ipaddress.ip_address("100.100.100.200"),  # Alibaba Cloud metadata
    ipaddress.ip_address("fd00:ec2::254"),  # AWS IPv6 metadata
}
_NAT64_WELL_KNOWN_PREFIX = ipaddress.ip_network("64:ff9b::/96")


class URLSecurityError(Exception):
    """Raised when a target resolves to or names a non-public destination."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class URLResolutionError(Exception):
    """Raised when a hostname cannot be resolved to any address."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _nat64_embedded_ipv4(ip: ipaddress.IPv6Address) -> ipaddress.IPv4Address | None:
    """Return the embedded IPv4 for an RFC 6052 NAT64 well-known prefix address."""
    if ip in _NAT64_WELL_KNOWN_PREFIX:
        return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return None


def is_forbidden_ip(address: str | ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Return True when an address is not a public, globally routable unicast IP."""
    try:
        ip = ipaddress.ip_address(address) if isinstance(address, str) else address
    except ValueError:
        return True

    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        else:
            embedded_ipv4 = _nat64_embedded_ipv4(ip)
            if embedded_ipv4 is not None:
                # NAT64 addresses are reserved; allow only when the embedded IPv4 is
                # itself a permitted public address.
                return is_forbidden_ip(embedded_ipv4)

    if ip in _BLOCKED_IPS:
        return True
    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        return True
    return not ip.is_global


def validate_hostname(hostname: str) -> None:
    """Reject obviously internal hostnames before DNS is consulted."""
    host = hostname.strip().rstrip(".").lower()
    if not host:
        raise URLSecurityError("The URL does not contain a valid hostname.")
    if host in _BLOCKED_HOSTNAMES or host.endswith(_BLOCKED_SUFFIXES):
        raise URLSecurityError("Local and internal hostnames cannot be fetched.")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        if "." not in host:
            raise URLSecurityError("Local and internal hostnames cannot be fetched.") from None
        return
    if is_forbidden_ip(ip):
        raise URLSecurityError("Private, local, and reserved IP addresses cannot be fetched.")


async def _default_lookup(host: str, port: int) -> list[AddressInfo]:
    loop = asyncio.get_running_loop()
    results = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(results)


async def resolve_public_addresses(
    hostname: str,
    port: int,
    *,
    lookup: Lookup | None = None,
) -> tuple[str, ...]:
    """Resolve a hostname and return its validated public IP addresses.

    Every resolved address must be public. A hostname that resolves to a mix of
    public and private addresses is rejected. The returned IPs are used directly
    for the connection so the resolver cannot return a different address later.
    """
    validate_hostname(hostname)
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        return (hostname,)

    resolver = lookup or _default_lookup
    try:
        records = await resolver(hostname, port)
    except (OSError, UnicodeError) as exc:
        raise URLResolutionError("The website address could not be resolved.") from exc

    addresses: list[str] = []
    for record in records:
        sockaddr = record[4]
        if not sockaddr:
            continue
        raw_address = str(sockaddr[0])
        if is_forbidden_ip(raw_address):
            raise URLSecurityError(
                "This URL resolves to a private, local, or reserved network address "
                "and cannot be fetched."
            )
        if raw_address not in addresses:
            addresses.append(raw_address)
    if not addresses:
        raise URLResolutionError("The website address could not be resolved.")
    return tuple(addresses)
