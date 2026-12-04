"""DNS-over-HTTPS resolver for investigating blocked domains.

Indonesian ISPs answer DNS for blocked domains with the Internet Positif block
page (even queries sent to 1.1.1.1 are intercepted). The Mirror Hunter must read
recently blocked gambling sites to find their replacement domains, so it resolves
through DoH (Cloudflare, then Google). Everything else keeps the system resolver,
so "reachable from Indonesia" is still measured honestly.

Results go through the same SSRF checks and IP pinning as any other fetch.
"""
from __future__ import annotations

import os
import threading
import time

import httpx

ENDPOINTS = ("https://cloudflare-dns.com/dns-query", "https://dns.google/resolve")
_cache: dict[str, tuple[float, list[str]]] = {}
_lock = threading.Lock()
_TTL = 300


def enabled() -> bool:
    return os.getenv("MIRROR_DOH", "1").strip().lower() not in {"0", "false", "no", "off"}


def doh_resolver(host: str) -> list[str]:
    host = host.lower().strip(".")
    with _lock:
        hit = _cache.get(host)
        if hit and time.time() - hit[0] < _TTL:
            return list(hit[1])
    last_error: Exception | None = None
    for endpoint in ENDPOINTS:
        try:
            ips: list[str] = []
            with httpx.Client(timeout=6, headers={"accept": "application/dns-json"}) as client:
                for rtype in ("A", "AAAA"):
                    resp = client.get(endpoint, params={"name": host, "type": rtype})
                    resp.raise_for_status()
                    for answer in resp.json().get("Answer") or []:
                        if answer.get("type") in (1, 28) and answer.get("data") not in ips:
                            ips.append(answer["data"])
            if not ips:
                raise OSError(f"DoH: tidak ada alamat untuk {host}")
            with _lock:
                _cache[host] = (time.time(), ips)
            return ips
        except Exception as exc:  # noqa: BLE001 - try the next endpoint
            last_error = exc
    raise OSError(str(last_error) if last_error else f"DoH gagal untuk {host}")
