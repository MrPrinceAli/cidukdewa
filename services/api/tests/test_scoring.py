from app.services import scoring

def test_no_deep_items():
    assert not any(k.startswith("DEEP") for k in scoring.ITEM_POINTS)

def test_domain_items_public_evidence():
    facts = {
        "server": {"ips": ["1.2.3.4"], "server": "nginx"},
        "mirrors": [{"domain": "a.com"}, {"domain": "b.com"}],
        "payments": {"accounts": [{"bank": "BCA"}], "qris": [{"nmid": "ID1"}]},
        "ad_networks": [{"id": "ca-pub-1"}],
        "apks": [{"value": "x.apk"}],
    }
    codes = {i["code"] for i in scoring.domain_items(facts, "VALID")}
    assert {"EVID_BASIC","EVID_KEYWORD","EVID_ACTIVE","EVID_FINGERPRINT","LINK_ALT","PAY_BANK","PAY_QRIS","ADS_NETWORK","ADS_STORE"} <= codes

def test_legal_claim_scored_from_public_facts():
    facts = {"legal_claims": [{"claim": "Berlisensi PAGCOR"}, {"claim": "18+"}]}
    items = {i["code"]: i for i in scoring.domain_items(facts, "VALID")}
    assert "LEGAL_CLAIM" in items and items["LEGAL_CLAIM"]["points"] == 2

def test_cluster_cap_20():
    cluster = {"independent_classes": 2, "verified": ["a.com","b.com","c.com"],
               "domains": [{"domain":"a.com","validity":"VALID"},{"domain":"b.com","validity":"VALID"}]}
    facts = {"server":{"ips":["1.1.1.1"],"server":"nginx"},"mirrors":[{"d":1},{"d":2}],
             "payments":{"accounts":[1],"qris":[1],"va":[1],"ewallets":["DANA"]},
             "ad_networks":[1],"apks":[1],"declared_links":[1],"trackers":[{"kind":"ga4"}]}
    res = scoring.cluster_scoring(cluster, {"a.com": facts, "b.com": facts})
    assert res["points"] == 20
    assert res["capped"] is True
    assert res["points_raw"] >= 20
