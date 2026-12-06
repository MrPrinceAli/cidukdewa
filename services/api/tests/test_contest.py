"""Tests for operator fingerprints, validity gate, clustering, and the Siap Submit flow."""
import base64
import json

import pytest
from fastapi.testclient import TestClient

from app.db import connect, get_default_user, get_default_workspace
from app.security import safe_fetch
from app.services import clusters, fingerprints, hunters, inspection, ready, validity
from app.services.candidates import add_candidate, get_candidate
from app.services.domains import registrable, seed_domain
from app.services.redact import redact


@pytest.fixture()
def ctx():
    conn = connect()
    ws = get_default_workspace(conn)
    user = get_default_user(conn)
    yield conn, ws["id"], user["id"]
    conn.close()


def page(brand: str, *, ga="G-ABC1234XYZ", extra="") -> bytes:
    return f"""<html><head><title>{brand.upper()} Situs Slot Gacor Maxwin Resmi</title>
    <link rel="icon" href="/fav.png">
    <script async src="https://www.googletagmanager.com/gtag/js?id={ga}"></script>
    <script>gtag('config', '{ga}'); window.__lc = {{}}; __lc.license = 15012345;</script>
    <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-1234567890123456"></script>
    </head><body>
    <h1>{brand} slot gacor hari ini, RTP live, bonus new member 100%, deposit pulsa dan QRIS</h1>
    <p>Licensed by PAGCOR. 18+ bermain secara bertanggung jawab.</p>
    <p>Deposit via Bank BCA no rek 1234567890 a/n Budi Santoso. Minimal depo 10.000. DANA 081234567890 a/n Rina</p>
    <a href="https://{brand}-alt1.xyz/">Link Alternatif 1</a>
    <a href="https://{brand}-alt2.top/login">Link Alternatif 2</a>
    <a href="https://t.me/{brand}official">Telegram</a>
    <a href="https://play.google.com/store/apps/details?id=com.{brand}.app">Download APK</a>
    {extra}
    </body></html>""".encode()


def inspect_fake(monkeypatch, conn, ws, cand_id, html: bytes, *, final_url=None, status=200, headers=None):
    def fake_safe_get(url, **kwargs):
        host = url.split("/")[2]
        if kwargs.get("dns_summary") is not None:
            kwargs["dns_summary"][host] = ["203.0.113.7"]
        return safe_fetch.FetchResult(
            url=url, final_url=final_url or url, status=status, content_type="text/html", content=html,
            headers=headers or {"server": "nginx", "x-powered-by": "PHP/8.1"},
        )

    monkeypatch.setattr(inspection, "safe_get", fake_safe_get)
    return inspection.inspect_candidate(conn, ws, cand_id)


# --- pure extractors --------------------------------------------------------------


def test_domains_and_seed_format():
    assert registrable("www.slot88.co.id") == "slot88.co.id"
    assert registrable("a.b.pages.dev") == "b.pages.dev"  # platform subdomains are separate owners
    assert seed_domain("WWW.Gacor.xyz") == "gacor.xyz"


def test_favicon_hash_matches_mmh3():
    assert fingerprints._murmur3_32(b"foo") == -156908512
    assert isinstance(fingerprints.favicon_hash(b"\x00" * 300), int)


def test_analyze_page_extracts_fingerprints_and_facts():
    result = fingerprints.analyze_page(page("jagotogel"), "https://jagotogel.vip/", {"server": "nginx"},
                                       {"jagotogel.vip": ["203.0.113.7"]})
    kinds = {(f["kind"], f["value"]) for f in result["fingerprints"]}
    assert ("ga4", "G-ABC1234XYZ") in kinds and ("livechat", "15012345") in kinds
    assert ("adsense", "ca-pub-1234567890123456") in kinds
    assert ("playstore", "com.jagotogel.app") in kinds and ("telegram", "jagotogelofficial") in kinds
    assert ("name_stem", "jagotogel") in kinds and ("ip", "203.0.113.7") in kinds
    facts = result["facts"]
    assert facts["parked"] is None and "Google AdSense" in facts["ad_networks"]
    assert {m["domain"] for m in facts["mirrors"]} == {"jagotogel-alt1.xyz", "jagotogel-alt2.top"}
    assert "PAGCOR" in {c["claim"] for c in facts["legal_claims"]}
    pay = facts["payments"]
    assert pay["accounts"] == [{"bank": "BCA", "number": "1234567890", "holder": "Budi Santoso",
                                "quote": pay["accounts"][0]["quote"]}]
    assert pay["ewallets"][0]["wallet"] == "DANA" and pay["ewallets"][0]["number"] == "081234567890"
    assert pay["ewallets"][0]["holder"] == "Rina"  # stops before the next link's text


def test_ip_is_not_recorded_behind_a_cdn():
    result = fingerprints.analyze_page(page("x"), "https://xslot.vip/", {"cf-ray": "abc", "server": "cloudflare"},
                                       {"xslot.vip": ["104.16.0.1"]})
    assert not any(f["kind"] == "ip" for f in result["fingerprints"])
    assert result["facts"]["server"]["cdn"] == "Cloudflare"


def test_amounts_and_phones_are_not_bank_accounts():
    pay = fingerprints.extract_payments("Min depo BCA 50.000.000 hubungi BRI 081234567890")
    assert pay["accounts"] == [] and pay["banks_listed"] == ["BCA", "BRI"]


def test_parked_pages_are_detected():
    assert fingerprints.parked_reason("slot88.com is for sale", "Buy this domain today", "https://slot88.com/")
    assert fingerprints.parked_reason(None, "", "https://sedo.com/search?d=x")
    assert fingerprints.parked_reason("Slot", "slot gacor", "https://a.com/") is None


def test_redaction_keeps_payment_numbers_only():
    text = "Hubungi admin 081298765432 atau x@y.com. NIK 3201234567890123. DANA 081234567890. password: rahasia"
    out = redact(text, keep={"081234567890"})
    assert "081234567890" in out and "081298765432" not in out
    assert "[email diredaksi]" in out and "[NIK diredaksi]" in out and "rahasia" not in out


# --- validity gate ------------------------------------------------------------------


def _cand(**kw):
    base = {"signal_score": 60, "signal_category": "ONLINE_GAMBLING", "signal_hits": '["slot gacor","maxwin"]',
            "trustpositif_status": "not_listed", "lifecycle_status": "INSPECTED", "id_probe_status": None}
    return {**base, **kw}


def test_validity_verdicts():
    ok = {"inspection_status": "OK", "http_status": 200}
    facts = {"text_length": 500, "parked": None}
    assert validity.judge(_cand(), ok, facts)[0] == "VALID"
    assert validity.judge(_cand(), None, facts)[0] == "UNKNOWN"
    assert validity.judge(_cand(), {"inspection_status": "UNREACHABLE"}, facts)[0] == "DEAD"
    assert validity.judge(_cand(), {**ok, "http_status": 404}, facts)[0] == "DEAD"
    assert validity.judge(_cand(), ok, {**facts, "parked": "for sale"})[0] == "PARKED"
    assert validity.judge(_cand(signal_score=10), ok, facts)[0] == "NOT_JUDOL"
    assert validity.judge(_cand(), ok, facts, ai_label="LIKELY_BENIGN")[0] == "NOT_JUDOL"
    assert validity.judge(_cand(trustpositif_status="blocked"), ok, facts)[0] == "BLOCKED_ID"
    assert validity.judge(_cand(id_probe_status="unreachable"), ok, facts)[0] == "DEAD"


def test_link_hubs_are_never_seeds_or_cluster_members(ctx):
    conn, ws, uid = ctx
    ok = {"inspection_status": "OK", "http_status": 200}
    assert validity.judge(_cand(hostname="heylink.me"), ok, {"text_length": 500})[0] == "HUB"
    hub = _domain(conn, ws, uid, "heylink.me/brandslot")
    a = _domain(conn, ws, uid, "brand-a.xyz")
    b = _domain(conn, ws, uid, "other-op.top")
    _fp(conn, ws, hub["id"], "heylink.me", [("ga4", "G-PLATFORM", "tracker")])
    _fp(conn, ws, a["id"], "brand-a.xyz", [("ga4", "G-PLATFORM", "tracker"), ("declares", "heylink.me", "redirect")])
    _fp(conn, ws, b["id"], "other-op.top", [("declares", "heylink.me", "redirect")])
    built = clusters.build(conn, ws)
    assert all(m["domain"] != "heylink.me" for cl in built for m in cl["domains"])
    assert all(cl["size"] == 1 for cl in built)  # no merge through the shared platform


def test_inspection_stores_fingerprints_and_marks_valid(ctx, monkeypatch):
    conn, ws, uid = ctx
    cand = add_candidate(conn, ws, uid, "https://jagotogel.vip/")
    assert inspect_fake(monkeypatch, conn, ws, cand["id"], page("jagotogel"))["status"] == "ok"
    after = get_candidate(conn, ws, cand["id"])
    assert after["validity"] == "VALID", after["validity_reason"]
    kinds = {r["kind"] for r in conn.execute("SELECT kind FROM fingerprints WHERE candidate_id = ?", (cand["id"],))}
    assert {"ga4", "livechat", "adsense", "playstore", "telegram", "name_stem"} <= kinds
    # Mirrors on the page were queued as new candidates.
    hosts = {r["hostname"] for r in conn.execute("SELECT hostname FROM candidates")}
    assert {"jagotogel-alt1.xyz", "jagotogel-alt2.top"} <= hosts


def test_parked_inspection_is_not_valid(ctx, monkeypatch):
    conn, ws, uid = ctx
    cand = add_candidate(conn, ws, uid, "https://slotgacor99.top/")
    inspect_fake(monkeypatch, conn, ws, cand["id"],
                 b"<title>slotgacor99.top - This domain may be for sale</title><p>Buy this domain</p>")
    assert get_candidate(conn, ws, cand["id"])["validity"] == "PARKED"


# --- clustering ------------------------------------------------------------------------


def _fp(conn, ws, cid, domain, rows):
    fingerprints.store(conn, ws, cid, domain, [
        {"kind": k, "value": v, "signal_class": c, "weak": c == "infra"} for k, v, c in rows
    ], {})
    conn.commit()


def _domain(conn, ws, uid, host, verdict="VALID"):
    c = add_candidate(conn, ws, uid, f"https://{host}/")
    conn.execute("UPDATE candidates SET validity = ? WHERE id = ?", (verdict, c["id"]))
    conn.commit()
    return c


def test_cluster_linking_rules(ctx):
    conn, ws, uid = ctx
    a, b, c, d, e = (_domain(conn, ws, uid, h) for h in ("alpha.xyz", "beta.top", "gamma.vip", "delta.site", "eps.fun"))
    _fp(conn, ws, a["id"], "alpha.xyz", [("ga4", "G-SAME", "tracker"), ("favicon_mmh3", "123", "favicon")])
    _fp(conn, ws, b["id"], "beta.top", [("ga4", "G-SAME", "tracker"), ("favicon_mmh3", "123", "favicon")])
    _fp(conn, ws, c["id"], "gamma.vip", [("favicon_mmh3", "123", "favicon"), ("ip", "1.2.3.4", "infra")])
    _fp(conn, ws, d["id"], "delta.site", [("ip", "1.2.3.4", "infra")])  # IP alone: never links
    _fp(conn, ws, e["id"], "eps.fun", [("favicon_mmh3", "999", "favicon")])
    built = {frozenset(m["domain"] for m in cl["domains"]): cl for cl in clusters.build(conn, ws)}
    # alpha-beta share a tracker; gamma shares favicon with them but only one class -> not linked.
    assert frozenset({"alpha.xyz", "beta.top"}) in built
    assert frozenset({"gamma.vip"}) in built and frozenset({"delta.site"}) in built
    big = built[frozenset({"alpha.xyz", "beta.top"})]
    assert big["handbook_classes"] == ["favicon", "tracker"] and big["independent_classes"] == 2
    assert clusters.cluster_items(big) == ["KLASTER_SIG1", "KLASTER_SIG2"]


def test_two_weak_ish_classes_link(ctx):
    conn, ws, uid = ctx
    a, b = _domain(conn, ws, uid, "slotkilat.xyz"), _domain(conn, ws, uid, "slotkilat.top")
    for cand, dom in ((a, "slotkilat.xyz"), (b, "slotkilat.top")):
        _fp(conn, ws, cand["id"], dom, [("favicon_mmh3", "55", "favicon"), ("name_stem", "slotkilat", "pattern")])
    sizes = sorted(cl["size"] for cl in clusters.build(conn, ws))
    assert sizes == [2]


def test_klaster_3_needs_three_verified(ctx):
    conn, ws, uid = ctx
    hosts = ["one-a.xyz", "one-b.xyz", "one-c.xyz"]
    for i, h in enumerate(hosts):
        cand = _domain(conn, ws, uid, h, "VALID" if i < 2 else "PARKED")
        _fp(conn, ws, cand["id"], h, [("gtm", "GTM-XX11", "tracker"), ("favicon_mmh3", "7", "favicon")])
    cl = clusters.build(conn, ws)[0]
    assert "KLASTER_3" not in clusters.cluster_items(cl)
    conn.execute("UPDATE candidates SET validity = 'BLOCKED_ID' WHERE hostname = 'one-c.xyz'")
    conn.commit()
    assert "KLASTER_3" in clusters.cluster_items(clusters.build(conn, ws)[0])


# --- Siap Submit ---------------------------------------------------------------


# An 8x8 red JPEG, inlined so the tests need no imaging library.
_TINY_JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDABALDA4MChAODQ4SERATGCgaGBYWGDEjJR0oOjM9PDkzODdASFxOQERXRTc4UG1RV19iZ2hnPk1xeXBkeFxlZ2P/2wBDARESEhgVGC8aGi9jQjhCY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2P/wAARCAAIAAgDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwDHooorhPqD/9k="
)


def _tiny_jpeg() -> bytes:
    return _TINY_JPEG


def _valid_cluster(conn, ws, uid, monkeypatch):
    from app.services.evidence import store_bytes

    ids = []
    for brand in ("jagotogel.vip", "jagotogel-alt1.xyz", "jagotogel-alt2.top"):
        cand = add_candidate(conn, ws, uid, f"https://{brand}/")
        inspect_fake(monkeypatch, conn, ws, cand["id"], page("jagotogel"))
        store_bytes(conn, cand["id"], "screenshot", _tiny_jpeg(), "image/jpeg", suffix=".jpg")
        conn.commit()
        ids.append(cand["id"])
    return ids


def test_submit_url_rules():
    gamble = {"original_url": "https://www.Jago88.vip/daftar?ref=x", "hostname": "www.jago88.vip",
              "signal_category": "ONLINE_GAMBLING"}
    assert ready.submit_url(gamble) == "https://www.jago88.vip/" and ready.submit_key(gamble) == "jago88.vip"
    hacked = {"original_url": "https://lppm.univ.ac.id/slot-gacor/?p=1", "hostname": "lppm.univ.ac.id",
              "signal_category": "ONLINE_GAMBLING"}
    assert ready.submit_key(hacked) == "lppm.univ.ac.id/slot-gacor"
    phish = {"original_url": "https://x.pages.dev/BCA/login", "hostname": "x.pages.dev", "signal_category": "PHISHING"}
    assert ready.submit_key(phish) == "x.pages.dev/BCA/login"


def test_ready_flow_needs_approval_and_batches(ctx, monkeypatch):
    conn, ws, uid = ctx
    ids = _valid_cluster(conn, ws, uid, monkeypatch)
    dup = add_candidate(conn, ws, uid, "https://jagotogel.vip/login")  # same link as ids[0] once normalized
    inspect_fake(monkeypatch, conn, ws, dup["id"], page("jagotogel"))
    data = ready.overview(conn, ws)
    assert data["counts"]["review"] == 3 and data["counts"]["queued"] == 0 and not data["batches"]
    assert {i["key"] for i in data["review"]} == {"jagotogel.vip", "jagotogel-alt1.xyz", "jagotogel-alt2.top"}

    with pytest.raises(ready.ReadyError):
        ready.approve(conn, ws, uid, ids, "")
    out = ready.approve(conn, ws, uid, ids + [dup["id"]], "dicek manual: aktif, judol")
    assert out["queued"] == 3 and len(out["skipped"]) == 1  # the duplicate is refused
    data = ready.overview(conn, ws)
    assert data["counts"]["queued"] == 3 and len(data["batches"]) == 1
    assert data["batches"][0]["text"].splitlines()[0].startswith("https://")

    ready.mark_sent(conn, ws, uid, data["batches"][0]["submission_ids"])
    data = ready.overview(conn, ws)
    assert data["counts"]["sent"] == 3 and data["counts"]["queued"] == 0
    assert data["counts"]["by_status"] == {"PENDING": 3}


def test_dead_link_leaves_the_queue(ctx, monkeypatch):
    conn, ws, uid = ctx
    ids = _valid_cluster(conn, ws, uid, monkeypatch)
    ready.approve(conn, ws, uid, ids, "aktif")
    inspect_fake(monkeypatch, conn, ws, ids[0], b"", status=404)
    assert ready.overview(conn, ws)["counts"]["queued"] == 2


def test_blocked_sites_are_optional(ctx, monkeypatch):
    conn, ws, uid = ctx
    ids = _valid_cluster(conn, ws, uid, monkeypatch)
    conn.execute("UPDATE candidates SET validity = 'BLOCKED_ID' WHERE id = ?", (ids[0],))
    conn.commit()
    assert ready.overview(conn, ws)["counts"]["review"] == 2
    assert ready.overview(conn, ws, include_blocked=True)["counts"]["review"] == 3


def test_ready_api_roundtrip(ctx, monkeypatch):
    from app.main import app

    conn, ws, uid = ctx
    ids = _valid_cluster(conn, ws, uid, monkeypatch)
    client = TestClient(app)
    client.post("/api/v1/auth/login", json={"email": "analyst@cidukdewa.local", "password": "cidukdewa"})
    assert client.get("/api/v1/hunt/ready").json()["counts"]["review"] == 3
    assert client.post("/api/v1/hunt/approve", json={"candidate_ids": ids, "reason": "x"}).status_code == 422
    assert client.post("/api/v1/hunt/approve", json={"candidate_ids": ids, "reason": "cek manual"}).json()["queued"] == 3
    batch = client.get("/api/v1/hunt/ready").json()["batches"][0]
    assert client.post("/api/v1/hunt/mark-sent", json={"submission_ids": batch["submission_ids"]}).json()["marked"] == 3
    cluster0 = client.get("/api/v1/hunt/clusters").json()["clusters"][0]
    assert cluster0["size"] == 3
    # scoring is attached, public-evidence only, capped at 20, never DEEP_*
    sc = cluster0["scoring"]
    assert 0 < sc["points"] <= 20
    assert sc["items"], "cluster should carry estimated evidence items"
    assert not any(it["code"].startswith("DEEP") for it in sc["items"])


def test_ai_usage_is_reported(ctx):
    from app.services import ai

    conn, ws, _ = ctx

    class P:
        provider_name, model_name, base_url = "openai-compatible", "deepseek/deepseek-v4.1-flash:uncensored", \
            "https://api.netra.sh/v1"

    ai.log_usage(conn, ws, P(), "klasifikasi halaman", ok=True)
    conn.commit()
    assert ready.ai_used(conn, ws) == ["deepseek/deepseek-v4.1-flash:uncensored via api.netra.sh"]


def test_telegram_channel_preview_yields_gambling_links(monkeypatch):
    html = b"""<div class="tgme_widget_message_text">Link alternatif terbaru slot gacor maxwin:
      <a href="https://gacorbaru88.xyz/">gacorbaru88.xyz</a> https://cadangan-toto.top/daftar</div>
      <div class="tgme_widget_message_text">Resep kue <a href="https://resep.id/">resep</a></div>"""
    monkeypatch.setattr("app.security.safe_fetch.safe_get", lambda url, **k: safe_fetch.FetchResult(
        url=url, final_url=url, status=200, content_type="text/html", content=html))
    items = hunters.fetch_telegram({"telegram_channels": ["promoslot"], "keywords": ["gacor"], "max_items": 10})
    assert sorted(i["url"] for i in items) == ["https://cadangan-toto.top/", "https://gacorbaru88.xyz/"]
    with pytest.raises(RuntimeError, match="Telegram"):
        hunters.fetch_telegram({"telegram_channels": [], "keywords": [], "max_items": 5})


def test_stale_valid_finds_old_inspections(ctx, monkeypatch):
    conn, ws, uid = ctx
    seed_id, *_ = _valid_cluster(conn, ws, uid, monkeypatch)
    assert ready.stale_valid(conn, ws) == []
    conn.execute("UPDATE observations SET observed_at = '2026-01-01T00:00:00+00:00'")
    conn.commit()
    assert len(ready.stale_valid(conn, ws, limit=10)) == 3
    assert all(i["needs_recheck"] for i in ready.overview(conn, ws)["review"])


def test_dossier_submission_public_evidence(ctx, monkeypatch):
    from app.services import dossier

    conn, ws, uid = ctx
    ids = _valid_cluster(conn, ws, uid, monkeypatch)

    pk = dossier.packages(conn, ws)
    assert pk["packages"], "a verified cluster should yield a submission package"
    top = pk["packages"][0]
    assert top["seed_candidate_id"] in ids
    assert "." in top["seed_domain"] and top["seed_domain"] == top["seed_domain"].lower()
    assert 0 < top["estimate"] <= 20

    pdf, doc = dossier.build_submission(conn, ws, top["seed_candidate_id"], team="Tim Uji", contact="a@b.id")
    assert pdf[:5] == b"%PDF-" and len(pdf) > 1000
    assert doc["category_claim"] == "judol"
    assert doc["claims"] and all(c["evidence_page"] >= 1 for c in doc["claims"])
    # public-evidence only: never a DEEP_* item, and the seed is not in its own cluster_claim
    assert not any(c["item_code"].startswith("DEEP") for c in doc["claims"])
    assert doc["seed_domain"] not in doc["cluster_claim"]


def test_dossier_missing_seed_raises(ctx):
    from app.services import dossier

    conn, ws, _ = ctx
    with pytest.raises(ValueError):
        dossier.build_submission(conn, ws, "does-not-exist", team="x", contact="y")
