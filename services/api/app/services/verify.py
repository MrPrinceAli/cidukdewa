"""One-by-one verification queue for the analyst.

Candidates nobody has reviewed yet, strongest signals first. The analyst opens
each site, decides, and moves on; nothing is decided automatically.
"""
from __future__ import annotations

import json
import sqlite3

from . import submissions
from .candidates import get_candidate
from .review import record_review

PENDING_STATUSES = ("DISCOVERED", "QUEUED_FOR_INSPECTION", "INSPECTED", "AI_ANALYZED", "NEEDS_REVIEW")
UNREACHABLE_STATUSES = ("UNREACHABLE", "UNSAFE_TO_INSPECT")

VERDICTS = {
    "illegal": "APPROVE",
    "not_illegal": "REJECT",
    "unsure": "NEEDS_MORE_EVIDENCE",
}

VALID_CATEGORIES = {
    "ONLINE_GAMBLING", "ILLEGAL_FINANCIAL_SERVICE_SUSPECTED", "PHISHING", "DIGITAL_SCAM",
    "ILLEGAL_INVESTMENT", "JOB_SCAM", "ILLEGAL_DRUGS", "OTHER_SUSPICIOUS_ACTIVITY",
}


_LATEST_AI = "(SELECT {col} FROM classifications cl WHERE cl.candidate_id = c.id ORDER BY cl.created_at DESC LIMIT 1)"
AI_COLUMNS = ", ".join(
    f"{_LATEST_AI.format(col=col)} AS ai_{col}" for col in ("category", "triage_label", "confidence")
)
# AI-labelled benign sites sink to the bottom; everything else keeps score order.
AI_BENIGN = (
    f"(CASE WHEN {_LATEST_AI.format(col='triage_label')} = 'LIKELY_BENIGN'"
    f" OR {_LATEST_AI.format(col='category')} = 'BENIGN' THEN 1 ELSE 0 END)"
)


# Live illegal sites first (they are what gets submitted); dead/parked/link hubs last.
VALIDITY_RANK = (
    "(CASE WHEN c.validity = 'VALID' THEN 0 WHEN c.validity = 'BLOCKED_ID' THEN 1"
    " WHEN c.validity IS NULL OR c.validity = 'UNKNOWN' THEN 2 WHEN c.validity = 'NOT_JUDOL' THEN 3 ELSE 4 END)"
)


def _where(include_blocked: bool, include_unreachable: bool, min_score: int) -> tuple[str, list]:
    statuses = PENDING_STATUSES + (UNREACHABLE_STATUSES if include_unreachable else ())
    clauses = [
        "c.workspace_id = ?",
        f"c.lifecycle_status IN ({','.join('?' * len(statuses))})",
        "NOT EXISTS (SELECT 1 FROM review_decisions rd WHERE rd.candidate_id = c.id)",
        "c.signal_score >= ?",
    ]
    params: list = [*statuses, min_score]
    if not include_blocked:
        clauses.append("COALESCE(c.trustpositif_status, '') <> 'blocked'")
    return " AND ".join(clauses), params


def queue(
    conn: sqlite3.Connection,
    workspace_id: str,
    *,
    include_blocked: bool = False,
    include_unreachable: bool = False,
    min_score: int = 0,
    limit: int = 100,
) -> dict:
    where, params = _where(include_blocked, include_unreachable, min_score)
    rows = conn.execute(
        f"""SELECT c.*,
              (SELECT s.name FROM candidate_sources cs LEFT JOIN sources s ON s.id = cs.source_id
                 WHERE cs.candidate_id = c.id ORDER BY cs.retrieved_at LIMIT 1) AS source_name,
              (SELECT cs.source_excerpt FROM candidate_sources cs
                 WHERE cs.candidate_id = c.id ORDER BY cs.retrieved_at LIMIT 1) AS source_note,
              {AI_COLUMNS}
            FROM candidates c WHERE {where}
            ORDER BY {VALIDITY_RANK} ASC, {AI_BENIGN} ASC, c.signal_score DESC, c.institution_compromise DESC,
                     c.created_at DESC
            LIMIT ?""",
        [workspace_id, *params, max(1, min(limit, 500))],
    ).fetchall()
    items = [_enrich(conn, dict(r)) for r in rows]

    def count(extra_where: str, extra_params: list) -> int:
        return int(
            conn.execute(
                f"SELECT COUNT(*) FROM candidates c WHERE {extra_where}", extra_params
            ).fetchone()[0]
        )

    base_where, base_params = _where(True, True, 0)
    return {
        "items": items,
        "counts": {
            "pending": count(where, [workspace_id, *params]),
            "all_unreviewed": count(base_where, [workspace_id, *base_params]),
            "blocked_hidden": 0 if include_blocked else count(
                base_where + " AND c.trustpositif_status = 'blocked'", [workspace_id, *base_params]
            ),
            "reviewed": int(
                conn.execute(
                    "SELECT COUNT(DISTINCT rd.candidate_id) FROM review_decisions rd"
                    " JOIN candidates c ON c.id = rd.candidate_id WHERE c.workspace_id = ?",
                    (workspace_id,),
                ).fetchone()[0]
            ),
        },
    }


def _enrich(conn: sqlite3.Connection, cand: dict) -> dict:
    obs = conn.execute(
        """SELECT id, final_url, http_status, page_title, meta_description, visible_text_excerpt,
                  inspection_status, observed_at, redirect_chain
           FROM observations WHERE candidate_id = ? ORDER BY observed_at DESC LIMIT 1""",
        (cand["id"],),
    ).fetchone()
    shot = conn.execute(
        "SELECT id FROM evidence WHERE candidate_id = ? AND evidence_type = 'screenshot'"
        " ORDER BY captured_at DESC LIMIT 1",
        (cand["id"],),
    ).fetchone()
    try:
        hits = json.loads(cand.get("signal_hits") or "[]")
    except ValueError:
        hits = []
    observation = None
    if obs:
        observation = {
            "final_url": obs["final_url"],
            "http_status": obs["http_status"],
            "page_title": obs["page_title"],
            "meta_description": obs["meta_description"],
            "snippet": (obs["visible_text_excerpt"] or "")[:600],
            "inspection_status": obs["inspection_status"],
            "observed_at": obs["observed_at"],
            "redirects": len(json.loads(obs["redirect_chain"] or "[]")),
        }
    return {
        "id": cand["id"],
        "original_url": cand["original_url"],
        "hostname": cand["hostname"],
        "lifecycle_status": cand["lifecycle_status"],
        "category": cand.get("category"),
        "signal_score": cand.get("signal_score") or 0,
        "signal_category": cand.get("signal_category"),
        "signal_hits": hits,
        "institution_compromise": bool(cand.get("institution_compromise")),
        "trustpositif_status": cand.get("trustpositif_status"),
        "source_name": cand.get("source_name"),
        "source_note": cand.get("source_note"),
        "created_at": cand["created_at"],
        "observation": observation,
        "screenshot_evidence_id": shot["id"] if shot else None,
        "ai": {
            "category": cand.get("ai_category"),
            "triage_label": cand.get("ai_triage_label"),
            "confidence": cand.get("ai_confidence"),
        } if cand.get("ai_triage_label") else None,
        "id_probe": {
            "status": cand.get("id_probe_status"),
            "nodes": _json(cand.get("id_probe_detail"), {}),
            "checked_at": cand.get("id_probe_at"),
        } if cand.get("id_probe_status") else None,
    }


def item(conn: sqlite3.Connection, workspace_id: str, candidate_id: str) -> dict | None:
    row = conn.execute(
        f"""SELECT c.*,
              (SELECT s.name FROM candidate_sources cs LEFT JOIN sources s ON s.id = cs.source_id
                 WHERE cs.candidate_id = c.id ORDER BY cs.retrieved_at LIMIT 1) AS source_name,
              (SELECT cs.source_excerpt FROM candidate_sources cs
                 WHERE cs.candidate_id = c.id ORDER BY cs.retrieved_at LIMIT 1) AS source_note,
              {AI_COLUMNS}
            FROM candidates c WHERE c.workspace_id = ? AND c.id = ?""",
        (workspace_id, candidate_id),
    ).fetchone()
    return _enrich(conn, dict(row)) if row else None


def _json(value, default):
    try:
        return json.loads(value) if value else default
    except ValueError:
        return default


class VerifyError(ValueError):
    pass


def decide(
    conn: sqlite3.Connection,
    workspace_id: str,
    candidate_id: str,
    user_id: str | None,
    *,
    verdict: str,
    reason: str,
    category: str | None = None,
    prepare: bool = False,
) -> dict:
    if verdict not in VERDICTS:
        raise VerifyError("Keputusan tidak valid")
    cand = get_candidate(conn, workspace_id, candidate_id)
    if not cand:
        raise VerifyError("Kandidat tidak ditemukan")
    if category and category not in VALID_CATEGORIES:
        raise VerifyError("Kategori tidak valid")

    review = record_review(conn, workspace_id, candidate_id, user_id, VERDICTS[verdict], reason)
    if category and verdict == "illegal":
        conn.execute("UPDATE candidates SET category = ? WHERE id = ?", (category, candidate_id))
        conn.commit()

    from . import validity

    validity.refresh(conn, candidate_id)  # an analyst's "not illegal" drops it from the hunt
    conn.commit()
    result: dict = {"review": review, "submission": None}
    if verdict == "illegal" and prepare:
        try:
            result["submission"] = submissions.prepare_submission(
                conn, workspace_id, candidate_id, user_id
            )
        except submissions.SubmissionError as exc:
            result["submission"] = {"status": "error", "message": str(exc)}
    return result
