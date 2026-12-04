"""Siap Submit: turn verified findings into entries for the organizer's form.

Contest rules (https://imphnen.dev/hackaton-anti-judol/info):
  * one entry = one http(s) link; every entry the organizer judges Valid = 1 point;
  * duplicates are global and first-come: the first team to record a normalized
    link holds it, so speed matters once submission opens;
  * the bulk form takes up to 20 links per send, 3 seconds apart.

This module only prepares and tracks. A human approves each link (review gate)
and pastes the batches into the organizer's form; nothing is auto-submitted.
"""
from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from ..db import audit, utcnow
from ..security.url_normalize import MAX_CONTEST_URL_LENGTH, validate_contest_url
from . import review, submissions, validity
from .signals import INSTITUTION_SUFFIXES

BATCH_SIZE = 20
RECHECK_HOURS = 3.0  # a link checked longer ago than this is re-inspected before sending
SENT = {"PENDING", "VALID", "DUPLICATE", "REJECTED", "DISQUALIFIED"}


class ReadyError(ValueError):
    pass


def submit_url(cand: dict) -> str:
    """The link to submit for a candidate.

    A gambling site on its own domain is submitted as its root (the domain is the
    illegal site). A compromised institutional site, or a scam/phishing page on a
    shared host, needs the exact path: the host itself is not illegal.
    """
    raw = cand.get("original_url") or ""
    parts = urlsplit(raw)
    scheme = parts.scheme if parts.scheme in {"http", "https"} else "https"
    host = (cand.get("hostname") or parts.hostname or "").lower()
    category = cand.get("category") or cand.get("signal_category")  # the analyst's call wins
    keep_path = host.endswith(INSTITUTION_SUFFIXES) or category not in (None, "ONLINE_GAMBLING")
    path = (parts.path or "").rstrip("/") if keep_path else ""
    url = f"{scheme}://{host}{path}/" if not path else f"{scheme}://{host}{path}"
    return url[:MAX_CONTEST_URL_LENGTH]


def submit_key(cand: dict) -> str | None:
    verdict = validate_contest_url(submit_url(cand))
    return verdict.normalized_key if verdict.ok else None


def revalidate(conn: sqlite3.Connection, workspace_id: str) -> dict:
    counts: dict[str, int] = {}
    for row in conn.execute("SELECT id FROM candidates WHERE workspace_id = ?", (workspace_id,)).fetchall():
        verdict, _ = validity.refresh(conn, row["id"])
        counts[verdict] = counts.get(verdict, 0) + 1
    conn.commit()
    return counts


def stale_valid(conn: sqlite3.Connection, workspace_id: str, hours: float = 20, limit: int = 3) -> list[str]:
    """VALID candidates whose last successful inspection is older than ``hours``."""
    cutoff = (datetime.now(UTC) - timedelta(hours=hours)).isoformat()
    rows = conn.execute(
        "SELECT c.id FROM candidates c LEFT JOIN (SELECT candidate_id, MAX(observed_at) AS seen FROM observations"
        " WHERE inspection_status = 'OK' GROUP BY candidate_id) o ON o.candidate_id = c.id"
        " WHERE c.workspace_id = ? AND c.validity = 'VALID' AND (o.seen IS NULL OR o.seen < ?)"
        " ORDER BY c.signal_score DESC LIMIT ?",
        (workspace_id, cutoff, limit),
    ).fetchall()
    return [r["id"] for r in rows]


def ai_used(conn: sqlite3.Connection, workspace_id: str) -> list[str]:
    """Models that actually answered (for the top-3 write-up)."""
    rows = conn.execute(
        "SELECT DISTINCT model, base_url FROM ai_usage WHERE workspace_id = ? AND ok = 1", (workspace_id,)
    ).fetchall()
    out = []
    for r in rows:
        host = urlsplit(r["base_url"] or "").hostname or ""
        out.append(f"{r['model']} via {host}" if host else r["model"])
    return sorted(out)


def _hours_since(iso: str | None) -> float | None:
    if not iso:
        return None
    try:
        then = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None
    if then.tzinfo is None:
        then = then.replace(tzinfo=UTC)
    return (datetime.now(UTC) - then).total_seconds() / 3600


def _rows(conn: sqlite3.Connection, workspace_id: str) -> list[dict]:
    return [dict(r) for r in conn.execute(
        """SELECT c.id, c.hostname, c.original_url, c.validity, c.validity_reason, c.signal_score,
                  c.signal_category, c.category, c.trustpositif_status, c.lifecycle_status, c.first_seen_at,
                  (SELECT MAX(o.observed_at) FROM observations o WHERE o.candidate_id = c.id
                     AND o.inspection_status = 'OK') AS last_ok,
                  s.id AS submission_id, s.organizer_status, s.submitted_at, s.contest_normalized_url
           FROM candidates c
           LEFT JOIN submissions s ON s.id = (SELECT s2.id FROM submissions s2 WHERE s2.candidate_id = c.id
                                               ORDER BY s2.created_at DESC LIMIT 1)
           WHERE c.workspace_id = ? AND (c.validity IN ('VALID','BLOCKED_ID') OR s.id IS NOT NULL)""",
        (workspace_id,),
    ).fetchall()]


def overview(conn: sqlite3.Connection, workspace_id: str, include_blocked: bool = False) -> dict:
    """Links grouped by stage: review -> queued (in batches of 20) -> sent."""
    ok_validity = {"VALID", "BLOCKED_ID"} if include_blocked else {"VALID"}
    seen: dict[str, dict] = {}
    for r in sorted(_rows(conn, workspace_id), key=lambda r: (r["submission_id"] is None, -(r["signal_score"] or 0))):
        key = r["contest_normalized_url"] or submit_key(r)
        if not key or key in seen:
            continue  # one entry per normalized link: a second one would be our own duplicate
        age = _hours_since(r["last_ok"])
        status = r["organizer_status"]
        if status in SENT:
            stage = "sent"
        elif r["validity"] not in ok_validity:
            continue  # no longer live/illegal (or blocked and not included): never send it
        elif status == "NOT_SUBMITTED":
            stage = "queued"
        else:
            stage = "review"
        seen[key] = {
            "candidate_id": r["id"], "submission_id": r["submission_id"], "key": key,
            "url": submit_url(r) if not r["contest_normalized_url"] else _url_for_key(r, key),
            "hostname": r["hostname"], "validity": r["validity"], "validity_reason": r["validity_reason"],
            "category": r["category"] or r["signal_category"], "signal_score": r["signal_score"],
            "trustpositif": r["trustpositif_status"], "first_seen_at": r["first_seen_at"],
            "checked_hours_ago": round(age, 1) if age is not None else None,
            "needs_recheck": age is None or age > RECHECK_HOURS,
            "organizer_status": status, "submitted_at": r["submitted_at"], "stage": stage,
        }
    items = list(seen.values())
    queued = [i for i in items if i["stage"] == "queued"]
    batches = [
        {"index": n + 1, "count": len(chunk), "text": "\n".join(i["url"] for i in chunk),
         "submission_ids": [i["submission_id"] for i in chunk],
         "needs_recheck": sum(1 for i in chunk if i["needs_recheck"])}
        for n, chunk in enumerate(queued[k:k + BATCH_SIZE] for k in range(0, len(queued), BATCH_SIZE))
    ]
    sent = [i for i in items if i["stage"] == "sent"]
    counts = {r["validity"] or "UNKNOWN": r["n"] for r in conn.execute(
        "SELECT validity, COUNT(*) AS n FROM candidates WHERE workspace_id = ? GROUP BY validity", (workspace_id,)
    ).fetchall()}
    by_status: dict[str, int] = {}
    for i in sent:
        by_status[i["organizer_status"]] = by_status.get(i["organizer_status"], 0) + 1
    return {
        "review": [i for i in items if i["stage"] == "review"],
        "queued": queued, "batches": batches, "sent": sent,
        "counts": {"review": len(items) - len(queued) - len(sent), "queued": len(queued), "sent": len(sent),
                   "points": by_status.get("VALID", 0), "by_status": by_status, "validity": counts},
        "batch_size": BATCH_SIZE, "recheck_hours": RECHECK_HOURS, "include_blocked": include_blocked,
        "ai_used": ai_used(conn, workspace_id),
    }


def _url_for_key(cand: dict, key: str) -> str:
    scheme = urlsplit(cand.get("original_url") or "").scheme
    return f"{scheme if scheme in {'http', 'https'} else 'https'}://{key}{'' if '/' in key else '/'}"


def approve(conn: sqlite3.Connection, workspace_id: str, user_id: str | None, candidate_ids: list[str],
            reason: str) -> dict:
    """The analyst's explicit approval of the listed links (review gate), then queue them."""
    if not candidate_ids:
        raise ReadyError("Pilih minimal satu link")
    if not reason or len(reason.strip()) < 3:
        raise ReadyError("Alasan wajib diisi minimal 3 karakter")
    queued, skipped = 0, []
    for cid in candidate_ids[:500]:
        row = conn.execute(
            "SELECT validity, lifecycle_status FROM candidates WHERE id = ? AND workspace_id = ?", (cid, workspace_id)
        ).fetchone()
        if not row or row["validity"] not in {"VALID", "BLOCKED_ID"}:
            skipped.append({"candidate_id": cid, "reason": "bukan VALID"})
            continue
        try:
            if row["lifecycle_status"] not in {"HUMAN_APPROVED", "READY_TO_SUBMIT", "SUBMITTED"}:
                review.record_review(conn, workspace_id, cid, user_id, "APPROVE", reason)
            result = submissions.prepare_submission(conn, workspace_id, cid, user_id)
        except (review.ReviewError, submissions.SubmissionError) as exc:
            skipped.append({"candidate_id": cid, "reason": str(exc)})
            continue
        if result["status"] == "ready":
            queued += 1
        else:
            skipped.append({"candidate_id": cid, "reason": result.get("message", result["status"])})
    return {"queued": queued, "skipped": skipped}


def mark_sent(conn: sqlite3.Connection, workspace_id: str, user_id: str | None, submission_ids: list[str]) -> dict:
    """Record that these queued links were pasted into the organizer's form (status: Menunggu penilaian)."""
    if not submission_ids:
        raise ReadyError("Tidak ada link")
    done = 0
    for sid in submission_ids[:BATCH_SIZE * 10]:
        try:
            submissions.record_result(conn, workspace_id, sid, user_id, "PENDING", None, None, True)
            done += 1
        except submissions.SubmissionError:
            continue
    audit(conn, workspace_id, user_id, "submission", "batch", "batch_marked_sent", {"count": done, "at": utcnow()})
    conn.commit()
    return {"marked": done}


def recheck_ids(conn: sqlite3.Connection, workspace_id: str, include_blocked: bool = False,
                only_stale: bool = True, limit: int = 200) -> list[str]:
    """Candidates to re-inspect before sending (queued and awaiting review)."""
    data = overview(conn, workspace_id, include_blocked)
    items = data["queued"] + data["review"]
    return [i["candidate_id"] for i in items if i["needs_recheck"] or not only_stale][:limit]
