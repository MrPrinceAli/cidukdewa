"""Safe public-web inspection (PRD section 7.3).

Design constraints enforced here:
- only http/https, no credentials, no non-standard ports,
- DNS resolved and SSRF-checked before every request and every redirect,
- bounded redirects, timeout, total navigation time, and response bytes,
- passive GET only: no forms, login, downloads, or transactions,
- a record is always stored, even when unreachable or blocked.
"""
from __future__ import annotations

import base64
import json
import sqlite3
import threading
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from ..config import get_settings
from ..db import audit, new_id, utcnow
from ..security.safe_fetch import safe_get
from ..security.ssrf import SsrfBlockedError, check_url_safe
from . import ai_triage
from .candidates import advance_lifecycle, get_candidate, update_signals
from .evidence import store_bytes
from .links import head_links, script_urls

INSPECTOR_VERSION = "inspector-v1"
USER_AGENT = "CidukDewaInspector/0.1 (+https://cidukdewa.local; passive public-page observation)"
MAX_EXCERPT_CHARS = 4000


def _extract_content(content: bytes, content_type: str, base_url: str | None = None) -> dict:
    """Parse HTML into bounded metadata. Never executes scripts."""
    result = {"title": None, "meta_description": None, "text_excerpt": None, "links": [], "link_items": []}
    if "html" not in (content_type or "").lower():
        return result
    try:
        soup = BeautifulSoup(content, "html.parser")
    except Exception:
        return result

    if soup.title and soup.title.string:
        result["title"] = soup.title.string.strip()[:500]
    meta = soup.find("meta", attrs={"name": "description"})
    if meta and meta.get("content"):
        result["meta_description"] = meta["content"].strip()[:1000]

    # Redirect targets hidden in scripts/attributes (location.href=..., window.open(...)).
    raw_html = content.decode("utf-8", errors="ignore") if isinstance(content, bytes) else str(content)
    for url in script_urls(raw_html):
        result["link_items"].append({"url": url[:500], "text": "script"})
    # canonical / amphtml / og:url: where SEO mirrors and injected pages really point.
    for url, kind in head_links(soup, base_url):
        result["link_items"].append({"url": url, "text": kind})

    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    text = " ".join(soup.get_text(" ", strip=True).split())
    result["text_excerpt"] = text[:MAX_EXCERPT_CHARS]

    for a in soup.find_all("a", href=True)[:300]:
        href = a["href"].strip()
        if not href.startswith(("http://", "https://", "/")):
            continue
        if len(result["links"]) < 100:
            result["links"].append(href[:500])
        absolute = urljoin(base_url, href) if base_url else href
        if absolute.startswith(("http://", "https://")):
            text = " ".join(a.get_text(" ", strip=True).split())[:120]
            result["link_items"].append({"url": absolute[:500], "text": text})
    return result


def _store_observation(
    conn: sqlite3.Connection,
    candidate_id: str,
    *,
    observed_url: str,
    final_url: str | None,
    http_status: int | None,
    content_type: str | None,
    title: str | None,
    meta_description: str | None,
    text_excerpt: str | None,
    redirect_chain: list,
    dns_summary: dict,
    inspection_status: str,
) -> str:
    obs_id = new_id()
    conn.execute(
        """INSERT INTO observations
           (id, candidate_id, observed_url, final_url, http_status, content_type,
            page_title, meta_description, visible_text_excerpt, redirect_chain,
            dns_summary, observed_at, inspector_version, inspection_status)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            obs_id, candidate_id, observed_url, final_url, http_status, content_type,
            title, meta_description, text_excerpt, json.dumps(redirect_chain),
            json.dumps(dns_summary), utcnow(), INSPECTOR_VERSION, inspection_status,
        ),
    )
    return obs_id


def inspect_candidate(conn: sqlite3.Connection, workspace_id: str, candidate_id: str) -> dict:
    settings = get_settings()
    cand = get_candidate(conn, workspace_id, candidate_id)
    if not cand:
        raise ValueError("Kandidat tidak ditemukan")

    advance_lifecycle(conn, candidate_id, "QUEUED_FOR_INSPECTION")
    conn.commit()

    # Delegate to the isolated Playwright crawler when configured.
    if settings.crawler_url:
        return _inspect_via_crawler(conn, workspace_id, candidate_id, cand, settings)

    url = cand["original_url"]
    redirect_chain: list[dict] = []
    dns_summary: dict = {}

    try:
        headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"}
        with httpx.Client(timeout=settings.inspection_timeout, headers=headers) as client:
            fetched = safe_get(
                url,
                client=client,
                max_redirects=settings.max_redirects,
                max_bytes=settings.max_html_bytes,
                deadline_seconds=settings.max_total_nav_seconds,
                redirect_chain=redirect_chain,
                dns_summary=dns_summary,
            )
        response = {
            "status": fetched.status,
            "content_type": fetched.content_type,
            "content": fetched.content,
            "final_url": fetched.final_url,
            "headers": getattr(fetched, "headers", {}) or {},
        }

        parsed = _extract_content(response["content"], response["content_type"], response["final_url"])
        rendered_shot = None
        if _needs_render(response, parsed, cand["hostname"]):
            # The page builds its content with JavaScript: read what a visitor actually sees.
            rendered = _render_page(settings, response["final_url"])
            if rendered:
                html, rendered_shot = rendered
                again = _extract_content(html, "text/html", response["final_url"])
                if len(again["text_excerpt"] or "") > len(parsed["text_excerpt"] or ""):
                    response["content"], parsed = html, again
                    response["rendered"] = True
        snippet = (parsed["text_excerpt"] or "")[:200].strip()
        obs_id = _store_observation(
            conn,
            candidate_id,
            observed_url=url,
            final_url=response["final_url"],
            http_status=response["status"],
            content_type=response["content_type"],
            title=parsed["title"],
            meta_description=parsed["meta_description"],
            text_excerpt=parsed["text_excerpt"],
            redirect_chain=redirect_chain,
            dns_summary=dns_summary,
            inspection_status="OK",
        )

        if parsed["text_excerpt"]:
            store_bytes(
                conn, candidate_id, "text_excerpt",
                parsed["text_excerpt"].encode("utf-8"), "text/plain",
                description="Bounded visible text excerpt", observation_id=obs_id, suffix=".txt",
            )
        meta_blob = {
            "title": parsed["title"],
            "meta_description": parsed["meta_description"],
            "final_url": response["final_url"],
            "http_status": response["status"],
            "content_type": response["content_type"],
            "links": parsed["links"][:50],
            "rendered_js": bool(response.get("rendered")),
        }
        store_bytes(
            conn, candidate_id, "metadata",
            json.dumps(meta_blob, ensure_ascii=False).encode("utf-8"), "application/json",
            description="Page metadata", observation_id=obs_id, suffix=".json",
        )
        scored = update_signals(
            conn, candidate_id, parsed["title"], parsed["meta_description"], parsed["text_excerpt"],
            response["final_url"],
        )
        advance_lifecycle(conn, candidate_id, "INSPECTED")
        audit(conn, workspace_id, None, "candidate", candidate_id, "inspected", {"status": response["status"]})
        # Commit before the (optional, slow) screenshot so the SQLite write lock is
        # not held while a browser loads the page.
        conn.commit()

        screenshot = rendered_shot or _maybe_screenshot(settings, candidate_id, response["final_url"])
        if screenshot:
            store_bytes(
                conn, candidate_id, "screenshot", screenshot, "image/jpeg",
                description="Page screenshot", observation_id=obs_id, suffix=".jpg",
            )
            conn.commit()

        extra_links = hunt_enrich(
            conn, workspace_id, candidate_id, response["content"], response["final_url"],
            response["headers"], dns_summary, response["content_type"],
        )
        _snowball(conn, workspace_id, candidate_id, cand["hostname"], parsed["link_items"] + extra_links, scored)
        ai_triage.enqueue(workspace_id, candidate_id, int(scored.get("score", 0)))
        return {
            "status": "ok", "observation_id": obs_id, "http_status": response["status"],
            "snippet": snippet, "signal_score": scored.get("score", 0),
        }

    except SsrfBlockedError as exc:
        obs_id = _store_observation(
            conn, candidate_id, observed_url=url, final_url=None, http_status=None,
            content_type=None, title=None, meta_description=None, text_excerpt=None,
            redirect_chain=redirect_chain, dns_summary=dns_summary, inspection_status="UNSAFE",
        )
        advance_lifecycle(conn, candidate_id, "UNSAFE_TO_INSPECT")
        audit(conn, workspace_id, None, "candidate", candidate_id, "inspection_blocked", {"reason": exc.reason})
        _refresh_validity(conn, candidate_id)  # no DNS / unsafe target: never offered for submission
        conn.commit()
        return {"status": "blocked", "reason": exc.reason, "observation_id": obs_id}

    except Exception as exc:  # noqa: BLE001 - record and surface any failure
        obs_id = _store_observation(
            conn, candidate_id, observed_url=url,
            final_url=redirect_chain[-1]["to"] if redirect_chain else None,
            http_status=None, content_type=None, title=None, meta_description=None,
            text_excerpt=None, redirect_chain=redirect_chain, dns_summary=dns_summary,
            inspection_status="UNREACHABLE",
        )
        advance_lifecycle(conn, candidate_id, "UNREACHABLE")
        _refresh_validity(conn, candidate_id)
        audit(conn, workspace_id, None, "candidate", candidate_id, "inspection_failed", {"error": str(exc)})
        conn.commit()
        return {"status": "unreachable", "reason": str(exc), "observation_id": obs_id}


def _snowball(
    conn: sqlite3.Connection,
    workspace_id: str,
    candidate_id: str,
    hostname: str,
    link_items: list[dict],
    scored: dict,
) -> int:
    """Gambling/scam pages link to their mirrors and partner sites. Queue those as
    new candidates. Only strong pages get a bounded follow-up inspection of a few
    leads (see discovery_engine.snowball_links), so the crawl cannot run away."""
    from .discovery_engine import snowball_links

    try:
        return snowball_links(conn, workspace_id, candidate_id, hostname, link_items, scored)
    except Exception:  # noqa: BLE001 - expansion is best-effort
        return 0


def _inspect_via_crawler(
    conn: sqlite3.Connection, workspace_id: str, candidate_id: str, cand: dict, settings
) -> dict:
    """Send the target to the isolated crawler service and persist its result."""
    url = cand["original_url"]
    try:
        resp = httpx.post(
            f"{settings.crawler_url}/inspect",
            json={"url": url, "capture_screenshot": True},
            headers={"X-Worker-Secret": settings.worker_shared_secret} if settings.worker_shared_secret else {},
            timeout=settings.max_total_nav_seconds + 15,
        )
        data = resp.json()
    except Exception as exc:  # noqa: BLE001
        obs_id = _store_observation(
            conn, candidate_id, observed_url=url, final_url=None, http_status=None,
            content_type=None, title=None, meta_description=None, text_excerpt=None,
            redirect_chain=[], dns_summary={}, inspection_status="UNREACHABLE",
        )
        advance_lifecycle(conn, candidate_id, "UNREACHABLE")
        conn.commit()
        return {"status": "unreachable", "reason": f"Crawler tidak dapat dihubungi: {exc}", "observation_id": obs_id}

    status = data.get("status", "unreachable")
    obs_id = _store_observation(
        conn,
        candidate_id,
        observed_url=url,
        final_url=data.get("final_url"),
        http_status=data.get("http_status"),
        content_type=data.get("content_type"),
        title=data.get("page_title"),
        meta_description=data.get("meta_description"),
        text_excerpt=data.get("visible_text_excerpt"),
        redirect_chain=data.get("redirect_chain", []),
        dns_summary=data.get("dns_summary", {}),
        inspection_status="OK" if status == "ok" else ("UNSAFE" if status == "blocked" else "UNREACHABLE"),
    )

    excerpt = data.get("visible_text_excerpt")
    if excerpt:
        store_bytes(
            conn, candidate_id, "text_excerpt", excerpt.encode("utf-8"), "text/plain",
            description="Bounded visible text excerpt (crawler)", observation_id=obs_id, suffix=".txt",
        )
    meta_blob = {
        "title": data.get("page_title"),
        "meta_description": data.get("meta_description"),
        "final_url": data.get("final_url"),
        "http_status": data.get("http_status"),
        "content_type": data.get("content_type"),
        "links": (data.get("links") or [])[:50],
    }
    store_bytes(
        conn, candidate_id, "metadata", json.dumps(meta_blob, ensure_ascii=False).encode("utf-8"),
        "application/json", description="Page metadata (crawler)", observation_id=obs_id, suffix=".json",
    )
    shot_b64 = data.get("screenshot_base64")
    if shot_b64:
        try:
            store_bytes(
                conn, candidate_id, "screenshot", base64.b64decode(shot_b64), "image/png",
                description="Page screenshot (crawler)", observation_id=obs_id, suffix=".png",
            )
        except Exception:
            pass

    if status == "ok":
        scored = update_signals(
            conn, candidate_id, data.get("page_title"), data.get("meta_description"),
            excerpt, data.get("final_url"),
        )
        advance_lifecycle(conn, candidate_id, "INSPECTED")
        conn.commit()
        extra_links = hunt_enrich(
            conn, workspace_id, candidate_id, (data.get("html") or "").encode("utf-8"),
            data.get("final_url") or url, data.get("response_headers") or {},
            data.get("dns_summary") or {}, data.get("content_type") or "",
        )
        _snowball(conn, workspace_id, candidate_id, cand["hostname"], _crawler_link_items(data) + extra_links, scored)
        ai_triage.enqueue(workspace_id, candidate_id, int(scored.get("score", 0)))
    elif status == "blocked":
        advance_lifecycle(conn, candidate_id, "UNSAFE_TO_INSPECT")
        _refresh_validity(conn, candidate_id)
    else:
        advance_lifecycle(conn, candidate_id, "UNREACHABLE")
        _refresh_validity(conn, candidate_id)
    audit(conn, workspace_id, None, "candidate", candidate_id, "inspected_crawler", {"status": status})
    conn.commit()
    return {"status": status, "reason": data.get("reason"), "observation_id": obs_id}


def _network_extras() -> bool:
    import os

    return os.getenv("HUNT_NETWORK_EXTRAS", "1").strip().lower() not in {"0", "false", "no", "off"}


def _refresh_validity(conn: sqlite3.Connection, candidate_id: str) -> None:
    from . import validity

    try:
        validity.refresh(conn, candidate_id)
    except Exception:  # noqa: BLE001 - verdicts are advisory
        pass


def hunt_enrich(
    conn: sqlite3.Connection, workspace_id: str, candidate_id: str, html: bytes, final_url: str,
    headers: dict, dns_summary: dict, content_type: str,
) -> list[dict]:
    """Fingerprints, page facts, favicon/certificate, and the validity verdict.

    Returns extra snowball leads (other domains on the site's own certificate).
    Best-effort: a failure here never fails the inspection.
    """
    from . import fingerprints
    from .domains import registrable

    leads: list[dict] = []
    try:
        host = (urlsplit(final_url).hostname or "").lower()
        own = registrable(host)
        row = conn.execute("SELECT hostname FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
        cand_domain = registrable(row["hostname"]) if row else own
        if html and "html" in (content_type or "html").lower():
            result = fingerprints.analyze_page(html, final_url, headers, dns_summary)
        else:
            result = {"facts": {"final_url": final_url, "final_domain": own, "text_length": 0,
                                "parked": None, "server": {"cdn": fingerprints.detect_cdn(headers)}},
                      "fingerprints": []}
        facts, fps = result["facts"], result["fingerprints"]
        facts["headers"] = {k: v for k, v in (headers or {}).items()
                            if k in {"server", "x-powered-by", "cf-ray", "content-type", "date", "via", "x-cache"}}
        if _network_extras() and facts.get("text_length"):
            icon = fingerprints.fetch_favicon(final_url, html)
            if icon:
                facts["favicon"] = icon
                fps.append({"kind": "favicon_mmh3", "value": str(icon["hash"]), "signal_class": "favicon",
                            "weak": False})
            if final_url.startswith("https://") and host:
                cert = fingerprints.fetch_certificate(host)
                if cert:
                    facts["certificate"] = cert
                    fps += fingerprints.cert_fingerprints(cert, own)
                    for name in cert.get("san", []):
                        if registrable(name) not in {own, ""}:
                            leads.append({"url": f"https://{name}/", "text": "cert-san"})
        if own and cand_domain and own != cand_domain:
            # The candidate redirected to another domain: same operator.
            fps.append({"kind": "redirect_to", "value": own, "signal_class": "redirect", "weak": False})
        previous = fingerprints.load_facts(conn, candidate_id)
        for key in ("rdap", "asn", "archive", "enriched_at"):
            if key in previous:  # keep slower lookups from the last enrichment
                facts[key] = previous[key]
        fingerprints.store(conn, workspace_id, candidate_id, cand_domain or own or host, fps, facts)
        _refresh_validity(conn, candidate_id)
        conn.commit()
        verdict = conn.execute("SELECT validity FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
        if verdict and verdict["validity"] == "VALID" and not previous.get("enriched_at"):
            from . import enrich

            enrich.enqueue(workspace_id, candidate_id)
    except Exception:  # noqa: BLE001
        conn.rollback()
    return leads[:20]


def _crawler_link_items(data: dict) -> list[dict]:
    """Outbound links from a crawler result. Newer crawlers send link_items (with
    anchor text and <head> links); older ones only bare hrefs."""
    items = [
        {"url": str(i.get("url", ""))[:500], "text": str(i.get("text", ""))[:120]}
        for i in (data.get("link_items") or []) if isinstance(i, dict)
    ]
    if items:
        return items
    base = data.get("final_url") or ""
    out = []
    for href in data.get("links") or []:
        absolute = urljoin(base, str(href)) if base else str(href)
        if absolute.startswith(("http://", "https://")):
            out.append({"url": absolute[:500], "text": ""})
    return out


# Headless browsers are memory hungry; never run more than two at once.
_SCREENSHOT_SLOTS = threading.BoundedSemaphore(2)


def _maybe_screenshot(settings, candidate_id: str, url: str) -> bytes | None:
    """Optional Playwright screenshot (JPEG). Disabled unless ENABLE_PLAYWRIGHT=1."""
    if not settings.enable_playwright:
        return None
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return None
    if not _SCREENSHOT_SLOTS.acquire(timeout=60):
        return None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--disable-dev-shm-usage"])
            try:
                context = browser.new_context(
                    viewport={"width": 1280, "height": 860},
                    java_script_enabled=True,
                    accept_downloads=False,
                    locale="id-ID",
                    user_agent=(
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
                    ),
                )
                page = context.new_page()
                page.route("**/*", _make_browser_guard())
                page.goto(url, timeout=int(settings.inspection_timeout * 1000), wait_until="domcontentloaded")
                page.wait_for_timeout(2500)  # let banners/sliders render
                data = page.screenshot(full_page=False, type="jpeg", quality=70)
            finally:
                browser.close()
        if len(data) > settings.max_screenshot_bytes:
            return None
        return data
    except Exception:
        return None
    finally:
        _SCREENSHOT_SLOTS.release()


RENDER_MIN_TEXT = 300


def _needs_render(response: dict, parsed: dict, host: str | None) -> bool:
    """A live HTML page whose raw HTML says little: content is probably built by JS."""
    import os

    from .signals import score_text

    if os.getenv("RENDER_JS", "1").strip().lower() in {"0", "false", "no", "off"}:
        return False
    if not (200 <= (response.get("status") or 0) < 400) or "html" not in (response.get("content_type") or "").lower():
        return False
    text = parsed.get("text_excerpt") or ""
    if len(text) >= RENDER_MIN_TEXT:
        return False
    score = score_text(parsed.get("title"), parsed.get("meta_description"), text, host=host).get("score", 0)
    return score < 30


def _render_page(settings, url: str) -> tuple[bytes, bytes | None] | None:
    """Rendered DOM (after JavaScript) plus a screenshot, with the same request guard
    as screenshots (every request SSRF-checked, GET only, no downloads)."""
    if not settings.enable_playwright:
        return None
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return None
    if not _SCREENSHOT_SLOTS.acquire(timeout=60):
        return None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--disable-dev-shm-usage"])
            try:
                context = browser.new_context(
                    viewport={"width": 1280, "height": 860}, java_script_enabled=True, accept_downloads=False,
                    locale="id-ID", user_agent=(
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
                    ),
                )
                page = context.new_page()
                page.route("**/*", _make_browser_guard())
                page.goto(url, timeout=int(settings.inspection_timeout * 1000), wait_until="domcontentloaded")
                page.wait_for_timeout(3000)
                html = page.content().encode("utf-8")[: settings.max_html_bytes]
                shot = page.screenshot(full_page=False, type="jpeg", quality=70)
            finally:
                browser.close()
        return html, (shot if len(shot) <= settings.max_screenshot_bytes else None)
    except Exception:
        return None
    finally:
        _SCREENSHOT_SLOTS.release()


def _make_browser_guard():
    """Route handler: abort unsafe destinations, non-GET methods, and heavy media."""
    verdicts: dict[str, bool] = {}

    def guard(route) -> None:
        request = route.request
        url = request.url
        if url.startswith(("data:", "blob:", "about:")):
            route.continue_()
            return
        if request.method not in {"GET", "HEAD"} or request.resource_type in {"media", "font", "websocket"}:
            route.abort()
            return
        try:
            key = urlsplit(url).netloc.lower()
        except ValueError:
            route.abort()
            return
        if key not in verdicts:
            verdicts[key] = check_url_safe(url).safe
        if verdicts[key]:
            route.continue_()
        else:
            route.abort()

    return guard
