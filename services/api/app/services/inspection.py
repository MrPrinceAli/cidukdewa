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
import time
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from ..config import get_settings
from ..db import audit, new_id, utcnow
from ..security.ssrf import SsrfBlockedError, check_url_safe
from .candidates import get_candidate, set_lifecycle
from .evidence import store_bytes

INSPECTOR_VERSION = "inspector-v1"
USER_AGENT = "CidukDewaInspector/0.1 (+https://cidukdewa.local; passive public-page observation)"
MAX_EXCERPT_CHARS = 4000


def _extract_content(content: bytes, content_type: str) -> dict:
    """Parse HTML into bounded metadata. Never executes scripts."""
    result = {"title": None, "meta_description": None, "text_excerpt": None, "links": []}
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

    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    text = " ".join(soup.get_text(" ", strip=True).split())
    result["text_excerpt"] = text[:MAX_EXCERPT_CHARS]

    for a in soup.find_all("a", href=True)[:100]:
        href = a["href"].strip()
        if href.startswith(("http://", "https://", "/")):
            result["links"].append(href[:500])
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

    set_lifecycle(conn, candidate_id, "QUEUED_FOR_INSPECTION")
    conn.commit()

    # Delegate to the isolated Playwright crawler when configured.
    if settings.crawler_url:
        return _inspect_via_crawler(conn, workspace_id, candidate_id, cand, settings)

    url = cand["original_url"]
    redirect_chain: list[dict] = []
    dns_summary: dict = {}
    started = time.monotonic()
    current = url

    try:
        headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"}
        with httpx.Client(timeout=settings.inspection_timeout, headers=headers) as client:
            response = None
            for _hop in range(settings.max_redirects + 1):
                verdict = check_url_safe(current)
                dns_summary[str(urlsplit(current).hostname)] = list(verdict.resolved_ips)
                if not verdict.safe:
                    raise SsrfBlockedError(verdict.reason or "Target tidak aman")

                if time.monotonic() - started > settings.max_total_nav_seconds:
                    raise TimeoutError("Batas total waktu navigasi terlampaui")

                with client.stream("GET", current, follow_redirects=False) as resp:
                    if resp.is_redirect and resp.headers.get("location"):
                        location = urljoin(current, resp.headers["location"])
                        redirect_chain.append(
                            {"from": current, "to": location, "status": resp.status_code}
                        )
                        if len(redirect_chain) > settings.max_redirects:
                            raise SsrfBlockedError("Batas redirect terlampaui")
                        current = location
                        continue

                    chunks: list[bytes] = []
                    total = 0
                    for chunk in resp.iter_bytes():
                        total += len(chunk)
                        if total > settings.max_html_bytes:
                            chunks.append(chunk[: max(0, settings.max_html_bytes - (total - len(chunk)))])
                            break
                        chunks.append(chunk)
                    content = b"".join(chunks)
                    response = {
                        "status": resp.status_code,
                        "content_type": resp.headers.get("content-type", ""),
                        "content": content,
                        "final_url": str(resp.url),
                    }
                    break

        if response is None:
            raise httpx.HTTPError("Tidak ada respons")

        parsed = _extract_content(response["content"], response["content_type"])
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
        }
        store_bytes(
            conn, candidate_id, "metadata",
            json.dumps(meta_blob, ensure_ascii=False).encode("utf-8"), "application/json",
            description="Page metadata", observation_id=obs_id, suffix=".json",
        )

        screenshot = _maybe_screenshot(settings, candidate_id, response["final_url"])
        if screenshot:
            store_bytes(
                conn, candidate_id, "screenshot", screenshot, "image/png",
                description="Page screenshot", observation_id=obs_id, suffix=".png",
            )

        set_lifecycle(conn, candidate_id, "INSPECTED")
        audit(conn, workspace_id, None, "candidate", candidate_id, "inspected", {"status": response["status"]})
        conn.commit()
        return {"status": "ok", "observation_id": obs_id, "http_status": response["status"], "snippet": snippet}

    except SsrfBlockedError as exc:
        obs_id = _store_observation(
            conn, candidate_id, observed_url=url, final_url=None, http_status=None,
            content_type=None, title=None, meta_description=None, text_excerpt=None,
            redirect_chain=redirect_chain, dns_summary=dns_summary, inspection_status="UNSAFE",
        )
        set_lifecycle(conn, candidate_id, "UNSAFE_TO_INSPECT")
        audit(conn, workspace_id, None, "candidate", candidate_id, "inspection_blocked", {"reason": exc.reason})
        conn.commit()
        return {"status": "blocked", "reason": exc.reason, "observation_id": obs_id}

    except Exception as exc:  # noqa: BLE001 - record and surface any failure
        obs_id = _store_observation(
            conn, candidate_id, observed_url=url, final_url=current if redirect_chain else None,
            http_status=None, content_type=None, title=None, meta_description=None,
            text_excerpt=None, redirect_chain=redirect_chain, dns_summary=dns_summary,
            inspection_status="UNREACHABLE",
        )
        set_lifecycle(conn, candidate_id, "UNREACHABLE")
        audit(conn, workspace_id, None, "candidate", candidate_id, "inspection_failed", {"error": str(exc)})
        conn.commit()
        return {"status": "unreachable", "reason": str(exc), "observation_id": obs_id}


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
        set_lifecycle(conn, candidate_id, "UNREACHABLE")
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
        "links": data.get("links", [])[:50],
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
        set_lifecycle(conn, candidate_id, "INSPECTED")
    elif status == "blocked":
        set_lifecycle(conn, candidate_id, "UNSAFE_TO_INSPECT")
    else:
        set_lifecycle(conn, candidate_id, "UNREACHABLE")
    audit(conn, workspace_id, None, "candidate", candidate_id, "inspected_crawler", {"status": status})
    conn.commit()
    return {"status": status, "reason": data.get("reason"), "observation_id": obs_id}


def _maybe_screenshot(settings, candidate_id: str, url: str) -> bytes | None:
    """Optional Playwright screenshot. Disabled unless ENABLE_PLAYWRIGHT=1."""
    if not settings.enable_playwright:
        return None
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 1200, "height": 800},
                java_script_enabled=True,
                accept_downloads=False,
            )
            page = context.new_page()
            page.goto(url, timeout=int(settings.inspection_timeout * 1000), wait_until="domcontentloaded")
            data = page.screenshot(full_page=False)
            context.close()
            browser.close()
            if len(data) > settings.max_screenshot_bytes:
                return None
            return data
    except Exception:
        return None
