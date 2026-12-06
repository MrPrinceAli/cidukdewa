"""Subdomain/pinjol/phishing hunters, Brave search, JS rendering, AI second opinion,
contest-window schedule and the new-link pulse."""
from datetime import UTC, datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from app.db import connect, get_default_user, get_default_workspace
from app.security import safe_fetch
from app.services import discovery_engine as de
from app.services import hunters, inspection, validity
from app.services.candidates import add_candidate, get_candidate


@pytest.fixture()
def ctx():
    conn = connect()
    ws = get_default_workspace(conn)
    user = get_default_user(conn)
    yield conn, ws["id"], user["id"]
    conn.close()


def _cfg(**kw):
    return {"max_items": 50, "timeout": 5, "keywords": ["slot"], "tlds": [], **kw}


def test_subdomains_from_certificates_and_wildcard_safe_dns(monkeypatch):
    ct = {"brand.com": {"wl2.brand.com", "www.brand.com", "*.brand.com", "other.net"}, "wild.vip": {"x.wild.vip"}}
    monkeypatch.setattr(hunters, "_ct_names", lambda client, base: ct[base])
    live = {"wl2.brand.com", "m.brand.com", "x.wild.vip", "m.wild.vip"}
    monkeypatch.setattr(de, "_resolves_public", lambda host: host in live or host.startswith("cdw-") and host.endswith("wild.vip"))
    items = hunters.fetch_subdomains(_cfg(valid_domains=["brand.com", "wild.vip"], known_all_hosts=set()))
    urls = {i["url"] for i in items}
    # CT names count even on wildcard DNS; guessed names only where DNS is not wildcard.
    assert urls == {"https://wl2.brand.com/", "https://m.brand.com/", "https://x.wild.vip/"}
    with pytest.raises(RuntimeError):
        hunters.fetch_subdomains(_cfg(valid_domains=[]))


def test_pinjol_and_phishing_hunters_skip_legal_domains(monkeypatch):
    monkeypatch.setattr(de, "fetch_crtsh", lambda cfg: [
        de._item("https://promo.kredivo.com/", "Certificate Transparency", "ct:crt.sh"),
        de._item("https://danacepat-kilat.xyz/", "Certificate Transparency", "ct:crt.sh"),
        de._item("https://klikbca-verifikasi.top/", "Certificate Transparency", "ct:crt.sh"),
        de._item("https://www.klikbca.com/", "Certificate Transparency", "ct:crt.sh"),
    ])
    pinjol = hunters.fetch_pinjol(_cfg())
    assert {i["url"] for i in pinjol} == {"https://danacepat-kilat.xyz/", "https://klikbca-verifikasi.top/"}
    assert pinjol[0]["source"] == "Pemburu pinjol ilegal"
    assert {i["source"] for i in hunters.fetch_phishing(_cfg())} == {"Pemburu phishing"}


def test_phishdb_feed_keeps_indonesian_targets(monkeypatch):
    text = "bca-mobile-login.xyz\npaypal-x.com\nwww.bca.co.id\nclaims.danaxkaget-id.my.id\ncanada-tax.com\n"
    monkeypatch.setattr(hunters, "_PHISHDB_CACHE", {"at": 0.0, "domains": []})
    monkeypatch.setattr(hunters.httpx, "get", lambda *a, **k: httpx.Response(200, text=text, request=httpx.Request("GET", a[0])))
    monkeypatch.setattr(de, "_resolves_public", lambda host: host != "bca-mobile-login.xyz")  # that one is dead
    urls = {i["url"] for i in hunters.fetch_phishdb(_cfg(known_all_hosts=set()))}
    assert urls == {"https://claims.danaxkaget-id.my.id/"}


def test_ct_hunters_fall_back_to_dns_when_crtsh_is_down(monkeypatch):
    def down(cfg):
        raise RuntimeError("crt.sh tidak merespons")

    monkeypatch.setattr(de, "fetch_crtsh", down)
    monkeypatch.setattr(de, "_resolves_public", lambda host: host == "pinjolcepat-id.my.id")
    items = hunters.fetch_pinjol(_cfg(guess_budget=100000))
    assert [i["url"] for i in items] == ["https://pinjolcepat-id.my.id/"]


def test_brave_search_provider(monkeypatch):
    seen = {}

    def fake_get(url, **kw):
        seen["url"], seen["headers"] = url, kw["headers"]
        return httpx.Response(200, json={"web": {"results": [
            {"url": "https://lppm.univ.ac.id/slot-gacor/", "title": "Slot gacor", "description": "maxwin"},
            {"url": "https://berita.example.com/", "title": "Berita", "description": "politik"},
        ]}}, request=httpx.Request("GET", url))

    monkeypatch.setattr(de.httpx, "get", fake_get)
    items = de.fetch_search(_cfg(search_provider="brave", api_key="k", queries=["slot gacor site:ac.id"]))
    assert [i["url"] for i in items] == ["https://lppm.univ.ac.id/slot-gacor/"]
    assert "brave.com" in seen["url"] and seen["headers"]["X-Subscription-Token"] == "k"


def test_validity_legal_domains_and_ai_second_opinion():
    ok = {"inspection_status": "OK", "http_status": 200}
    facts = {"text_length": 400}
    lender = {"hostname": "kredivo.com", "signal_category": "ILLEGAL_FINANCIAL_SERVICE_SUSPECTED",
              "signal_score": 60, "signal_hits": '["pinjol","cair cepat"]'}
    assert validity.judge(lender, ok, facts)[0] == "NOT_JUDOL"
    weak = {"hostname": "x.xyz", "signal_category": "ONLINE_GAMBLING", "signal_score": 12, "signal_hits": '["slot"]'}
    assert validity.judge(weak, ok, facts)[0] == "NOT_JUDOL"
    assert validity.judge(weak, ok, facts, "SUSPICIOUS", "ONLINE_GAMBLING")[0] == "VALID"
    assert validity.judge(weak, ok, facts, "LIKELY_BENIGN", "ONLINE_GAMBLING")[0] == "NOT_JUDOL"
    pinjol = {"hostname": "danacepat.xyz", "signal_category": "ILLEGAL_FINANCIAL_SERVICE_SUSPECTED",
              "signal_score": 34, "signal_hits": '["pinjol","modal ktp"]'}
    assert validity.judge(pinjol, ok, facts)[0] == "VALID"


def test_js_built_page_is_rendered_before_scoring(ctx, monkeypatch):
    conn, ws, uid = ctx
    cand = add_candidate(conn, ws, uid, "https://spa-judol.xyz/")
    shell = b"<html><head><title>Loading</title></head><body><div id=app></div><script src=/a.js></script></body></html>"
    monkeypatch.setattr(inspection, "safe_get", lambda url, **k: safe_fetch.FetchResult(
        url=url, final_url=url, status=200, content_type="text/html", content=shell, headers={}))
    rendered = (b"<html><head><title>SPA Slot Gacor Maxwin</title></head><body><h1>Slot gacor hari ini, togel, "
                b"bonus new member 100%, deposit pulsa, link alternatif, RTP live</h1>" + b"<p>main sekarang</p>" * 40
                + b"</body></html>")
    monkeypatch.setattr(inspection, "_render_page", lambda settings, url: (rendered, None))
    inspection.inspect_candidate(conn, ws, cand["id"])
    after = get_candidate(conn, ws, cand["id"])
    assert after["signal_score"] >= 50 and after["signal_category"] == "ONLINE_GAMBLING"
    assert after["validity"] == "VALID"


def test_render_is_skipped_for_rich_pages():
    rich = {"status": 200, "content_type": "text/html"}
    assert not inspection._needs_render(rich, {"text_excerpt": "x" * 400}, "a.com")
    assert inspection._needs_render(rich, {"text_excerpt": "loading"}, "a.com")
    assert not inspection._needs_render({"status": 404, "content_type": "text/html"}, {"text_excerpt": ""}, "a.com")


def test_contest_window_speeds_up_the_schedule(ctx, monkeypatch):
    conn, ws, _ = ctx
    inside = datetime(2026, 12, 6, 3, 0, tzinfo=UTC)  # 6 Dec 10.00 WIB
    monkeypatch.setenv("CONTEST_INTERVAL_MINUTES", "10")
    assert de.contest_interval(inside) == 10
    assert de.contest_interval(datetime(2026, 12, 8, tzinfo=UTC)) == 0
    monkeypatch.setattr(de, "contest_interval", lambda now=None: 10)
    conn.execute(
        "INSERT INTO workspace_discovery_settings (workspace_id, enabled, adapters, interval_minutes, updated_at)"
        " VALUES (?, 1, '[]', 0, '2026-12-04T00:00:00+00:00') ON CONFLICT(workspace_id) DO UPDATE SET"
        " enabled = 1, interval_minutes = 0", (ws,))
    conn.commit()
    assert (ws, 10) in de.scheduled_workspaces(conn)


def test_pulse_counts_new_valid_links(ctx):
    from app.main import app

    conn, ws, uid = ctx
    cand = add_candidate(conn, ws, uid, "https://pulse-slot.xyz/")
    conn.execute("UPDATE candidates SET validity = 'VALID', validated_at = '2026-12-05T00:00:00+00:00' WHERE id = ?",
                 (cand["id"],))
    conn.commit()
    client = TestClient(app)
    client.post("/api/v1/auth/login", json={"email": "analyst@cidukdewa.local", "password": "cidukdewa"})
    body = client.get("/api/v1/hunt/pulse").json()
    assert body["new_valid"] >= 1 and body["latest"]


def test_one_click_hunt_reaches_its_target(ctx, monkeypatch):
    import time as _time

    from app.services import hunt_job

    conn, ws, uid = ctx
    calls = []

    def fake_scan(conn, workspace_id, user_id, overrides=None, trigger="manual"):
        calls.append(overrides)
        n = len(calls)
        ids = [add_candidate(conn, workspace_id, user_id, f"https://hunt{n}-{i}.xyz/")["id"] for i in range(3)]
        conn.commit()
        return {"created_ids": ids, "stats": {}}

    def fake_inspect(workspace_id, cid):
        c = connect()
        c.execute("UPDATE candidates SET validity = 'VALID', signal_category = 'ONLINE_GAMBLING' WHERE id = ?", (cid,))
        c.commit()
        row = dict(c.execute("SELECT id, hostname, original_url, validity, signal_category, signal_score FROM candidates"
                             " WHERE id = ?", (cid,)).fetchone())
        c.close()
        return row

    monkeypatch.setattr(de, "run_scan", fake_scan)
    monkeypatch.setattr(hunt_job, "_inspect_one", fake_inspect)
    with pytest.raises(hunt_job.HuntError):
        hunt_job.start(ws, uid, "all", [], 5)
    hunt_job.start(ws, uid, "gov", ["judol", "pinjol"], 5)
    for _ in range(100):
        if hunt_job.status(ws)["state"] == "done":
            break
        _time.sleep(0.05)
    job = hunt_job.status(ws)
    assert job["state"] == "done" and job["valid"] >= 5 and job["reason"] == "target tercapai"
    assert calls[0]["only_institutions"] is True
    assert set(calls[0]["adapters"]) <= hunt_job.GOV_ADAPTERS
    assert all("site:" in q for q in calls[0]["queries"])


def test_new_categories_score_and_count_as_illegal():
    from app.services import signals, validity

    cases = {
        "ILLEGAL_INVESTMENT": "Robot trading resmi, profit harian 5%, jaminan profit, bonus referral",
        "JOB_SCAM": "Kerja online dibayar per tugas! Like video dibayar, komisi per tugas, deposit untuk aktivasi tugas",
        "ILLEGAL_DRUGS": "Jual cytotec asli, obat aborsi ampuh tanpa resep dokter, kirim rahasia",
    }
    for cat, text in cases.items():
        out = signals.score_text(text)
        assert out["category"] == cat, (cat, out)
        assert out["score"] >= 20 and len(out["hits"]) >= 2
        assert cat in validity.ILLEGAL_CATEGORIES


def test_licensed_platforms_are_excluded():
    from app.services.legit import is_legit

    assert is_legit("indodax.com") and is_legit("www.halodoc.com") and is_legit("id.jobstreet.co.id")
    assert not is_legit("robottrading-profit.xyz")


def test_hunt_plan_all_categories():
    from app.services import hunt_job

    adapters, queries, signals_ = hunt_job._plan("all", list(hunt_job.CATEGORIES))
    assert {"investasi", "lowongan", "obat", "pinjol", "mirrors"} <= set(adapters)
    assert {"ILLEGAL_INVESTMENT", "JOB_SCAM", "ILLEGAL_DRUGS", "ONLINE_GAMBLING"} <= signals_
    assert len(adapters) == len(set(adapters))
    gov_adapters, gov_queries, _ = hunt_job._plan("gov", ["obat"])
    assert set(gov_adapters) <= hunt_job.GOV_ADAPTERS and all("site:" in q for q in gov_queries)


def test_new_hunters_filter_licensed(monkeypatch):
    from app.services import discovery_engine, hunters

    monkeypatch.setattr(discovery_engine, "fetch_crtsh", lambda cfg: [
        discovery_engine._item("https://jualcytotec-asli.xyz/", "crt.sh", "ct"),
        discovery_engine._item("https://k24klik.com/", "crt.sh", "ct"),
    ])
    urls = [i["url"] for i in hunters.fetch_obat({"max_items": 50})]
    assert urls == ["https://jualcytotec-asli.xyz/"]
    assert discovery_engine._fetcher("investasi") and discovery_engine._fetcher("lowongan")


def test_trustpositif_failure_is_recorded(monkeypatch):
    import httpx as _httpx

    from app.services import trustpositif

    def boom(*a, **kw):
        raise _httpx.ConnectTimeout("timed out")

    monkeypatch.setattr(trustpositif.httpx, "stream", boom)
    monkeypatch.setattr(trustpositif, "_mirror_urls", lambda: ["https://mirror.example/domains_001.txt"])
    monkeypatch.setattr(trustpositif, "_last_error", {})
    with pytest.raises(_httpx.ConnectTimeout):
        trustpositif.build()
    st = trustpositif.status()
    assert st["last_error"].startswith("ConnectTimeout") and st["last_error_at"] and not st["building"]


def test_trustpositif_falls_back_to_mirror(monkeypatch, tmp_path):
    import httpx as _httpx

    from app.services import trustpositif

    parts = {
        "https://mirror.example/domains_001.txt": "lama-satu.com\nlama-dua.net\n",
        "https://mirror.example/domains_002.txt": "slotbaru88.xyz\n",
    }
    fetched = []

    class Part:
        headers = {"last-modified": "Fri, 04 Dec 2026 07:43:48 GMT"}

        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def raise_for_status(self):
            return None

        def iter_lines(self):
            yield from self.body.splitlines()

    def stream(method, url, **kw):
        fetched.append(url)
        if url == trustpositif.LIST_URL:
            raise _httpx.ConnectTimeout("geo-blocked")
        return Part(parts[url])

    monkeypatch.setattr(trustpositif.httpx, "stream", stream)
    monkeypatch.setattr(trustpositif, "_mirror_urls", lambda: list(parts))
    monkeypatch.setattr(trustpositif, "MIN_DOMAINS", 1)
    monkeypatch.setattr(trustpositif, "_last_error", {})
    st = trustpositif.build()
    assert st["ready"] and st["domains"] == 3 and "Skiddle-ID" in st["source"] and not st["last_error"]
    assert fetched == [trustpositif.LIST_URL, *parts]
    assert trustpositif.lookup("slotbaru88.xyz") == "blocked"
    assert trustpositif.recent_gambling()[-1] == "slotbaru88.xyz"
