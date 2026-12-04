"""Small link helpers shared by inspection and discovery."""
from __future__ import annotations

import re

# location.href = "...", location.replace("..."), window.open("..."), data-href="..."
_SCRIPT_URL = re.compile(
    r"""(?:location(?:\.href)?\s*=\s*|location\.(?:replace|assign)\(\s*|window\.open\(\s*|data-(?:href|url|link)\s*=\s*)
        ["'](https?://[^"'\s<>]{4,300})["']""",
    re.IGNORECASE | re.VERBOSE,
)


def script_urls(html: str, limit: int = 30) -> list[str]:
    """Absolute URLs that page scripts/attributes redirect or link to."""
    seen: list[str] = []
    for match in _SCRIPT_URL.finditer(html or ""):
        url = match.group(1)
        if url not in seen:
            seen.append(url)
        if len(seen) >= limit:
            break
    return seen


_DIGITS = re.compile(r"\d+")


def sequence_neighbors(host: str, forward: int = 4, backward: int = 2) -> list[str]:
    """Domains that differ only in their serial number: toto78042.com -> toto78043.com ...

    Uses the last digit run of the left-most label that has one, keeps zero
    padding, and never goes below zero.
    """
    labels = host.lower().split(".")
    for idx, label in enumerate(labels[:-1]):
        runs = list(_DIGITS.finditer(label))
        if not runs:
            continue
        run = runs[-1]
        digits = run.group(0)
        if len(digits) > 7:
            return []
        value, width = int(digits), len(digits)
        out: list[str] = []
        for delta in list(range(1, forward + 1)) + [-d for d in range(1, backward + 1)]:
            n = value + delta
            if n < 0:
                continue
            num = str(n).zfill(width) if digits.startswith("0") else str(n)
            new_label = label[: run.start()] + num + label[run.end():]
            out.append(".".join(labels[:idx] + [new_label] + labels[idx + 1:]))
        return out
    return []


# <link rel="amphtml|canonical|alternate"> and og:url. Parasite pages injected into
# institutional sites and SEO mirrors point at the operator's real domain here,
# often without a single visible <a> link to it.
_HEAD_RELS = {"amphtml", "canonical", "alternate"}


def head_links(soup, base_url: str | None = None, limit: int = 10) -> list[tuple[str, str]]:
    """(absolute_url, kind) pairs from <link rel=...> and og:url, in document order."""
    from urllib.parse import urljoin

    out: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(href: str | None, kind: str) -> None:
        href = (href or "").strip()
        if not href:
            return
        url = urljoin(base_url, href) if base_url else href
        if not url.startswith(("http://", "https://")) or url in seen:
            return
        seen.add(url)
        out.append((url[:500], kind))

    for tag in soup.find_all("link", href=True):
        rels = tag.get("rel") or []
        if isinstance(rels, str):
            rels = rels.split()
        kind = next((r.lower() for r in rels if r.lower() in _HEAD_RELS), None)
        if kind:
            add(tag["href"], kind)
        if len(out) >= limit:
            return out
    og = soup.find("meta", attrs={"property": "og:url"})
    if og is not None:
        add(og.get("content"), "og:url")
    return out[:limit]


_BRAND_GENERIC = {
    "www", "link", "login", "daftar", "situs", "slot", "togel", "judi", "casino", "poker", "toto",
    "gacor", "maxwin", "bet", "game", "games", "online", "official", "resmi", "alternatif", "vip",
    "app", "web", "mobile", "amp", "home", "blog", "news", "shop", "store", "admin", "mail",
}


# Free hosting / site-builder platforms: the operator's brand is the subdomain,
# the registrable label ("pages", "vercel") is the platform's, never a brand.
PLATFORM_SUFFIXES = (
    "pages.dev", "workers.dev", "r2.dev", "vercel.app", "netlify.app", "github.io", "gitlab.io",
    "blogspot.com", "wordpress.com", "web.app", "firebaseapp.com", "appspot.com", "herokuapp.com",
    "glitch.me", "wixsite.com", "weebly.com", "webflow.io", "framer.app", "framer.website",
    "carrd.co", "notion.site", "canva.site", "azurewebsites.net", "cloudfront.net", "amazonaws.com",
    "onrender.com", "fly.dev", "replit.app", "surge.sh", "ngrok.io", "ngrok-free.app", "tumblr.com",
    "b-cdn.net", "translate.goog", "ampproject.org", "sites.google.com", "000webhostapp.com",
    "mystrikingly.com", "jimdosite.com", "squarespace.com", "myshopify.com", "bitbucket.io",
)


def is_platform_host(host: str) -> bool:
    host = host.lower().strip(".")
    return any(host == p or host.endswith("." + p) for p in PLATFORM_SUFFIXES)


def brand_label(host: str) -> str | None:
    """The operator's brand label of a host: dewapoker88.com -> dewapoker88.

    Uses the registrable label (left of the public suffix). Returns None for
    labels that are too short or too generic to be a brand, and for hosting
    platforms (x.pages.dev), whose registrable label belongs to the platform.
    """
    if is_platform_host(host):
        return None
    labels = [x for x in host.lower().strip(".").split(".") if x]
    if len(labels) < 2:
        return None
    if len(labels) >= 3 and labels[-2] in {"co", "my", "biz", "ac", "go", "or", "sch", "web", "net", "com"}:
        label = labels[-3]
    else:
        label = labels[-2]
    core = re.sub(r"[-_]?\d+$", "", label)
    if len(core) < 4 or core in _BRAND_GENERIC or not re.fullmatch(r"[a-z0-9-]+", label):
        return None
    return label


def brand_stem(label: str) -> str:
    """Brand label without its trailing serial: watitoto78042 -> watitoto."""
    return re.sub(r"[-_]?\d+$", "", label)
