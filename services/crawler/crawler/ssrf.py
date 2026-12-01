"""SSRF protection for the isolated crawler (PRD section 7.3).

The crawler must not be able to reach internal infrastructure even if the API
layer is bypassed. This module is deliberately self-contained so the worker can
be deployed and audited independently.
"""
from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from typing import Callable, Iterable
from urllib.parse import urlsplit

Resolver = Callable[[str], Iterable[str]]


class SsrfBlockedError(ValueError):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class SafetyVerdict:
    safe: bool
    reason: str | None
    resolved_ips: tuple[str, ...] = ()


def default_resolver(host: str) -> list[str]:
    return list({info[4][0] for info in socket.getaddrinfo(host, None)})


def is_forbidden_ip(ip: str) -> tuple[bool, str | None]:
    try:
        addr = ipaddress.ip_address(ip.strip("[]"))
    except ValueError:
        return True, f"IP tidak valid: {ip}"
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
    try:
        _, host = validate_scheme_and_host(url)
    except SsrfBlockedError as exc:
        return SafetyVerdict(False, exc.reason)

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
    except Exception as exc:
        return SafetyVerdict(False, f"Resolusi DNS gagal: {exc}")
    if not ips:
        return SafetyVerdict(False, "Hostname tidak dapat diresolusi")
    for ip in ips:
        forbidden, reason = is_forbidden_ip(ip)
        if forbidden:
            return SafetyVerdict(False, reason, ips)
    return SafetyVerdict(True, None, ips)
