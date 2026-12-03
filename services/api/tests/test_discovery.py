"""Discovery engine tests: filtering, dedupe, and adapter failure isolation."""
import pytest

from app.db import connect, get_default_user, get_default_workspace
from app.services import discovery_engine as engine


def test_tld_and_blocklist_filters():
    assert engine._matches_tld("situs.id", [".id"])
    assert engine._matches_tld("www.situs.co.id", [".id"])
    assert not engine._matches_tld("example.com", [".id"])
    assert engine._blocked("news.detik.com")
    assert not engine._blocked("slot-gacor.id")
    assert engine._keyword_hit("Situs Togel Online", ["togel", "slot"]) == "togel"


@pytest.fixture()
def ctx():
    conn = connect()
    ws = get_default_workspace(conn)
    user = get_default_user(conn)
    yield conn, ws["id"], user["id"]
    conn.close()


def test_scan_creates_candidates_and_dedupes(ctx, monkeypatch):
    conn, ws_id, uid = ctx

    def fake_feed(config):
        return [
            engine._item("https://slot-gacor.id/", "URLhaus", "feed:urlhaus"),
            engine._item("https://slot-gacor.id/", "URLhaus", "feed:urlhaus"),
            engine._item("https://togel-online.id/", "OpenPhish", "feed:openphish"),
        ]

    monkeypatch.setattr(engine, "fetch_urlhaus", fake_feed)
    result = engine.run_scan(
        conn, ws_id, uid, {"adapters": ["urlhaus"], "auto_inspect": False}, trigger="test"
    )
    assert result["found"] == 2  # duplicate in the same batch is collapsed
    assert result["created"] == 2
    assert result["duplicates"] == 0
    rows = conn.execute("SELECT COUNT(*) AS c FROM candidates WHERE workspace_id = ?", (ws_id,)).fetchone()
    assert rows["c"] == 2

    # Second scan with the same URLs is fully deduplicated.
    again = engine.run_scan(
        conn, ws_id, uid, {"adapters": ["urlhaus"], "auto_inspect": False}, trigger="test"
    )
    assert again["created"] == 0
    assert again["duplicates"] == 2


def test_search_without_key_is_isolated_failure(ctx):
    conn, ws_id, uid = ctx
    result = engine.run_scan(
        conn, ws_id, uid, {"adapters": ["search"], "auto_inspect": False}, trigger="test"
    )
    assert result["created"] == 0
    assert "error" in result["stats"]["search"]


def test_runs_are_listed(ctx, monkeypatch):
    conn, ws_id, uid = ctx
    monkeypatch.setattr(engine, "fetch_urlhaus", lambda cfg: [])
    engine.run_scan(conn, ws_id, uid, {"adapters": ["urlhaus"], "auto_inspect": False}, trigger="test")
    runs = engine.list_runs(conn, ws_id)
    assert runs and runs[0]["trigger"] == "test"


def test_urlhaus_key_is_stored_encrypted(ctx):
    from app.services.discovery_settings import (
        get_discovery_settings,
        masked_status,
        save_discovery_settings,
    )

    conn, ws_id, _uid = ctx
    save_discovery_settings(
        conn, ws_id,
        enabled=True,
        adapters=["urlhaus"],
        queries="slot",
        tlds=".id",
        seed_urls="",
        auto_inspect=True,
        interval_minutes=0,
        search_provider="serpapi",
        search_engine_id="",
        api_key=None,
        urlhaus_api_key="rh-test-key",
    )
    cfg = get_discovery_settings(conn, ws_id)
    assert cfg["urlhaus_api_key"] == "rh-test-key"
    masked = masked_status(conn, ws_id)
    assert masked["urlhaus_has_key"] is True
    assert "urlhaus_api_key" not in masked
