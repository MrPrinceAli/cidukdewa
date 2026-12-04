"""Operator fingerprints and page facts from a public page (read-only).

Everything here works on what the site serves to an anonymous visitor: the HTML
of the public page, its response headers, its favicon, and its TLS certificate.
Nothing logs in, probes hidden paths, or changes the site.

Fingerprints (stored per candidate) link domains run by one operator:
  tracker  GA4/UA/GTM/AdSense/Pixel/TikTok/LiveChat/Tawk/Crisp/Histats/... IDs
  favicon  Shodan-style mmh3 hash of the favicon
  cert     SHA-256 of the TLS certificate (multi-domain certificates)
  apk      Play Store package or APK file name
  pattern  brand stem of the domain name (jagotogel.xyz ~ jagotogel.top)
  redirect the page redirects to / declares (canonical, amphtml, og:url) another domain
  contact  Telegram handle / WhatsApp number shown as customer service
  infra    IP address (weak: never links domains on its own; skipped behind CDNs)

Facts (one JSON per candidate) back the contest's evidence items: judol
markers, licence claims, publicly displayed payment details, ad networks,
mirror lists, server fingerprint, and parked-domain detection.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import socket
import sqlite3
import ssl
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from ..db import new_id, utcnow
from .domains import registrable
from .links import brand_label, brand_stem, head_links

# --- favicon hash (Shodan's http.favicon.hash) --------------------------------


def _murmur3_32(data: bytes, seed: int = 0) -> int:
    c1, c2 = 0xCC9E2D51, 0x1B873593
    length = len(data)
    h = seed & 0xFFFFFFFF
    rounded = length - (length % 4)
    for i in range(0, rounded, 4):
        k = int.from_bytes(data[i:i + 4], "little")
        k = (k * c1) & 0xFFFFFFFF
        k = ((k << 15) | (k >> 17)) & 0xFFFFFFFF
        k = (k * c2) & 0xFFFFFFFF
        h ^= k
        h = ((h << 13) | (h >> 19)) & 0xFFFFFFFF
        h = (h * 5 + 0xE6546B64) & 0xFFFFFFFF
    k = 0
    tail = length & 3
    if tail == 3:
        k ^= data[rounded + 2] << 16
    if tail >= 2:
        k ^= data[rounded + 1] << 8
    if tail >= 1:
        k ^= data[rounded]
        k = (k * c1) & 0xFFFFFFFF
        k = ((k << 15) | (k >> 17)) & 0xFFFFFFFF
        k = (k * c2) & 0xFFFFFFFF
        h ^= k
    h ^= length
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & 0xFFFFFFFF
    h ^= h >> 16
    return h - 0x100000000 if h & 0x80000000 else h


def favicon_hash(content: bytes) -> int:
    """Same value Shodan/FOFA show as the favicon hash (mmh3 of base64 with newlines)."""
    return _murmur3_32(base64.encodebytes(content))


# --- extraction patterns ------------------------------------------------------

_TRACKERS: list[tuple[str, re.Pattern]] = [
    ("ga4", re.compile(r"""(?:gtag\(\s*['"]config['"]\s*,\s*['"]|googletagmanager\.com/gtag/js\?id=)(G-[A-Z0-9]{6,12})""")),
    ("ua", re.compile(r"\b(UA-\d{4,10}-\d{1,4})\b")),
    ("gtm", re.compile(r"\b(GTM-[A-Z0-9]{4,9})\b")),
    ("google_ads", re.compile(r"""(?:gtag\(\s*['"]config['"]\s*,\s*['"]|gtag/js\?id=)(AW-\d{6,12})""")),
    ("adsense", re.compile(r"\b(ca-pub-\d{10,20})\b")),
    ("fb_pixel", re.compile(r"""fbq\(\s*['"]init['"]\s*,\s*['"]?(\d{10,20})""")),
    ("tiktok_pixel", re.compile(r"""ttq\.load\(\s*['"]([A-Z0-9]{15,25})['"]""")),
    ("livechat", re.compile(r"""__lc\.license\s*=\s*(\d{5,10})""")),
    ("tawk", re.compile(r"embed\.tawk\.to/([a-f0-9]{24}/[a-z0-9]{6,12})")),
    ("crisp", re.compile(r"""CRISP_WEBSITE_ID\s*=\s*['"]([a-f0-9-]{36})['"]""")),
    ("histats", re.compile(r"""Histats\.start['"]\s*,\s*['"]1\s*,\s*(\d{5,9})""")),
    ("statcounter", re.compile(r"""sc_project\s*=\s*(\d{5,10})""")),
    ("yandex_metrika", re.compile(r"""\bym\(\s*(\d{6,10})\s*,\s*['"]init""")),
    ("clarity", re.compile(r"""clarity\.ms/tag/['"]?\s*\+?\s*['"]?([a-z0-9]{8,12})""")),
    ("clarity", re.compile(r"""\(\s*window\s*,\s*document\s*,\s*['"]clarity['"]\s*,\s*['"]script['"]\s*,\s*['"]([a-z0-9]{8,12})['"]""")),
    ("cf_beacon", re.compile(r"""cloudflareinsights\.com/beacon[^>]{0,200}?['"]token['"]\s*:\s*['"]([a-f0-9]{32})['"]""")),
    ("onesignal", re.compile(r"""OneSignal[\s\S]{0,200}?appId\s*:\s*['"]([a-f0-9-]{36})['"]""")),
    ("jivo", re.compile(r"code\.jivosite\.com/widget/([A-Za-z0-9]{6,16})")),
    ("zendesk", re.compile(r"static\.zdassets\.com/ekr/snippet\.js\?key=([a-f0-9-]{36})")),
    ("smartsupp", re.compile(r"""_smartsupp\.key\s*=\s*['"]([a-f0-9]{40})['"]""")),
]

AD_NETWORKS: dict[str, re.Pattern] = {
    "Google AdSense": re.compile(r"pagead2\.googlesyndication\.com|adsbygoogle", re.I),
    "Adsterra": re.compile(r"adsterra|highperformanceformat\.com|profitablecpmrate|effectiveratecpm", re.I),
    "PropellerAds": re.compile(r"propellerads|propu\.sh|prplads", re.I),
    "Monetag": re.compile(r"monetag|alwingulla\.com|ofklefkian\.com", re.I),
    "PopAds": re.compile(r"popads\.net|popcash\.net", re.I),
    "ExoClick": re.compile(r"exoclick|magsrv\.com|exosrv\.com", re.I),
    "HilltopAds": re.compile(r"hilltopads", re.I),
    "Clickadu": re.compile(r"clickadu", re.I),
    "Adcash": re.compile(r"adcash|acscdn\.com", re.I),
    "A-ADS": re.compile(r"a-ads\.com", re.I),
    "Meta Pixel": re.compile(r"connect\.facebook\.net/[^\"']*fbevents\.js", re.I),
}

_LICENSE = re.compile(
    r"(PAGCOR|Cura[cç]ao(?:\s+e?Gaming)?|Gaming\s+Cura[cç]ao|Malta\s+Gaming\s+Authority|\bMGA\b|"
    r"First\s+Cagayan|Isle\s+of\s+Man|BMM\s*Test\s*Labs|iTech\s*Labs|\bGLI\b|Gaming\s+Laborator(?:y|ies)|"
    r"Gaming\s+Control\s+Board|berlisensi(?:\s+resmi)?|lisensi\s+resmi|licen[cs]ed\s+(?:and\s+regulated\s+)?by)",
    re.I,
)
_ADULT = re.compile(r"(\b18\s*\+|\b21\s*\+|responsible\s+gaming|bermain\s+secara\s+bertanggung\s+jawab)", re.I)

BANKS = [
    "BCA", "BRI", "BNI", "Mandiri", "CIMB Niaga", "CIMB", "Danamon", "Permata", "BSI", "BTN", "Panin",
    "Maybank", "OCBC", "Bank Jago", "SeaBank", "Jenius", "Bank Neo", "Bank Mega", "Sinarmas", "BJB",
    "Bank DKI", "Allo Bank", "Bank Raya", "BPD",
]
EWALLETS = ["DANA", "OVO", "GoPay", "Gopay", "LinkAja", "ShopeePay", "Sakuku"]
_BANK_RX = re.compile(r"\b(" + "|".join(re.escape(b) for b in BANKS) + r")\b")
_EWALLET_RX = re.compile(r"\b(" + "|".join(re.escape(w) for w in EWALLETS) + r")\b")
_ACCOUNT_RX = re.compile(r"(?<![\d.,])(\d(?:[ \-]?\d){7,17})(?![\d.,])")
_THOUSANDS = re.compile(r"^\d{1,3}(?:[.,]\d{3})+$")
# Owner name: capitalised words after "a/n", "atas nama" (stops at punctuation / lower-case words).
_HOLDER_RX = re.compile(
    r"(?i:a\.?\s*/\s*n\.?|atas\s+nama|nama\s+rekening)\s*:?\s*"
    r"((?:[A-Z][A-Za-z']+|[A-Z]\.)(?:\s+(?:[A-Z][A-Za-z']+|[A-Z]\.)){0,4})"
)
_PHONE_RX = re.compile(r"(?<!\d)((?:\+?62|0)8\d{7,11})(?!\d)")
_NMID_RX = re.compile(r"NMID\s*[:\-]?\s*(ID\d{10,15})", re.I)
_VA_RX = re.compile(r"(?:virtual\s+account|\bVA\b)[^\d\n]{0,30}(\d{10,20})", re.I)

_PLAYSTORE = re.compile(r"play\.google\.com/store/apps/details\?id=([A-Za-z0-9_.]{3,120})")
_APK = re.compile(r"""href=["']([^"']+\.apk)(?:\?[^"']*)?["']""", re.I)
_TELEGRAM = re.compile(r"(?:t\.me|telegram\.me)/(?!s/|share|joinchat|\+)([A-Za-z][A-Za-z0-9_]{4,31})")
_WHATSAPP = re.compile(r"(?:wa\.me/|api\.whatsapp\.com/send\?phone=|whatsapp\.com/send\?phone=)\+?(\d{9,15})")
_GENERATOR = re.compile(r"""<meta[^>]+name=["']generator["'][^>]+content=["']([^"']{2,80})["']""", re.I)

PARKED_MARKERS = [
    "domain is for sale", "this domain may be for sale", "buy this domain", "is parked", "parked domain",
    "parkingcrew", "sedoparking", "sedo domain parking", "afternic", "hugedomains", "dan.com", "bodis.com",
    "domain dijual", "dijual domain", "this domain has been registered", "domain expired", "this domain has expired",
    "renew this domain", "account suspended", "suspendedpage", "this account has been suspended",
    "website is suspended", "default web site page", "welcome to nginx", "apache2 ubuntu default page",
    "apache2 debian default page", "it works!", "future home of", "related searches", "coming soon",
    "under construction", "website sedang dalam perbaikan", "index of /", "domain registered at",
    "this site can’t be reached", "web server is down", "origin is unreachable",
]
PARKING_HOSTS = {
    "sedo.com", "dan.com", "afternic.com", "hugedomains.com", "bodis.com", "parkingcrew.net", "above.com",
    "domainmarket.com", "undeveloped.com", "sav.com", "porkbun.com", "namecheap.com", "godaddy.com",
}

CDN_HEADERS = [
    ("Cloudflare", lambda h: "cf-ray" in h or h.get("server", "").lower() == "cloudflare"),
    ("Amazon CloudFront", lambda h: "x-amz-cf-id" in h),
    ("Fastly", lambda h: "x-served-by" in h and "cache-" in h.get("x-served-by", "")),
    ("Vercel", lambda h: "x-vercel-id" in h),
    ("Netlify", lambda h: "x-nf-request-id" in h),
    ("Akamai", lambda h: any(k.startswith("x-akamai") for k in h)),
    ("Sucuri", lambda h: "x-sucuri-id" in h),
    ("DDoS-Guard", lambda h: "ddos-guard" in h.get("server", "").lower()),
    ("BunnyCDN", lambda h: h.get("server", "").lower().startswith("bunnycdn")),
]

# Handbook signal classes; "infra" is weak (never links alone, never counted alone).
HANDBOOK_CLASSES = {"favicon", "tracker", "cert", "apk", "infra", "pattern"}
STRONG_LINK_CLASSES = {"tracker", "cert", "apk", "redirect", "contact"}


def _visible_text(soup: BeautifulSoup) -> str:
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    return " ".join(soup.get_text(" ", strip=True).split())


def _quote(text: str, start: int, end: int, pad: int = 40) -> str:
    return text[max(0, start - pad): min(len(text), end + pad)].strip()


def detect_cdn(headers: dict) -> str | None:
    h = {k.lower(): str(v) for k, v in (headers or {}).items()}
    for name, test in CDN_HEADERS:
        try:
            if test(h):
                return name
        except Exception:  # noqa: BLE001
            continue
    return None


def parked_reason(title: str | None, text: str, final_url: str | None) -> str | None:
    host = (urlsplit(final_url or "").hostname or "").lower()
    if host and registrable(host) in PARKING_HOSTS:
        return f"dialihkan ke {registrable(host)}"
    blob = f"{title or ''} {text[:3000]}".lower()
    for marker in PARKED_MARKERS:
        if marker in blob:
            return f"penanda halaman parkir/mati: '{marker}'"
    return None


_HOLDER_STOP = {
    "link", "alternatif", "daftar", "login", "masuk", "bank", "deposit", "depo", "minimal", "min", "telegram",
    "whatsapp", "wa", "download", "apk", "slot", "togel", "bonus", "via", "dana", "ovo", "gopay", "bca", "bri",
    "bni", "mandiri", "qris", "rekening", "no", "nomor", "withdraw", "wd", "promo", "hubungi", "livechat",
}


def _holder(match: re.Match | None) -> str | None:
    if not match:
        return None
    words = []
    for word in match.group(1).split():
        if word.lower().strip(".") in _HOLDER_STOP:
            break
        words.append(word)
    return " ".join(words) or None


def extract_payments(text: str) -> dict:
    """Payment details printed on the public page (never behind a login)."""
    banks = sorted({m.group(1) for m in _BANK_RX.finditer(text)})
    ewallets = sorted({m.group(1).replace("Gopay", "GoPay") for m in _EWALLET_RX.finditer(text)})
    accounts: list[dict] = []
    for m in _BANK_RX.finditer(text):
        window = text[m.end(): m.end() + 90]
        num = _ACCOUNT_RX.search(window)
        if not num:
            continue
        raw = num.group(1)
        digits = re.sub(r"\D", "", raw)
        if _THOUSANDS.match(raw) or not 8 <= len(digits) <= 18 or _PHONE_RX.fullmatch(digits):
            continue
        holder = _HOLDER_RX.search(text[m.start(): m.end() + 160])
        entry = {
            "bank": m.group(1), "number": digits,
            "holder": _holder(holder),
            "quote": _quote(text, m.start(), m.end() + num.end()),
        }
        if entry["number"] not in {a["number"] for a in accounts}:
            accounts.append(entry)
    wallets: list[dict] = []
    for m in _EWALLET_RX.finditer(text):
        num = _PHONE_RX.search(text[m.end(): m.end() + 60])
        if not num:
            continue
        holder = _HOLDER_RX.search(text[m.end(): m.end() + 140])
        entry = {
            "wallet": m.group(1).replace("Gopay", "GoPay"), "number": num.group(1),
            "holder": _holder(holder),
            "quote": _quote(text, m.start(), m.end() + num.end()),
        }
        if entry["number"] not in {w["number"] for w in wallets}:
            wallets.append(entry)
    qris = [{"nmid": m.group(1), "quote": _quote(text, m.start(), m.end())} for m in _NMID_RX.finditer(text)]
    va = [{"number": m.group(1), "prefix": m.group(1)[:5], "quote": _quote(text, m.start(), m.end())}
          for m in _VA_RX.finditer(text)]
    return {
        "banks_listed": banks, "ewallets_listed": ewallets, "accounts": accounts[:20],
        "ewallets": wallets[:20], "qris": qris[:10], "va": va[:10],
        "qris_mentioned": bool(re.search(r"\bQRIS\b", text)),
    }


def analyze_page(html: bytes | str, final_url: str, headers: dict | None = None,
                 dns_summary: dict | None = None) -> dict:
    """Facts + fingerprints of one public page. Pure function (no network)."""
    raw = html.decode("utf-8", errors="ignore") if isinstance(html, bytes) else (html or "")
    raw = raw[:3_000_000]
    headers = {k.lower(): str(v) for k, v in (headers or {}).items()}
    host = (urlsplit(final_url).hostname or "").lower()
    own = registrable(host)
    soup = BeautifulSoup(raw, "html.parser")
    title = soup.title.string.strip()[:300] if soup.title and soup.title.string else None
    heads = head_links(soup, final_url)
    anchors = []
    for a in soup.find_all("a", href=True)[:600]:
        url = urljoin(final_url, a["href"].strip())
        if url.startswith(("http://", "https://")):
            anchors.append((url, " ".join(a.get_text(" ", strip=True).split())[:120]))
    text = _visible_text(soup)

    fps: list[dict] = []

    def fp(kind: str, value: str, cls: str, weak: bool = False) -> None:
        value = str(value).strip()
        if value and not any(f["kind"] == kind and f["value"] == value for f in fps):
            fps.append({"kind": kind, "value": value, "signal_class": cls, "weak": weak})

    trackers = []
    for kind, rx in _TRACKERS:
        for m in rx.finditer(raw):
            fp(kind, m.group(1), "tracker")
            if not any(t["kind"] == kind and t["value"] == m.group(1) for t in trackers):
                trackers.append({"kind": kind, "value": m.group(1)})
    ads = [name for name, rx in AD_NETWORKS.items() if rx.search(raw)]

    apks = []
    for m in _PLAYSTORE.finditer(raw):
        fp("playstore", m.group(1), "apk")
        apks.append({"type": "playstore", "value": m.group(1)})
    for m in _APK.finditer(raw):
        apk_url = urljoin(final_url, m.group(1))
        name = apk_url.rsplit("/", 1)[-1].lower()
        fp("apk_file", name, "apk")
        apks.append({"type": "apk", "value": apk_url[:300]})

    contacts = {"telegram": [], "whatsapp": []}
    for m in _TELEGRAM.finditer(raw):
        handle = m.group(1).lower()
        if handle not in contacts["telegram"]:
            contacts["telegram"].append(handle)
            fp("telegram", handle, "contact")
    for m in _WHATSAPP.finditer(raw):
        num = m.group(1)
        if num not in contacts["whatsapp"]:
            contacts["whatsapp"].append(num)
            fp("whatsapp", num, "contact")

    label = brand_label(host)
    if label:
        stem = brand_stem(label)
        if len(stem) >= 6:
            fp("name_stem", stem, "pattern")

    redirects = []
    final_reg = registrable(host)
    for url, kind in heads:
        target = registrable(urlsplit(url).hostname or "")
        if target and target != own and kind in {"amphtml", "canonical", "og:url"}:
            fp("declares", target, "redirect")
            redirects.append({"kind": kind, "target": target, "url": url})

    cdn = detect_cdn(headers)
    ips = list((dns_summary or {}).get(host) or [])
    if not cdn:
        for ip in ips[:4]:
            fp("ip", ip, "infra", weak=True)

    # Mirrors: outbound links to other domains labelled as alternative/login links.
    mirror_rx = re.compile(r"alternatif|alternative|mirror|link\s*\d|login|daftar|masuk|official|resmi|backup|cadangan", re.I)
    from .discovery_engine import _blocked  # messengers, app stores, big platforms

    mirrors: dict[str, dict] = {}
    for url, label_text in anchors:
        target_host = (urlsplit(url).hostname or "").lower()
        target = registrable(target_host)
        if not target or target == own or target in mirrors or _blocked(target_host):
            continue
        if mirror_rx.search(label_text) or mirror_rx.search(url):
            mirrors[target] = {"url": url[:300], "text": label_text, "domain": target}

    legal = []
    for m in _LICENSE.finditer(text):
        legal.append({"claim": m.group(1), "quote": _quote(text, m.start(), m.end())})
        if len(legal) >= 8:
            break
    adult = [{"claim": m.group(1), "quote": _quote(text, m.start(), m.end())} for m in list(_ADULT.finditer(text))[:3]]
    generator = _GENERATOR.search(raw)

    facts = {
        "final_url": final_url,
        "final_domain": final_reg,
        "title": title,
        "text_length": len(text),
        "parked": parked_reason(title, text, final_url),
        "trackers": trackers,
        "ad_networks": ads,
        "apks": apks[:10],
        "contacts": contacts,
        "declared_links": redirects,
        "mirrors": list(mirrors.values())[:30],
        "legal_claims": legal,
        "adult_badges": adult,
        "payments": extract_payments(text),
        "server": {
            "server": headers.get("server"), "x_powered_by": headers.get("x-powered-by"),
            "cdn": cdn, "generator": generator.group(1) if generator else None, "ips": ips[:6],
        },
    }
    return {"facts": facts, "fingerprints": fps, "text": text}


# --- network helpers (bounded, SSRF-checked) ---------------------------------


def fetch_favicon(final_url: str, html: bytes | str, timeout: float = 8.0) -> dict | None:
    from ..security.safe_fetch import safe_get

    raw = html.decode("utf-8", errors="ignore") if isinstance(html, bytes) else (html or "")
    soup = BeautifulSoup(raw[:500_000], "html.parser")
    href = None
    for tag in soup.find_all("link", href=True):
        rels = tag.get("rel") or []
        rels = rels.split() if isinstance(rels, str) else rels
        if any("icon" in r.lower() for r in rels):
            href = tag["href"].strip()
            break
    if href and href.startswith("data:"):
        try:
            data = base64.b64decode(href.split(",", 1)[1])
            return {"hash": favicon_hash(data), "url": "data:", "bytes": len(data)}
        except Exception:  # noqa: BLE001
            return None
    url = urljoin(final_url, href) if href else urljoin(final_url, "/favicon.ico")
    try:
        with httpx.Client(timeout=timeout, headers={"User-Agent": "Mozilla/5.0"}) as client:
            res = safe_get(url, client=client, max_redirects=3, max_bytes=300_000, deadline_seconds=timeout + 4)
    except Exception:  # noqa: BLE001
        return None
    ctype = res.content_type.lower()
    if res.status >= 400 or len(res.content) < 100 or "html" in ctype:
        return None
    return {"hash": favicon_hash(res.content), "url": res.final_url, "bytes": len(res.content)}


def fetch_certificate(host: str, timeout: float = 8.0) -> dict | None:
    """The TLS certificate the site presents (subject names, issuer, SHA-256)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes

    from ..security.safe_fetch import _prefer_ipv4
    from ..security.ssrf import check_url_safe

    verdict = check_url_safe(f"https://{host}/")
    if not verdict.safe or not verdict.resolved_ips:
        return None
    ip = _prefer_ipv4(verdict.resolved_ips)[0].strip("[]")
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # we read the certificate, we do not trust it
    try:
        with socket.create_connection((ip, 443), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as tls:
                der = tls.getpeercert(binary_form=True)
    except (OSError, ssl.SSLError):
        return None
    if not der:
        return None
    cert = x509.load_der_x509_certificate(der)
    try:
        names = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(
            x509.DNSName)
    except x509.ExtensionNotFound:
        names = []
    return {
        "sha256": cert.fingerprint(hashes.SHA256()).hex(),
        "issuer": cert.issuer.rfc4514_string()[:200],
        "not_before": cert.not_valid_before_utc.isoformat(),
        "not_after": cert.not_valid_after_utc.isoformat(),
        "san": [n.lower().lstrip("*.") for n in names][:200],
    }


def cert_fingerprints(cert: dict | None, own: str) -> list[dict]:
    """A certificate shared by several of an operator's domains links them."""
    if not cert:
        return []
    others = {registrable(n) for n in cert.get("san", [])} - {own, ""}
    if not others or len(others) > 50:  # single-domain or shared-hosting certificate
        return []
    return [{"kind": "cert_sha256", "value": cert["sha256"], "signal_class": "cert", "weak": False}]


# --- persistence -------------------------------------------------------------


def store(conn: sqlite3.Connection, workspace_id: str, candidate_id: str, domain: str,
          fps: list[dict], facts: dict) -> None:
    conn.execute("DELETE FROM fingerprints WHERE candidate_id = ?", (candidate_id,))
    now = utcnow()
    for f in fps:
        conn.execute(
            "INSERT OR IGNORE INTO fingerprints (id, workspace_id, candidate_id, domain, kind, value,"
            " signal_class, weak, observed_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (new_id(), workspace_id, candidate_id, domain, f["kind"], f["value"][:300],
             f["signal_class"], 1 if f.get("weak") else 0, now),
        )
    conn.execute(
        "INSERT INTO page_facts (candidate_id, workspace_id, facts, updated_at) VALUES (?,?,?,?)"
        " ON CONFLICT(candidate_id) DO UPDATE SET facts = excluded.facts, updated_at = excluded.updated_at",
        (candidate_id, workspace_id, json.dumps(facts, ensure_ascii=False), now),
    )


def load_facts(conn: sqlite3.Connection, candidate_id: str) -> dict:
    row = conn.execute("SELECT facts FROM page_facts WHERE candidate_id = ?", (candidate_id,)).fetchone()
    try:
        return json.loads(row["facts"]) if row else {}
    except ValueError:
        return {}


def merge_facts(conn: sqlite3.Connection, workspace_id: str, candidate_id: str, extra: dict) -> dict:
    facts = load_facts(conn, candidate_id)
    facts.update(extra)
    conn.execute(
        "INSERT INTO page_facts (candidate_id, workspace_id, facts, updated_at) VALUES (?,?,?,?)"
        " ON CONFLICT(candidate_id) DO UPDATE SET facts = excluded.facts, updated_at = excluded.updated_at",
        (candidate_id, workspace_id, json.dumps(facts, ensure_ascii=False), utcnow()),
    )
    return facts


def content_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
