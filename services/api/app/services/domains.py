"""Registrable domains (eTLD+1) from the bundled Public Suffix List.

Clusters and seed domains are counted per registrable domain, so subdomains of
one operator are never counted twice (the contest's anti-farming rule). The list
ships with tldextract; nothing is downloaded at runtime.
"""
from __future__ import annotations

from functools import lru_cache

import tldextract

# Private suffixes on (pages.dev, vercel.app, blogspot.com ...): x.pages.dev and
# y.pages.dev belong to different people, so they are different domains.
_EXTRACT = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None, include_psl_private_domains=True)


@lru_cache(maxsize=50_000)
def registrable(host: str) -> str:
    host = (host or "").lower().strip().strip(".")
    if not host:
        return ""
    parts = _EXTRACT(host)
    if parts.suffix and parts.domain:
        return f"{parts.domain}.{parts.suffix}"
    return host


def seed_domain(host: str) -> str:
    """Contest seed format: lower case, no www, no path, no port."""
    host = (host or "").lower().strip().strip(".").split(":")[0]
    return host[4:] if host.startswith("www.") else host
