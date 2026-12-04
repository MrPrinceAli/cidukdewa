"""Bounded, SSRF-safe HTTP GET shared by inspection and discovery.

Every hop (the first request and each redirect) is checked with
:func:`check_url_safe`, and the connection is *pinned* to the IP address that
passed the check. httpx would otherwise resolve the hostname a second time, so a
domain that answers with a public IP during the check and a private IP during the
request (DNS rebinding) could reach internal services. Pinning keeps TLS intact:
the original hostname is still sent as the ``Host`` header and as the TLS SNI
name, and the certificate is verified against it.
"""
from __future__ import annotations

import ipaddress
import time
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit

import httpx

from .ssrf import Resolver, SsrfBlockedError, check_url_safe, default_resolver


@dataclass
class FetchResult:
    url: str
    final_url: str
    status: int
    content_type: str
    content: bytes
    redirect_chain: list[dict] = field(default_factory=list)
    dns_summary: dict = field(default_factory=dict)
    # Response headers of the final hop (lower-case names), for fingerprinting.
    headers: dict = field(default_factory=dict)


def _prefer_ipv4(ips: tuple[str, ...]) -> list[str]:
    def is_v4(ip: str) -> bool:
        try:
            return ipaddress.ip_address(ip.strip("[]")).version == 4
        except ValueError:
            return False

    return sorted(ips, key=lambda ip: 0 if is_v4(ip) else 1)


def pin_request(url: str, ip: str) -> tuple[httpx.URL, dict, dict]:
    """Return (pinned_url, headers, extensions) that connect to ``ip`` for ``url``."""
    parsed = httpx.URL(url)
    host_ascii = parsed.raw_host.decode("ascii")
    pinned = parsed.copy_with(host=ip.strip("[]"))
    headers = {"Host": host_ascii}
    extensions = {"sni_hostname": host_ascii} if parsed.scheme == "https" else {}
    return pinned, headers, extensions


def safe_get(
    url: str,
    *,
    client: httpx.Client,
    max_redirects: int = 3,
    max_bytes: int = 5 * 1024 * 1024,
    deadline_seconds: float = 35.0,
    resolver: Resolver = default_resolver,
    redirect_chain: list[dict] | None = None,
    dns_summary: dict | None = None,
) -> FetchResult:
    """GET ``url`` following at most ``max_redirects`` safe redirects.

    ``redirect_chain`` and ``dns_summary`` may be passed in so callers keep the
    partial trace when an :class:`SsrfBlockedError` or timeout is raised.
    Raises SsrfBlockedError, TimeoutError, or httpx.HTTPError.
    """
    chain = redirect_chain if redirect_chain is not None else []
    dns = dns_summary if dns_summary is not None else {}
    started = time.monotonic()
    current = url

    for _hop in range(max_redirects + 1):
        verdict = check_url_safe(current, resolver)
        try:
            host = urlsplit(current).hostname
        except ValueError:
            host = None
        dns[str(host)] = list(verdict.resolved_ips)
        if not verdict.safe:
            raise SsrfBlockedError(verdict.reason or "Target tidak aman")
        if time.monotonic() - started > deadline_seconds:
            raise TimeoutError("Batas total waktu navigasi terlampaui")

        ip = _prefer_ipv4(verdict.resolved_ips)[0]
        pinned, headers, extensions = pin_request(current, ip)
        with client.stream(
            "GET", pinned, headers=headers, extensions=extensions, follow_redirects=False
        ) as resp:
            location = resp.headers.get("location")
            if resp.is_redirect and location:
                target = urljoin(current, location)
                chain.append({"from": current, "to": target, "status": resp.status_code})
                if len(chain) > max_redirects:
                    raise SsrfBlockedError("Batas redirect terlampaui")
                current = target
                continue

            chunks: list[bytes] = []
            total = 0
            for chunk in resp.iter_bytes():
                if time.monotonic() - started > deadline_seconds:
                    raise TimeoutError("Batas total waktu navigasi terlampaui")
                remaining = max_bytes - total
                if len(chunk) >= remaining:
                    chunks.append(chunk[: max(0, remaining)])
                    break
                chunks.append(chunk)
                total += len(chunk)
            return FetchResult(
                url=url,
                final_url=current,
                status=resp.status_code,
                content_type=resp.headers.get("content-type", ""),
                content=b"".join(chunks),
                redirect_chain=chain,
                dns_summary=dns,
                headers={k.lower(): v for k, v in resp.headers.items() if k.lower() != "set-cookie"},
            )

    raise SsrfBlockedError("Batas redirect terlampaui")
