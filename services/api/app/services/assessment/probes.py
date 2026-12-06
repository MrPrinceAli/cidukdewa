"""Bounded, scope-limited HTTP probing for the assessment module.

Differences from :mod:`app.security.safe_fetch`:

* every redirect target is re-checked against the engagement scope; a redirect
  that leaves scope is reported, never followed;
* the response body is kept in memory with a hard cap and is never persisted
  verbatim by the engine;
* ``Set-Cookie`` is preserved as a list so cookie flags can be assessed (the
  generic inspection fetcher strips it).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from urllib.parse import urljoin

import httpx

from ...security.safe_fetch import _prefer_ipv4, pin_request
from ...security.ssrf import SsrfBlockedError, check_url_safe
from .scope import ScopeError, ScopeViolation, host_matches, normalize_host

USER_AGENT = "CidukDewa-Assessment/0.1 (authorized non-destructive check)"
BASE_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.8",
}
MAX_BODY_BYTES = 256 * 1024


@dataclass
class ProbeResult:
    url: str
    final_url: str
    status: int | None = None
    headers: dict[str, str] = field(default_factory=dict)
    set_cookie: list[str] = field(default_factory=list)
    location: str | None = None
    content_type: str = ""
    body: bytes = b""
    body_bytes: int = 0
    truncated: bool = False
    duration_ms: int = 0
    error: str | None = None
    scope_stopped: bool = False

    @property
    def body_text(self) -> str:
        return self.body.decode("utf-8", errors="replace")


def _covered(targets: list[str], host: str) -> bool:
    return any(host_matches(target, host) for target in targets)


def scoped_get(
    client: httpx.Client,
    url: str,
    *,
    targets: list[str],
    extra_headers: dict[str, str] | None = None,
    max_redirects: int = 2,
    max_bytes: int = MAX_BODY_BYTES,
    timeout_seconds: float = 8.0,
    deadline_seconds: float = 20.0,
) -> ProbeResult:
    """GET ``url`` without ever leaving the engagement scope.

    Raises :class:`ScopeViolation` when the initial host is not covered.
    Network and SSRF failures are returned as ``error`` on the result so one
    failed check does not abort the scan.
    """
    started = time.monotonic()
    current = url
    for hop in range(max_redirects + 1):
        try:
            host = normalize_host(current)
        except ScopeError as exc:
            raise ScopeViolation(str(exc)) from exc
        if not _covered(targets, host):
            if hop == 0:
                raise ScopeViolation(f"Host {host} di luar scope engagement")
            return ProbeResult(url=url, final_url=current, scope_stopped=True,
                               error=f"Redirect keluar scope: {host}")
        if time.monotonic() - started > deadline_seconds:
            return ProbeResult(url=url, final_url=current, error="Batas waktu probe terlampaui")

        try:
            verdict = check_url_safe(current)
        except SsrfBlockedError as exc:
            return ProbeResult(url=url, final_url=current, error=f"SSRF guard: {exc.reason}")
        if not verdict.safe:
            return ProbeResult(url=url, final_url=current,
                               error=f"SSRF guard: {verdict.reason or 'target tidak aman'}")

        ip = _prefer_ipv4(verdict.resolved_ips)[0]
        pinned, pin_headers, extensions = pin_request(current, ip)
        headers = {**BASE_HEADERS, **(extra_headers or {}), **pin_headers}
        hop_started = time.monotonic()
        try:
            with client.stream(
                "GET",
                pinned,
                headers=headers,
                extensions=extensions,
                follow_redirects=False,
                timeout=timeout_seconds,
            ) as resp:
                status = resp.status_code
                location = resp.headers.get("location")
                set_cookie = resp.headers.get_list("set-cookie")
                resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                if resp.is_redirect and location and hop < max_redirects:
                    next_url = urljoin(current, location)
                    try:
                        next_host = normalize_host(next_url)
                    except ScopeError:
                        next_host = ""
                    if not _covered(targets, next_host):
                        return ProbeResult(
                            url=url,
                            final_url=current,
                            status=status,
                            headers=resp_headers,
                            set_cookie=set_cookie,
                            location=location,
                            content_type=resp.headers.get("content-type", ""),
                            duration_ms=int((time.monotonic() - hop_started) * 1000),
                            scope_stopped=True,
                        )
                    current = next_url
                    continue

                chunks: list[bytes] = []
                total = 0
                truncated = False
                for chunk in resp.iter_bytes():
                    if time.monotonic() - hop_started > timeout_seconds:
                        truncated = True
                        break
                    remaining = max_bytes - total
                    if len(chunk) >= remaining:
                        chunks.append(chunk[: max(0, remaining)])
                        total = max_bytes
                        truncated = True
                        break
                    chunks.append(chunk)
                    total += len(chunk)
                return ProbeResult(
                    url=url,
                    final_url=current,
                    status=status,
                    headers=resp_headers,
                    set_cookie=set_cookie,
                    location=location,
                    content_type=resp.headers.get("content-type", ""),
                    body=b"".join(chunks),
                    body_bytes=total,
                    truncated=truncated,
                    duration_ms=int((time.monotonic() - hop_started) * 1000),
                )
        except httpx.TimeoutException:
            return ProbeResult(url=url, final_url=current, error="Timeout",
                               duration_ms=int((time.monotonic() - hop_started) * 1000))
        except httpx.HTTPError as exc:
            return ProbeResult(url=url, final_url=current,
                               error=f"{type(exc).__name__}: {exc}",
                               duration_ms=int((time.monotonic() - hop_started) * 1000))

    return ProbeResult(url=url, final_url=current, error="Batas redirect terlampaui")