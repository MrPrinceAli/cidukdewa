"""Contest URL normalization and validation tests (PRD 7.7 / 16.D)."""
import pytest

from app.security.url_normalize import (
    ContestUrlError,
    normalize_contest_url,
    validate_contest_url,
)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("https://www.TokoBudi.id/", "tokobudi.id"),
        ("http://TOKOBUDI.id/?utm=ig#promo", "tokobudi.id"),
        ("https://tokobudi.id/produk", "tokobudi.id/produk"),
        ("https://tokobudi.id/Produk", "tokobudi.id/Produk"),
        ("https://blog.tokobudi.id/", "blog.tokobudi.id"),
        ("https://tokobudi.id/produk/", "tokobudi.id/produk"),
        ("https://tokobudi.id//", "tokobudi.id"),
    ],
)
def test_documented_examples(raw, expected):
    assert normalize_contest_url(raw) == expected


def test_path_case_preserved_and_distinct():
    a = normalize_contest_url("https://tokobudi.id/produk")
    b = normalize_contest_url("https://tokobudi.id/Produk")
    assert a != b


def test_subdomains_remain_distinct():
    assert normalize_contest_url("https://blog.tokobudi.id/") != normalize_contest_url(
        "https://tokobudi.id/"
    )


def test_empty_url_raises():
    with pytest.raises(ContestUrlError):
        normalize_contest_url("   ")


@pytest.mark.parametrize(
    "url",
    [
        "ftp://tokobudi.id/",
        "https://user:pass@tokobudi.id/",
        "https://tokobudi.id:8443/",
        "https://127.0.0.1/",
        "https://[::1]/",
        "http://localhost/",
        "http://localhost:8000/",
        "https://169.254.169.254/latest/meta-data/",
        "https://intranet/",
        "https://" + "a" * 300 + ".com/",
    ],
)
def test_invalid_contest_urls_rejected(url):
    result = validate_contest_url(url)
    assert result.ok is False
    assert result.reason


def test_valid_contest_url_returns_key():
    result = validate_contest_url("https://www.TokoBudi.id/")
    assert result.ok is True
    assert result.normalized_key == "tokobudi.id"
