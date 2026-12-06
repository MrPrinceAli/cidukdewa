"""Tests for discovery/verification features: signals, TrustPositif, crt.sh, snowball, verify queue."""
import json

import httpx
import pytest

from app.db import connect, get_default_user, get_default_workspace
from app.services import discovery_engine, signals, submissions, trustpositif, verify
from app.services.candidates import add_candidate, get_candidate


@pytest.fixture()
def ctx():
    conn = connect()
    ws = get_default_workspace(conn)
    user = get_default_user(conn)
    yield conn, ws["id"], user["id"]
    conn.close()


@pytest.fixture()
def tp_index(monkeypatch, tmp_path):
    """Build a tiny TrustPositif index from a fake list."""
    monkeypatch.setattr(
        trustpositif, "_paths", lambda: (tmp_path / "tp.bloom", tmp_path / "tp.json")
    )
    monkeypatch.setattr(trustpositif, "MIN_DOMAINS", 1)
    monkeypatch.setattr(trustpositif, "_bits", None)
    monkeypatch.setattr(trustpositif, "_meta", {})
    body = "slotlama88.com\nwww.togelblokir.net\nblokir-induk.xyz\n"

    class FakeStream:
        headers = {"last-modified": "Thu, 03 Dec 2026 03:50:07 GMT"}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def raise_for_status(self):
            return None

        def iter_lines(self):
            yield from body.splitlines()

    monkeypatch.setattr(trustpositif.httpx, "stream", lambda *a, **k: FakeStream())
    trustpositif.build()
    yield


def test_signals_rank_gambling_page_high():
    gambling = signals.score_text("Slot Gacor Maxwin", "Bonus new member 100%, deposit pulsa", host="gacor88.xyz")
    news = signals.score_text("Berita ekonomi hari ini", "Harga cabai naik", host="kabar.id")
    assert gambling["category"] == "ONLINE_GAMBLING" and gambling["score"] >= 50
    assert news["score"] == 0 and news["category"] is None


def test_signals_flag_compromised_institution():
    r = signals.score_text("Slot gacor hari ini", "link alternatif rtp", host="pmb.univ-contoh.ac.id")
    assert r["institution_compromise"] is True


def test_trustpositif_lookup(tp_index):
    assert trustpositif.lookup("slotlama88.com") == "blocked"
    assert trustpositif.lookup("www.slotlama88.com") == "blocked"
    assert trustpositif.lookup("togelblokir.net") == "blocked"  # listed with www.
    assert trustpositif.lookup("mirror.blokir-induk.xyz") == "blocked"  # parent listed
    assert trustpositif.lookup("situsbaru-gacor.com") == "not_listed"
    assert trustpositif.status()["ready"] is True and trustpositif.status()["domains"] == 3


def test_new_candidates_get_trustpositif_and_score(ctx, tp_index):
    conn, ws, uid = ctx
    blocked = add_candidate(conn, ws, uid, "https://slotlama88.com/")
    fresh = add_candidate(conn, ws, uid, "https://gacor-maxwin-baru.com/", note="slot gacor")
    assert get_candidate(conn, ws, blocked["id"])["trustpositif_status"] == "blocked"
    row = get_candidate(conn, ws, fresh["id"])
    assert row["trustpositif_status"] == "not_listed" and row["signal_score"] > 0


def test_crtsh_adapter_parses_recent_certificates(monkeypatch):
    rows = [
        {"name_value": "*.gacor-baru.xyz\ngacor-baru.xyz", "not_before": "2026-12-02T10:00:00"},
        {"name_value": "lama-gacor.xyz", "not_before": "2025-01-01T10:00:00"},
        {"name_value": "gacor.google.com", "not_before": "2026-12-02T10:00:00"},
    ]

    def fake_get(url, **kwargs):
        return httpx.Response(200, json=rows, request=httpx.Request("GET", url))

    monkeypatch.setattr(discovery_engine.httpx, "get", fake_get)
    cfg = {"timeout": 5, "tlds": [".xyz"], "keywords": ["gacor"], "max_items": 50, "crtsh_keywords": ["gacor"]}
    items = discovery_engine.fetch_crtsh(cfg)
    assert [i["url"] for i in items] == ["https://gacor-baru.xyz/"]


def test_crtsh_outage_is_reported(monkeypatch):
    def fake_get(url, **kwargs):
        return httpx.Response(502, request=httpx.Request("GET", url))

    monkeypatch.setattr(discovery_engine.httpx, "get", fake_get)
    with pytest.raises(RuntimeError, match="crt.sh"):
        discovery_engine.fetch_crtsh({"timeout": 5, "tlds": [], "keywords": [], "max_items": 5, "crtsh_keywords": ["x"]})


def test_snowball_adds_outbound_suspicious_links(ctx):
    conn, ws, uid = ctx
    origin = add_candidate(conn, ws, uid, "https://slotutama.xyz/")
    links = [
        {"url": "https://slotutama.xyz/daftar", "text": "Daftar"},          # same site: skipped
        {"url": "https://mirror-gacor.top/login", "text": "Link alternatif"},
        {"url": "https://www.google.com/search?q=slot", "text": "slot"},     # blocked host
        {"url": "https://resep-masakan.id/", "text": "Resep"},               # no signal
    ]
    added = discovery_engine.snowball_links(conn, ws, origin["id"], "slotutama.xyz", links, {"score": 60})
    assert added == 1
    hosts = {r["hostname"] for r in conn.execute("SELECT hostname FROM candidates").fetchall()}
    assert "mirror-gacor.top" in hosts and "resep-masakan.id" not in hosts


def test_snowball_skipped_for_low_score_pages(ctx):
    conn, ws, uid = ctx
    origin = add_candidate(conn, ws, uid, "https://blog.example.id/")
    links = [{"url": "https://mirror-gacor.top/", "text": "slot gacor"}]
    assert discovery_engine.snowball_links(conn, ws, origin["id"], "blog.example.id", links, {"score": 5}) == 0


def test_verify_queue_orders_by_score_and_hides_blocked(ctx, tp_index):
    conn, ws, uid = ctx
    add_candidate(conn, ws, uid, "https://resep-enak.id/")
    strong = add_candidate(conn, ws, uid, "https://slot-gacor-maxwin.xyz/", note="bonus new member togel")
    add_candidate(conn, ws, uid, "https://slotlama88.com/", note="slot gacor")
    data = verify.queue(conn, ws)
    assert data["items"][0]["id"] == strong["id"]
    assert all(i["trustpositif_status"] != "blocked" for i in data["items"])
    assert data["counts"]["blocked_hidden"] == 1
    assert len(verify.queue(conn, ws, include_blocked=True)["items"]) == 3


def test_verify_decision_approves_and_queues(ctx):
    conn, ws, uid = ctx
    cand = add_candidate(conn, ws, uid, "https://www.slot-gacor-maxwin.xyz/promo?ref=1")
    result = verify.decide(
        conn, ws, cand["id"], uid, verdict="illegal", reason="Halaman judi slot aktif",
        category="ONLINE_GAMBLING", prepare=True,
    )
    assert result["submission"]["status"] == "ready"
    # A gambling site on its own domain is submitted as the domain root.
    assert result["submission"]["normalized_key"] == "slot-gacor-maxwin.xyz"
    assert get_candidate(conn, ws, cand["id"])["category"] == "ONLINE_GAMBLING"
    assert len(submissions.list_queue(conn, ws)) == 1
    # Decided candidates leave the verification queue.
    assert all(i["id"] != cand["id"] for i in verify.queue(conn, ws, include_blocked=True)["items"])


def test_verify_decision_rejects_without_queueing(ctx):
    conn, ws, uid = ctx
    cand = add_candidate(conn, ws, uid, "https://toko-resmi.id/")
    result = verify.decide(conn, ws, cand["id"], uid, verdict="not_illegal", reason="Toko resmi", prepare=True)
    assert result["submission"] is None
    assert get_candidate(conn, ws, cand["id"])["lifecycle_status"] == "REJECTED_BY_REVIEW"


def test_verify_api_roundtrip():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    client.post("/api/v1/auth/login", json={"email": "analyst@cidukdewa.local", "password": "cidukdewa"})
    created = client.post("/api/v1/candidates", json={"url": "https://gacor-hoki.xyz/"}).json()["candidate"]
    queue = client.get("/api/v1/verify/queue").json()
    assert queue["items"][0]["id"] == created["id"] and "trustpositif" in queue
    resp = client.post(
        f"/api/v1/verify/{created['id']}/decision",
        json={"verdict": "illegal", "reason": "Judi slot", "category": "ONLINE_GAMBLING", "prepare": True},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["submission"]["status"] == "ready"
    bad = client.post(f"/api/v1/verify/{created['id']}/decision", json={"verdict": "maybe", "reason": "xx"})
    assert bad.status_code == 422


def test_saved_adapter_lists_gain_crtsh(ctx):
    from app.services.discovery_settings import get_discovery_settings

    conn, ws, _ = ctx
    conn.execute(
        "INSERT INTO workspace_discovery_settings (workspace_id, adapters, updated_at) VALUES (?,?,?)",
        (ws, json.dumps(["openphish", "seed"]), "2026-12-02T00:00:00+00:00"),
    )
    conn.commit()
    assert "crtsh" in get_discovery_settings(conn, ws)["adapters"]


def test_mirror_hunter_follows_blocked_site_to_new_domains(monkeypatch):
    from app.security.safe_fetch import FetchResult

    html = (
        b'<html><head><meta http-equiv="refresh" content="5;url=https://togelbaru-02.com/"></head>'
        b'<body><a href="https://cadangan-gacor.xyz/daftar">Link Alternatif</a>'
        b'<a href="https://lama-togel.com/promo">promo</a>'
        b'<a href="https://www.youtube.com/watch?v=x">slot video</a></body></html>'
    )

    def fake_safe_get(url, **kwargs):
        return FetchResult(url=url, final_url="https://lama-togel.com/", status=200,
                           content_type="text/html", content=html)

    monkeypatch.setattr(discovery_engine, "safe_get", fake_safe_get)
    monkeypatch.setattr(trustpositif, "recent_gambling", lambda: ["lama-togel.com"])
    cfg = {"keywords": ["togel", "gacor"], "max_items": 20, "mirror_sample": 4, "tlds": []}
    urls = sorted(i["url"] for i in discovery_engine.fetch_mirrors(cfg))
    assert urls == ["https://cadangan-gacor.xyz/", "https://togelbaru-02.com/"]


def test_mirror_hunter_reports_missing_index(monkeypatch):
    monkeypatch.setattr(trustpositif, "recent_gambling", lambda: [])
    with pytest.raises(RuntimeError, match="TrustPositif"):
        discovery_engine.fetch_mirrors({"keywords": [], "max_items": 5})


def test_trustpositif_build_keeps_recent_gambling_domains(tp_index):
    assert trustpositif.recent_gambling() == ["slotlama88.com", "www.togelblokir.net"]


def test_lead_urls_keep_paths_for_link_hubs_and_skip_messengers():
    assert discovery_engine._lead_url("https://linktr.ee/slotgacor88?x=1") == "https://linktr.ee/slotgacor88"
    assert discovery_engine._lead_url("https://linktr.ee/") == ""
    assert discovery_engine._lead_url("https://mirror-gacor.top/login?ref=2") == "https://mirror-gacor.top/"
    assert discovery_engine._blocked("t.me") and discovery_engine._blocked("api.whatsapp.com")


def test_scheduler_uses_env_interval_until_settings_are_saved(ctx, monkeypatch):
    from app.config import get_settings
    from app.services.discovery_settings import save_discovery_settings

    conn, ws, _ = ctx
    monkeypatch.setattr(get_settings(), "discovery_interval_minutes", 30)
    monkeypatch.setattr(get_settings(), "discovery_enabled", True)
    assert discovery_engine.scheduled_workspaces(conn) == [(ws, 30)]
    save_discovery_settings(
        conn, ws, enabled=True, adapters=["mirrors"], queries="", tlds="", seed_urls="",
        auto_inspect=True, interval_minutes=0, search_provider="serpapi", search_engine_id="", api_key=None,
    )
    assert discovery_engine.scheduled_workspaces(conn) == []
