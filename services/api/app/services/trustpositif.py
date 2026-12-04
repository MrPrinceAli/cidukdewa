"""Komdigi TrustPositif blocklist lookup.

The official blocklist (``domains_isp``, ~10 million domains, ~230 MB) is
downloaded at most once a day, streamed line by line, and compacted into a Bloom
filter (~20 MB, false-positive rate ~0.05%) stored next to the database. Lookups
are local and instant; no per-domain requests are sent to the government site.

Status values:
- ``blocked``: the domain (or a parent domain) is on the list, so Indonesian ISPs
  already block it.
- ``not_listed``: not on the list; likely still reachable from Indonesia.
- ``None``: the index is not built yet.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
import time
from collections import deque
from datetime import UTC, datetime
from pathlib import Path

import httpx

from ..config import get_settings
from ..db import connect, utcnow

LIST_URL = os.getenv(
    "TRUSTPOSITIF_URL", "https://trustpositif.komdigi.go.id/assets/db/domains_isp"
)
# Komdigi serves the list only to Indonesian networks; cloud hosts abroad time out.
# Fallback: a public GitHub mirror of the same domains_isp list, updated hourly and
# split into domains_NNN.txt parts (listed through the GitHub contents API).
MIRROR_REPO = os.getenv("TRUSTPOSITIF_MIRROR_REPO", "Skiddle-ID/blocklist")
MIRROR_PARTS = 5  # used when the contents API is unavailable
EXPECTED_DOMAINS = 12_000_000
FALSE_POSITIVE_RATE = 0.0005
REFRESH_SECONDS = 24 * 3600
# A truncated/failed download must never replace a good index.
MIN_DOMAINS = 100_000

_M = int(-EXPECTED_DOMAINS * math.log(FALSE_POSITIVE_RATE) / (math.log(2) ** 2))
_K = max(1, round(_M / EXPECTED_DOMAINS * math.log(2)))

# The list is appended in chronological batches, so the tail holds the most
# recently blocked domains. Recent gambling domains seed the mirror hunter.
RECENT_KEEP = 5000
_GAMBLING_RX = re.compile(r"gacor|slot|togel|toto|maxwin|judi|casino|kasino|poker|sbobet|bet|jackpot|scatter|zeus")

_lock = threading.Lock()
_building = threading.Event()
_bits: bytearray | None = None
_meta: dict = {}
# Last failed download, shown in the UI so a silent failure is visible.
_last_error: dict = {}
RETRY_SECONDS = 15 * 60


def _paths() -> tuple[Path, Path]:
    base = get_settings().sqlite_path.parent
    return base / "trustpositif.bloom", base / "trustpositif.json"


def _recent_path() -> Path:
    bloom_path, _ = _paths()
    return bloom_path.with_name("trustpositif_recent_gambling.json")


def recent_gambling() -> list[str]:
    """Most recently blocked gambling-looking domains (newest last)."""
    try:
        return json.loads(_recent_path().read_text())
    except (OSError, ValueError):
        return []


def _indexes(domain: str) -> list[int]:
    digest = hashlib.blake2b(domain.encode("utf-8"), digest_size=16).digest()
    a = int.from_bytes(digest[:8], "little")
    b = int.from_bytes(digest[8:], "little") | 1
    return [(a + i * b) % _M for i in range(_K)]


def _load_from_disk() -> bool:
    global _bits, _meta
    bloom_path, meta_path = _paths()
    if not bloom_path.exists() or not meta_path.exists():
        return False
    try:
        meta = json.loads(meta_path.read_text())
        if meta.get("m") != _M or meta.get("k") != _K:
            return False
        data = bytearray(bloom_path.read_bytes())
    except (OSError, ValueError):
        return False
    with _lock:
        _bits, _meta = data, meta
    return True


def _candidates(host: str) -> list[str]:
    host = host.lower().strip().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    labels = host.split(".")
    # host itself plus each parent with at least two labels (a.b.example.com -> example.com)
    return [".".join(labels[i:]) for i in range(0, max(1, len(labels) - 1))]


def lookup(host: str | None) -> str | None:
    if not host:
        return None
    if _bits is None and not _load_from_disk():
        return None
    bits = _bits
    assert bits is not None
    for name in _candidates(host):
        for variant in (name, "www." + name):
            if all(bits[i >> 3] >> (i & 7) & 1 for i in _indexes(variant)):
                return "blocked"
    return "not_listed"


def status() -> dict:
    if _bits is None:
        _load_from_disk()
    return {
        "ready": _bits is not None,
        "building": _building.is_set(),
        "domains": _meta.get("count"),
        "updated_at": _meta.get("built_at"),
        "source_last_modified": _meta.get("last_modified"),
        "last_error": _last_error.get("message"),
        "last_error_at": _last_error.get("at"),
        "source": _meta.get("source"),
    }


def _needs_refresh() -> bool:
    if _bits is None and not _load_from_disk():
        return True
    built = _meta.get("built_at")
    if not built:
        return True
    try:
        age = (datetime.now(UTC) - datetime.fromisoformat(built)).total_seconds()
    except ValueError:
        return True
    return age >= REFRESH_SECONDS


def build(timeout: float = 900.0) -> dict:
    """Download the list and rebuild the filter. Safe to call from a thread."""
    if _building.is_set():
        return status()
    _building.set()
    print(f"[trustpositif] downloading {LIST_URL}", flush=True)
    try:
        return _build(timeout)
    except Exception as exc:
        _last_error.update(message=f"{type(exc).__name__}: {str(exc)[:200]}", at=utcnow())
        print(f"[trustpositif] download failed: {_last_error['message']}", flush=True)
        raise
    finally:
        _building.clear()


def _mirror_urls() -> list[str]:
    raw = f"https://raw.githubusercontent.com/{MIRROR_REPO}/main"
    try:
        resp = httpx.get(f"https://api.github.com/repos/{MIRROR_REPO}/contents/", timeout=20)
        resp.raise_for_status()
        names = sorted(x["name"] for x in resp.json() if re.fullmatch(r"domains_\d+\.txt", x.get("name", "")))
        if names:
            return [f"{raw}/{n}" for n in names]
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        pass
    return [f"{raw}/domains_{i:03d}.txt" for i in range(1, MIRROR_PARTS + 1)]


def _index(urls: list[str], timeout: float) -> tuple[bytearray, int, deque, str | None]:
    """Stream the list (one or more parts, in order) into a fresh Bloom filter."""
    bits = bytearray((_M + 7) // 8)
    count = 0
    recent: deque[str] = deque(maxlen=RECENT_KEEP)
    last_modified = None
    limits = httpx.Timeout(timeout, connect=20.0)
    for url in urls:
        with httpx.stream("GET", url, timeout=limits, follow_redirects=True) as resp:
            resp.raise_for_status()
            last_modified = resp.headers.get("last-modified") or last_modified
            for line in resp.iter_lines():
                domain = line.strip().lower()
                if not domain or domain.startswith("#"):
                    continue
                for i in _indexes(domain):
                    bits[i >> 3] |= 1 << (i & 7)
                if _GAMBLING_RX.search(domain):
                    recent.append(domain)
                count += 1
    return bits, count, recent, last_modified


def _build(timeout: float) -> dict:
    global _bits, _meta
    try:
        bits, count, recent, last_modified = _index([LIST_URL], timeout)
        source = LIST_URL
    except httpx.HTTPError as exc:
        urls = _mirror_urls()
        print(f"[trustpositif] Komdigi unreachable ({type(exc).__name__}); using mirror {MIRROR_REPO}", flush=True)
        bits, count, recent, last_modified = _index(urls, timeout)
        source = f"github.com/{MIRROR_REPO}"
    if count < MIN_DOMAINS:
        raise RuntimeError(f"Daftar TrustPositif terlalu kecil ({count}); diabaikan")
    meta = {"m": _M, "k": _K, "count": count, "built_at": utcnow(), "last_modified": last_modified, "source": source}
    bloom_path, meta_path = _paths()
    bloom_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = bloom_path.with_suffix(".tmp")
    tmp.write_bytes(bits)
    tmp.replace(bloom_path)
    meta_path.write_text(json.dumps(meta))
    _recent_path().write_text(json.dumps(list(recent)))
    with _lock:
        _bits, _meta = bits, meta
    _last_error.clear()
    print(f"[trustpositif] index ready: {count} domains", flush=True)
    recheck_candidates()
    return status()


def recheck_candidates() -> int:
    """Re-evaluate TrustPositif status for every candidate."""
    if _bits is None:
        return 0
    conn = connect()
    try:
        rows = conn.execute("SELECT id, hostname FROM candidates").fetchall()
        now = utcnow()
        for row in rows:
            conn.execute(
                "UPDATE candidates SET trustpositif_status = ?, trustpositif_checked_at = ? WHERE id = ?",
                (lookup(row["hostname"]), now, row["id"]),
            )
        conn.commit()
        return len(rows)
    finally:
        conn.close()


def start_refresher() -> None:
    """Build on startup when missing or stale, then re-check every few hours."""
    if os.getenv("TRUSTPOSITIF_ENABLED", "1").strip().lower() in {"0", "false", "no", "off"}:
        return

    def loop() -> None:
        time.sleep(30)
        while True:
            try:
                if _needs_refresh():
                    build()
            except Exception:  # noqa: BLE001 - refresher must never crash the app
                pass
            # Retry soon while there is no index (e.g. the source timed out); otherwise every 3 h.
            time.sleep(3 * 3600 if _bits is not None else RETRY_SECONDS)

    threading.Thread(target=loop, daemon=True, name="trustpositif").start()
