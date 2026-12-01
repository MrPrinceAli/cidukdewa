"""Automated discovery engine: feeds, targeted search, seed crawling.

The engine finds candidates so the analyst does not type URLs by hand. It only
reads public feeds and public pages, follows search APIs the operator enables, and
never bypasses authentication or access controls. Every adapter is bounded and
failure-isolated.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from ..config import get_settings
from ..db import connect, get_default_workspace, new_id, rows_to_dicts, utcnow
from ..security.ssrf import check_url_safe
from .candidates import IntakeError, add_candidate
from .discovery_settings import DEFAULT_ADAPTERS, get_discovery_settings

USER_AGENT = "CidukDewaDiscovery/0.1 (+https://cidukdewa.local; public-signal discovery)"

BLOCKED_HOSTS = {
    "google.com", "google.co.id", "youtube.com", "facebook.com", "instagram.com",
    "tiktok.com", "twitter.com", "x.com", "wikipedia.org", "kominfo.go.id", "ojk.go.id",
    "bing.com", "microsoft.com", "cloudflare.com", "github.com", "linkedin.com",
    "pinterest.com", "reddit.com", "medium.com", "quora.com", "tokopedia.com",
    "shopee.co.id", "bukalapak.com", "detik.com", "kompas.com", "cnnindonesia.com",
    "liputan6.com", "kumparan.com", "tribunnews.com", "okezone.com", "sindonews.com",
    "antaranews.com", "bbc.com", "aljazeera.com", "tempo.co", "katadata.co.id",
}

_FETCHER_NAMES = {
    "urlhaus": "fetch_urlhaus",
    "openphish": "fetch_openphish",
    "search": "fetch_search",
    "seed": "fetch_seed",
}


def _split(value) -> list[str]:
    if not value:
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    return [v.strip() for v in str(value).replace("\n", ",").split(",") if v.strip()]


def _host(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def _blocked(host: str) -> bool:
    return any(host == b or host.endswith("." + b) for b in BLOCKED_HOSTS)


def _matches_tld(host: str, tlds: list[str]) -> bool:
    if not tlds:
        return True
    return any(host == t.lstrip(".") or host.endswith("." + t.lstrip(".")) for t in tlds)


def _keyword_hit(text: str, keywords: list[str]) -> str | None:
    low = text.lower()
    for keyword in keywords:
        if keyword.lower() in low:
            return keyword
    return None


def _item(url: str, source: str, signal: str, note: str = "") -> dict:
    return {"url": url.strip(), "source": source, "signal": signal, "note": note[:300]}


def fetch_urlhaus(config: dict) -> list[dict]:
    """URLhaus recent-URLs API. Malware scope only; requires an Auth-Key."""
    key = config.get("urlhaus_api_key") or ""
    if not key:
        raise RuntimeError("URLhaus Auth-Key belum diatur")
    resp = httpx.post(
        "https://urlhaus-api.abuse.ch/v1/urls/recent/",
        headers={"Auth-Key": key, "User-Agent": USER_AGENT},
        timeout=config["timeout"],
    )
    resp.raise_for_status()
    items: list[dict] = []
    for row in resp.json().get("urls", []):
        url = row.get("url", "")
        if not url.startswith("http"):
            continue
        host = _host(url)
        if not host or _blocked(host):
            continue
        if _matches_tld(host, config["tlds"]) or _keyword_hit(url, config["keywords"]):
            items.append(_item(url, "URLhaus", "feed:urlhaus"))
        if len(items) >= config["max_items"]:
            break
    return items


def fetch_openphish(config: dict) -> list[dict]:
    resp = httpx.get(
        "https://openphish.com/feed.txt",
        headers={"User-Agent": USER_AGENT},
        timeout=config["timeout"],
        follow_redirects=True,
    )
    resp.raise_for_status()
    items: list[dict] = []
    for line in resp.text.splitlines():
        url = line.strip()
        if not url.startswith("http"):
            continue
        host = _host(url)
        if not host or _blocked(host):
            continue
        if _matches_tld(host, config["tlds"]) or _keyword_hit(url, config["keywords"]):
            items.append(_item(url, "OpenPhish", "feed:openphish"))
        if len(items) >= config["max_items"]:
            break
    return items


def fetch_search(config: dict) -> list[dict]:
    provider = config.get("search_provider") or "serpapi"
    api_key = config.get("api_key") or ""
    if not api_key:
        raise RuntimeError("Search API key belum diatur")
    items: list[dict] = []
    for query in config["queries"][:6]:
        results: list[tuple[str, str, str]] = []
        if provider == "serpapi":
            resp = httpx.get(
                "https://serpapi.com/search.json",
                params={"engine": "google", "q": query, "num": 20, "gl": "id", "hl": "id", "api_key": api_key},
                headers={"User-Agent": USER_AGENT},
                timeout=config["timeout"],
            )
            resp.raise_for_status()
            for row in resp.json().get("organic_results", []):
                results.append((row.get("link", ""), row.get("title", ""), row.get("snippet", "")))
        elif provider == "bing":
            resp = httpx.get(
                "https://api.bing.microsoft.com/v7.0/search",
                params={"q": query, "mkt": "id-ID", "count": 20},
                headers={"Ocp-Apim-Subscription-Key": api_key, "User-Agent": USER_AGENT},
                timeout=config["timeout"],
            )
            resp.raise_for_status()
            for row in resp.json().get("webPages", {}).get("value", []):
                results.append((row.get("url", ""), row.get("name", ""), row.get("snippet", "")))
        elif provider == "google_cse":
            resp = httpx.get(
                "https://www.googleapis.com/customsearch/v1",
                params={"key": api_key, "cx": config.get("search_engine_id") or "", "q": query, "num": 10, "hl": "id"},
                headers={"User-Agent": USER_AGENT},
                timeout=config["timeout"],
            )
            resp.raise_for_status()
            for row in resp.json().get("items", []):
                results.append((row.get("link", ""), row.get("title", ""), row.get("snippet", "")))
        else:
            raise RuntimeError(f"Search provider tidak didukung: {provider}")

        for url, title, snippet in results:
            if not url.startswith("http"):
                continue
            host = _host(url)
            if not host or _blocked(host):
                continue
            hit = _keyword_hit(f"{url} {title} {snippet}", config["keywords"])
            if not hit:
                continue
            items.append(_item(url, f"Search:{query}", f"search:{hit}", note=title))
            if len(items) >= config["max_items"]:
                return items
    return items


def fetch_seed(config: dict) -> list[dict]:
    items: list[dict] = []
    for seed in config["seed_urls"][:5]:
        if not seed.startswith("http"):
            seed = "https://" + seed
        verdict = check_url_safe(seed)
        if not verdict.safe:
            continue
        try:
            resp = httpx.get(
                seed, headers={"User-Agent": USER_AGENT}, timeout=config["timeout"], follow_redirects=True
            )
            resp.raise_for_status()
        except Exception:
            continue
        if "html" not in resp.headers.get("content-type", "").lower():
            continue
        soup = BeautifulSoup(resp.text[:2_000_000], "html.parser")
        for anchor in soup.find_all("a", href=True)[:300]:
            url = urljoin(seed, anchor["href"])
            if not url.startswith("http"):
                continue
            host = _host(url)
            if not host or _blocked(host):
                continue
            if _matches_tld(host, config["tlds"]) or _keyword_hit(url, config["keywords"]):
                items.append(_item(url, "Seed Crawler", f"seed:{_host(seed)}"))
            if len(items) >= config["max_items"]:
                return items
    return items


def _collect(cfg: dict, adapters: list[str]) -> tuple[list[dict], dict]:
    items: list[dict] = []
    stats: dict = {}
    for adapter in adapters:
        fn_name = _FETCHER_NAMES.get(adapter)
        fn = globals().get(fn_name) if fn_name else None
        if fn is None:
            stats[adapter] = {"error": "adapter tidak dikenal"}
            continue
        try:
            result = fn(cfg)
            stats[adapter] = {"found": len(result)}
            items.extend(result)
        except Exception as exc:  # noqa: BLE001 - isolate adapter failures
            stats[adapter] = {"error": str(exc)[:300]}
    return items, stats


def _source_id(conn: sqlite3.Connection, name: str) -> str:
    row = conn.execute("SELECT id FROM sources WHERE name = ? LIMIT 1", (name,)).fetchone()
    if row:
        return row["id"]
    source_id = new_id()
    conn.execute(
        "INSERT INTO sources (id, workspace_id, name, source_type, enabled, created_at)"
        " VALUES (?,?,?,?,?,?)",
        (source_id, None, name, "discovery", 1, utcnow()),
    )
    return source_id


def _inspect_async(workspace_id: str, candidate_ids: list[str], max_items: int) -> None:
    ids = candidate_ids[: max(0, max_items)]
    if not ids:
        return

    def worker() -> None:
        from . import inspection

        conn = connect()
        try:
            for candidate_id in ids:
                try:
                    inspection.inspect_candidate(conn, workspace_id, candidate_id)
                except Exception:  # noqa: BLE001 - inspection failures are recorded per candidate
                    continue
        finally:
            conn.close()

    threading.Thread(target=worker, daemon=True).start()


def run_scan(
    conn: sqlite3.Connection,
    workspace_id: str,
    user_id: str | None,
    overrides: dict | None = None,
    trigger: str = "manual",
) -> dict:
    settings = get_settings()
    base = get_discovery_settings(conn, workspace_id)
    overrides = overrides or {}
    adapters = overrides.get("adapters") or base["adapters"] or DEFAULT_ADAPTERS
    cfg = {
        "adapters": adapters,
        "queries": _split(overrides.get("queries")) or base["queries"],
        "tlds": _split(overrides.get("tlds")) or base["tlds"],
        "seed_urls": _split(overrides.get("seed_urls")) or base["seed_urls"],
        "search_provider": overrides.get("search_provider") or base["search_provider"],
        "search_engine_id": overrides.get("search_engine_id") or base.get("search_engine_id", ""),
        "api_key": overrides.get("api_key") or base.get("api_key", ""),
        "urlhaus_api_key": get_settings().urlhaus_api_key,
        "keywords": _split(overrides.get("keywords")) or _split(settings.discovery_keywords),
        "max_items": max(1, min(int(overrides.get("max_items") or settings.discovery_max_items), 200)),
        "timeout": 20,
    }
    auto_inspect = overrides.get("auto_inspect")
    if auto_inspect is None:
        auto_inspect = base.get("auto_inspect", settings.discovery_auto_inspect)

    run_id = new_id()
    conn.execute(
        "INSERT INTO discovery_runs (id, workspace_id, source_id, status, started_at, items_found, trigger, stats)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (run_id, workspace_id, None, "running", utcnow(), 0, trigger, "{}"),
    )
    conn.commit()

    items, stats = _collect(cfg, adapters)

    seen: set[str] = set()
    unique: list[dict] = []
    for item in items:
        url = item.get("url")
        if url and url not in seen:
            seen.add(url)
            unique.append(item)

    created: list[str] = []
    duplicates = 0
    for item in unique:
        try:
            result = add_candidate(
                conn,
                workspace_id,
                user_id,
                item["url"],
                source_id=_source_id(conn, item["source"]),
                discovery_run_id=run_id,
                note=item.get("signal"),
            )
        except IntakeError:
            continue
        if result.get("deduplicated"):
            duplicates += 1
        else:
            created.append(result["id"])

    stats["_summary"] = {"found": len(unique), "created": len(created), "duplicates": duplicates}
    conn.execute(
        "UPDATE discovery_runs SET status='completed', completed_at=?, items_found=?, stats=? WHERE id=?",
        (utcnow(), len(unique), json.dumps(stats), run_id),
    )
    conn.commit()

    if auto_inspect and created:
        _inspect_async(workspace_id, created, settings.discovery_auto_inspect_max)

    return {
        "run_id": run_id,
        "trigger": trigger,
        "adapters": adapters,
        "found": len(unique),
        "created": len(created),
        "duplicates": duplicates,
        "auto_inspect": bool(auto_inspect),
        "stats": stats,
    }


def list_runs(conn: sqlite3.Connection, workspace_id: str, limit: int = 25) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM discovery_runs WHERE workspace_id = ? ORDER BY started_at DESC LIMIT ?",
        (workspace_id, limit),
    ).fetchall()
    out = []
    for row in rows_to_dicts(rows):
        try:
            row["stats"] = json.loads(row.get("stats") or "{}")
        except Exception:
            row["stats"] = {}
        out.append(row)
    return out


def adapter_status(cfg: dict) -> list[dict]:
    return [
        {"key": "urlhaus", "name": "URLhaus", "enabled": bool(cfg.get("urlhaus_has_key")), "note": "Butuh Auth-Key URLhaus." if not cfg.get("urlhaus_has_key") else "Aktif. Feed malware publik, disaring ke target Indonesia."},
        {"key": "openphish", "name": "OpenPhish", "enabled": True, "note": "Feed phishing publik, disaring ke target Indonesia."},
        {"key": "search", "name": "Pencarian terarah", "enabled": bool(cfg.get("has_api_key")), "note": "Butuh API key SerpAPI, Bing, atau Google CSE." if not cfg.get("has_api_key") else "Aktif. Menjalankan query kata kunci."},
        {"key": "seed", "name": "Seed crawler", "enabled": True, "note": "Mengikuti tautan publik dari seed yang Anda tentukan."},
        {"key": "manual", "name": "Manual / CSV", "enabled": True, "note": "Tetap tersedia sebagai cadangan."},
    ]


def _due(last_iso: str | None, interval_minutes: int) -> bool:
    if not last_iso:
        return True
    try:
        last = datetime.fromisoformat(last_iso)
    except ValueError:
        return True
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - last).total_seconds() >= max(1, interval_minutes) * 60


def start_scheduler() -> None:
    """Check workspace discovery settings once a minute and run due scans."""

    def loop() -> None:
        time.sleep(20)
        while True:
            try:
                conn = connect()
                try:
                    rows = conn.execute(
                        "SELECT workspace_id, interval_minutes FROM workspace_discovery_settings"
                        " WHERE enabled = 1 AND interval_minutes > 0"
                    ).fetchall()
                    for row in rows:
                        last = conn.execute(
                            "SELECT MAX(started_at) FROM discovery_runs"
                            " WHERE workspace_id = ? AND trigger = 'schedule'",
                            (row["workspace_id"],),
                        ).fetchone()
                        last_iso = last[0] if last else None
                        if _due(last_iso, int(row["interval_minutes"])):
                            run_scan(conn, row["workspace_id"], None, trigger="schedule")
                finally:
                    conn.close()
            except Exception:  # noqa: BLE001 - scheduler must not crash the app
                pass
            time.sleep(60)

    threading.Thread(target=loop, daemon=True).start()
