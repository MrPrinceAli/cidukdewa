"""Handbook item codes and points (TECHNICAL HACKATHON 303 handbook v1.0, Appendix A).

Every point this module can award comes from a PUBLIC page or public records:
screenshot, keywords, trackers, payment details printed on the page, ad network
IDs, APK listings, declared mirrors, and the cluster signals in clusters.py.

The DEEP_* family (reading .env/.git, phpMyAdmin, databases, proving write
access) is deliberately NOT here: it is unauthorized access, which CidukDewa
never performs. The organizer deck itself says "tanpa uji celah atau akses".

ACT_* (takedown proof: tickets, Komdigi reports, confirmed blocks) are also not
auto-scored here: they need a real ticket/aduan number, and the tool never
fabricates one. A human adds an ACT_* item only when a genuine reference exists.

Everything here is an ESTIMATE for the operator; only the jury assigns final
points. The per-cluster cap is 20 (handbook scoring rules).
"""
from __future__ import annotations

CLUSTER_CAP = 20

# code -> (points, short Indonesian label). Public-evidence items only.
ITEM_POINTS: dict[str, tuple[int, str]] = {
    # EVID — bukti dasar per domain
    "EVID_BASIC": (1, "Domain aktif + screenshot ber-timestamp"),
    "EVID_ACTIVE": (1, "Bukti aktif: header HTTP, IP, ASN"),
    "EVID_FINGERPRINT": (1, "Fingerprint: server, generator, CDN"),
    "EVID_KEYWORD": (1, "Elemen judol terverifikasi (slot/gacor/rtp/wd)"),
    # LINK — halaman link alternatif
    "LINK_ALT": (2, "Halaman link alternatif dengan >=2 mirror"),
    # KLASTER — jaringan operator
    "KLASTER_SIG1": (1, "Satu sinyal klaster"),
    "KLASTER_SIG2": (2, ">=2 sinyal dari >=2 kelas independen"),
    "KLASTER_3": (3, ">=3 domain terverifikasi di klaster"),
    "KLASTER_10": (3, ">=10 domain terverifikasi di klaster"),
    # PAY — instrumen pembayaran yang terpampang di halaman
    "PAY_BANK": (4, "Rekening bank deposit terpampang"),
    "PAY_EWALLET": (4, "E-wallet deposit terpampang"),
    "PAY_QRIS": (4, "QRIS merchant / NMID terpampang"),
    "PAY_VA": (4, "Prefix VA payment gateway"),
    # ADS — jejak iklan / distribusi
    "ADS_NETWORK": (3, "Ad network / AdSense teridentifikasi"),
    "ADS_AUDIT": (3, "Audit pelacak lengkap (GA/GTM/pixel)"),
    "ADS_STORE": (3, "APK atau Play Store listing"),
    "ADS_REDIRECT": (3, "Rantai redirect iklan ke mirror"),
    # LEGAL — klaim legal yang tercantum di halaman (publik)
    "LEGAL_CLAIM": (2, "Klaim lisensi/ToS/badge 18+/kontak resmi terdokumentasi"),
}

VERIFIED = {"VALID", "BLOCKED_ID"}


def _nonempty(facts: dict, key: str) -> bool:
    v = facts.get(key)
    return bool(v)


def domain_items(facts: dict, validity: str | None) -> list[dict]:
    """Public-evidence item codes a single domain supports, from its stored facts."""
    items: list[dict] = []

    def add(code: str, note: str | None = None) -> None:
        pts, label = ITEM_POINTS[code]
        items.append({"code": code, "points": pts, "note": note or label})

    active = validity in VERIFIED
    if active:
        add("EVID_BASIC")
        add("EVID_KEYWORD")
    server = facts.get("server") or {}
    if server.get("ips"):
        add("EVID_ACTIVE")
    if server.get("server") or server.get("generator") or server.get("cdn"):
        add("EVID_FINGERPRINT")

    if len(facts.get("mirrors") or []) >= 2:
        add("LINK_ALT", f"{len(facts['mirrors'])} mirror di halaman")

    pay = facts.get("payments") or {}
    if pay.get("accounts"):
        add("PAY_BANK", f"{len(pay['accounts'])} rekening terpampang")
    if pay.get("ewallets") or pay.get("ewallets_listed"):
        add("PAY_EWALLET")
    if pay.get("qris"):
        add("PAY_QRIS")
    if pay.get("va"):
        add("PAY_VA")

    if facts.get("ad_networks"):
        add("ADS_NETWORK")
    trackers = facts.get("trackers") or []
    if any(t.get("kind") in {"ga4", "gtm", "meta_pixel", "tiktok_pixel"} for t in trackers):
        add("ADS_AUDIT")
    if facts.get("apks"):
        add("ADS_STORE")
    if facts.get("declared_links"):
        add("ADS_REDIRECT")

    if facts.get("legal_claims"):
        add("LEGAL_CLAIM", f"{len(facts['legal_claims'])} klaim legal terdokumentasi")
    return items


def cluster_scoring(cluster: dict, facts_by_domain: dict[str, dict]) -> dict:
    """Estimate items and points for a cluster, capped at CLUSTER_CAP.

    Cluster-level KLASTER_* items (from clusters.cluster_items) plus the union of
    public-evidence items across members. The same item code is counted once per
    cluster (the strongest proof), so two domains both showing a bank account do
    not double-count. Points are capped at CLUSTER_CAP.
    """
    from .clusters import cluster_items as klaster_codes

    per_domain: dict[str, list[dict]] = {}
    best: dict[str, dict] = {}

    for code in klaster_codes(cluster):
        pts, label = ITEM_POINTS[code]
        best[code] = {"code": code, "points": pts, "note": label, "scope": "cluster"}

    for member in cluster.get("domains", []):
        domain = member.get("domain")
        facts = facts_by_domain.get(domain) or {}
        found = domain_items(facts, member.get("validity"))
        per_domain[domain] = found
        for it in found:
            prev = best.get(it["code"])
            if prev is None or it["points"] > prev["points"]:
                best[it["code"]] = {**it, "scope": "domain", "domain": domain}

    items = sorted(best.values(), key=lambda i: (-i["points"], i["code"]))
    raw = sum(i["points"] for i in items)
    return {
        "items": items,
        "points_raw": raw,
        "points": min(raw, CLUSTER_CAP),
        "capped": raw > CLUSTER_CAP,
        "per_domain": per_domain,
    }
