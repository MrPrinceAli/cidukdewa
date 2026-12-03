"""Tests for serial-number guessing, link hubs, script redirects, AI triage, and the Indonesia probe."""
import json

import httpx
import pytest

from app.db import connect, get_default_user, get_default_workspace, new_id, utcnow
from app.services import ai_triage, discovery_engine, id_probe, trustpositif, verify
from app.services.candidates import add_candidate
from app.services.links import script_urls, sequence_neighbors


@pytest.fixture()
def ctx():
    conn = connect()
    ws = get_default_workspace(conn)
    user = get_default_user(conn)
    yield conn, ws["id"], user["id"]
    conn.close()


def test_sequence_neighbors_keeps_padding_and_position():
    assert sequence_neighbors("watitoto78042.com", forward=2, backward=1) == [
        "watitoto78043.com", "watitoto78044.com", "watitoto78041.com"]
    assert sequence_neighbors("vv0511.gresiktoto.online", forward=1, backward=0) == ["vv0512.gresiktoto.online"]
    assert sequence_neighbors("vivatogel-51.com", forward=1, backward=0) == ["vivatogel-52.com"]
    assert sequence_neighbors("tokobaju.com") == []


def test_script_urls_found():
    html = """<script>setTimeout(function(){location.href="https://baru-gacor.xyz/";},0)</script>
              <button onclick="window.open('https://cadangan.top/daftar')">x</button>
              <div data-href="https://lain.site/">y</div>"""
    assert script_urls(html) == ["https://baru-gacor.xyz/", "https://cadangan.top/daftar", "https://lain.site/"]


def test_fetch_sequence_returns_live_unblocked_neighbors(monkeypatch):
    monkeypatch.setattr(trustpositif, "recent_gambling", lambda: ["toto100.com", "vv01.wild.net"])
    monkeypatch.setattr(trustpositif, "lookup", lambda host: "blocked" if host == "toto101.com" else "not_listed")
    live = {"toto102.com", "toto99.com", "vv02.wild.net"}

    def fake_resolves(host):
        return host in live or host.endswith(".wild.net")  # wild.net answers for everything

    monkeypatch.setattr(discovery_engine, "_resolves_public", fake_resolves)
    cfg = {"max_items": 50, "known_hosts": []}
    urls = sorted(i["url"] for i in discovery_engine.fetch_sequence(cfg))
    assert urls == ["https://toto102.com/", "https://toto99.com/"]


def test_link_hub_page_harvests_all_outbound_links(ctx):
    conn, ws, uid = ctx
    hub = add_candidate(conn, ws, uid, "https://linktr.ee/brandslot")
    links = [
        {"url": "https://brand-a.com/", "text": "Link 1"},
        {"url": "https://brand-b.net/", "text": "Link 2"},
        {"url": "https://t.me/brand", "text": "Telegram"},
    ]
    added = discovery_engine.snowball_links(conn, ws, hub["id"], "linktr.ee", links, {"score": 0})
    assert added == 2


def test_ai_triage_only_queues_strong_candidates(monkeypatch):
    started = []
    monkeypatch.setenv("AI_AUTO_TRIAGE", "1")
    monkeypatch.setattr(ai_triage, "_ensure_worker", lambda: started.append(True))
    assert ai_triage.enqueue("ws", "weak", 3) is False
    assert ai_triage.enqueue("ws", "strong", 40) is True
    assert ai_triage._jobs.get_nowait() == ("ws", "strong", False)
    monkeypatch.setenv("AI_AUTO_TRIAGE", "0")
    assert ai_triage.enqueue("ws", "strong", 90) is False


def test_verify_queue_sinks_ai_benign(ctx):
    conn, ws, uid = ctx
    benign = add_candidate(conn, ws, uid, "https://slot-gacor-maxwin-togel.xyz/")
    other = add_candidate(conn, ws, uid, "https://gacor-biasa.xyz/")
    conn.execute(
        "INSERT INTO classifications (id, candidate_id, model_provider, model_name, prompt_version, category,"
        " triage_label, confidence, result, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (new_id(), benign["id"], "x", "x", "v", "BENIGN", "LIKELY_BENIGN", 0.9, "{}", utcnow()),
    )
    conn.commit()
    items = verify.queue(conn, ws)["items"]
    assert [i["id"] for i in items] == [other["id"], benign["id"]]
    assert items[1]["ai"]["triage_label"] == "LIKELY_BENIGN"


def test_id_probe_summary_and_polling():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path == "/check-http":
            return httpx.Response(200, json={"request_id": "abc"})
        return httpx.Response(200, json={
            "id1.node.check-host.net": [[1, 0.12, "OK", "200", "1.2.3.4"]],
            "id2.node.check-host.net": [[0, None, "Connection timed out", None, None]],
        })

    client = httpx.Client(transport=httpx.MockTransport(handler))
    import app.services.id_probe as mod

    mod_sleep = mod.time.sleep
    mod.time.sleep = lambda s: None
    try:
        result = id_probe.probe("https://situs.example/", client=client)
    finally:
        mod.time.sleep = mod_sleep
    assert result["status"] == "reachable"
    assert result["nodes"]["id1.node.check-host.net"]["http_status"] == "200"
    assert calls[0] == "/check-http"


def test_id_probe_unreachable_summary():
    s = id_probe._summarize({
        "id1.node.check-host.net": [[0, None, "Connection refused", None, None]],
        "id2.node.check-host.net": [[0, None, "Timeout", None, None]],
    })
    assert s["status"] == "unreachable"


def test_probe_endpoint_stores_result(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.setattr(id_probe, "probe", lambda url, **kw: {"status": "reachable", "nodes": {"id1": {"ok": True}}})
    client = TestClient(app)
    client.post("/api/v1/auth/login", json={"email": "analyst@cidukdewa.local", "password": "cidukdewa"})
    cand = client.post("/api/v1/candidates", json={"url": "https://gacor-hoki.xyz/"}).json()["candidate"]
    resp = client.post(f"/api/v1/verify/{cand['id']}/probe-id")
    assert resp.status_code == 200, resp.text
    assert resp.json()["id_probe"]["status"] == "reachable"
    assert json.dumps(resp.json()["id_probe"]["nodes"])


def test_analyze_endpoint_queues_in_background(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    from app.services import ai

    queued = []
    monkeypatch.setattr(ai, "get_provider", lambda conn, ws: object())
    monkeypatch.setattr(ai_triage, "request_analysis", lambda ws, cid: queued.append(cid) or True)
    client = TestClient(app)
    client.post("/api/v1/auth/login", json={"email": "analyst@cidukdewa.local", "password": "cidukdewa"})
    cand = client.post("/api/v1/candidates", json={"url": "https://gacor-hoki.xyz/"}).json()["candidate"]
    resp = client.post(f"/api/v1/candidates/{cand['id']}/analyze")
    assert resp.status_code == 200 and resp.json()["status"] == "queued" and queued == [cand["id"]]


def test_ai_triage_queue_items_carry_force_flag(monkeypatch):
    monkeypatch.setenv("AI_AUTO_TRIAGE", "1")
    monkeypatch.setattr(ai_triage, "_ensure_worker", lambda: None)
    assert ai_triage.request_analysis("ws", "c1") is True
    assert ai_triage._jobs.get_nowait() == ("ws", "c1", True)
