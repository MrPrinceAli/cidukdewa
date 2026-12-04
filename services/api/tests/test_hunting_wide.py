"""Tests for the wider hunters: head links, brand learning, TLD hopping, archive sweep,
urlscan, crt.sh keyword rotation, parallel adapters, and the bounded snowball chain."""
import json

import httpx
import pytest
from bs4 import BeautifulSoup

from app.db import connect, get_default_user, get_default_workspace
from app.services import discovery_engine, hunters, inspection, trustpositif
from app.services.candidates import add_candidate
from app.services.links import brand_label, brand_stem, head_links


@pytest.fixture()
def ctx():
    conn = connect()
    ws = get_default_workspace(conn)
    user = get_default_user(conn)
    yield conn, ws["id"], user["id"]
    conn.close()


INJECTED = (
    b'<html><head><title>Slot Gacor Maxwin</title>'
    b'<link rel="canonical" href="/stats/slot-gacor.html">'
    b'<link rel="amphtml" href="https://amp-gacorbaru.xyz/">'
    b'<meta property="og:url" content="https://gacor-utama.vip/"></head>'
    b'<body>Kampus</body></html>'
)


def test_head_links_find_amphtml_canonical_and_og():
    soup = BeautifulSoup(INJECTED, "html.parser")
    assert head_links(soup, "https://pmb.kampus.ac.id/x/") == [
        ("https://pmb.kampus.ac.id/stats/slot-gacor.html", "canonical"),
        ("https://amp-gacorbaru.xyz/", "amphtml"),
        ("https://gacor-utama.vip/", "og:url"),
    ]


def test_brand_label_and_stem():
    assert brand_label("www.dewapoker88.com") == "dewapoker88"
    assert brand_label("vv01.gresiktoto.co.id") == "gresiktoto"
    assert brand_label("slot.com") is None  # generic
    assert brand_label("ab1.net") is None  # too short
    assert brand_label("dolarslot-okejp.pages.dev") is None  # hosting platform, not a brand
    assert brand_label("gacor.vercel.app") is None
    assert brand_stem("watitoto78042") == "watitoto" and brand_stem("vivatogel-51") == "vivatogel"


def test_learn_brands_prefers_confirmed_then_newest_blocked():
    brands = hunters.learn_brands(["dewapoker88.com"], ["lama-togel.com", "slot.com", "baruslot77.net"])
    assert brands == ["dewapoker88", "baruslot77", "lama-togel"]
    assert hunters.brand_stems(brands) == ["dewapoker", "baruslot", "lama-togel"]


def test_inspection_extract_keeps_head_links():
    parsed = inspection._extract_content(INJECTED, "text/html", "https://pmb.kampus.ac.id/")
    kinds = {i["text"]: i["url"] for i in parsed["link_items"]}
    assert kinds["amphtml"] == "https://amp-gacorbaru.xyz/"
    assert kinds["og:url"] == "https://gacor-utama.vip/"


def test_snowball_trusts_amphtml_without_keyword(ctx):
    conn, ws, uid = ctx
    origin = add_candidate(conn, ws, uid, "https://pmb.kampus.ac.id/stats/slot.html")
    links = [
        {"url": "https://brand-baru.top/", "text": "amphtml"},     # no keyword, trusted kind
        {"url": "https://resep-masakan.id/", "text": "Resep"},     # no signal
    ]
    added = discovery_engine.snowball_links(conn, ws, origin["id"], "pmb.kampus.ac.id", links, {"score": 40})
    assert added == 1
    hosts = {r["hostname"] for r in conn.execute("SELECT hostname FROM candidates").fetchall()}
    assert "brand-baru.top" in hosts and "resep-masakan.id" not in hosts


def test_snowball_chain_is_bounded_by_depth(ctx, monkeypatch):
    conn, ws, uid = ctx
    monkeypatch.setenv("SNOWBALL_CHAIN", "1")
    monkeypatch.setenv("SNOWBALL_DEPTH", "1")
    monkeypatch.setattr(discovery_engine, "_HOPS", {})
    inspected: list[str] = []
    monkeypatch.setattr(inspection, "inspect_candidate", lambda c, w, cid: inspected.append(cid))

    class SyncThread:
        def __init__(self, target, daemon=None):
            self.target = target

        def start(self):
            self.target()

    monkeypatch.setattr(discovery_engine.threading, "Thread", SyncThread)
    origin = add_candidate(conn, ws, uid, "https://slotutama.xyz/")
    links = [{"url": f"https://mirror{i}-gacor.top/", "text": "link alternatif"} for i in range(5)]
    discovery_engine.snowball_links(conn, ws, origin["id"], "slotutama.xyz", links, {"score": 80})
    assert len(inspected) == discovery_engine.SNOWBALL_CHAIN_PER_PAGE  # first hop: capped per page

    # A lead found one hop away does not chain again at depth 1.
    hop1 = inspected[0]
    inspected.clear()
    more = [{"url": "https://cucu-gacor.top/", "text": "link alternatif"}]
    discovery_engine.snowball_links(conn, ws, hop1, "mirror0-gacor.top", more, {"score": 80})
    assert inspected == []

    # Weak pages never chain.
    inspected.clear()
    weak = add_candidate(conn, ws, uid, "https://lemah.xyz/")
    discovery_engine.snowball_links(
        conn, ws, weak["id"], "lemah.xyz", [{"url": "https://lain-gacor.top/", "text": "slot"}], {"score": 35})
    assert inspected == []


def test_crtsh_rotation_mixes_brands_and_pool():
    words = discovery_engine.crtsh_keywords_for_run(["dewapoker", "watitoto"])
    assert len(words) == discovery_engine.CRTSH_PER_RUN
    assert {"dewapoker", "watitoto"} <= set(words)
    assert len(set(words)) == len(words)


def test_crtsh_keeps_hosts_matching_the_brand_keyword(monkeypatch):
    rows = [{"not_before": "2099-01-01T00:00:00", "name_value": "dewapoker-baru.store"}]
    monkeypatch.setattr(discovery_engine.httpx, "get",
                        lambda url, **k: httpx.Response(200, json=rows, request=httpx.Request("GET", url)))
    cfg = {"timeout": 5, "tlds": [".id"], "keywords": ["slot"], "max_items": 5, "crtsh_keywords": ["dewapoker"]}
    assert [i["url"] for i in discovery_engine.fetch_crtsh(cfg)] == ["https://dewapoker-baru.store/"]


def test_fetch_tldswap_keeps_live_unblocked_variants(monkeypatch):
    monkeypatch.setattr(trustpositif, "recent_gambling", lambda: ["dewapoker88.com"])
    monkeypatch.setattr(trustpositif, "lookup",
                        lambda host: "blocked" if host == "dewapoker88.net" else "not_listed")
    live = {"dewapoker88.net", "dewapoker88.xyz", "dewapoker88.vip"}
    monkeypatch.setattr(discovery_engine, "_resolves_public", lambda host: host in live)
    items = hunters.fetch_tldswap({"max_items": 50, "known_hosts": []})
    assert sorted(i["url"] for i in items) == ["https://dewapoker88.vip/", "https://dewapoker88.xyz/"]
    assert all(i["signal"] == "tldswap:dns" for i in items)


def test_fetch_tldswap_needs_a_base(monkeypatch):
    monkeypatch.setattr(trustpositif, "recent_gambling", lambda: [])
    with pytest.raises(RuntimeError, match="domain dasar"):
        hunters.fetch_tldswap({"max_items": 5, "known_hosts": []})


def test_fetch_archive_groups_injected_pages_per_host(monkeypatch):
    monkeypatch.setattr(hunters, "_cdx_pages", lambda client, suffix: 10)
    pages = {
        "ac.id": [
            ["https://training.kampus.ac.id/stats/slot-gacor.html", "20260101000000"],
            ["https://training.kampus.ac.id/stats/mahjong-ways.html", "20261101000000"],
            ["http://pmb.lain.ac.id/togel/", "20260601000000"],
        ],
    }
    monkeypatch.setattr(hunters, "_cdx_page", lambda client, suffix, page: pages.get(suffix, []))
    cfg = {"max_items": 10, "archive_suffixes": ["ac.id", "go.id"], "archive_pages": 1}
    items = hunters.fetch_archive(cfg)
    # One lead per host; newest injection first; newest URL kept with its path.
    assert [i["url"] for i in items] == [
        "https://training.kampus.ac.id/stats/mahjong-ways.html", "http://pmb.lain.ac.id/togel/"]
    assert "2 halaman judi" in items[0]["note"] and "2026-11-01" in items[0]["note"]
    # An age limit drops older injections client-side.
    recent = hunters.fetch_archive({**cfg, "archive_days": 30000})
    assert len(recent) == 2
    old = hunters.fetch_archive({**cfg, "archive_days": 1})
    assert old == []


def test_fetch_archive_reports_outage(monkeypatch):
    def boom(client, suffix):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(hunters, "_cdx_pages", boom)
    with pytest.raises(RuntimeError, match="Wayback"):
        hunters.fetch_archive({"max_items": 5, "archive_suffixes": ["ac.id"]})


def test_fetch_urlscan_requires_key_and_scores_titles(monkeypatch):
    with pytest.raises(RuntimeError, match="URLSCAN_API_KEY"):
        hunters.fetch_urlscan({"timeout": 5, "max_items": 5})
    body = {"results": [
        {"page": {"url": "https://gacor-hoki.site/daftar", "title": "Slot Gacor Maxwin Hari Ini"}},
        {"page": {"url": "https://sim.desa-x.desa.id/slot/", "title": "Slot Gacor Maxwin link alternatif"}},
        {"page": {"url": "https://tokoroti.com/", "title": "Roti enak"}},
    ]}
    seen = {}

    def fake_get(url, params=None, headers=None, timeout=None):
        seen.update(headers or {})
        return httpx.Response(200, json=body, request=httpx.Request("GET", url))

    monkeypatch.setattr(hunters.httpx, "get", fake_get)
    items = hunters.fetch_urlscan({"timeout": 5, "max_items": 5, "urlscan_api_key": "k"})
    assert [i["url"] for i in items] == ["https://gacor-hoki.site/", "https://sim.desa-x.desa.id/slot/"]
    assert seen["API-Key"] == "k"


def test_collect_runs_adapters_in_parallel_and_isolates_errors(monkeypatch):
    import threading

    barrier = threading.Barrier(2, timeout=5)

    def a(cfg):
        barrier.wait()  # deadlocks unless both adapters run at the same time
        return [{"url": "https://a-gacor.xyz/"}]

    def b(cfg):
        barrier.wait()
        raise RuntimeError("rusak")

    monkeypatch.setattr(discovery_engine, "_FETCHER_NAMES", {"a": "fa", "b": "fb"})
    monkeypatch.setitem(discovery_engine.__dict__, "fa", a)
    monkeypatch.setitem(discovery_engine.__dict__, "fb", b)
    items, stats = discovery_engine._collect({}, ["a", "b", "zz"])
    assert items == [{"url": "https://a-gacor.xyz/"}]
    assert stats["a"]["found"] == 1 and stats["b"]["error"] == "rusak"
    assert stats["zz"]["error"] == "adapter tidak dikenal"


def test_new_adapters_resolve():
    for key in ("tldswap", "archive", "urlscan", "mirrors", "crtsh"):
        assert callable(discovery_engine._fetcher(key))


def test_mirror_hunter_follows_amphtml(monkeypatch):
    from app.security.safe_fetch import FetchResult

    html = b'<html><head><link rel="amphtml" href="https://amp-brand.top/"></head><body></body></html>'
    monkeypatch.setattr(discovery_engine, "safe_get", lambda url, **k: FetchResult(
        url=url, final_url="https://lama-togel.com/", status=200, content_type="text/html", content=html))
    monkeypatch.setattr(trustpositif, "recent_gambling", lambda: ["lama-togel.com"])
    cfg = {"keywords": ["togel"], "max_items": 20, "mirror_sample": 4, "tlds": []}
    assert [i["url"] for i in discovery_engine.fetch_mirrors(cfg)] == ["https://amp-brand.top/"]


def test_crawler_results_feed_the_snowball():
    data = {"final_url": "https://slot-x.xyz/home", "links": ["/daftar", "https://mirror-gacor.top/login", "mailto:x"]}
    assert inspection._crawler_link_items(data) == [
        {"url": "https://slot-x.xyz/daftar", "text": ""},
        {"url": "https://mirror-gacor.top/login", "text": ""},
    ]
    richer = {"link_items": [{"url": "https://amp.top/", "text": "amphtml"}], "links": ["/x"]}
    assert inspection._crawler_link_items(richer) == [{"url": "https://amp.top/", "text": "amphtml"}]


def test_saved_adapter_lists_gain_new_hunters(ctx):
    from app.services.discovery_settings import get_discovery_settings

    conn, ws, _ = ctx
    conn.execute(
        "INSERT INTO workspace_discovery_settings (workspace_id, adapters, updated_at) VALUES (?,?,?)",
        (ws, json.dumps(["mirrors"]), "2026-12-04T00:00:00+00:00"),
    )
    conn.commit()
    adapters = get_discovery_settings(conn, ws)["adapters"]
    assert {"tldswap", "archive", "urlscan"} <= set(adapters)
    assert "crtsh" not in adapters  # saved after crt.sh existed: the analyst's choice stands
