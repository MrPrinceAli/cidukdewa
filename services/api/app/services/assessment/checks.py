"""Non-destructive detection checks.

Every check in this module is read-only: GET requests, no form submissions, no
credentials, no uploads, no payloads that alter state, and no command execution.
Evidence stored in the database is limited to status codes, header names, byte
counts, and scanner-generated markers. Response bodies are inspected in memory
and discarded.

Findings that would require exploitation to confirm are labeled ``INDICATOR`` and
stay manual work under the engagement's rules of engagement.
"""
from __future__ import annotations

import html
import re
import secrets
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from .knowledge import references_for
from .probes import ProbeResult

SEVERITY_ORDER = {"INFO": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}

WORKFLOWS: dict[str, dict] = {
    "surface": {
        "name": "Surface & transport",
        "note": "Header, TLS, cookie, well-known, dan permukaan CMS.",
    },
    "exposure": {
        "name": "Exposure & configuration",
        "note": "File sensitif, backup, panel admin, dan dokumentasi API.",
    },
    "injection": {
        "name": "Web injection indicators",
        "note": "Refleksi XSS, SQLi, SSTI, CORS, open redirect — indikator non-destruktif.",
    },
    "ai": {
        "name": "AI triage",
        "note": "Ringkasan, prioritas remediasi, dan batasan.",
    },
}

SECURITY_HEADERS = (
    ("strict-transport-security", "HSTS"),
    ("content-security-policy", "CSP"),
    ("x-content-type-options", "X-Content-Type-Options"),
    ("referrer-policy", "Referrer-Policy"),
    ("permissions-policy", "Permissions-Policy"),
)

_DB_ERROR_MARKERS = (
    "sql syntax",
    "mysql_fetch",
    "mysqli",
    "pg_query",
    "postgresql",
    "sqlite3",
    "sqlite error",
    "ora-0",
    "oracle error",
    "sqlstate",
    "unclosed quotation mark",
    "quoted string not properly terminated",
    "you have an error in your sql",
    "warning: mysql",
)

_ADMIN_APP_MARKERS = ("logout", "sign out", "wp-admin-bar")
_LOGIN_MARKERS = ('type="password"', "type='password'", 'name="password"', "name='password'")


@dataclass
class FindingDraft:
    check_id: str
    title: str
    severity: str
    confidence: str
    endpoint: str
    evidence: dict = field(default_factory=dict)
    remediation: str = ""
    references: list[dict] = field(default_factory=list)


@dataclass
class CheckContext:
    target_url: str
    engagement: dict
    probe: Callable[..., ProbeResult]
    baseline: ProbeResult | None = None

    @property
    def scheme(self) -> str:
        return urlsplit(self.target_url).scheme or "https"


def _h(headers: dict[str, str], name: str) -> str:
    return str(headers.get(name.lower(), "") or "")


def missing_security_headers(headers: dict[str, str], scheme: str) -> list[str]:
    lowered = {key.lower() for key in headers}
    missing = [label for key, label in SECURITY_HEADERS if key not in lowered]
    if scheme == "https" and "strict-transport-security" in lowered:
        missing = [item for item in missing if item != "HSTS"]
    csp = _h(headers, "content-security-policy").lower()
    if "x-frame-options" not in lowered and "frame-ancestors" not in csp:
        missing.append("X-Frame-Options / frame-ancestors")
    return missing


def parse_cookie_flags(set_cookie: list[str]) -> list[dict]:
    cookies: list[dict] = []
    for raw in set_cookie:
        parts = [part.strip() for part in raw.split(";") if part.strip()]
        if not parts or "=" not in parts[0]:
            continue
        name = parts[0].split("=", 1)[0].strip()
        attrs: dict[str, str] = {}
        flags: set[str] = set()
        for part in parts[1:]:
            if "=" in part:
                key, value = part.split("=", 1)
                attrs[key.strip().lower()] = value.strip()
            else:
                flags.add(part.strip().lower())
        cookies.append(
            {
                "name": name,
                "secure": "secure" in flags,
                "httponly": "httponly" in flags,
                "samesite": attrs.get("samesite", ""),
            }
        )
    return cookies


def detect_db_error(text: str) -> str | None:
    lowered = text.lower()
    for marker in _DB_ERROR_MARKERS:
        if marker in lowered:
            return marker
    return None


def detect_cms(headers: dict[str, str], body: str) -> str | None:
    lowered = body.lower()
    if "wp-content/" in lowered or "wp-includes/" in lowered or "wordpress" in lowered:
        return "WordPress"
    if "content=\"joomla" in lowered or "/media/jui/" in lowered:
        return "Joomla"
    if "drupal-settings-json" in lowered or "/sites/default/files/" in lowered:
        return "Drupal"
    if "x-generator" in {key.lower() for key in headers}:
        return _h(headers, "x-generator")[:80]
    return None


def _has_version(value: str) -> bool:
    return bool(re.search(r"\d+\.\d+", value or ""))


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, "/", "", ""))


def _mutate_first_param(url: str, suffix: str) -> tuple[str, str]:
    parts = urlsplit(url)
    query = parse_qsl(parts.query, keep_blank_values=True)
    if query:
        name, value = query[0]
        query[0] = (name, value + suffix)
    else:
        name = "cd_probe"
        query = [(name, suffix)]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), "")), name


def _redirect_param_url(url: str, value: str) -> tuple[str, str]:
    parts = urlsplit(url)
    query = parse_qsl(parts.query, keep_blank_values=True)
    names = {"next", "url", "redirect", "return", "returnurl", "continue", "target", "dest"}
    for index, (name, _old) in enumerate(query):
        if name.lower() in names:
            query[index] = (name, value)
            return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), "")), name
    query.append(("next", value))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), "")), "next"


def _headers_findings(ctx: CheckContext) -> list[FindingDraft]:
    baseline = ctx.baseline
    if baseline is None or baseline.status is None:
        return []
    findings: list[FindingDraft] = []
    endpoint = ctx.target_url

    if ctx.scheme == "http":
        findings.append(
            FindingDraft(
                "headers", "Transport tanpa TLS", "MEDIUM", "CONFIRMED", endpoint,
                {"scheme": "http"},
                "Sajikan lewat HTTPS dan redirect paksa dari HTTP.",
            )
        )

    missing = missing_security_headers(baseline.headers, ctx.scheme)
    if missing:
        findings.append(
            FindingDraft(
                "headers", "Header keamanan tidak lengkap", "LOW", "CONFIRMED", endpoint,
                {"missing": missing},
                "Tambahkan header yang hilang di reverse proxy/aplikasi; mulai dari HSTS, "
                "CSP, X-Content-Type-Options, dan frame-ancestors.",
            )
        )

    server = _h(baseline.headers, "server")
    powered = _h(baseline.headers, "x-powered-by")
    if _has_version(server) or _has_version(powered):
        findings.append(
            FindingDraft(
                "headers", "Versi server diungkap", "INFO", "CONFIRMED", endpoint,
                {"server": server[:80], "x_powered_by": powered[:80]},
                "Sembunyikan versi produk pada header Server/X-Powered-By.",
            )
        )

    cookies = parse_cookie_flags(baseline.set_cookie)
    weak = [
        cookie for cookie in cookies
        if not cookie["secure"] or not cookie["httponly"] or cookie["samesite"].lower() not in {"lax", "strict"}
    ]
    if weak:
        findings.append(
            FindingDraft(
                "headers", "Atribut cookie belum aman", "LOW", "CONFIRMED", endpoint,
                {"cookies": [
                    {"name": c["name"], "secure": c["secure"], "httponly": c["httponly"],
                     "samesite": c["samesite"] or "unset"}
                    for c in weak
                ]},
                "Set cookie sesi dengan Secure, HttpOnly, dan SameSite=Lax/Strict.",
            )
        )
    return findings


def _cors_findings(ctx: CheckContext) -> list[FindingDraft]:
    origin = "https://example.org"
    result = ctx.probe(ctx.target_url, extra_headers={"Origin": origin}, max_redirects=1)
    if result.status is None:
        return []
    acao = _h(result.headers, "access-control-allow-origin")
    acac = _h(result.headers, "access-control-allow-credentials").lower() == "true"
    if not acao:
        return []
    if acao == origin and acac:
        return [
            FindingDraft(
                "cors", "CORS mencerminkan origin arbitrer dengan kredensial", "MEDIUM",
                "CONFIRMED", ctx.target_url,
                {"origin_sent": origin, "acao": acao, "acac": acac},
                "Batasi Access-Control-Allow-Origin ke origin tepercaya; jangan gabungkan "
                "refleksi origin dengan Allow-Credentials.",
            )
        ]
    if acao == "*" and not acac:
        return [
            FindingDraft(
                "cors", "CORS wildcard tanpa kredensial", "INFO", "CONFIRMED", ctx.target_url,
                {"acao": acao, "acac": acac},
                "Wildcard tanpa kredensial tidak membocorkan sesi; pastikan endpoint memang publik.",
            )
        ]
    if acao == origin:
        return [
            FindingDraft(
                "cors", "Origin arbitrer dicerminkan tanpa kredensial", "LOW", "INDICATOR",
                ctx.target_url, {"origin_sent": origin, "acao": acao},
                "Refleksi origin tanpa Allow-Credentials berisiko rendah; tinjau kebijakan CORS.",
            )
        ]
    return []


_EXPOSURES = (
    ("/.env", "text/plain", "HIGH",
     lambda r: r.status == 200 and b"<html" not in r.body[:2048].lower()
     and re.search(rb"(?m)^[A-Z][A-Z0-9_]{1,}=", r.body) is not None,
     "Env file dapat dibaca publik. Pindahkan di luar web root dan putar ulang semua kredensial."),
    ("/.git/HEAD", None, "HIGH",
     lambda r: r.status == 200 and r.body.lstrip().startswith(b"ref: "),
     "Metadata Git terekspos. Blokir /.git/ dan audit riwayat untuk rahasia."),
    ("/.git/config", None, "HIGH",
     lambda r: r.status == 200 and r.body.lstrip().startswith(b"[core]"),
     "Konfigurasi Git terekspos; blokir /.git/ di reverse proxy."),
    ("/.DS_Store", None, "LOW",
     lambda r: r.status == 200 and r.body.startswith(b"\x00\x00\x00\x01Bud1"),
     "Hapus .DS_Store dari artefak deploy."),
    ("/server-status", None, "MEDIUM",
     lambda r: r.status == 200 and b"apache server status" in r.body.lower(),
     "Batasi /server-status ke localhost atau nonaktifkan mod_status."),
    ("/phpinfo.php", None, "HIGH",
     lambda r: r.status == 200 and (b"phpinfo(" in r.body.lower() or b"php version" in r.body.lower()),
     "Hapus phpinfo(); halaman ini membocorkan konfigurasi dan path server."),
    ("/backup.zip", "application/zip", "MEDIUM",
     lambda r: r.status == 200 and "zip" in r.content_type.lower(),
     "Arsip cadangan dapat diunduh. Pindahkan dari web root dan rotasi kredensial di dalamnya."),
    ("/actuator/health", "application/json", "LOW",
     lambda r: r.status == 200 and "json" in r.content_type.lower() and b'"status"' in r.body.lower(),
     "Batasi endpoint actuator ke jaringan manajemen."),
)


def _exposure_findings(ctx: CheckContext) -> list[FindingDraft]:
    findings: list[FindingDraft] = []
    root = _origin(ctx.target_url)
    for path, _ctype, severity, matcher, remediation in _EXPOSURES:
        url = urljoin(root, path.lstrip("/"))
        result = ctx.probe(url, max_redirects=0)
        if result.status is None:
            continue
        try:
            matched = matcher(result)
        except Exception:  # noqa: BLE001 - matcher is defensive but never fatal
            matched = False
        if not matched:
            continue
        findings.append(
            FindingDraft(
                "exposure", f"File sensitif terekspos: {path}", severity, "CONFIRMED", url,
                {"path": path, "status": result.status, "content_type": result.content_type[:80],
                 "bytes_inspected": result.body_bytes},
                remediation,
            )
        )
    return findings


_ADMIN_PATHS = ("/admin/", "/wp-admin/", "/administrator/", "/admin/login", "/login")


def _admin_findings(ctx: CheckContext) -> list[FindingDraft]:
    findings: list[FindingDraft] = []
    root = _origin(ctx.target_url)
    for path in _ADMIN_PATHS:
        url = urljoin(root, path.lstrip("/"))
        result = ctx.probe(url, max_redirects=0)
        if result.status is None:
            continue
        text = result.body_text.lower()
        if result.status == 200 and any(marker in text for marker in _ADMIN_APP_MARKERS):
            findings.append(
                FindingDraft(
                    "admin", f"Antarmuka admin tampak terbuka: {path}", "HIGH", "INDICATOR", url,
                    {"path": path, "status": 200, "markers": [
                        marker for marker in _ADMIN_APP_MARKERS if marker in text
                    ][:3]},
                    "Pastikan panel admin memerlukan autentikasi dan tidak diekspos ke internet "
                    "tanpa kontrol akses (VPN, IP allowlist, MFA).",
                )
            )
        elif result.status == 200 and any(marker in text for marker in _LOGIN_MARKERS):
            findings.append(
                FindingDraft(
                    "admin", f"Halaman login admin dapat dijangkau: {path}", "INFO", "CONFIRMED",
                    url, {"path": path, "status": 200},
                    "Normal jika memang publik; batasi bila tidak diperlukan dan tegakkan MFA "
                    "serta rate limit.",
                )
            )
        elif result.status in (401, 403):
            findings.append(
                FindingDraft(
                    "admin", f"Permukaan admin ada dan terlindungi: {path}", "INFO", "CONFIRMED",
                    url, {"path": path, "status": result.status},
                    "Tidak ada tindakan wajib; pastikan perlindungan konsisten.",
                )
            )
    return findings


def _reflection_findings(ctx: CheckContext) -> list[FindingDraft]:
    marker = "cdx" + secrets.token_hex(4)
    url, param = _mutate_first_param(ctx.target_url, marker)
    result = ctx.probe(url, max_redirects=0)
    if result.status is None or marker not in result.body_text:
        return []
    encoded = html.escape(marker) not in result.body_text and marker in result.body_text
    return [
        FindingDraft(
            "reflection", "Input tercermin di respons", "LOW", "INDICATOR", url,
            {"parameter": param, "status": result.status, "encoded_probe": encoded},
            "Verifikasi encoding output secara manual di bawah ROE; jangan gunakan payload "
            "berbahaya pada sistem produksi.",
        )
    ]


def _sqli_findings(ctx: CheckContext) -> list[FindingDraft]:
    url, param = _mutate_first_param(ctx.target_url, "'")
    result = ctx.probe(url, max_redirects=0)
    if result.status is None:
        return []
    marker = detect_db_error(result.body_text)
    findings: list[FindingDraft] = []
    if marker:
        findings.append(
            FindingDraft(
                "sqli", "Tanda error database setelah probe kutip", "MEDIUM", "INDICATOR", url,
                {"parameter": param, "status": result.status, "error_marker": marker},
                "Gunakan parameterized query/prepared statement dan matikan detail error database "
                "di respons produksi. Validasi eksploitasi hanya manual dan di lingkungan uji.",
            )
        )
    elif result.status >= 500 and (ctx.baseline is None or (ctx.baseline.status or 0) < 500):
        findings.append(
            FindingDraft(
                "sqli", "Server error setelah probe kutip", "LOW", "INDICATOR", url,
                {"parameter": param, "status": result.status},
                "Tinjau penanganan input pada parameter tersebut; jangan lanjut tanpa persetujuan.",
            )
        )
    return findings


def _ssti_findings(ctx: CheckContext) -> list[FindingDraft]:
    token = "{{7331*3}}"
    expected = "21993"
    url, param = _mutate_first_param(ctx.target_url, token)
    result = ctx.probe(url, max_redirects=0)
    if result.status is None:
        return []
    text = result.body_text
    if expected in text and token not in text:
        return [
            FindingDraft(
                "ssti", "Ekspresi template dievaluasi", "HIGH", "INDICATOR", url,
                {"parameter": param, "status": result.status, "expression": token,
                 "result_marker": expected},
                "Jangan render input pengguna sebagai template. Validasi lanjutan (termasuk "
                "eksekusi perintah) adalah pekerjaan manual di lingkungan uji terisolasi.",
            )
        ]
    return []


def _redirect_findings(ctx: CheckContext) -> list[FindingDraft]:
    probe_value = "https://example.org/cidukdewa-redirect-probe"
    url, param = _redirect_param_url(ctx.target_url, probe_value)
    result = ctx.probe(url, max_redirects=0)
    if not result.location:
        return []
    target_host = (urlsplit(result.location).hostname or "").lower()
    if target_host != "example.org":
        return []
    return [
        FindingDraft(
            "redirect", "Open redirect ke origin eksternal", "MEDIUM", "CONFIRMED", url,
            {"parameter": param, "status": result.status, "location": result.location[:200]},
            "Terima hanya path relatif atau origin yang di-allowlist untuk parameter redirect.",
        )
    ]


def _integrity_findings(ctx: CheckContext) -> list[FindingDraft]:
    baseline = ctx.baseline
    if baseline is None or baseline.status is None:
        return []
    body = baseline.body_text
    cms = detect_cms(baseline.headers, body)
    if not cms:
        return []
    findings = [
        FindingDraft(
            "integrity", f"Permukaan manajemen konten terdeteksi: {cms}", "INFO", "CONFIRMED",
            ctx.target_url, {"cms": cms},
            "Integritas konten bergantung pada kredensial admin. Tidak ada perubahan konten "
            "yang dilakukan oleh scanner ini.",
        )
    ]
    if cms == "WordPress":
        url = urljoin(_origin(ctx.target_url), "xmlrpc.php")
        result = ctx.probe(url, max_redirects=0)
        if result.status == 200 and "xml-rpc server accepts post requests only" in result.body_text.lower():
            findings.append(
                FindingDraft(
                    "integrity", "XML-RPC WordPress aktif", "LOW", "CONFIRMED", url,
                    {"status": 200},
                    "Nonaktifkan XML-RPC bila tidak dipakai; endpoint ini sering menjadi target "
                    "percobaan kredensial.",
                )
            )
    return findings


_API_PATHS = ("/openapi.json", "/swagger.json", "/api-docs", "/graphql")


def _api_surface_findings(ctx: CheckContext) -> list[FindingDraft]:
    findings: list[FindingDraft] = []
    root = _origin(ctx.target_url)
    for path in _API_PATHS:
        url = urljoin(root, path.lstrip("/"))
        result = ctx.probe(url, max_redirects=0)
        if result.status is None or result.status >= 400:
            continue
        body = result.body_text
        lowered = body.lower()
        ctype = result.content_type.lower()
        if path in ("/openapi.json", "/swagger.json") and "json" in ctype and (
            '"openapi"' in lowered or '"swagger"' in lowered or '"paths"' in lowered
        ):
            findings.append(
                FindingDraft(
                    "api", f"Spesifikasi API terekspos: {path}", "LOW", "CONFIRMED", url,
                    {"path": path, "status": result.status, "content_type": ctype[:60]},
                    "Batasi dokumentasi API ke jaringan internal atau nonaktifkan di produksi.",
                )
            )
        elif path == "/api-docs" and "swagger" in lowered:
            findings.append(
                FindingDraft(
                    "api", "UI dokumentasi API terekspos", "LOW", "CONFIRMED", url,
                    {"path": path, "status": result.status},
                    "Batasi Swagger UI di produksi.",
                )
            )
        elif path == "/graphql" and (
            "graphql" in lowered or "graphql" in ctype
        ):
            findings.append(
                FindingDraft(
                    "api", "Endpoint GraphQL terdeteksi", "INFO", "INDICATOR", url,
                    {"path": path, "status": result.status},
                    "Uji otorisasi field/mutation secara manual di bawah ROE; scanner ini tidak "
                    "mengirim query introspeksi.",
                )
            )
    return findings


_WELLKNOWN_PATHS = (
    "/.well-known/security.txt",
    "/robots.txt",
    "/.well-known/openid-configuration",
)
_ROBOTS_SENSITIVE = ("admin", "backup", "config", "private", "internal", "db", "sql",
                     ".git", "debug", "test", "api/")


def _wellknown_findings(ctx: CheckContext) -> list[FindingDraft]:
    findings: list[FindingDraft] = []
    root = _origin(ctx.target_url)
    for path in _WELLKNOWN_PATHS:
        url = urljoin(root, path.lstrip("/"))
        result = ctx.probe(url, max_redirects=0)
        if result.status != 200:
            continue
        text = result.body_text
        lowered = text.lower()
        if path.endswith("security.txt") and "contact:" in lowered:
            findings.append(
                FindingDraft(
                    "wellknown", "security.txt tersedia", "INFO", "CONFIRMED", url,
                    {"path": path, "status": result.status},
                    "Tidak ada tindakan wajib; pastikan alamat kontak masih aktif.",
                )
            )
        elif path.endswith("robots.txt"):
            exposed = []
            for line in text.splitlines():
                if line.lower().startswith("disallow:"):
                    value = line.split(":", 1)[1].strip()
                    if value and any(key in value.lower() for key in _ROBOTS_SENSITIVE):
                        exposed.append(value[:120])
            if exposed:
                findings.append(
                    FindingDraft(
                        "wellknown", "robots.txt mengungkap path sensitif", "LOW", "CONFIRMED",
                        url, {"paths": exposed[:10]},
                        "Jangan andalkan robots.txt untuk menyembunyikan path; pindahkan kontrol "
                        "akses ke autentikasi server.",
                    )
                )
        elif "openid-configuration" in path and '"issuer"' in lowered:
            findings.append(
                FindingDraft(
                    "wellknown", "Metadata OpenID Connect terekspos", "INFO", "CONFIRMED", url,
                    {"path": path, "status": result.status},
                    "Normal untuk identity provider publik; tinjau bila tidak dimaksudkan.",
                )
            )
    return findings


_BACKUP_PATHS = ("/backup.sql", "/www.zip", "/site.tar.gz", "/.env.bak", "/config.php.bak")


def _backup_findings(ctx: CheckContext) -> list[FindingDraft]:
    findings: list[FindingDraft] = []
    root = _origin(ctx.target_url)
    for path in _BACKUP_PATHS:
        url = urljoin(root, path.lstrip("/"))
        result = ctx.probe(url, max_redirects=0)
        if result.status != 200:
            continue
        head = result.body[:512].lower()
        if b"<html" in head or b"<!doctype html" in head:
            continue
        ctype = result.content_type.lower()
        archive = any(token in ctype for token in
                      ("sql", "zip", "gzip", "x-tar", "octet-stream"))
        config = path.endswith(".bak")
        if not archive and not config:
            continue
        severity = "HIGH" if archive else "MEDIUM"
        findings.append(
            FindingDraft(
                "backup", f"Arsip/cadangan terekspos: {path}", severity, "CONFIRMED", url,
                {"path": path, "status": result.status, "content_type": ctype[:60],
                 "bytes_inspected": result.body_bytes},
                "Pindahkan artefak cadangan dari web root dan rotasi kredensial yang ada di dalamnya.",
            )
        )
    return findings


CHECK_REGISTRY: dict[str, dict] = {
    "headers": {
        "name": "Header, TLS, dan cookie",
        "note": "Memeriksa header keamanan, HTTPS, versi server, dan atribut cookie.",
        "workflow": "surface",
        "requests": 0,
        "run": _headers_findings,
    },
    "wellknown": {
        "name": "Well-known & robots",
        "note": "security.txt, robots.txt (indikasi path sensitif), OpenID configuration.",
        "workflow": "surface",
        "requests": len(_WELLKNOWN_PATHS),
        "run": _wellknown_findings,
    },
    "integrity": {
        "name": "Permukaan integritas konten",
        "note": "Deteksi CMS dan XML-RPC. Tidak ada perubahan konten.",
        "workflow": "surface",
        "requests": 2,
        "run": _integrity_findings,
    },
    "exposure": {
        "name": "Paparan file sensitif",
        "note": "GET pada path umum (.env, .git, server-status). Isi file tidak disimpan.",
        "workflow": "exposure",
        "requests": len(_EXPOSURES),
        "run": _exposure_findings,
    },
    "backup": {
        "name": "Arsip & backup terekspos",
        "note": "GET pada nama backup umum. Hanya status, tipe, dan ukuran yang disimpan.",
        "workflow": "exposure",
        "requests": len(_BACKUP_PATHS),
        "run": _backup_findings,
    },
    "admin": {
        "name": "Permukaan admin",
        "note": "Deteksi panel/login admin. Tanpa percobaan kredensial.",
        "workflow": "exposure",
        "requests": len(_ADMIN_PATHS),
        "run": _admin_findings,
    },
    "api": {
        "name": "Permukaan API",
        "note": "Deteksi dokumentasi OpenAPI/Swagger dan endpoint GraphQL. Tanpa query.",
        "workflow": "exposure",
        "requests": len(_API_PATHS),
        "run": _api_surface_findings,
    },
    "cors": {
        "name": "Kebijakan CORS",
        "note": "Satu request dengan Origin contoh; tidak mengeksploitasi sesi.",
        "workflow": "injection",
        "requests": 1,
        "run": _cors_findings,
    },
    "reflection": {
        "name": "Refleksi input (XSS)",
        "note": "Marker alfanumerik; tanpa tag HTML atau payload berbahaya.",
        "workflow": "injection",
        "requests": 1,
        "run": _reflection_findings,
    },
    "sqli": {
        "name": "Indikator SQL injection",
        "note": "Probe kutip tunggal dan deteksi pesan error; tanpa ekstraksi data.",
        "workflow": "injection",
        "requests": 1,
        "run": _sqli_findings,
    },
    "ssti": {
        "name": "Indikator template injection",
        "note": "Ekspresi aritmetika jinak; tanpa eksekusi perintah.",
        "workflow": "injection",
        "requests": 1,
        "run": _ssti_findings,
    },
    "redirect": {
        "name": "Indikator open redirect",
        "note": "Location menuju example.org (domain IANA); tidak diikuti.",
        "workflow": "injection",
        "requests": 1,
        "run": _redirect_findings,
    },
}

DEFAULT_CHECKS = list(CHECK_REGISTRY)


def run_checks(ctx: CheckContext, selected: list[str]) -> list[FindingDraft]:
    findings: list[FindingDraft] = []
    for key in selected:
        entry = CHECK_REGISTRY.get(key)
        if not entry:
            continue
        try:
            found = entry["run"](ctx)
        except Exception:  # noqa: BLE001 - a failing check must not abort the scan
            continue
        for item in found:
            item.references = references_for(key)
        findings.extend(found)
    return findings


def severity_counts(findings: list[FindingDraft]) -> dict[str, int]:
    counts = {level: 0 for level in SEVERITY_ORDER}
    for finding in findings:
        counts[finding.severity] = counts.get(finding.severity, 0) + 1
    return counts