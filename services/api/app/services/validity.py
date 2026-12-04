"""Is this candidate a live illegal site (judol, pinjol ilegal, phishing, scam)?

The organizer only counts links it judges Valid, and a dead, parked or harmless
link wastes the team's time and credibility, so nothing is offered for submission
unless it passes every check here. Verdicts:

  VALID       live (2xx), illegal content, not parked, not blocked in Indonesia
  PARKED      parking / for-sale / default / suspended page
  DEAD        unreachable, error status, or empty page
  NOT_JUDOL   live but not (clearly) illegal; or the analyst/AI said benign
  BLOCKED_ID  on the TrustPositif list (ISPs block it): hunt its mirrors instead
  HUB         a link-hub / shortener page (linktr.ee, heylink.me ...): evidence of
              mirrors, never a seed or a cluster member (the platform is not the operator)
  UNKNOWN     not inspected yet

The verdict only filters; the analyst still confirms every report.
"""
from __future__ import annotations

import json
import os
import sqlite3

from ..db import utcnow

VALID = "VALID"
ILLEGAL_CATEGORIES = {
    "ONLINE_GAMBLING", "ILLEGAL_FINANCIAL_SERVICE_SUSPECTED", "PHISHING", "DIGITAL_SCAM",
    "ILLEGAL_INVESTMENT", "JOB_SCAM", "ILLEGAL_DRUGS",
}


def min_score() -> int:
    try:
        return int(os.getenv("VALID_MIN_SCORE", "30"))
    except ValueError:
        return 30


def ai_min_score() -> int:
    try:
        return int(os.getenv("VALID_AI_MIN_SCORE", "10"))
    except ValueError:
        return 10


def judge(cand: dict, obs: dict | None, facts: dict, ai_label: str | None = None,
          ai_category: str | None = None) -> tuple[str, str]:
    from .discovery_engine import PATH_HOSTS

    if (cand.get("hostname") or "").lower().removeprefix("www.") in PATH_HOSTS:
        return "HUB", "halaman link hub/shortener: bukti mirror, bukan seed"
    if not obs:
        return "UNKNOWN", "belum diinspeksi"
    status = obs.get("inspection_status")
    http = obs.get("http_status") or 0
    if status != "OK" or not http:
        return "DEAD", f"tidak terjangkau ({status or 'tanpa respons'})"
    if http >= 400:
        return "DEAD", f"HTTP {http}"
    if facts.get("parked"):
        return "PARKED", facts["parked"]
    if (facts.get("text_length") or 0) < 40 and (cand.get("signal_score") or 0) < min_score():
        return "DEAD", "halaman kosong"
    if cand.get("lifecycle_status") in {"HUMAN_REJECTED", "REJECTED_BY_REVIEW"}:
        return "NOT_JUDOL", "ditolak analis"
    from .legit import is_legit

    if is_legit(cand.get("hostname") or ""):
        return "NOT_JUDOL", "domain resmi / terdaftar OJK"
    if ai_label == "LIKELY_BENIGN" or ai_category == "BENIGN":
        return "NOT_JUDOL", "AI menilai tidak berbahaya (cek manual bila ragu)"
    hits = json.loads(cand.get("signal_hits") or "[]") if isinstance(cand.get("signal_hits"), str) else (
        cand.get("signal_hits") or [])
    score = cand.get("signal_score") or 0
    keywords_ok = cand.get("signal_category") in ILLEGAL_CATEGORIES and score >= min_score() and len(hits) >= 2
    # Second opinion: the AI read the page and called it illegal, and the keywords agree at
    # least a little. Rescues pages with few keywords (images, JS) without trusting AI alone.
    ai_ok = ai_category in ILLEGAL_CATEGORIES and ai_label != "LIKELY_BENIGN" and score >= ai_min_score() and hits
    if not (keywords_ok or ai_ok):
        return "NOT_JUDOL", f"sinyal ilegal lemah (skor {score}, {len(hits)} penanda)"
    if cand.get("trustpositif_status") == "blocked":
        return "BLOCKED_ID", "sudah di daftar blokir TrustPositif; cari mirror-nya"
    if cand.get("id_probe_status") == "unreachable":
        return "DEAD", "tidak terjangkau dari node Jakarta"
    return VALID, "aktif, konten ilegal, belum diblokir"


def refresh(conn: sqlite3.Connection, candidate_id: str) -> tuple[str, str]:
    from .fingerprints import load_facts

    cand = conn.execute("SELECT * FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
    if not cand:
        return "UNKNOWN", "kandidat tidak ada"
    obs = conn.execute(
        "SELECT * FROM observations WHERE candidate_id = ? ORDER BY observed_at DESC LIMIT 1", (candidate_id,)
    ).fetchone()
    ai = conn.execute(
        "SELECT triage_label, category FROM classifications WHERE candidate_id = ? ORDER BY created_at DESC LIMIT 1",
        (candidate_id,),
    ).fetchone()
    verdict, reason = judge(
        dict(cand), dict(obs) if obs else None, load_facts(conn, candidate_id),
        ai["triage_label"] if ai else None, ai["category"] if ai else None,
    )
    conn.execute(
        "UPDATE candidates SET validity = ?, validity_reason = ?, validated_at = ? WHERE id = ?",
        (verdict, reason, utcnow(), candidate_id),
    )
    return verdict, reason
