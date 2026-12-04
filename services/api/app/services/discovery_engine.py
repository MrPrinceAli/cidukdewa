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
from .signals import INSTITUTION_SUFFIXES
from .candidates import IntakeError, add_candidate
from .discovery_settings import DEFAULT_ADAPTERS, get_discovery_settings
from .links import head_links, script_urls, sequence_neighbors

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
    # hunters.py
    "tldswap": "fetch_tldswap",
    "archive": "fetch_archive",
    "urlscan": "fetch_urlscan",
    "telegram": "fetch_telegram",
    "subdomains": "fetch_subdomains",
    "pinjol": "fetch_pinjol",
    "investasi": "fetch_investasi",
    "lowongan": "fetch_lowongan",
    "obat": "fetch_obat",
    "phishing": "fetch_phishing",
    "phishdb": "fetch_phishdb",
}

# Keywords queried against Certificate Transparency logs. Gambling operators buy
# fresh domains constantly; new TLS certificates reveal them within minutes.
# Each run queries CRTSH_PER_RUN of them: learned brand names first, then a rotating
# sample of this pool, so successive runs cover different keywords.
CRTSH_KEYWORDS = [
    "gacor", "maxwin", "togel", "slot88", "slot777", "sbobet", "toto", "judi", "slotgacor",
    "rtpslot", "rtplive", "linkalternatif", "bandartogel", "situsslot", "mahjong", "scatter",
    "olympus", "zeus", "pragmatic", "pgsoft", "jackpot", "casino", "kasino", "poker", "domino",
    "parlay", "sabung", "judibola", "taruhan", "hoki", "jepe", "wdcepat", "depopulsa", "toto4d",
    "togel4d", "slotdana", "slotpulsa", "akunpro", "slotthai", "situsgacor",
]
CRTSH_PER_RUN = 10
SNOWBALL_MIN_SCORE = 30
SNOWBALL_MAX_PER_PAGE = 25
# Links a page declares about itself (redirects, canonical/amphtml, og:url): no
# keyword needed, they name the operator's real domain.
TRUSTED_LINK_KINDS = {"script", "meta-refresh", "amphtml", "canonical", "og:url", "alternate", "cert-san"}
# Bounded follow-up: a strong page's newest leads are inspected too (one extra hop).
SNOWBALL_CHAIN_MIN_SCORE = 50
SNOWBALL_CHAIN_PER_PAGE = 3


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
    queries = list(config["queries"])
    per_run = _to_int(os.getenv("SEARCH_QUERIES_PER_RUN"), 12)
    if len(queries) > per_run:  # rotate: every run covers a different sample
        queries = random.sample(queries, per_run)
    for query in queries:
        results: list[tuple[str, str, str]] = []
        if provider == "brave":
            resp = httpx.get(
                "https://api.search.brave.com/res/v1/web/search",
                params={"q": query, "country": "ID", "search_lang": "id", "count": 20},
                headers={"X-Subscription-Token": api_key, "Accept": "application/json", "User-Agent": USER_AGENT},
                timeout=config["timeout"],
            )
            resp.raise_for_status()
            for row in resp.json().get("web", {}).get("results", []):
                results.append((row.get("url", ""), row.get("title", ""), row.get("description", "")))
        elif provider == "serpapi":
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
    keywords = config.get("crtsh_keywords") or crtsh_keywords_for_run(config.get("brand_stems", []))
    since = datetime.now(UTC) - timedelta(days=int(config.get("crtsh_days", 14)))
    found: dict[str, str] = {}
    errors: list[str] = []
    failures_in_row = 0
    for keyword in keywords[:CRTSH_PER_RUN]:
        if failures_in_row >= 3:
            errors.append("berhenti: crt.sh sedang down (3 kegagalan beruntun)")
            break
        try:
            resp = httpx.get(
                f"https://crt.sh/?q={quote('%' + keyword + '%')}&output=json&exclude=expired",
                headers={"User-Agent": USER_AGENT},
                timeout=max(25, config["timeout"]),
            )
            resp.raise_for_status()
            rows = resp.json()
            failures_in_row = 0
        except Exception as exc:  # noqa: BLE001 - crt.sh is frequently overloaded
            errors.append(f"{keyword}: {str(exc)[:80]}")
            failures_in_row += 1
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
                if not (_matches_tld(host, config["tlds"]) or _keyword_hit(host, config["keywords"])
                        or keyword in host):
                    continue
                found[host] = issued[:10]
    if not found and errors:
        raise RuntimeError("crt.sh tidak merespons: " + "; ".join(errors[:3]))
    newest = sorted(found.items(), key=lambda kv: kv[1], reverse=True)[: config["max_items"]]
    return [_item(f"https://{host}/", "Certificate Transparency", "ct:crt.sh", note=f"sertifikat {day}")
            for host, day in newest]


def crtsh_keywords_for_run(stems: list[str]) -> list[str]:
    """Up to half learned brand stems, the rest a random sample of the pool."""
    brands = random.sample(stems, min(len(stems), CRTSH_PER_RUN // 2))
    pool = [k for k in CRTSH_KEYWORDS if k not in brands]
    return brands + random.sample(pool, min(len(pool), CRTSH_PER_RUN - len(brands)))


_META_REFRESH = re.compile(r"""http-equiv=["']?refresh["']?[^>]*?url=['"]?([^"'>\s]+)""", re.IGNORECASE)


def _mirror_leads(blocked: str, config: dict) -> list[dict]:
    """Open one recently blocked gambling domain and collect where it points now."""
    from ..security import doh
    from ..security.ssrf import default_resolver

    leads: list[dict] = []
    # Blocked domains resolve to the ISP block page inside Indonesia: read them via DoH.
    resolver = doh.doh_resolver if doh.enabled() else default_resolver
    try:
        with httpx.Client(headers={"User-Agent": BROWSER_UA}, timeout=12) as client:
            fetched = safe_get(
                f"https://{blocked}/", client=client, max_redirects=5, max_bytes=1_500_000,
                deadline_seconds=20, resolver=resolver,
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
    for url, kind in head_links(soup, fetched.final_url):
        targets.append((url, kind))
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
        if text not in TRUSTED_LINK_KINDS and not _keyword_hit(f"{url} {text}", keywords):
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
    sample = random.sample(newest, min(int(config.get("mirror_sample", 24)), len(newest)))
    items: list[dict] = []
    with ThreadPoolExecutor(max_workers=12) as executor:
        for leads in executor.map(lambda d: _mirror_leads(d, config), sample):
            items.extend(leads)
    # One lead per URL; several blocked sites often point at the same new mirror.
    unique: dict[str, dict] = {}
    for it in items:
        unique.setdefault(it["url"], it)
    items = list(unique.values())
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
    new_ids: list[str] = []
    source_id = _source_id(conn, "Snowball (tautan dari situs mencurigakan)")
    for link in link_items:
        url = link.get("url", "")
        host = _host(url)
        if not host or _blocked(host) or _registrable(host) == own or host in seen_hosts:
            continue
        # A link hub page (linktr.ee/brand) exists only to list the operator's
        # sites, so every outbound link counts there.
        if not hub and link.get("text") not in TRUSTED_LINK_KINDS and not _keyword_hit(
            f"{url} {link.get('text', '')}", keywords
        ):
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
            new_ids.append(result["id"])
        if len(seen_hosts) >= SNOWBALL_MAX_PER_PAGE:
            break
    conn.commit()
    if new_ids and (hub or (scored or {}).get("score", 0) >= SNOWBALL_CHAIN_MIN_SCORE):
        _chain_inspect(workspace_id, from_candidate_id, new_ids[:SNOWBALL_CHAIN_PER_PAGE])
    return added


# candidate_id -> hop count of leads queued by the snowball chain (process-local).
_HOPS: dict[str, int] = {}
_HOPS_LOCK = threading.Lock()
_CHAIN_SLOTS = threading.BoundedSemaphore(2)


def _chain_inspect(workspace_id: str, parent_id: str, ids: list[str]) -> None:
    """Inspect a strong page's newest leads too, at most SNOWBALL_DEPTH hops deep."""
    if os.getenv("SNOWBALL_CHAIN", "1").strip().lower() in {"0", "false", "no", "off"}:
        return
    depth = _to_int(os.getenv("SNOWBALL_DEPTH"), 1)
    with _HOPS_LOCK:
        hop = _HOPS.get(parent_id, 0) + 1
        if hop > depth:
            return
        for cid in ids:
            _HOPS[cid] = hop
        while len(_HOPS) > 5000:
            _HOPS.pop(next(iter(_HOPS)))

    def worker() -> None:
        from . import inspection

        with _CHAIN_SLOTS:
            conn = connect()
            try:
                for cid in ids:
                    try:
                        inspection.inspect_candidate(conn, workspace_id, cid)
                    except Exception:  # noqa: BLE001 - recorded per candidate
                        continue
            finally:
                conn.close()

    threading.Thread(target=worker, daemon=True).start()


def _fetcher(adapter: str):
    from . import hunters

    name = _FETCHER_NAMES.get(adapter)
    if not name:
        return None
    return globals().get(name) or getattr(hunters, name, None)


def _collect(cfg: dict, adapters: list[str]) -> tuple[list[dict], dict]:
    """Run adapters in parallel (each is network-bound and failure-isolated);
    results keep the configured adapter order."""
    from concurrent.futures import ThreadPoolExecutor

    stats: dict = {}
    runnable = []
    for adapter in adapters:
        fn = _fetcher(adapter)
        if fn is None:
            stats[adapter] = {"error": "adapter tidak dikenal"}
        else:
            runnable.append((adapter, fn))

    progress = cfg.get("on_progress")

    def run(adapter, fn):
        started = time.monotonic()
        try:
            out = fn(cfg), None, time.monotonic() - started
        except Exception as exc:  # noqa: BLE001 - isolate adapter failures
            out = [], str(exc)[:300], time.monotonic() - started
        if progress:
            try:
                progress(adapter, len(out[0]), out[1])
            except Exception:  # noqa: BLE001 - a progress hook must never break a scan
                pass
        return out

    items: list[dict] = []
    with ThreadPoolExecutor(max_workers=max(1, len(runnable))) as executor:
        futures = [(adapter, executor.submit(run, adapter, fn)) for adapter, fn in runnable]
        for adapter, future in futures:
            result, error, seconds = future.result()
            if error:
                stats[adapter] = {"error": error, "seconds": round(seconds, 1)}
            else:
                stats[adapter] = {"found": len(result), "seconds": round(seconds, 1)}
                items.extend(result)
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
    known_hosts = [
        r["hostname"] for r in conn.execute(
            "SELECT hostname FROM candidates WHERE workspace_id = ? AND (lifecycle_status IN"
            " ('HUMAN_APPROVED','READY_TO_SUBMIT','SUBMITTED') OR validity IN ('VALID','BLOCKED_ID'))"
            " ORDER BY updated_at DESC LIMIT 300",
            (workspace_id,),
        ).fetchall()
    ]
    valid_domains = [
        r["d"] for r in conn.execute(
            "SELECT COALESCE(registrable_domain, hostname) AS d, MAX(updated_at) AS u FROM candidates"
            " WHERE workspace_id = ? AND validity IN ('VALID','BLOCKED_ID') GROUP BY d ORDER BY u DESC LIMIT 400",
            (workspace_id,),
        ).fetchall()
    ]
    known_all_hosts = {
        r["hostname"] for r in conn.execute("SELECT hostname FROM candidates WHERE workspace_id = ?", (workspace_id,))
    }
    telegram_channels = [
        r["value"] for r in conn.execute(
            "SELECT value, MAX(observed_at) AS seen FROM fingerprints WHERE workspace_id = ? AND kind = 'telegram'"
            " GROUP BY value ORDER BY seen DESC LIMIT 80", (workspace_id,),
        ).fetchall()
    ]
    from . import hunters, trustpositif

    brands = hunters.learn_brands(known_hosts, trustpositif.recent_gambling()[-1500:])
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
        "known_hosts": known_hosts,
        "brands": brands,
        "brand_stems": hunters.brand_stems(brands),
        "mirror_sample": _to_int(os.getenv("MIRROR_SAMPLE"), 24),
        "sequence_budget": _to_int(os.getenv("SEQUENCE_BUDGET"), 360),
        "tldswap_budget": _to_int(os.getenv("TLDSWAP_BUDGET"), 480),
        "archive_pages": _to_int(os.getenv("ARCHIVE_PAGES_PER_SUFFIX"), 5),
        "archive_days": _to_int(os.getenv("ARCHIVE_DAYS"), 0),
        "archive_deadline": _to_int(os.getenv("ARCHIVE_DEADLINE_SECONDS"), 90),
        "archive_suffixes": hunters.env_list("ARCHIVE_SUFFIXES"),
        "urlscan_api_key": settings.urlscan_api_key,
        "telegram_channels": hunters.env_list("TELEGRAM_CHANNELS") + telegram_channels,
        "urlscan_query": os.getenv("URLSCAN_QUERY", ""),
        "valid_domains": valid_domains,
        "known_all_hosts": known_all_hosts,
        "subdomain_bases": _to_int(os.getenv("SUBDOMAIN_BASES"), 12),
        "subdomain_budget": _to_int(os.getenv("SUBDOMAIN_BUDGET"), 600),
        "on_progress": overrides.get("on_progress"),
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
    only_institutions = bool(overrides.get("only_institutions"))
    for item in items:
        url = item.get("url")
        if only_institutions and not _host(url or "").endswith(INSTITUTION_SUFFIXES):
            continue  # "government & education sites" hunt: keep only those hosts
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
        "created_ids": created,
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
        {"key": "search", "name": "Pencarian terarah", "enabled": bool(cfg.get("has_api_key")), "note": "Butuh API key Brave, SerpAPI, Bing, atau Google CSE." if not cfg.get("has_api_key") else "Aktif. Menjalankan query kata kunci."},
        {"key": "seed", "name": "Seed crawler", "enabled": True, "note": "Mengikuti tautan publik dari seed yang Anda tentukan."},
        {"key": "crtsh", "name": "Certificate Transparency (crt.sh)", "enabled": True, "note": "Domain baru dari log sertifikat TLS. Tanpa akun."},
        {"key": "mirrors", "name": "Mirror Hunter", "enabled": True, "note": "Membuka situs judi yang baru diblokir Komdigi dan mengambil domain cadangan barunya. Tanpa akun."},
        {"key": "sequence", "name": "Tebak nomor seri", "enabled": True, "note": "toto78042 → toto78043: mencoba nomor berikutnya lewat DNS, buang yang sudah diblokir. Tanpa akun."},
        {"key": "tldswap", "name": "Lompat TLD", "enabled": True, "note": "Brand yang sama di TLD lain (brand.com → brand.xyz, .vip, .site ...), dicek lewat DNS. Tanpa akun."},
        {"key": "archive", "name": "Arsip web situs institusi", "enabled": True, "note": "Menyapu indeks Wayback Machine .go.id/.ac.id/.sch.id/.desa.id untuk halaman slot yang disusupkan. Tanpa akun."},
        {"key": "telegram", "name": "Kanal Telegram publik", "enabled": True, "note": "Membaca pratinjau publik t.me/s/<kanal> yang ditautkan situs judol, mengambil link alternatif terbaru. Tanpa akun."},
        {"key": "urlscan", "name": "urlscan.io", "enabled": bool(cfg.get("urlscan_has_key")), "note": "Aktif. Halaman berjudul judi yang dipindai publik 3 hari terakhir." if cfg.get("urlscan_has_key") else "Butuh URLSCAN_API_KEY (akun gratis)."},
        {"key": "subdomains", "name": "Subdomain Hunter", "enabled": True, "note": "Subdomain aktif dari situs VALID (wl2., m., amp. ...) lewat log sertifikat dan DNS. Tiap subdomain = entri terpisah. Tanpa akun."},
        {"key": "pinjol", "name": "Pemburu pinjol ilegal", "enabled": True, "note": "Domain baru bernama pinjol/dana cepat dari log sertifikat, kecuali yang terdaftar OJK. Tanpa akun."},
        {"key": "phishing", "name": "Pemburu phishing", "enabled": True, "note": "Domain baru yang meniru bank/e-wallet Indonesia (BCA, BRI, DANA ...), kecuali domain resminya. Tanpa akun."},
        {"key": "investasi", "name": "Pemburu investasi ilegal", "enabled": True, "note": "Domain baru bernama robot trading/profit harian dari log sertifikat, kecuali platform berizin OJK/Bappebti. Tanpa akun."},
        {"key": "lowongan", "name": "Pemburu lowongan palsu", "enabled": True, "note": "Domain baru bernama kerja online/tugas berbayar, kecuali portal lowongan resmi. Tanpa akun."},
        {"key": "obat", "name": "Pemburu obat ilegal", "enabled": True, "note": "Domain baru penjual obat aborsi/obat keras tanpa resep, kecuali apotek berizin. Tanpa akun."},
        {"key": "phishdb", "name": "Phishing.Database", "enabled": True, "note": "Feed phishing publik harian, disaring ke target Indonesia. Tanpa akun."},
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
    contest = contest_interval()
    for ws in conn.execute("SELECT id FROM workspaces").fetchall():
        row = saved.get(ws["id"])
        if row is not None:
            interval = int(row["interval_minutes"] or 0)
            if row["enabled"] and (interval > 0 or contest):
                out.append((ws["id"], min(i for i in (interval, contest) if i) if contest else interval))
        elif settings.discovery_enabled and (settings.discovery_interval_minutes > 0 or contest):
            base = settings.discovery_interval_minutes
            out.append((ws["id"], min(i for i in (base, contest) if i) if contest else base))
    return out


def contest_interval(now: datetime | None = None) -> int:
    """During the contest's submission window every enabled workspace scans at least
    every CONTEST_INTERVAL_MINUTES (default 10): new links are worth most early, before
    another team claims them. 0 outside the window."""
    now = now or datetime.now(UTC)
    try:
        start = datetime.fromisoformat(os.getenv("CONTEST_START", "2026-12-05T17:00:00+00:00"))
        end = datetime.fromisoformat(os.getenv("CONTEST_END", "2026-12-06T17:00:00+00:00"))
    except ValueError:
        return 0
    if not (start - timedelta(hours=2) <= now < end):
        return 0
    return max(1, _to_int(os.getenv("CONTEST_INTERVAL_MINUTES"), 10))


def _keep_fresh(conn: sqlite3.Connection) -> None:
    """Re-inspect a few VALID sites older than 20 h, so packages keep a fresh found_at
    and sites that died or got blocked drop out before anyone reports them."""
    if os.getenv("HUNT_KEEP_FRESH", "1").strip().lower() in {"0", "false", "no", "off"}:
        return
    from . import inspection, ready

    for ws in conn.execute("SELECT id FROM workspaces").fetchall():
        for cid in ready.stale_valid(conn, ws["id"], limit=_to_int(os.getenv("HUNT_FRESH_PER_MINUTE"), 3)):
            try:
                inspection.inspect_candidate(conn, ws["id"], cid)
            except Exception:  # noqa: BLE001
                continue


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
                    _keep_fresh(conn)
                finally:
                    conn.close()
            except Exception:  # noqa: BLE001 - scheduler must not crash the app
                pass
            time.sleep(60)

    threading.Thread(target=loop, daemon=True).start()
