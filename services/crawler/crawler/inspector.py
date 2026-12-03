"""Passive, bounded, SSRF-safe inspection of public pages.

Only GET requests. No forms, logins, downloads, or transactions. A fresh browser
context is used per screenshot; downloads and persistent state are disabled.
"""
from __future__ import annotations

import base64
import time
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from .ssrf import SsrfBlockedError, check_url_safe, default_resolver

USER_AGENT = "CidukDewaCrawler/0.1 (+https://cidukdewa.local; passive observation)"
MAX_EXCERPT_CHARS = 4000


def extract_content(content: bytes, content_type: str) -> dict:
    result = {"page_title": None, "meta_description": None, "visible_text_excerpt": None, "links": []}
    if "html" not in (content_type or "").lower():
        return result
    try:
        soup = BeautifulSoup(content, "html.parser")
    except Exception:
        return result
    if soup.title and soup.title.string:
        result["page_title"] = soup.title.string.strip()[:500]
    meta = soup.find("meta", attrs={"name": "description"})
    if meta and meta.get("content"):
        result["meta_description"] = meta["content"].strip()[:1000]
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    text = " ".join(soup.get_text(" ", strip=True).split())
    result["visible_text_excerpt"] = text[:MAX_EXCERPT_CHARS]
    for a in soup.find_all("a", href=True)[:100]:
        href = a["href"].strip()
        if href.startswith(("http://", "https://", "/")):
            result["links"].append(href[:500])
    return result


def _screenshot(url: str, timeout_ms: int, max_bytes: int) -> str | None:
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 1200, "height": 800},
                accept_downloads=False,
                java_script_enabled=True,
            )
            page = context.new_page()
            page.route("**/*", _guard_browser_request)
            page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
            data = page.screenshot(full_page=False)
            context.close()
            browser.close()
            if len(data) > max_bytes:
                return None
            return base64.b64encode(data).decode("ascii")
    except Exception:
        return None


def _guard_browser_request(route) -> None:
    """Abort browser sub-requests/redirects to unsafe destinations and non-GET methods."""
    request = route.request
    if request.url.startswith(("data:", "blob:", "about:")):
        route.continue_()
        return
    if request.method not in {"GET", "HEAD"} or not check_url_safe(request.url).safe:
        route.abort()
        return
    route.continue_()


def inspect(
    url: str,
    *,
    timeout: float = 25.0,
    max_redirects: int = 3,
    max_html_bytes: int = 5 * 1024 * 1024,
    max_total_seconds: float = 35.0,
    capture_screenshot: bool = False,
    max_screenshot_bytes: int = 5 * 1024 * 1024,
    resolver=default_resolver,
) -> dict:
    redirect_chain: list[dict] = []
    dns_summary: dict = {}
    started = time.monotonic()
    current = url

    try:
        headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"}
        with httpx.Client(timeout=timeout, headers=headers) as client:
            response = None
            for _hop in range(max_redirects + 1):
                verdict = check_url_safe(current, resolver)
                dns_summary[str(urlsplit(current).hostname)] = list(verdict.resolved_ips)
                if not verdict.safe:
                    raise SsrfBlockedError(verdict.reason or "Target tidak aman")
                if time.monotonic() - started > max_total_seconds:
                    raise TimeoutError("Batas total waktu navigasi terlampaui")

                # Pin the connection to the IP that passed the SSRF check (no second
                # DNS lookup, so DNS rebinding cannot swap in a private address).
                ip = sorted(verdict.resolved_ips, key=lambda a: ":" in a)[0]
                target = httpx.URL(current)
                host_ascii = target.raw_host.decode("ascii")
                extensions = {"sni_hostname": host_ascii} if target.scheme == "https" else {}
                with client.stream(
                    "GET", target.copy_with(host=ip.strip("[]")), headers={"Host": host_ascii},
                    extensions=extensions, follow_redirects=False,
                ) as resp:
                    if resp.is_redirect and resp.headers.get("location"):
                        location = urljoin(current, resp.headers["location"])
                        redirect_chain.append({"from": current, "to": location, "status": resp.status_code})
                        if len(redirect_chain) > max_redirects:
                            raise SsrfBlockedError("Batas redirect terlampaui")
                        current = location
                        continue
                    chunks: list[bytes] = []
                    total = 0
                    for chunk in resp.iter_bytes():
                        total += len(chunk)
                        if total > max_html_bytes:
                            chunks.append(chunk[: max(0, max_html_bytes - (total - len(chunk)))])
                            break
                        chunks.append(chunk)
                    response = {
                        "http_status": resp.status_code,
                        "content_type": resp.headers.get("content-type", ""),
                        "content": b"".join(chunks),
                        "final_url": current,
                    }
                    break

        if response is None:
            raise httpx.HTTPError("Tidak ada respons")

        parsed = extract_content(response["content"], response["content_type"])
        screenshot_b64 = None
        if capture_screenshot:
            screenshot_b64 = _screenshot(
                response["final_url"], int(timeout * 1000), max_screenshot_bytes
            )
        return {
            "status": "ok",
            "reason": None,
            "final_url": response["final_url"],
            "http_status": response["http_status"],
            "content_type": response["content_type"],
            "redirect_chain": redirect_chain,
            "dns_summary": dns_summary,
            "screenshot_base64": screenshot_b64,
            **parsed,
        }
    except SsrfBlockedError as exc:
        return {
            "status": "blocked", "reason": exc.reason, "final_url": None, "http_status": None,
            "content_type": None, "redirect_chain": redirect_chain, "dns_summary": dns_summary,
            "page_title": None, "meta_description": None, "visible_text_excerpt": None,
            "links": [], "screenshot_base64": None,
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "unreachable", "reason": str(exc), "final_url": None, "http_status": None,
            "content_type": None, "redirect_chain": redirect_chain, "dns_summary": dns_summary,
            "page_title": None, "meta_description": None, "visible_text_excerpt": None,
            "links": [], "screenshot_base64": None,
        }
