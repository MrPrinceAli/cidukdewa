"""Authorized assessment tests: scope gate, non-destructive checks, report."""
import json
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qsl, urlsplit

import pytest
from fastapi.testclient import TestClient

from app.db import connect, get_default_user, get_default_workspace
from app.main import app
from app.services.assessment import checks, engine, probes, report, scope

CREDS = {"email": "analyst@cidukdewa.local", "password": "cidukdewa"}


@pytest.fixture()
def ctx():
    conn = connect()
    ws = get_default_workspace(conn)
    user = get_default_user(conn)
    yield conn, ws["id"], user["id"]
    conn.close()


def _engagement(conn, ws_id, uid, **overrides):
    payload = {
        "name": "BSSN authorized window",
        "organization": "BSSN",
        "authorization_ref": "TICKET-2026-001",
        "authorized_by": "Direktur Test",
        "targets": ["example.com"],
        "valid_from": datetime.now(UTC).date().isoformat(),
        "valid_to": (datetime.now(UTC) + timedelta(days=7)).date().isoformat(),
    }
    payload.update(overrides)
    return scope.create_engagement(conn, ws_id, uid, payload)


# --- Scope -----------------------------------------------------------------


def test_host_normalization_and_matching():
    assert scope.normalize_host("https://WWW.Example.com/path?q=1") == "www.example.com"
    assert scope.normalize_host("example.com:8443") == "example.com"
    assert scope.host_matches("example.com", "www.example.com")
    assert scope.host_matches("example.com", "example.com")
    assert scope.host_matches("*.example.com", "a.example.com")
    assert not scope.host_matches("*.example.com", "example.com")
    assert not scope.host_matches("example.com", "notexample.com")


def test_engagement_validates_authorization_fields(ctx):
    conn, ws_id, uid = ctx
    with pytest.raises(scope.ScopeError):
        _engagement(conn, ws_id, uid, authorization_ref="")
    with pytest.raises(scope.ScopeError):
        _engagement(conn, ws_id, uid, authorized_by="")
    with pytest.raises(scope.ScopeError):
        _engagement(conn, ws_id, uid, targets=[])
    with pytest.raises(scope.ScopeError):
        _engagement(conn, ws_id, uid, valid_from="2030-01-02T12:00:00Z", valid_to="2030-01-01")


def test_scope_gate_allows_only_listed_hosts_and_audits(ctx):
    conn, ws_id, uid = ctx
    engagement = _engagement(conn, ws_id, uid, targets=["example.com", "*.scope.test"])
    allowed = scope.authorize_target(conn, ws_id, "https://sub.example.com/", actor_id=uid)
    assert allowed["id"] == engagement["id"]
    assert scope.authorize_target(conn, ws_id, "https://a.scope.test/")["id"] == engagement["id"]
    with pytest.raises(scope.ScopeViolation):
        scope.authorize_target(conn, ws_id, "https://outside.test/", actor_id=uid)
    events = [
        row["action"]
        for row in conn.execute(
            "SELECT action FROM audit_events WHERE entity_type = 'assessment_target'"
        ).fetchall()
    ]
    assert "assessment_scope_allowed" in events
    assert "assessment_scope_blocked" in events


def test_scope_gate_rejects_expired_and_revoked(ctx):
    conn, ws_id, uid = ctx
    expired = scope.create_engagement(
        conn, ws_id, uid,
        {
            "name": "Old window",
            "authorization_ref": "OLD-1",
            "authorized_by": "Test",
            "targets": ["old.example"],
            "valid_from": "2020-01-01",
            "valid_to": "2020-01-02",
        },
    )
    assert expired["state"] == "expired"
    with pytest.raises(scope.ScopeViolation):
        scope.authorize_target(conn, ws_id, "https://old.example/")

    engagement = _engagement(conn, ws_id, uid)
    assert engagement["state"] == "active"
    revoked = scope.revoke_engagement(conn, ws_id, engagement["id"], uid)
    assert revoked["state"] == "revoked"
    with pytest.raises(scope.ScopeViolation):
        scope.authorize_target(conn, ws_id, "https://example.com/")


def test_scan_refuses_out_of_scope_target_without_any_request(ctx, monkeypatch):
    conn, ws_id, uid = ctx
    engagement = _engagement(conn, ws_id, uid)
    calls = {"n": 0}

    def forbidden(*_args, **_kwargs):
        calls["n"] += 1
        raise AssertionError("network must not be touched for an out-of-scope target")

    monkeypatch.setattr(probes, "scoped_get", forbidden)
    with pytest.raises(scope.ScopeViolation):
        engine.start_scan(
            conn, ws_id, uid,
            engagement_id=engagement["id"],
            target_url="https://evil.example.net/",
            run_async=False,
        )
    assert calls["n"] == 0


# --- Checks ----------------------------------------------------------------


def test_all_checks_have_a_known_workflow():
    for entry in checks.CHECK_REGISTRY.values():
        assert entry["workflow"] in checks.WORKFLOWS
    assert {"surface", "exposure", "injection", "ai"} <= set(checks.WORKFLOWS)


def test_backup_check_flags_public_archive_without_storing_body():
    def probe(url, **_kwargs):
        return probes.ProbeResult(
            url=url, final_url=url, status=200,
            headers={"content-type": "application/sql"},
            content_type="application/sql",
            body=b"CREATE TABLE users(id int); SECRET=1", body_bytes=37,
        )

    ctx = checks.CheckContext(target_url="https://example.com/", engagement={"targets": ["example.com"]}, probe=probe)
    found = checks.CHECK_REGISTRY["backup"]["run"](ctx)
    assert found and all(item.check_id == "backup" for item in found)
    assert any(item.severity == "HIGH" for item in found)
    assert "SECRET" not in json.dumps([item.evidence for item in found])


def test_cookie_and_header_helpers():
    cookies = checks.parse_cookie_flags(
        ["sid=abc; Path=/; Secure", "theme=dark; SameSite=None; Path=/"]
    )
    assert cookies[0]["secure"] is True
    assert cookies[1]["httponly"] is False
    missing = checks.missing_security_headers(
        {"server": "nginx", "x-content-type-options": "nosniff"}, "https"
    )
    assert "HSTS" in missing and "CSP" in missing
    assert checks.detect_db_error("You have an error in your SQL syntax") is not None
    assert checks.detect_db_error("all good") is None
    assert checks.detect_cms({}, "<link href='/wp-content/x.css'>") == "WordPress"


# --- Engine (stubbed transport) -------------------------------------------


def _fake_probe(client, url, *, targets, extra_headers=None, max_redirects=2, **kwargs):
    """Deterministic stand-in for probes.scoped_get. No network."""
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query))
    path = parts.path or "/"
    origin = "https://example.com"

    def result(status=200, body=b"", headers=None, location=None):
        base = {"content-type": "text/html", "server": "nginx/1.18.0"}
        base.update(headers or {})
        return probes.ProbeResult(
            url=url, final_url=url, status=status, headers=base, location=location,
            content_type=base.get("content-type", ""), body=body, body_bytes=len(body),
        )

    if extra_headers and extra_headers.get("Origin"):
        return result(headers={
            "access-control-allow-origin": "https://example.org",
            "access-control-allow-credentials": "true",
        })
    if query.get("next"):
        return result(status=302, location=query["next"], headers={"location": query["next"]})
    if "cd_probe" in query:
        value = query["cd_probe"]
        if value == "{{7331*3}}":
            return result(body=b"result=21993")
        if "'" in value:
            return result(status=500, body=b"SQL syntax error near '1'")
        return result(body=("echo " + value).encode())
    if path in ("/", ""):
        return result(body=(
            b"<html><title>Home</title><form><input type=password name=password></form></html>"
        ))
    if path == "/.env":
        return result(headers={"content-type": "text/plain"}, body=b"SECRET_KEY=abc123\nDB_PASS=xyz")
    if path == "/.git/HEAD":
        return result(headers={"content-type": "text/plain"}, body=b"ref: refs/heads/main\n")
    if path == "/admin/":
        return result(body=b"<html>dashboard logout</html>")
    return result(status=404, body=b"not found")


def test_engine_completes_and_records_non_destructive_findings(ctx, monkeypatch):
    conn, ws_id, uid = ctx
    engagement = _engagement(conn, ws_id, uid)
    monkeypatch.setattr(probes, "scoped_get", _fake_probe)

    scan = engine.start_scan(
        conn, ws_id, uid,
        engagement_id=engagement["id"],
        target_url="https://example.com/",
        run_async=False,
    )
    assert scan["status"] == "completed", scan.get("error")
    assert 0 < scan["request_count"] <= 40

    detail = engine.scan_detail(conn, ws_id, scan["id"])
    titles = {finding["title"] for finding in detail["findings"]}
    assert "File sensitif terekspos: /.env" in titles
    assert "File sensitif terekspos: /.git/HEAD" in titles
    assert "Antarmuka admin tampak terbuka: /admin/" in titles
    assert "CORS mencerminkan origin arbitrer dengan kredensial" in titles
    assert "Tanda error database setelah probe kutip" in titles
    assert "Ekspresi template dievaluasi" in titles
    assert "Open redirect ke origin eksternal" in titles
    assert "Header keamanan tidak lengkap" in titles

    severities = {finding["severity"] for finding in detail["findings"]}
    assert {"HIGH", "MEDIUM", "LOW"} <= severities

    exposure = next(f for f in detail["findings"] if f["title"].endswith("/.env"))
    assert exposure["references"], "findings must carry manual-validation references"
    assert any("github.com" in ref["url"] for ref in exposure["references"])

    # Raw response bodies (and any secrets inside them) are never persisted.
    blob = json.dumps(detail["findings"])
    assert "SECRET_KEY" not in blob and "DB_PASS" not in blob
    for request_row in detail["requests"]:
        assert "?" not in request_row["url"]


def test_async_scan_worker_reaches_completed(ctx, monkeypatch):
    conn, ws_id, uid = ctx
    engagement = _engagement(conn, ws_id, uid)
    monkeypatch.setattr(probes, "scoped_get", _fake_probe)
    monkeypatch.setenv("ASSESSMENT_REQUEST_GAP_SECONDS", "0")

    scan = engine.start_scan(
        conn, ws_id, uid,
        engagement_id=engagement["id"],
        target_url="https://example.com/",
        selected_checks=["headers"],
        run_async=True,
    )
    assert scan["status"] == "queued"
    deadline = time.monotonic() + 10
    status = scan["status"]
    while time.monotonic() < deadline:
        row = conn.execute(
            "SELECT status, error FROM assessment_scans WHERE id = ?", (scan["id"],)
        ).fetchone()
        status = row["status"]
        if status in ("completed", "failed"):
            break
        time.sleep(0.1)
    assert status == "completed", row["error"] if row else None


def test_check_runs_and_ai_step_are_recorded(ctx, monkeypatch):
    conn, ws_id, uid = ctx
    engagement = _engagement(conn, ws_id, uid, targets=["example.com"])
    monkeypatch.setattr(probes, "scoped_get", _fake_probe)
    scan = engine.start_scan(
        conn, ws_id, uid,
        engagement_id=engagement["id"],
        target_url="https://example.com/",
        selected_checks=["headers", "exposure"],
        run_async=False,
    )
    detail = engine.scan_detail(conn, ws_id, scan["id"])
    runs = {run["check_id"]: run for run in detail["check_runs"]}
    assert set(runs) == {"headers", "exposure", "ai_triage"}
    assert runs["headers"]["status"] == "completed"
    assert runs["headers"]["workflow"] == "surface"
    assert runs["exposure"]["status"] == "completed"
    assert runs["exposure"]["workflow"] == "exposure"
    assert runs["exposure"]["findings"] >= 1
    # No AI provider is configured in tests: the step is visible and skipped.
    assert runs["ai_triage"]["status"] == "skipped"
    assert runs["ai_triage"]["workflow"] == "ai"
    assert [run["position"] for run in detail["check_runs"]] == sorted(
        run["position"] for run in detail["check_runs"]
    )


def test_api_quick_scan_and_findings_review(monkeypatch):
    monkeypatch.setattr(probes, "scoped_get", _fake_probe)
    monkeypatch.setenv("ASSESSMENT_REQUEST_GAP_SECONDS", "0")
    client = TestClient(app)
    assert client.post("/api/v1/auth/login", json=CREDS).status_code == 200

    missing_attestation = client.post(
        "/api/v1/assessment/quick-scan",
        json={"target_url": "https://example.com/", "authorization_ref": "Q-1",
              "authorized_by": "Test"},
    )
    assert missing_attestation.status_code == 422

    started = client.post(
        "/api/v1/assessment/quick-scan",
        json={
            "target_url": "https://example.com/",
            "checks": ["headers", "exposure"],
            "authorization_ref": "QUICK-2026-1",
            "authorized_by": "Direktur Test",
            "attestation": True,
            "valid_from": datetime.now(UTC).date().isoformat(),
            "valid_to": (datetime.now(UTC) + timedelta(days=2)).date().isoformat(),
        },
    )
    assert started.status_code == 200, started.text
    scan_id = started.json()["scan"]["id"]

    deadline = time.monotonic() + 10
    scan_detail = None
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/assessment/scans/{scan_id}")
        assert response.status_code == 200
        scan_detail = response.json()
        if scan_detail["scan"]["status"] in ("completed", "failed"):
            break
        time.sleep(0.1)
    assert scan_detail and scan_detail["scan"]["status"] == "completed", (
        scan_detail and scan_detail["scan"].get("error")
    )

    queue = client.get("/api/v1/assessment/findings?review_status=PENDING").json()
    assert queue["counts"]["PENDING"] >= 1
    finding = queue["findings"][0]

    bad = client.post(
        f"/api/v1/assessment/findings/{finding['id']}/review",
        json={"decision": "CONFIRMED", "reason": ""},
    )
    assert bad.status_code == 422

    ok = client.post(
        f"/api/v1/assessment/findings/{finding['id']}/review",
        json={"decision": "CONFIRMED", "reason": "Verified manually under the ROE"},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["finding"]["review_status"] == "CONFIRMED"

    after = client.get("/api/v1/assessment/findings?review_status=CONFIRMED").json()
    assert any(item["id"] == finding["id"] for item in after["findings"])


def test_report_contains_authorization_and_limitations(ctx, monkeypatch):
    conn, ws_id, uid = ctx
    engagement = _engagement(conn, ws_id, uid)
    monkeypatch.setattr(probes, "scoped_get", _fake_probe)
    scan = engine.start_scan(
        conn, ws_id, uid,
        engagement_id=engagement["id"],
        target_url="https://example.com/",
        selected_checks=["headers", "exposure"],
        run_async=False,
    )
    markdown = report.build_markdown(conn, ws_id, scan["id"])
    assert markdown
    assert "TICKET-2026-001" in markdown
    assert "Batasan" in markdown
    assert "Tidak ada defacement" in markdown
    assert "Audit request" in markdown
    assert "File sensitif terekspos" in markdown


# --- API ------------------------------------------------------------------


def test_api_scope_is_enforced_and_authorization_required():
    client = TestClient(app)
    resp = client.post("/api/v1/auth/login", json=CREDS)
    assert resp.status_code == 200

    bad = client.post(
        "/api/v1/assessment/engagements",
        json={"name": "No auth", "authorization_ref": "", "authorized_by": "x",
              "targets": ["example.com"], "attestation": True},
    )
    assert bad.status_code == 422

    no_attestation = client.post(
        "/api/v1/assessment/engagements",
        json={"name": "No attestation", "authorization_ref": "T-1", "authorized_by": "x",
              "targets": ["example.com"]},
    )
    assert no_attestation.status_code == 422
    assert "Atestasi" in no_attestation.json()["detail"]

    created = client.post(
        "/api/v1/assessment/engagements",
        json={
            "name": "API window",
            "authorization_ref": "TICKET-API-1",
            "authorized_by": "Direktur Test",
            "targets": ["example.com"],
            "valid_from": datetime.now(UTC).date().isoformat(),
            "valid_to": (datetime.now(UTC) + timedelta(days=1)).date().isoformat(),
            "attestation": True,
        },
    )
    assert created.status_code == 200, created.text
    engagement_id = created.json()["engagement"]["id"]

    blocked = client.post(
        "/api/v1/assessment/scans",
        json={"engagement_id": engagement_id, "target_url": "https://outside.test/"},
    )
    assert blocked.status_code == 403

    anonymous = TestClient(app).get("/api/v1/assessment/engagements")
    assert anonymous.status_code == 401

def test_workspace_attestation_is_one_time():
    client = TestClient(app)
    assert client.post("/api/v1/auth/login", json=CREDS).status_code == 200

    first = client.get("/api/v1/assessment/attestation").json()
    assert first["attestation"] is None  # tests reset the table

    bad = client.post(
        "/api/v1/assessment/attestation",
        json={"authorization_ref": "x", "authorized_by": "Tester", "attestation": True},
    )
    assert bad.status_code == 422

    saved = client.post(
        "/api/v1/assessment/attestation",
        json={"authorization_ref": "TICKET-ATT-1", "authorized_by": "Direktur Test",
              "attestation": True},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["attestation"]["attested_by"] == "Direktur Test"

    second = client.get("/api/v1/assessment/attestation").json()
    assert second["attestation"]["authorization_ref"] == "TICKET-ATT-1"
