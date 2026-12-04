"""Wider hunting adapters: brand learning, TLD hopping, web-archive sweeps of
Indonesian institutional domains, and urlscan.io.

All of them read public data passively and stay bounded (request budgets,
timeouts, per-run sampling). Like the other adapters they only produce leads;
inspection and the analyst decide.
"""
from __future__ import annotations

import os
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import UTC, datetime, timedelta

import httpx

from . import discovery_engine as de
from .links import brand_label, brand_stem
from .signals import score_text

# --- Brand learning -------------------------------------------------------------


def learn_brands(known_hosts: list[str], recent_blocked: list[str], limit: int = 60) -> list[str]:
    """Brand labels of confirmed sites first, then of the newest blocked domains.

    dewapoker88.com -> dewapoker88. Confirmed hosts come from the analyst's own
    approvals, so they lead; the TrustPositif tail adds fresh operator brands.
    """
    out: list[str] = []
    seen: set[str] = set()
    for host in list(known_hosts) + list(reversed(recent_blocked)):
        label = brand_label(host)
        if label and label not in seen:
            seen.add(label)
            out.append(label)
        if len(out) >= limit:
            break
    return out


def brand_stems(brands: list[str], limit: int = 20) -> list[str]:
    """Brand names without serials (watitoto78042 -> watitoto) for keyword search."""
    out: list[str] = []
    for label in brands:
        stem = brand_stem(label)
        if len(stem) >= 5 and stem not in out:
            out.append(stem)
        if len(out) >= limit:
            break
    return out


# --- TLD hopping ----------------------------------------------------------------

# When a domain is blocked, operators often re-register the same brand under a
# cheap TLD (brand.com -> brand.net -> brand.xyz ...).
SWAP_TLDS = [
    "com", "net", "org", "info", "xyz", "top", "site", "online", "vip", "pro", "live", "club",
    "store", "shop", "icu", "cc", "me", "co", "id", "biz", "asia", "fun", "lol", "sbs", "cfd",
    "click", "link", "bond", "pw", "ink", "win", "bet", "life", "world", "today", "space",
    "website", "tech", "one", "in", "my.id", "biz.id", "web.id",
]


def _swap_candidates(host: str) -> list[str]:
    label = brand_label(host)
    if not label:
        return []
    own = de._registrable(host)
    return [f"{label}.{tld}" for tld in SWAP_TLDS if f"{label}.{tld}" != own]


def fetch_tldswap(config: dict) -> list[dict]:
    """Same brand, other TLDs: keep the names that exist in DNS and are not blocked."""
    from . import trustpositif

    bases = list(dict.fromkeys(config.get("known_hosts", []) + trustpositif.recent_gambling()[-800:][::-1]))
    bases = [b for b in bases if brand_label(b)]
    if not bases:
        raise RuntimeError("Belum ada domain dasar (setujui kandidat atau tunggu indeks TrustPositif)")
    # Confirmed hosts always; a rotating sample of the blocked tail fills the rest.
    known = [b for b in bases if b in set(config.get("known_hosts", []))]
    rest = [b for b in bases if b not in set(known)]
    random.shuffle(rest)
    budget = int(config.get("tldswap_budget", 480))
    guesses: dict[str, str] = {}
    for base in known + rest:
        for name in _swap_candidates(base):
            if name in guesses or de._blocked(name) or trustpositif.lookup(name) == "blocked":
                continue
            guesses[name] = base
        if len(guesses) >= budget:
            break

    with ThreadPoolExecutor(max_workers=32) as executor:
        futures = {executor.submit(de._resolves_public, name): name for name in list(guesses)[:budget]}
        done, _ = wait(list(futures), timeout=45)
    items = [
        de._item(f"https://{name}/", "Lompat TLD", "tldswap:dns", note=f"brand sama dengan {guesses[name]}")
        for future, name in futures.items()
        if future in done and not future.exception() and future.result()
    ]
    return items[: config["max_items"]]


# --- Web archive sweep of institutional domains ----------------------------------

CDX_URL = "https://web.archive.org/cdx/search/cdx"
ARCHIVE_SUFFIXES = ["go.id", "ac.id", "sch.id", "desa.id"]
# Paths of injected gambling pages on hacked CMSs: /slot-gacor/, /stats/...mahjong-ways.html
ARCHIVE_PATTERN = (
    r".*(slot|gacor|togel|maxwin|sbobet|toto|judi|casino|mahjong|scatter|olympus|pragmatic|rtp-).*"
)
_PAGE_COUNTS: dict[str, tuple[float, int]] = {}


def _cdx_get(client: httpx.Client, params: dict) -> httpx.Response:
    """GET the CDX API; one retry after a pause when the archive sheds load."""
    resp = client.get(CDX_URL, params=params)
    if resp.status_code in (429, 502, 503):
        time.sleep(4)
        resp = client.get(CDX_URL, params=params)
    resp.raise_for_status()
    return resp


def _cdx_pages(client: httpx.Client, suffix: str) -> int:
    cached = _PAGE_COUNTS.get(suffix)
    if cached and time.time() - cached[0] < 24 * 3600:
        return cached[1]
    resp = _cdx_get(client, {"url": suffix, "matchType": "domain", "showNumPages": "true"})
    pages = int(resp.text.strip() or 0)
    _PAGE_COUNTS[suffix] = (time.time(), pages)
    return pages


def _cdx_page(client: httpx.Client, suffix: str, page: int) -> list[list[str]]:
    # Only the URL regex runs server-side: adding from=/statuscode: filters makes
    # the archive several times slower, and age is judged client-side instead.
    resp = _cdx_get(client, {
        "url": suffix, "matchType": "domain", "page": str(page),
        "filter": "original:" + ARCHIVE_PATTERN,
        "fl": "original,timestamp", "collapse": "urlkey", "output": "json",
    })
    rows = resp.json()  # "Temporarily Offline" HTML raises here and is reported
    return [r for r in rows[1:] if isinstance(r, list) and len(r) >= 2] if rows else []


def fetch_archive(config: dict) -> list[dict]:
    """Sample the Wayback Machine index of .go.id/.ac.id/... for injected gambling pages.

    Each run reads a few random index pages per suffix (server-side regex filter),
    so successive runs sweep different parts of the namespace. One lead per host:
    its most recent injected URL, kept with its path because that page is the evidence.
    Index pages take 5-40 s each, so the sweep stops at archive_deadline seconds.
    """
    suffixes = config.get("archive_suffixes") or ARCHIVE_SUFFIXES
    per_suffix = int(config.get("archive_pages", 5))
    days = int(config.get("archive_days", 0) or 0)
    since = (datetime.now(UTC) - timedelta(days=days)).strftime("%Y%m%d") if days > 0 else ""
    deadline = float(config.get("archive_deadline", 90))
    errors: list[str] = []
    jobs: list[tuple[str, int]] = []
    with httpx.Client(headers={"User-Agent": de.USER_AGENT}, timeout=45, follow_redirects=True) as client:
        for suffix in suffixes:
            try:
                pages = _cdx_pages(client, suffix)
            except Exception as exc:  # noqa: BLE001 - archive.org is often busy
                errors.append(f"{suffix}: {str(exc)[:80]}")
                continue
            if pages > 0:
                jobs += [(suffix, p) for p in random.sample(range(pages), min(per_suffix, pages))]

        hits: dict[str, dict] = {}

        def run(job: tuple[str, int]) -> list[list[str]]:
            return _cdx_page(client, job[0], job[1])

        # The archive rate-limits aggressive clients; four requests at a time.
        executor = ThreadPoolExecutor(max_workers=4)
        try:
            futures = {executor.submit(run, job): job for job in jobs}
            done, _ = wait(list(futures), timeout=deadline)
        finally:
            executor.shutdown(wait=False, cancel_futures=True)
        for future, job in futures.items():
            if future not in done:
                continue  # still running at the deadline: next scan samples other pages
            try:
                rows = future.result()
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{job[0]}#{job[1]}: {str(exc)[:60]}")
                continue
            for original, stamp in ((r[0], r[1]) for r in rows):
                if since and stamp[:8] < since:
                    continue
                url = original if original.startswith("http") else "https://" + original
                host = de._host(url)
                if not host or de._blocked(host):
                    continue
                entry = hits.setdefault(host, {"url": url, "stamp": stamp, "count": 0})
                entry["count"] += 1
                if stamp > entry["stamp"]:
                    entry["url"], entry["stamp"] = url, stamp
    if not hits and errors and len(errors) >= len(jobs or [1]):
        raise RuntimeError("Wayback Machine tidak merespons: " + "; ".join(errors[:3]))
    # Newest injections first: those sites are most likely still compromised.
    ranked = sorted(hits.items(), key=lambda kv: (kv[1]["stamp"][:6], kv[1]["count"]), reverse=True)
    items = []
    for host, h in ranked[: config["max_items"]]:
        day = f"{h['stamp'][:4]}-{h['stamp'][4:6]}-{h['stamp'][6:8]}"
        items.append(de._item(
            h["url"], "Arsip web (situs institusi)", "archive:wayback",
            note=f"{h['count']} halaman judi terarsip di {host}, terbaru {day}",
        ))
    return items


# --- urlscan.io --------------------------------------------------------------------

URLSCAN_QUERY = (
    'page.title:(gacor OR maxwin OR togel OR "slot online" OR "link alternatif" OR "rtp slot" '
    'OR "bandar togel" OR "situs slot") AND date:>now-3d'
)


def fetch_urlscan(config: dict) -> list[dict]:
    """Pages other people scanned on urlscan.io in the last days whose title is gambling."""
    key = config.get("urlscan_api_key") or ""
    if not key:
        raise RuntimeError("URLSCAN_API_KEY belum diatur (akun gratis urlscan.io)")
    resp = httpx.get(
        "https://urlscan.io/api/v1/search/",
        params={"q": config.get("urlscan_query") or URLSCAN_QUERY, "size": 100},
        headers={"API-Key": key, "User-Agent": de.USER_AGENT},
        timeout=config["timeout"],
    )
    resp.raise_for_status()
    items: list[dict] = []
    seen: set[str] = set()
    for row in resp.json().get("results", []):
        page = row.get("page") or {}
        url = page.get("url") or (row.get("task") or {}).get("url") or ""
        host = de._host(url)
        if not host or de._blocked(host) or host in seen:
            continue
        title = str(page.get("title") or "")
        scored = score_text(title, url, host=host)
        if scored["score"] < 20:
            continue
        seen.add(host)
        # Injected pages on institutional hosts keep their path; that page is the evidence.
        lead = url if scored["institution_compromise"] else de._lead_url(url)
        if lead:
            items.append(de._item(lead, "urlscan.io", "urlscan:title", note=title))
        if len(items) >= config["max_items"]:
            break
    return items


def env_list(name: str) -> list[str]:
    return [x.strip() for x in re.split(r"[,\n]", os.getenv(name, "")) if x.strip()]


# --- Telegram public channel previews ----------------------------------------------

_TG_URL = re.compile(r"https?://[^\s<>\"']{4,300}")


def fetch_telegram(config: dict) -> list[dict]:
    """Gambling promoters post fresh "link alternatif" in public Telegram channels.

    Reads the public web preview (t.me/s/<channel>, no account) of channels that
    gambling sites link to, and returns the gambling domains posted there.
    """
    from bs4 import BeautifulSoup

    from ..security.safe_fetch import safe_get

    handles = list(dict.fromkeys(h.lower() for h in config.get("telegram_channels", []) if h))
    if not handles:
        raise RuntimeError("Belum ada kanal Telegram (dipanen otomatis dari situs judol, atau isi TELEGRAM_CHANNELS)")
    head, tail = handles[:8], handles[8:]
    picked = head + random.sample(tail, min(len(tail), 12))

    def read(handle: str) -> list[tuple[str, str]]:
        try:
            with httpx.Client(headers={"User-Agent": de.BROWSER_UA}, timeout=15) as client:
                page = safe_get(f"https://t.me/s/{handle}", client=client, max_redirects=2,
                                max_bytes=1_500_000, deadline_seconds=20)
        except Exception:  # noqa: BLE001
            return []
        soup = BeautifulSoup(page.content, "html.parser")
        found: list[tuple[str, str]] = []
        for msg in soup.select(".tgme_widget_message_text, .tgme_widget_message_link_preview")[-60:]:
            text = " ".join(msg.get_text(" ", strip=True).split())[:300]
            for a in msg.find_all("a", href=True):
                found.append((a["href"], text))
            for m in _TG_URL.finditer(text):
                found.append((m.group(0), text))
            if msg.name == "a" and msg.get("href"):
                found.append((msg["href"], text))
        return found

    items: list[dict] = []
    seen: set[str] = set()
    with ThreadPoolExecutor(max_workers=6) as executor:
        for handle, rows in zip(picked, executor.map(read, picked)):
            for url, text in rows:
                host = de._host(url)
                if not host or de._blocked(host) or host.endswith("t.me") or host in seen:
                    continue
                if score_text(text, url, host=host)["score"] < 20 and not de._keyword_hit(url, config["keywords"]):
                    continue
                lead = de._lead_url(url)
                if not lead:
                    continue
                seen.add(host)
                items.append(de._item(lead, "Telegram publik", "telegram:channel", note=f"diposting di t.me/{handle}"))
    return items[: config["max_items"]]


# --- Subdomain hunter -------------------------------------------------------------

# Each live subdomain is its own contest entry. Gambling operators run many:
# wl2.brand.com, red6.brand.com, m.brand.com, amp.brand.com ...
SUB_WORDS = [
    "m", "mobile", "wap", "amp", "app", "apk", "web", "link", "login", "daftar", "register", "rtp",
    "live", "promo", "bonus", "vip", "member", "play", "game", "games", "slot", "togel", "casino",
    "bola", "sport", "id", "indo", "new", "baru", "alt", "alternatif", "official", "resmi", "main",
    "cs", "chat", "info", "go", "a", "b", "c", "x", "s", "w", "wl", "red", "blue", "gold", "pro",
] + [f"{p}{n}" for p in ("w", "wl", "m", "link", "red", "s", "a") for n in range(1, 10)]


def _ct_names(client: httpx.Client, base: str) -> set[str]:
    """Subdomain names from Certificate Transparency (Cert Spotter, then crt.sh)."""
    names: set[str] = set()
    try:
        resp = client.get(
            "https://api.certspotter.com/v1/issuances",
            params={"domain": base, "include_subdomains": "true", "expand": "dns_names"},
        )
        if resp.status_code == 200:
            for row in resp.json():
                names.update(str(n).lower() for n in row.get("dns_names", []))
            return names
    except Exception:  # noqa: BLE001 - fall back to crt.sh
        pass
    try:
        resp = client.get("https://crt.sh/", params={"q": f"%.{base}", "output": "json", "exclude": "expired"})
        if resp.status_code == 200:
            for row in resp.json():
                names.update(str(row.get("name_value", "")).lower().split("\n"))
    except Exception:  # noqa: BLE001
        pass
    return names


def fetch_subdomains(config: dict) -> list[dict]:
    """Live subdomains of confirmed sites: from certificates, plus a wildcard-safe DNS
    sweep of common operator prefixes. DNS + public CT logs only."""
    bases = list(dict.fromkeys(config.get("valid_domains") or []))
    if not bases:
        raise RuntimeError("Belum ada domain VALID sebagai dasar")
    random.shuffle(bases)
    bases = bases[: int(config.get("subdomain_bases", 12))]
    known = set(config.get("known_all_hosts") or [])
    budget = int(config.get("subdomain_budget", 600))

    found: dict[str, str] = {}
    with httpx.Client(headers={"User-Agent": de.USER_AGENT}, timeout=20) as client, \
            ThreadPoolExecutor(max_workers=4) as pool:
        ct = dict(zip(bases, pool.map(lambda b: _ct_names(client, b), bases)))
    for base, names in ct.items():
        for name in names:
            name = name.strip().lstrip("*.").rstrip(".")
            if name.endswith("." + base) and not name.startswith("www.") and name not in known:
                found.setdefault(name, f"sertifikat {base}")

    guesses = {f"{w}.{base}": base for base in bases for w in SUB_WORDS}
    guesses = {n: b for n, b in list(guesses.items())[:budget] if n not in known and n not in found}
    with ThreadPoolExecutor(max_workers=32) as pool:
        wild = {b: pool.submit(de._resolves_public, f"cdw-{random.randint(10**6, 10**7)}.{b}") for b in bases}
        ct_live = {n: pool.submit(de._resolves_public, n) for n in found}
        dns = {n: pool.submit(de._resolves_public, n) for n in guesses}
        done, _ = wait(list(wild.values()) + list(ct_live.values()) + list(dns.values()), timeout=45)
    wildcard = {b for b, f in wild.items() if f in done and f.result()}

    items: list[dict] = []
    for name, note in found.items():
        f = ct_live[name]
        if f in done and f.result():
            items.append(de._item(f"https://{name}/", "Subdomain Hunter", "subdomain:ct", note=note))
    for name, base in guesses.items():
        f = dns[name]
        if base not in wildcard and f in done and f.result():
            items.append(de._item(f"https://{name}/", "Subdomain Hunter", "subdomain:dns", note=f"subdomain {base}"))
    return items[: config["max_items"]]


# --- Pinjol ilegal and phishing hunters ---------------------------------------------

PINJOL_KEYWORDS = [
    "pinjol", "pinjaman", "pinjamandana", "danacepat", "dana-cepat", "uangcepat", "kreditcepat",
    "cairkilat", "cair-cepat", "pinjamuang", "modalktp", "tanpajaminan", "kta-online", "pinjamdana",
    "dana-tunai", "danatunai", "pinjamanonline", "pinjolcepat", "limitkredit", "kreditonline",
]

# Imitations of Indonesian banks, e-wallets and agencies in new certificate names.
PHISH_KEYWORDS = [
    "klikbca", "mybca", "bcamobile", "bca-id", "brimo", "bri-id", "bribank", "livin-mandiri",
    "mandiri-id", "bnimobile", "bni-id", "bsi-mobile", "danakaget", "dana-kaget", "dana-id",
    "klaim-dana", "ovo-id", "ovopoint", "gopay-id", "shopeepay-id", "bpjs-", "coretax", "djponline",
    "pln-token", "jne-resi", "jnt-resi", "cek-resi", "undangan-digital",
]


def _ct_hunt(config: dict, pool: list[str], per_run: int, source: str, signal: str) -> list[dict]:
    from .legit import is_legit

    sub = {
        **config,
        "crtsh_keywords": random.sample(pool, min(per_run, len(pool))),
        "keywords": pool,
        "tlds": [],
        "crtsh_days": int(config.get("crtsh_days", 30)),
    }
    try:
        items = de.fetch_crtsh(sub)
    except RuntimeError:
        # crt.sh is often down: fall back to guessing names in DNS.
        items = _dns_guesses(pool, source, int(config.get("guess_budget", 400)))
    out = []
    for item in items:
        if is_legit(de._host(item["url"])):
            continue
        out.append({**item, "source": source, "signal": signal})
    return out


GUESS_TLDS = ["my.id", "biz.id", "web.id", "id", "com", "net", "xyz", "online", "site", "top", "vip", "cc", "info"]
GUESS_SUFFIXES = ["", "-id", "id", "24", "-online", "online", "resmi", "-resmi", "app", "-app"]


def _dns_guesses(pool: list[str], source: str, budget: int) -> list[dict]:
    names = [f"{k.strip('-')}{s}.{t}" for k in pool for s in GUESS_SUFFIXES for t in GUESS_TLDS]
    random.shuffle(names)
    names = names[:budget]
    with ThreadPoolExecutor(max_workers=32) as ex:
        futures = {ex.submit(de._resolves_public, n): n for n in names}
        done, _ = wait(futures, timeout=40)
    return [de._item(f"https://{futures[f]}/", source, "dns:guess") for f in done if f.result()]


def fetch_pinjol(config: dict) -> list[dict]:
    """New pinjol-looking domains from CT logs, minus licensed (OJK) lenders."""
    return _ct_hunt(config, PINJOL_KEYWORDS, 8, "Pemburu pinjol ilegal", "ct:pinjol")


def fetch_phishing(config: dict) -> list[dict]:
    """New domains imitating Indonesian banks/e-wallets, minus the official ones."""
    return _ct_hunt(config, PHISH_KEYWORDS, 8, "Pemburu phishing", "ct:phishing")


INVEST_KEYWORDS = [
    "robottrading", "robot-trading", "profitharian", "profit-harian", "investasi", "invest-id", "tradingpro",
    "forexpro", "cuanharian", "cuan-harian", "doubledana", "miningpro", "cloudmining", "binaryoption",
    "fixedprofit", "dividenharian", "asetkripto", "kriptoprofit",
]
JOB_KEYWORDS = [
    "kerjaonline", "kerja-online", "lokerkerja", "loker-online", "tugasharian", "tugas-online", "freelancelike",
    "likeberbayar", "kerjadarirumah", "gajiharian", "komisiharian", "rekrutmen-", "lowongan-kerja",
    "taskonline", "kerjasampingan",
]
DRUG_KEYWORDS = [
    "cytotec", "misoprostol", "gastrul", "obataborsi", "obat-aborsi", "obatpenggugur", "penggugurkandungan",
    "obattelatbulan", "jualcytotec", "tramadol", "obatkeras", "apotekaborsi", "jualobat",
]


def fetch_investasi(config: dict) -> list[dict]:
    """New domains named like robot trading / guaranteed-profit schemes, minus licensed platforms."""
    return _ct_hunt(config, INVEST_KEYWORDS, 8, "Pemburu investasi ilegal", "ct:investasi")


def fetch_lowongan(config: dict) -> list[dict]:
    """New domains named like paid-task / work-from-home job offers, minus real job portals."""
    return _ct_hunt(config, JOB_KEYWORDS, 8, "Pemburu lowongan palsu", "ct:lowongan")


def fetch_obat(config: dict) -> list[dict]:
    """New domains selling abortion pills / prescription drugs, minus licensed pharmacies."""
    return _ct_hunt(config, DRUG_KEYWORDS, 8, "Pemburu obat ilegal", "ct:obat")


# --- Extra public phishing feed ------------------------------------------------------

# Accumulated list of active phishing domains (~400k); filtered to Indonesian targets it
# still holds thousands, so each run inspects a fresh random sample.
PHISHDB_URL = "https://raw.githubusercontent.com/mitchellkrogza/Phishing.Database/master/phishing-domains-ACTIVE.txt"
_ID_TARGETS = re.compile(
    r"(?:^|[.\-])(?:klikbca|mybca|bca|brimo|bri|bribank|mandiri|livin|bni|bsi|danakaget|dana|ovo|gopay|shopeepay|"
    r"bpjs|djp|coretax|pln|jne|jnt|posindo|telkomsel|indihome|jenius|seabank|akulaku|kredivo)(?:$|[.\-]|\d)"
    r"|\.(?:co|my|web|biz|or|ac|go|sch|desa)\.id$|\.id$",
    re.IGNORECASE,
)
_PHISHDB_CACHE: dict = {"at": 0.0, "domains": []}
PHISHDB_TTL = 6 * 3600


def _phishdb_domains() -> list[str]:
    if time.time() - _PHISHDB_CACHE["at"] < PHISHDB_TTL and _PHISHDB_CACHE["domains"]:
        return _PHISHDB_CACHE["domains"]
    resp = httpx.get(PHISHDB_URL, headers={"User-Agent": de.USER_AGENT}, timeout=90)
    resp.raise_for_status()
    domains = [d.strip().lower() for d in resp.text.splitlines() if _ID_TARGETS.search(d.strip())]
    _PHISHDB_CACHE.update(at=time.time(), domains=domains)
    return domains


def fetch_phishdb(config: dict) -> list[dict]:
    """Phishing.Database active domains aimed at Indonesian users (random sample per run)."""
    from .legit import is_legit

    known = set(config.get("known_all_hosts") or [])
    pool = [d for d in _phishdb_domains() if d not in known and not de._blocked(d) and not is_legit(d)]
    # Most listed phishing domains die within days: keep only names that still resolve.
    sample = random.sample(pool, min(len(pool), config["max_items"] * 5))
    with ThreadPoolExecutor(max_workers=32) as ex:
        futures = {ex.submit(de._resolves_public, d): d for d in sample}
        done, _ = wait(futures, timeout=40)
    live = [futures[f] for f in done if f.result()][: config["max_items"]]
    return [de._item(f"https://{d}/", "Phishing.Database", "feed:phishdb") for d in live]
