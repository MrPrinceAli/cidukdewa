"""Keyword signal scoring for triage ordering.

A cheap, deterministic score (0-100) computed from the URL, discovery note, and
(after inspection) the page title, description, and visible text. It only orders
the verification queue; it is never a verdict. The analyst decides.
"""
from __future__ import annotations

import re

# (pattern, weight). Patterns are matched case-insensitively on word-ish boundaries.
_CATEGORIES: dict[str, list[tuple[str, int]]] = {
    "ONLINE_GAMBLING": [
        (r"slot\s*gacor", 18), (r"gacor", 10), (r"maxwin", 14), (r"togel", 16), (r"toto(?:\s*macau)?", 8),
        (r"judi", 10), (r"casino|kasino", 10), (r"poker", 6), (r"sbobet", 14), (r"taruhan", 8),
        (r"bandar", 6), (r"\brtp\b", 10), (r"scatter", 10), (r"jackpot", 6), (r"pragmatic\s*play", 12),
        (r"pg\s*soft", 12), (r"mahjong\s*ways", 14), (r"gates\s*of\s*olympus|olympus\s*1000", 12),
        (r"starlight\s*princess", 12), (r"link\s*alternatif", 12), (r"bonus\s*new\s*member", 14),
        (r"deposit\s*(?:pulsa|dana|qris)", 12), (r"min(?:imal)?\s*depo", 10), (r"parlay", 10),
        (r"sabung\s*ayam", 12), (r"live\s*casino", 10), (r"slot88|slot777|slot\s*online", 14),
        (r"\bslot\b", 6), (r"situs\s*resmi", 4), (r"daftar\s*sekarang", 4), (r"anti\s*rungkad", 14),
        (r"zeus", 4), (r"\bwd\b|withdraw", 4),
    ],
    "ILLEGAL_FINANCIAL_SERVICE_SUSPECTED": [
        (r"pinjol", 12), (r"pinjaman\s*online", 10), (r"cair\s*(?:cepat|dalam)", 10),
        (r"tanpa\s*(?:bi\s*checking|jaminan|survei)", 12), (r"modal\s*ktp", 12),
        (r"bunga\s*rendah", 4), (r"limit\s*(?:pinjaman|hingga)", 6),
    ],
    "PHISHING": [
        (r"verifikasi\s*akun", 10), (r"masukkan\s*(?:pin|otp|kode)", 14), (r"kode\s*otp", 10),
        (r"klaim\s*(?:hadiah|bonus|saldo)", 10), (r"akun\s*anda\s*(?:diblokir|ditangguhkan)", 14),
        (r"update\s*data", 6), (r"(?:bca|bri|bni|mandiri|dana|ovo|gopay)\s*(?:login|verifikasi)", 12),
    ],
    "DIGITAL_SCAM": [
        (r"arisan\s*online", 8), (r"giveaway", 4), (r"hadiah\s*langsung", 6), (r"undian\s*berhadiah", 8),
        (r"transfer\s*(?:biaya|ongkir)\s*(?:dulu|terlebih)", 10),
    ],
    # Illegal investment: unlicensed robot trading / forex / crypto, Ponzi schemes (OJK, Satgas PASTI, Bappebti).
    "ILLEGAL_INVESTMENT": [
        (r"profit\s*(?:harian|per\s*hari|tetap)", 12), (r"robot\s*trading", 12), (r"investasi\s*(?:aman|pasti|tanpa\s*risiko)", 10),
        (r"double\s*dana", 14), (r"passive\s*income", 6), (r"return\s*\d+\s*%", 10), (r"jaminan\s*profit", 12),
        (r"bonus\s*(?:referral|sponsor)", 8), (r"paket\s*investasi", 8), (r"binary\s*option", 12),
        (r"(?:cloud\s*)?mining\s*(?:profit|harian)", 10), (r"profit\s*\d+\s*%", 10), (r"withdraw\s*(?:harian|setiap\s*hari)", 8),
    ],
    # Fake jobs and "task" scams: paid likes/reviews that end in a deposit.
    "JOB_SCAM": [
        (r"kerja\s*(?:online|dari\s*rumah)\s*(?:dibayar|gaji)", 12), (r"dibayar\s*per\s*(?:tugas|like|video|klik)", 14),
        (r"komisi\s*per\s*(?:tugas|order)", 12), (r"like\s*(?:dan|&)\s*(?:subscribe|follow)\s*dibayar", 14),
        (r"(?:like|tonton)\s*video\s*dibayar", 14), (r"tugas\s*(?:harian|online)\s*(?:dibayar|komisi)", 12),
        (r"(?:deposit|top\s*up)\s*(?:untuk\s*)?(?:aktivasi|membuka)\s*(?:tugas|akun\s*kerja)", 14),
        (r"gaji\s*(?:harian|per\s*hari)\s*rp", 8), (r"freelance\s*(?:like|rating|review)", 10),
    ],
    # Prescription-only and banned drugs sold without a licence (BPOM / UU Kesehatan).
    "ILLEGAL_DRUGS": [
        (r"cytotec|misoprostol|gastrul", 16), (r"obat\s*(?:aborsi|penggugur(?:\s*kandungan)?|telat\s*bulan)", 16),
        (r"tramadol", 10), (r"(?:trihex|hexymer|riklona|alprazolam|xanax|dumolid|calmlet)", 12),
        (r"tanpa\s*resep(?:\s*dokter)?", 6), (r"jual\s*obat\s*(?:keras|daftar\s*g)", 12), (r"pil\s*koplo|double\s*y", 12),
        (r"(?:cod|kirim)\s*(?:aman|rahasia|tertutup)", 6), (r"obat\s*kuat\s*(?:asli|herbal)", 4),
    ],
}

_COMPILED = {
    cat: [(re.compile(p, re.IGNORECASE), p, w) for p, w in pats] for cat, pats in _CATEGORIES.items()
}

# Indonesian institutional suffixes. Gambling content on these hosts usually
# means the site was compromised (very common: injected "slot gacor" pages).
INSTITUTION_SUFFIXES = (".go.id", ".ac.id", ".sch.id", ".mil.id", ".desa.id", ".or.id", ".net.id")


def _label(pattern: str) -> str:
    return re.sub(r"\\[sb]\*?|\(\?:|\)|\\|\?|\*", " ", pattern).split("|")[0].strip()


def score_text(*texts: str | None, host: str | None = None) -> dict:
    """Score combined text. Returns {score, category, hits, institution_compromise}."""
    blob = " ".join(t for t in texts if t)
    if host:
        # Hostnames glue words together ("slotgacor88"), so also score them with
        # separators inserted between letters and digits.
        blob += " " + host + " " + re.sub(r"[.\-_]", " ", host)
    best_cat, best_score, all_hits = None, 0, []
    for cat, patterns in _COMPILED.items():
        cat_score = 0
        for rx, raw, weight in patterns:
            if rx.search(blob):
                cat_score += weight
                all_hits.append(_label(raw))
        if cat_score > best_score:
            best_cat, best_score = cat, cat_score

    score = min(100, best_score)
    hostname = (host or "").lower()
    institution = bool(
        hostname.endswith(INSTITUTION_SUFFIXES) and best_cat == "ONLINE_GAMBLING" and score >= 20
    )
    if institution:
        score = min(100, score + 15)
    seen: set[str] = set()
    hits = [h for h in all_hits if not (h in seen or seen.add(h))][:15]
    return {
        "score": score,
        "category": best_cat if score > 0 else None,
        "hits": hits,
        "institution_compromise": institution,
    }
