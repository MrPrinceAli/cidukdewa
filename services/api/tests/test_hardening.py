"""Regression tests for the security and workflow fixes (December 2026 review)."""
import time

import httpx
import pytest

from app.db import connect, get_default_user, get_default_workspace
from app.security import safe_fetch
from app.security.ssrf import SsrfBlockedError
from app.services import ai, ai_settings, discovery_engine, inspection, submissions
from app.services.candidates import add_candidate, get_candidate
from app.services.evidence import store_bytes
from app.services.review import ReviewError, record_review


@pytest.fixture()
def ctx():
    conn = connect()
    ws = get_default_workspace(conn)
    user = get_default_user(conn)
    yield conn, ws["id"], user["id"]
    conn.close()


def _resolver(mapping):
    def resolve(host):
        if host in mapping:
            return mapping[host]
        raise OSError("unknown host")

    return resolve


def _approved_and_queued(conn, ws, uid, url="https://tokobudi.id/"):
    cand = add_candidate(conn, ws, uid, url)
    record_review(conn, ws, cand["id"], uid, "APPROVE", "Bukti judi online jelas")
    sub = submissions.prepare_submission(conn, ws, cand["id"], uid)
    return cand, sub


# --- safe_get ---------------------------------------------------------------


def test_safe_get_pins_ip_and_keeps_host_header():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["host"] = request.url.host
        seen["header"] = request.headers["host"]
        seen["sni"] = request.extensions.get("sni_hostname")
        return httpx.Response(200, headers={"content-type": "text/html"}, content=b"<title>x</title>")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = safe_fetch.safe_get(
        "https://situs.example/", client=client, resolver=_resolver({"situs.example": ["93.184.216.34"]})
    )
    assert result.status == 200
    assert seen == {"host": "93.184.216.34", "header": "situs.example", "sni": "situs.example"}
    assert result.final_url == "https://situs.example/"


def test_safe_get_blocks_redirect_into_private_network():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "http://internal.example/admin"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    chain: list = []
    with pytest.raises(SsrfBlockedError):
        safe_fetch.safe_get(
            "https://public.example/",
            client=client,
            resolver=_resolver({"public.example": ["93.184.216.34"], "internal.example": ["10.0.0.5"]}),
            redirect_chain=chain,
        )
    assert chain and chain[0]["to"] == "http://internal.example/admin"


def test_safe_get_caps_body_size():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/html"}, content=b"a" * 5000)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = safe_fetch.safe_get(
        "https://big.example/", client=client, max_bytes=1000,
        resolver=_resolver({"big.example": ["93.184.216.34"]}),
    )
    assert len(result.content) == 1000


def test_seed_crawler_uses_safe_fetch(monkeypatch):
    calls = []

    def fake_safe_get(url, **kwargs):
        calls.append(url)
        raise SsrfBlockedError("Rentang IP private diblokir")

    monkeypatch.setattr(discovery_engine, "safe_get", fake_safe_get)
    cfg = {"seed_urls": ["https://seed.example/"], "timeout": 5, "tlds": [], "keywords": ["slot"], "max_items": 10}
    assert discovery_engine.fetch_seed(cfg) == []
    assert calls == ["https://seed.example/"]


# --- AI provider settings -----------------------------------------------------


def test_ai_token_not_reused_for_a_different_origin(ctx):
    conn, ws, _ = ctx
    ai_settings.save_workspace_ai_settings(
        conn, ws, provider="x", base_url="https://real.example/v1", model="m", api_key="SECRET", enabled=True
    )
    with pytest.raises(ai_settings.AISettingsError):
        ai_settings.save_workspace_ai_settings(
            conn, ws, provider="x", base_url="https://attacker.example/v1", model="m", api_key=None, enabled=True
        )
    # Same origin, different path keeps the stored token.
    ai_settings.save_workspace_ai_settings(
        conn, ws, provider="x", base_url="https://real.example/v2", model="m2", api_key=None, enabled=True
    )
    cfg = ai.resolve_provider_config(conn, ws)
    assert cfg.base_url == "https://real.example/v2" and cfg.api_key == "SECRET" and cfg.trusted is False


@pytest.mark.parametrize(
    "url",
    ["http://real.example/v1", "https://localhost/v1", "https://10.0.0.1/v1", "https://x.example:8443/v1",
     "https://user:pw@x.example/v1", "https://169.254.169.254/v1"],
)
def test_ai_base_url_must_be_public_https(ctx, url):
    conn, ws, _ = ctx
    with pytest.raises(ai_settings.AISettingsError):
        ai_settings.save_workspace_ai_settings(
            conn, ws, provider="x", base_url=url, model="m", api_key="k", enabled=True
        )


def test_workspace_ai_request_blocked_when_dns_points_inside(monkeypatch):
    from app.security.ssrf import SafetyVerdict

    monkeypatch.setattr(ai, "check_url_safe", lambda url: SafetyVerdict(False, "Rentang IP private diblokir"))
    provider = ai.OpenAICompatibleProvider(
        ai.ProviderConfig(base_url="https://rebind.example/v1", model="m", api_key="k", trusted=False)
    )
    with pytest.raises(ai.AIError, match="diblokir"):
        provider.complete_json("s", "u")


def test_ai_settings_api_rejects_origin_change():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    client.post("/api/v1/auth/login", json={"email": "analyst@cidukdewa.local", "password": "cidukdewa"})
    body = {"provider": "p", "base_url": "https://real.example/v1", "model": "m", "api_key": "tok", "enabled": True}
    assert client.put("/api/v1/settings/ai", json=body).status_code == 200
    body.update(base_url="https://evil.example/v1", api_key=None)
    resp = client.put("/api/v1/settings/ai", json=body)
    assert resp.status_code == 422 and "token" in resp.json()["detail"].lower()


# --- workflow -----------------------------------------------------------------


def test_prepare_twice_keeps_one_submission(ctx):
    conn, ws, uid = ctx
    cand, first = _approved_and_queued(conn, ws, uid)
    second = submissions.prepare_submission(conn, ws, cand["id"], uid)
    assert second["submission_id"] == first["submission_id"] and second["already_queued"] is True
    rows = conn.execute("SELECT COUNT(*) FROM submissions WHERE candidate_id = ?", (cand["id"],)).fetchone()[0]
    assert rows == 1
    assert len(submissions.list_queue(conn, ws)) == 1


class _FakeProvider:
    provider_name = "fake"
    model_name = "fake"

    def complete_json(self, system, user):
        return {"category": "ONLINE_GAMBLING", "triage_label": "SUSPECTED", "confidence": 0.8}


def test_ai_rerun_keeps_submitted_candidate_in_queue(ctx):
    conn, ws, uid = ctx
    cand, sub = _approved_and_queued(conn, ws, uid)
    store_bytes(conn, cand["id"], "text_excerpt", b"slot gacor", "text/plain")
    conn.commit()
    submissions.record_result(conn, ws, sub["submission_id"], uid, "PENDING", None, None, True)
    assert ai.analyze_candidate(conn, ws, cand["id"], provider=_FakeProvider())["status"] == "ok"
    assert get_candidate(conn, ws, cand["id"])["lifecycle_status"] == "SUBMITTED"
    assert len(submissions.list_queue(conn, ws)) == 1


def test_reinspection_keeps_ready_candidate_in_queue(ctx, monkeypatch):
    conn, ws, uid = ctx
    cand, _ = _approved_and_queued(conn, ws, uid)

    def fake_safe_get(url, **kwargs):
        return safe_fetch.FetchResult(
            url=url, final_url=url, status=200, content_type="text/html",
            content=b"<title>Slot Gacor</title><p>deposit pulsa maxwin</p>",
        )

    monkeypatch.setattr(inspection, "safe_get", fake_safe_get)
    assert inspection.inspect_candidate(conn, ws, cand["id"])["status"] == "ok"
    after = get_candidate(conn, ws, cand["id"])
    assert after["lifecycle_status"] == "READY_TO_SUBMIT"
    assert after["signal_score"] >= 30


def test_submitted_at_is_set_once(ctx):
    conn, ws, uid = ctx
    _, sub = _approved_and_queued(conn, ws, uid)
    first = submissions.record_result(conn, ws, sub["submission_id"], uid, "PENDING", None, None, True)
    time.sleep(0.01)
    second = submissions.record_result(conn, ws, sub["submission_id"], uid, "VALID", None, None, True)
    assert first["submitted_at"] and first["submitted_at"] == second["submitted_at"]


def test_review_cannot_rewrite_submitted_candidate(ctx):
    conn, ws, uid = ctx
    cand, sub = _approved_and_queued(conn, ws, uid)
    submissions.record_result(conn, ws, sub["submission_id"], uid, "PENDING", None, None, True)
    with pytest.raises(ReviewError):
        record_review(conn, ws, cand["id"], uid, "REJECT", "berubah pikiran")


def test_env_search_key_survives_saved_workspace_settings(ctx, monkeypatch):
    from app.config import get_settings
    from app.services.discovery_settings import get_discovery_settings, save_discovery_settings

    conn, ws, _ = ctx
    monkeypatch.setattr(get_settings(), "search_api_key", "ENV-KEY")
    save_discovery_settings(
        conn, ws, enabled=True, adapters=["search"], queries="slot", tlds=".id", seed_urls="",
        auto_inspect=False, interval_minutes=0, search_provider="serpapi", search_engine_id="", api_key=None,
    )
    assert get_discovery_settings(conn, ws)["api_key"] == "ENV-KEY"
