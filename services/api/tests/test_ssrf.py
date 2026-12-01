"""SSRF protection tests (PRD 7.3 / 16.B)."""
import pytest

from app.security.ssrf import (
    SsrfBlockedError,
    assert_url_safe,
    check_url_safe,
    is_forbidden_ip,
    validate_scheme_and_host,
)


def _resolver(mapping):
    def resolve(host):
        if host in mapping:
            return mapping[host]
        raise OSError("unknown host")

    return resolve


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "10.0.0.5",
        "172.16.4.4",
        "192.168.1.1",
        "169.254.169.254",
        "0.0.0.0",
        "::1",
        "fe80::1",
        "fc00::1",
        "224.0.0.1",
    ],
)
def test_forbidden_ips_blocked(ip):
    forbidden, reason = is_forbidden_ip(ip)
    assert forbidden is True
    assert reason


def test_public_ip_allowed():
    forbidden, _ = is_forbidden_ip("93.184.216.34")
    assert forbidden is False


def test_loopback_hostname_blocked():
    with pytest.raises(SsrfBlockedError):
        validate_scheme_and_host("http://localhost/")


def test_credentials_and_ports_blocked():
    with pytest.raises(SsrfBlockedError):
        validate_scheme_and_host("http://user:pass@example.com/")
    with pytest.raises(SsrfBlockedError):
        validate_scheme_and_host("http://example.com:8080/")
    with pytest.raises(SsrfBlockedError):
        validate_scheme_and_host("ftp://example.com/")


def test_hostname_resolving_to_private_is_blocked():
    resolver = _resolver({"evil.example": ["10.1.2.3"]})
    verdict = check_url_safe("http://evil.example/", resolver)
    assert verdict.safe is False


def test_hostname_resolving_to_metadata_is_blocked():
    resolver = _resolver({"meta.example": ["169.254.169.254"]})
    verdict = check_url_safe("http://meta.example/", resolver)
    assert verdict.safe is False
    assert "metadata" in (verdict.reason or "").lower() or "link-local" in (verdict.reason or "").lower()


def test_public_hostname_allowed():
    resolver = _resolver({"example.com": ["93.184.216.34"]})
    verdict = check_url_safe("https://example.com/", resolver)
    assert verdict.safe is True
    assert verdict.resolved_ips == ("93.184.216.34",)


def test_ip_redirect_target_blocked():
    # Simulates a resolved redirect destination that is private.
    verdict = check_url_safe("http://192.168.10.10/")
    assert verdict.safe is False


def test_assert_raises_on_unsafe():
    with pytest.raises(SsrfBlockedError):
        assert_url_safe("http://10.0.0.1/")
