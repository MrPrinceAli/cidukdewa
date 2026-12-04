"""Crawler safety and extraction tests."""
import pytest

from crawler.inspector import extract_content, inspect
from crawler.ssrf import check_url_safe, is_forbidden_ip


@pytest.mark.parametrize(
    "ip",
    ["127.0.0.1", "10.0.0.1", "192.168.1.1", "169.254.169.254", "::1", "fe80::1"],
)
def test_crawler_blocks_internal_ips(ip):
    assert is_forbidden_ip(ip)[0] is True


def test_crawler_blocks_localhost_target_without_network():
    result = inspect("http://localhost/")
    assert result["status"] == "blocked"
    assert result["reason"]


def test_crawler_blocks_host_resolving_private():
    def resolver(host):
        return ["10.9.8.7"]

    result = inspect("https://internal.example/", resolver=resolver)
    assert result["status"] == "blocked"


def test_extract_content_bounded():
    html = b"""
    <html><head><title>Contoh</title>
    <meta name="description" content="Deskripsi singkat">
    </head><body><h1>Judul</h1><p>Isi halaman</p>
    <script>alert('x')</script><a href="https://example.com/x">link</a></body></html>
    """
    parsed = extract_content(html, "text/html; charset=utf-8")
    assert parsed["page_title"] == "Contoh"
    assert parsed["meta_description"] == "Deskripsi singkat"
    assert "Isi halaman" in parsed["visible_text_excerpt"]
    assert "alert" not in parsed["visible_text_excerpt"]
    assert "https://example.com/x" in parsed["links"]


def test_public_hostname_context_safe():
    verdict = check_url_safe("https://example.com/", resolver=lambda h: ["93.184.216.34"])
    assert verdict.safe is True


def test_crawler_pins_connection_to_checked_ip(monkeypatch):
    import httpx

    import crawler.inspector as inspector

    seen = {}

    def handler(request):
        seen["host"], seen["header"] = request.url.host, request.headers["host"]
        return httpx.Response(200, headers={"content-type": "text/html"}, content=b"<title>ok</title>")

    real_client = httpx.Client
    monkeypatch.setattr(
        inspector.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw)
    )
    result = inspect("https://situs.example/", resolver=lambda host: ["93.184.216.34"])
    assert result["status"] == "ok" and result["final_url"] == "https://situs.example/"
    assert seen == {"host": "93.184.216.34", "header": "situs.example"}


def test_extract_content_returns_link_items_with_head_links():
    html = (
        b'<html><head><link rel="amphtml" href="https://amp-gacor.xyz/">'
        b'<meta property="og:url" content="https://brand-utama.vip/"></head>'
        b'<body><a href="/daftar">Daftar</a><a href="https://mirror.top/">Link alternatif</a></body></html>'
    )
    parsed = extract_content(html, "text/html", "https://slot-x.site/home")
    assert parsed["link_items"] == [
        {"url": "https://amp-gacor.xyz/", "text": "amphtml"},
        {"url": "https://brand-utama.vip/", "text": "og:url"},
        {"url": "https://slot-x.site/daftar", "text": "Daftar"},
        {"url": "https://mirror.top/", "text": "Link alternatif"},
    ]
