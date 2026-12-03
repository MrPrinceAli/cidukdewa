"""Automated discovery engine: feeds, targeted search, seed crawling.

The engine finds candidates so the analyst does not type URLs by hand. It only
reads public feeds and public pages, follows search APIs the operator enables, and
never bypasses authentication or access controls. Every adapter is bounded and
failure-isolated.
"""
from __future__ import annotations

import json
import os
import random
import re
import sqlite3
import threading
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import quote, urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from ..config import get_settings
from ..db import connect, new_id, rows_to_dicts, utcnow
from ..security.safe_fetch import safe_get
from .candidates import IntakeError, add_candidate
from .discovery_settings import DEFAULT_ADAPTERS, get_discovery_settings
from .links import script_urls, sequence_neighbors

USER_AGENT = "CidukDewaDiscovery/0.1 (+https://cidukdewa.local; public-signal discovery)"
# Some gambling pages serve an empty shell to unknown agents; mirror hunting uses a
# browser-like agent for the same passive GET.
BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0 Safari/537.36"
)

BLOCKED_HOSTS = {
    "google.com", "google.co.id", "youtube.com", "facebook.com", "instagram.com",
    "tiktok.com", "twitter.com", "x.com", "wikipedia.org", "kominfo.go.id", "ojk.go.id",
    "bing.com", "microsoft.com", "cloudflare.com", "github.com", "linkedin.com",
    "pinterest.com", "reddit.com", "medium.com", "quora.com", "tokopedia.com",
    "shopee.co.id", "bukalapak.com", "detik.com", "kompas.com", "cnnindonesia.com",
    "liputan6.com", "kumparan.com", "tribunnews.com", "okezone.com", "sindonews.com",
    "antaranews.com", "bbc.com", "aljazeera.com", "tempo.co", "katadata.co.id",
    # messengers and app stores: never the illegal site itself
    "t.me", "telegram.me", "telegram.org", "wa.me", "whatsapp.com", "line.me", "discord.gg",
    "discord.com", "apple.com", "play.google.com", "googleusercontent.com", "gstatic.com",
    "schema.org", "w3.org", "wordpress.org", "jquery.com", "cloudflare.net", "jsdelivr.net",
}

# Link hubs and shorteners: the path *is* the target (e.g. linktr.ee/brandslot), so
# keep the full URL instead of collapsing to the site root.
PATH_HOSTS = {
    "linktr.ee", "heylink.me", "linkr.bio", "lnk.bio", "bio.link", "s.id", "bit.ly", "tinyurl.com",
    "cutt.ly", "rebrand.ly", "shorturl.at", "rb.gy", "ndut.link", "linkfly.to", "msha.ke",
    "taplink.cc", "beacons.ai", "solo.to", "allmylinks.com", "campsite.bio", "linkin.bio",
    "official.link", "lnkl.st", "linkbio.co", "link.space", "zaap.bio",
}


def _lead_url(url: str) -> str:
    host = _host(url)
    if host in PATH_HOSTS:
        parts = urlsplit(url)
        return f"https://{host}{parts.path}" if parts.path not in ("", "/") else ""
    return f"https://{host}/"

_FETCHER_NAMES = {
    "urlhaus": "fetch_urlhaus",
    "openphish": "fetch_openphish",
    "search": "fetch_search",
    "seed": "fetch_seed",
    "crtsh": "fetch_crtsh",
    "mirrors": "fetch_mirrors",
    "sequence": "fetch_sequence",
}

# Keywords queried against Certificate Transparency logs. Gambling operators buy
# fresh domains constantly; new TLS certificates reveal them within minutes.
CRTSH_KEYWORDS = ["gacor", "maxwin", "togel", "slot88", "slot777", "sbobet", "toto", "judi"]
SNOWBALL_MIN_SCORE = 30
SNOWBALL_MAX_PER_PAGE = 25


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


def _to_int(value, default: int) -> int:
    try:
        return int(value) if value not in (None, "") else int(default)
    except (TypeError, ValueError):
        return int(default)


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
    for query in config["queries"][:10]:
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
        try:
            # SSRF check on every hop and DNS pinning (redirects are never followed blindly).
            with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=config["timeout"]) as client:
                fetched = safe_get(
                    seed, client=client, max_redirects=3, max_bytes=2_000_000,
                    deadline_seconds=float(config["timeout"]) + 10,
                )
        except Exception:  # noqa: BLE001 - unsafe/unreachable seeds are skipped
            continue
        if fetched.status >= 400 or "html" not in fetched.content_type.lower():
            continue
        page_url = fetched.final_url
        soup = BeautifulSoup(fetched.content, "html.parser")
        for anchor in soup.find_all("a", href=True)[:300]:
            url = urljoin(page_url, anchor["href"])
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


def fetch_crtsh(config: dict) -> list[dict]:
    """New domains from Certificate Transparency logs (crt.sh, no account needed)."""
    keywords = config.get("crtsh_keywords") or CRTSH_KEYWORDS
    since = datetime.now(UTC) - timedelta(days=int(config.get("crtsh_days", 14)))
    found: dict[str, str] = {}
    errors: list[str] = []
    for keyword in keywords[:8]:
        try:
            resp = httpx.get(
                f"https://crt.sh/?q={quote('%' + keyword + '%')}&output=json&exclude=expired",
                headers={"User-Agent": USER_AGENT},
                timeout=max(30, config["timeout"]),
            )
            resp.raise_for_status()
            rows = resp.json()
        except Exception as exc:  # noqa: BLE001 - crt.sh is frequently overloaded
            errors.append(f"{keyword}: {str(exc)[:80]}")
            continue
        for row in rows:
            issued = str(row.get("not_before") or row.get("entry_timestamp") or "")
            try:
                issued_at = datetime.fromisoformat(issued.replace("Z", "")).replace(tzinfo=UTC)
            except ValueError:
                continue
            if issued_at < since:
                continue
            for name in str(row.get("name_value", "")).split("\n"):
                host = name.strip().lower().lstrip("*.").rstrip(".")
                if not host or "." not in host or _blocked(host) or host in found:
                    continue
                if not (_matches_tld(host, config["tlds"]) or _keyword_hit(host, config["keywords"])):
                    continue
                found[host] = issued[:10]
    if not found and errors:
        raise RuntimeError("crt.sh tidak merespons: " + "; ".join(errors[:3]))
    newest = sorted(found.items(), key=lambda kv: kv[1], reverse=True)[: config["max_items"]]
    return [_item(f"https://{host}/", "Certificate Transparency", "ct:crt.sh", note=f"sertifikat {day}")
            for host, day in newest]


_META_REFRESH = re.compile(r"""http-equiv=["']?refresh["']?[^>]*?url=['"]?([^"'>\s]+)""", re.IGNORECASE)


def _mirror_leads(blocked: str, config: dict) -> list[dict]:
    """Open one recently blocked gambling domain and collect where it points now."""
    leads: list[dict] = []
    try:
        with httpx.Client(headers={"User-Agent": BROWSER_UA}, timeout=12) as client:
            fetched = safe_get(
                f"https://{blocked}/", client=client, max_redirects=5, max_bytes=1_500_000,
                deadline_seconds=20,
            )
    except Exception:  # noqa: BLE001 - dead or unsafe domains are skipped
        return leads
    own = _registrable(blocked)
    final_host = _host(fetched.final_url)
    if final_host and _registrable(final_host) != own and not _blocked(final_host):
        lead = _lead_url(fetched.final_url)
        if lead:
            leads.append(_item(lead, "Mirror Hunter", "mirror:redirect", note=f"redirect dari {blocked} (sudah diblokir)"))
    if "html" not in fetched.content_type.lower():
        return leads
    html = fetched.content.decode("utf-8", errors="ignore")
    refresh = _META_REFRESH.search(html)
    targets: list[tuple[str, str]] = []
    if refresh:
        targets.append((urljoin(fetched.final_url, refresh.group(1)), "meta-refresh"))
    for script_url in script_urls(html):
        targets.append((script_url, "meta-refresh"))  # treated like a redirect
    soup = BeautifulSoup(html, "html.parser")
    for anchor in soup.find_all("a", href=True)[:300]:
        text = " ".join(anchor.get_text(" ", strip=True).split())[:80]
        targets.append((urljoin(fetched.final_url, anchor["href"]), text))
    keywords = config["keywords"] + ["link alternatif", "daftar", "login", "situs", "rtp"]
    seen: set[str] = {own}
    for url, text in targets:
        host = _host(url)
        if not host or not url.startswith("http") or _blocked(host):
            continue
        reg = host if host in PATH_HOSTS else _registrable(host)
        if reg in seen:
            continue
        if text != "meta-refresh" and not _keyword_hit(f"{url} {text}", keywords):
            continue
        lead = _lead_url(url)
        if not lead:
            continue
        seen.add(reg)
        leads.append(_item(lead, "Mirror Hunter", "mirror:link", note=f"ditautkan dari {blocked} (sudah diblokir): {text}"))
    return leads


def fetch_mirrors(config: dict) -> list[dict]:
    """Recently blocked gambling sites keep linking/redirecting to their new mirrors.

    Samples domains from the tail of the TrustPositif list (newest blocks), opens
    them passively, and returns the domains they point to. No account needed.
    """
    from concurrent.futures import ThreadPoolExecutor

    from . import trustpositif

    pool = trustpositif.recent_gambling()
    if not pool:
        raise RuntimeError("Indeks TrustPositif belum siap (daftar domain terbaru belum ada)")
    newest = pool[-1500:]
    sample = random.sample(newest, min(int(config.get("mirror_sample", 16)), len(newest)))
    items: list[dict] = []
    with ThreadPoolExecutor(max_workers=8) as executor:
        for leads in executor.map(lambda d: _mirror_leads(d, config), sample):
            items.extend(leads)
    # Prefer leads that are not blocked yet; they are the reachable ones.
    items.sort(key=lambda it: trustpositif.lookup(_host(it["url"])) == "blocked")
    return items[: config["max_items"]]


def _resolves_public(host: str) -> bool:
    from ..security.ssrf import default_resolver, is_forbidden_ip

    try:
        ips = default_resolver(host)
    except Exception:  # noqa: BLE001 - NXDOMAIN and timeouts mean "not registered/live"
        return False
    return bool(ips) and not any(is_forbidden_ip(ip)[0] for ip in ips)


def fetch_sequence(config: dict) -> list[dict]:
    """Guess the next serial-numbered mirrors (toto78042 -> toto78043) and keep
    the ones that exist in DNS and are not on the blocklist yet. DNS only."""
    from concurrent.futures import ThreadPoolExecutor, wait

    from . import trustpositif

    bases = list(dict.fromkeys(config.get("known_hosts", []) + trustpositif.recent_gambling()[-1500:][::-1]))
    bases = [b for b in bases if sequence_neighbors(b)]
    if not bases:
        raise RuntimeError("Belum ada domain bernomor seri sebagai dasar (indeks TrustPositif belum siap?)")
    budget = int(config.get("sequence_budget", 360))
    guesses: dict[str, str] = {}
    for base in bases:
        for name in sequence_neighbors(base):
            if name not in guesses and not _blocked(name) and trustpositif.lookup(name) != "blocked":
                guesses[name] = base
        if len(guesses) >= budget:
            break

    # Parents with wildcard DNS answer for any name: skip them (false positives).
    parents = {".".join(n.split(".")[1:]) for n in guesses if n.count(".") >= 2}
    with ThreadPoolExecutor(max_workers=32) as executor:
        probe = {p: executor.submit(_resolves_public, f"cdw-{random.randint(10**6, 10**7)}.{p}") for p in parents}
        futures = {executor.submit(_resolves_public, name): name for name in guesses}
        done, _ = wait(list(futures) + list(probe.values()), timeout=40)
    wildcard = {p for p, f in probe.items() if f in done and f.result()}
    items: list[dict] = []
    for future, name in futures.items():
        if future not in done or not future.result():
            continue
        parent = ".".join(name.split(".")[1:])
        if name.count(".") >= 2 and parent in wildcard:
            continue
        items.append(_item(f"https://{name}/", "Tebak nomor seri", "sequence:dns", note=f"urutan dari {guesses[name]}"))
    return items[: config["max_items"]]


def _registrable(host: str) -> str:
    labels = host.lower().split(".")
    if len(labels) >= 3 and labels[-2] in {"co", "my", "biz", "ac", "go", "or", "sch", "web", "net", "com"}:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def snowball_links(
    conn: sqlite3.Connection,
    workspace_id: str,
    from_candidate_id: str,
    from_host: str,
    link_items: list[dict],
    scored: dict,
) -> int:
    """Queue outbound links of a suspicious page as new candidates (one hop)."""
    if os.getenv("SNOWBALL_ENABLED", "1").strip().lower() in {"0", "false", "no", "off"}:
        return 0
    hub = from_host in PATH_HOSTS
    if not hub and (scored or {}).get("score", 0) < SNOWBALL_MIN_SCORE:
        return 0
    settings = get_settings()
    keywords = _split(settings.discovery_keywords) + ["link alternatif", "daftar", "login", "situs"]
    own = from_host if from_host in PATH_HOSTS else _registrable(from_host)
    seen_hosts: set[str] = set()
    added = 0
    source_id = _source_id(conn, "Snowball (tautan dari situs mencurigakan)")
    for link in link_items:
        url = link.get("url", "")
        host = _host(url)
        if not host or _blocked(host) or _registrable(host) == own or host in seen_hosts:
            continue
        # A link hub page (linktr.ee/brand) exists only to list the operator's
        # sites, so every outbound link counts there.
        if not hub and link.get("text") != "script" and not _keyword_hit(f"{url} {link.get('text', '')}", keywords):
            continue
        root = _lead_url(url)
        if not root:
            continue
        seen_hosts.add(host)
        try:
            result = add_candidate(
                conn, workspace_id, None, root, source_id=source_id,
                note=f"dari {from_host}: {link.get('text', '')}"[:300],
            )
        except IntakeError:
            continue
        if not result.get("deduplicated"):
            added += 1
        if len(seen_hosts) >= SNOWBALL_MAX_PER_PAGE:
            break
    conn.commit()
    return added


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
        "urlhaus_api_key": overrides.get("urlhaus_api_key") or base.get("urlhaus_api_key") or get_settings().urlhaus_api_key,
        "keywords": _split(overrides.get("keywords")) or _split(settings.discovery_keywords),
        "max_items": max(1, min(_to_int(overrides.get("max_items"), settings.discovery_max_items), 200)),
        "timeout": 20,
        "known_hosts": [
            r["hostname"] for r in conn.execute(
                "SELECT hostname FROM candidates WHERE workspace_id = ? AND lifecycle_status IN"
                " ('HUMAN_APPROVED','READY_TO_SUBMIT','SUBMITTED') ORDER BY updated_at DESC LIMIT 200",
                (workspace_id,),
            ).fetchall()
        ],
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
                note=" · ".join(x for x in (item.get("signal"), item.get("note")) if x)[:300],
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
        # Inspect the strongest signals first; the rest are inspected on demand
        # from the verification tab.
        marks = ",".join("?" * len(created))
        ranked = [
            r["id"] for r in conn.execute(
                f"SELECT id FROM candidates WHERE id IN ({marks}) ORDER BY signal_score DESC", created
            ).fetchall()
        ]
        _inspect_async(workspace_id, ranked, settings.discovery_auto_inspect_max)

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
        {"key": "crtsh", "name": "Certificate Transparency (crt.sh)", "enabled": True, "note": "Domain baru dari log sertifikat TLS. Tanpa akun."},
        {"key": "mirrors", "name": "Mirror Hunter", "enabled": True, "note": "Membuka situs judi yang baru diblokir Komdigi dan mengambil domain cadangan barunya. Tanpa akun."},
        {"key": "sequence", "name": "Tebak nomor seri", "enabled": True, "note": "toto78042 → toto78043: mencoba nomor berikutnya lewat DNS, buang yang sudah diblokir. Tanpa akun."},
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
        last = last.replace(tzinfo=UTC)
    return (datetime.now(UTC) - last).total_seconds() >= max(1, interval_minutes) * 60


def scheduled_workspaces(conn: sqlite3.Connection) -> list[tuple[str, int]]:
    """(workspace_id, interval) pairs due for automatic scans.

    Saved workspace settings win; workspaces that never saved settings follow
    DISCOVERY_ENABLED / DISCOVERY_INTERVAL_MINUTES from the environment.
    """
    settings = get_settings()
    out: list[tuple[str, int]] = []
    saved = {
        r["workspace_id"]: r
        for r in conn.execute(
            "SELECT workspace_id, enabled, interval_minutes FROM workspace_discovery_settings"
        ).fetchall()
    }
    for ws in conn.execute("SELECT id FROM workspaces").fetchall():
        row = saved.get(ws["id"])
        if row is not None:
            if row["enabled"] and int(row["interval_minutes"] or 0) > 0:
                out.append((ws["id"], int(row["interval_minutes"])))
        elif settings.discovery_enabled and settings.discovery_interval_minutes > 0:
            out.append((ws["id"], settings.discovery_interval_minutes))
    return out


def start_scheduler() -> None:
    """Check workspace discovery settings once a minute and run due scans."""

    def loop() -> None:
        time.sleep(20)
        while True:
            try:
                conn = connect()
                try:
                    for workspace_id, interval in scheduled_workspaces(conn):
                        last = conn.execute(
                            "SELECT MAX(started_at) FROM discovery_runs"
                            " WHERE workspace_id = ? AND trigger = 'schedule'",
                            (workspace_id,),
                        ).fetchone()
                        last_iso = last[0] if last else None
                        if _due(last_iso, interval):
                            run_scan(conn, workspace_id, None, trigger="schedule")
                finally:
                    conn.close()
            except Exception:  # noqa: BLE001 - scheduler must not crash the app
                pass
            time.sleep(60)

    threading.Thread(target=loop, daemon=True).start()
