"""Competition URL normalization and validation.

Implements exactly the organizer's documented rules from the PRD (section 7.7):

1. Remove ``http://`` or ``https://`` from the comparison key.
2. Remove a leading ``www.`` from the hostname.
3. Lowercase the hostname.
4. Remove the query string (everything after ``?``).
5. Remove the fragment (everything after ``#``).
6. Remove trailing slash(es) from the path.
7. Preserve the path and its case.
8. Preserve subdomains as distinct hostnames.

Do not add extra normalization that changes documented behavior. The algorithm
version is stored alongside every submission so historical keys stay traceable.
"""
from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

NORMALIZATION_VERSION = "contest-v1"
MAX_CONTEST_URL_LENGTH = 300

_LOCAL_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home", ".corp")
_IP_LITERAL_RE = re.compile(r"^\[?[0-9a-fA-F:.]+$")


class ContestUrlError(ValueError):
    """Raised when a URL fails an organizer rule."""


@dataclass(frozen=True)
class ContestUrlResult:
    ok: bool
    normalized_key: str | None
    reason: str | None


def _split(url: str):
    try:
        return urlsplit(url.strip())
    except ValueError as exc:  # malformed
        raise ContestUrlError(f"URL tidak dapat diurai: {exc}") from exc


def _is_ip_literal(host: str) -> bool:
    candidate = host.strip("[]")
    try:
        ipaddress.ip_address(candidate)
        return True
    except ValueError:
        return False


def _is_local_hostname(host: str) -> bool:
    host = host.lower().rstrip(".")
    if host == "localhost" or host.endswith(_LOCAL_SUFFIXES):
        return True
    if host in {"metadata.google.internal", "metadata"}:
        return True
    return False


def normalize_contest_url(url: str) -> str:
    """Return the organizer's contest duplicate-check key for ``url``.

    Raises :class:`ContestUrlError` if the URL cannot be parsed or has no host.
    """
    if not isinstance(url, str) or not url.strip():
        raise ContestUrlError("URL kosong")

    parts = _split(url)
    host = (parts.hostname or "").lower()
    if not host:
        raise ContestUrlError("URL tidak memiliki hostname")

    # Rule 2: drop a leading www. (exactly one label, per documented behavior).
    if host.startswith("www."):
        host = host[4:]

    # Rule 4/5: query and fragment are discarded by not reading them.
    path = parts.path or ""

    # Rule 6: strip trailing slash(es) from the path. Root becomes "".
    path = path.rstrip("/")

    # Rule 3/7/8: hostname lowercased, path case preserved, subdomains distinct.
    return f"{host}{path}"


def validate_contest_url(url: str) -> ContestUrlResult:
    """Validate a candidate against organizer submission rules.

    Returns a :class:`ContestUrlResult`; never raises for ordinary bad input.
    """
    if not isinstance(url, str) or not url.strip():
        return ContestUrlResult(False, None, "URL kosong")

    raw = url.strip()

    if len(raw) > MAX_CONTEST_URL_LENGTH:
        return ContestUrlResult(
            False, None, f"URL melebihi {MAX_CONTEST_URL_LENGTH} karakter ({len(raw)})"
        )

    if any(ch.isspace() for ch in raw):
        return ContestUrlResult(False, None, "URL mengandung spasi")

    try:
        parts = urlsplit(raw)
    except ValueError as exc:
        return ContestUrlResult(False, None, f"URL tidak dapat diurai: {exc}")

    scheme = (parts.scheme or "").lower()
    if scheme not in {"http", "https"}:
        return ContestUrlResult(False, None, "Hanya skema http/https yang diizinkan")

    if parts.username is not None or parts.password is not None:
        return ContestUrlResult(False, None, "URL tidak boleh memuat username/password")

    try:
        port = parts.port
    except ValueError:
        return ContestUrlResult(False, None, "Port tidak valid")
    if port is not None:
        return ContestUrlResult(False, None, "URL tidak boleh memuat port")

    host = (parts.hostname or "").strip()
    if not host:
        return ContestUrlResult(False, None, "URL tidak memiliki hostname")

    if _is_ip_literal(host):
        return ContestUrlResult(False, None, "Alamat IP literal tidak diizinkan")

    if host.lower() == "localhost" or "localhost" in host.lower():
        return ContestUrlResult(False, None, "localhost tidak diizinkan")

    if _is_local_hostname(host):
        return ContestUrlResult(False, None, "Hostname lokal/internal tidak diizinkan")

    if "." not in host:
        return ContestUrlResult(False, None, "Hostname harus berupa domain publik")

    try:
        key = normalize_contest_url(raw)
    except ContestUrlError as exc:
        return ContestUrlResult(False, None, str(exc))

    return ContestUrlResult(True, key, None)


def is_contest_eligible(url: str) -> bool:
    return validate_contest_url(url).ok
