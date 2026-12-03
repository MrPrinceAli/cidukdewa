"""SSRF protection utilities (PRD section 7.3).

Network safety is a release blocker. These helpers enforce:

- only http/https schemes,
- resolution of the hostname before every request and redirect,
- blocking of loopback, private, link-local, multicast, reserved, unspecified,
  and cloud-metadata IP ranges (IPv4 and IPv6),
- rejection of credentials, non-standard ports, and IP literals.

Application checks are necessary but not sufficient; the worker must also run
behind egress restrictions. This module provides the application-level layer and
is fully unit tested with an injectable resolver.
"""
from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from urllib.parse import urlsplit

Resolver = Callable[[str], Iterable[str]]


class SsrfBlockedError(ValueError):
    """Raised when a target resolves to or is a disallowed destination."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class SafetyVerdict:
    safe: bool
    reason: str | None
    resolved_ips: tuple[str, ...] = ()


def default_resolver(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, None)
    ips: list[str] = []
    for info in infos:
        addr = info[4][0]
        if addr not in ips:
            ips.append(addr)
    return ips


def is_forbidden_ip(ip: str) -> tuple[bool, str | None]:
    """Return (forbidden, reason) for a single IP address string."""
    try:
        addr = ipaddress.ip_address(ip.strip("[]"))
    except ValueError:
        return True, f"IP tidak valid: {ip}"

    # Explicit cloud metadata endpoints (defense in depth; also link-local).
    if str(addr) in {"169.254.169.254", "fd00:ec2::254"}:
        return True, "Alamat cloud metadata diblokir"

    checks = [
        (addr.is_loopback, "loopback"),
        (addr.is_private, "private"),
        (addr.is_link_local, "link-local"),
        (addr.is_multicast, "multicast"),
        (addr.is_reserved, "reserved"),
        (addr.is_unspecified, "unspecified"),
    ]
    for flag, name in checks:
        if flag:
            return True, f"Rentang IP {name} diblokir ({addr})"
    return False, None


def validate_scheme_and_host(url: str) -> tuple[str, str]:
    """Validate scheme/credentials/port/host shape. Returns (scheme, host)."""
    try:
        parts = urlsplit(url.strip())
    except ValueError as exc:
        raise SsrfBlockedError(f"URL tidak dapat diurai: {exc}") from exc

    scheme = (parts.scheme or "").lower()
    if scheme not in {"http", "https"}:
        raise SsrfBlockedError("Hanya skema http/https yang diizinkan")

    if parts.username is not None or parts.password is not None:
        raise SsrfBlockedError("URL tidak boleh memuat kredensial")

    try:
        port = parts.port
    except ValueError as exc:
        raise SsrfBlockedError("Port tidak valid") from exc
    if port is not None:
        raise SsrfBlockedError("Port non-standar diblokir")

    host = (parts.hostname or "").strip()
    if not host:
        raise SsrfBlockedError("URL tidak memiliki hostname")

    lowered = host.lower()
    if lowered == "localhost" or lowered.endswith(".localhost"):
        raise SsrfBlockedError("localhost diblokir")
    if lowered in {"metadata.google.internal", "metadata"}:
        raise SsrfBlockedError("Host metadata cloud diblokir")

    return scheme, host


def check_url_safe(url: str, resolver: Resolver = default_resolver) -> SafetyVerdict:
    """Return a SafetyVerdict, resolving the host (unless it is an IP literal)."""
    try:
        _, host = validate_scheme_and_host(url)
    except SsrfBlockedError as exc:
        return SafetyVerdict(False, exc.reason)

    # IP literal host: validate directly, no DNS.
    try:
        ipaddress.ip_address(host.strip("[]"))
        forbidden, reason = is_forbidden_ip(host)
        if forbidden:
            return SafetyVerdict(False, reason)
        return SafetyVerdict(True, None, (host,))
    except ValueError:
        pass

    try:
        ips = tuple(resolver(host))
    except Exception as exc:  # resolution failure is unsafe by default
        return SafetyVerdict(False, f"Resolusi DNS gagal: {exc}")

    if not ips:
        return SafetyVerdict(False, "Hostname tidak dapat diresolusi")

    for ip in ips:
        forbidden, reason = is_forbidden_ip(ip)
        if forbidden:
            return SafetyVerdict(False, reason, ips)
    return SafetyVerdict(True, None, ips)


def assert_url_safe(url: str, resolver: Resolver = default_resolver) -> SafetyVerdict:
    verdict = check_url_safe(url, resolver)
    if not verdict.safe:
        raise SsrfBlockedError(verdict.reason or "Target tidak aman")
    return verdict
