"""Submission queue, contest validation, internal duplicate check, organizer results."""
from __future__ import annotations

import sqlite3

from ..db import audit, new_id, row_to_dict, rows_to_dicts, utcnow
from ..security.url_normalize import NORMALIZATION_VERSION, validate_contest_url
from .candidates import get_candidate, set_lifecycle
from .review import latest_approval


class SubmissionError(ValueError):
    pass


def prepare_submission(
    conn: sqlite3.Connection, workspace_id: str, candidate_id: str, user_id: str | None
) -> dict:
    cand = get_candidate(conn, workspace_id, candidate_id)
    if not cand:
        raise SubmissionError("Kandidat tidak ditemukan")

    approval = latest_approval(conn, candidate_id)
    if not approval:
        raise SubmissionError("Kandidat harus disetujui manusia sebelum masuk antrean submit")

    from .ready import submit_url

    url = submit_url(cand)
    verdict = validate_contest_url(url)
    if not verdict.ok:
        set_lifecycle(conn, candidate_id, "INVALID_CONTEST_URL")
        conn.commit()
        raise SubmissionError(f"URL tidak valid untuk kontes: {verdict.reason}")

    key = verdict.normalized_key
    assert key is not None

    # Already queued for this candidate (double click, or re-approved after a
    # re-review): reuse the existing entry instead of creating a second one.
    own = conn.execute(
        "SELECT id, organizer_status FROM submissions WHERE candidate_id = ?"
        " ORDER BY created_at DESC LIMIT 1",
        (candidate_id,),
    ).fetchone()
    if own:
        if cand["lifecycle_status"] != "SUBMITTED":
            set_lifecycle(conn, candidate_id, "READY_TO_SUBMIT")
            conn.commit()
        return {
            "status": "ready",
            "already_queued": True,
            "submission_id": own["id"],
            "normalized_key": key,
            "original_url": url,
            "message": "Kandidat ini sudah ada di antrean submit.",
        }

    # Internal duplicate check against the team's own submissions.
    existing = conn.execute(
        "SELECT s.id, s.candidate_id, c.original_url FROM submissions s"
        " JOIN candidates c ON c.id = s.candidate_id"
        " WHERE c.workspace_id = ? AND s.contest_normalized_url = ? AND s.candidate_id != ?"
        " LIMIT 1",
        (workspace_id, key, candidate_id),
    ).fetchone()
    if existing:
        set_lifecycle(conn, candidate_id, "INTERNAL_DUPLICATE")
        conn.commit()
        return {
            "status": "internal_duplicate",
            "normalized_key": key,
            "duplicate_of": row_to_dict(existing),
            "message": f"Duplikat internal: {key} sudah ada pada kandidat {existing['candidate_id']}",
        }

    submission_id = new_id()
    conn.execute(
        """INSERT INTO submissions
           (id, candidate_id, contest_normalized_url, normalization_version,
            organizer_status, created_by, created_at)
           VALUES (?,?,?,?,?,?,?)""",
        (submission_id, candidate_id, key, NORMALIZATION_VERSION, "NOT_SUBMITTED", user_id, utcnow()),
    )
    set_lifecycle(conn, candidate_id, "READY_TO_SUBMIT")
    audit(
        conn, workspace_id, user_id, "candidate", candidate_id, "prepared_submission",
        {"submission_id": submission_id, "normalized_key": key},
    )
    conn.commit()
    return {
        "status": "ready",
        "submission_id": submission_id,
        "normalized_key": key,
        "original_url": url,
    }


def list_queue(conn: sqlite3.Connection, workspace_id: str) -> list[dict]:
    rows = conn.execute(
        """SELECT s.id AS submission_id, s.contest_normalized_url, s.organizer_status,
                  s.organizer_reference, s.submitted_at, s.created_at,
                  c.id AS candidate_id, c.original_url, c.category, c.hostname, c.lifecycle_status,
                  (SELECT rd.reason FROM review_decisions rd WHERE rd.candidate_id = c.id
                     AND rd.decision = 'APPROVE' ORDER BY rd.created_at DESC LIMIT 1) AS approval_reason,
                  (SELECT rd.created_at FROM review_decisions rd WHERE rd.candidate_id = c.id
                     AND rd.decision = 'APPROVE' ORDER BY rd.created_at DESC LIMIT 1) AS approval_at
           FROM submissions s JOIN candidates c ON c.id = s.candidate_id
           WHERE c.workspace_id = ? AND c.lifecycle_status IN ('READY_TO_SUBMIT','SUBMITTED')
           ORDER BY s.created_at DESC""",
        (workspace_id,),
    ).fetchall()
    return rows_to_dicts(rows)


def record_result(
    conn: sqlite3.Connection,
    workspace_id: str,
    submission_id: str,
    user_id: str | None,
    organizer_status: str,
    organizer_reference: str | None,
    organizer_reason: str | None,
    submitted: bool,
) -> dict:
    row = conn.execute(
        "SELECT s.*, c.workspace_id, c.id AS cid FROM submissions s"
        " JOIN candidates c ON c.id = s.candidate_id WHERE s.id = ? AND c.workspace_id = ?",
        (submission_id, workspace_id),
    ).fetchone()
    if not row:
        raise SubmissionError("Submission tidak ditemukan")

    allowed = {"NOT_SUBMITTED", "PENDING", "VALID", "REJECTED", "DUPLICATE", "DISQUALIFIED"}
    if organizer_status not in allowed:
        raise SubmissionError("Status organizer tidak valid")

    now = utcnow()
    # submitted_at records when the entry first reached the organizer; later status
    # updates (PENDING -> VALID) must not move it.
    submitted_at = row["submitted_at"]
    if submitted and organizer_status != "NOT_SUBMITTED" and not submitted_at:
        submitted_at = now
    conn.execute(
        """UPDATE submissions SET organizer_status = ?, organizer_reference = ?,
           organizer_reason = ?, submitted_at = ?, last_status_checked_at = ? WHERE id = ?""",
        (organizer_status, organizer_reference, organizer_reason, submitted_at, now, submission_id),
    )
    if organizer_status in {"PENDING", "VALID", "REJECTED", "DUPLICATE", "DISQUALIFIED"}:
        set_lifecycle(conn, row["cid"], "SUBMITTED")
    audit(
        conn, workspace_id, user_id, "submission", submission_id, "organizer_result_recorded",
        {"organizer_status": organizer_status},
    )
    conn.commit()
    return {
        "submission_id": submission_id,
        "organizer_status": organizer_status,
        "submitted_at": submitted_at,
    }
