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
