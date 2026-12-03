"""Human review gate (PRD section 7.6).

The system never auto-approves or auto-submits. Submission readiness requires an
explicit human approval record with a reason.
"""
from __future__ import annotations

import sqlite3

from ..db import audit, new_id, utcnow
from .candidates import get_candidate, set_lifecycle


class ReviewError(ValueError):
    pass


_DECISION_TO_STATUS = {
    "APPROVE": "HUMAN_APPROVED",
    "REJECT": "REJECTED_BY_REVIEW",
    "NEEDS_MORE_EVIDENCE": "NEEDS_REVIEW",
}


def record_review(
    conn: sqlite3.Connection,
    workspace_id: str,
    candidate_id: str,
    reviewer_id: str | None,
    decision: str,
    reason: str,
) -> dict:
    if decision not in _DECISION_TO_STATUS:
        raise ReviewError("Keputusan review tidak valid")
    if not reason or len(reason.strip()) < 3:
        raise ReviewError("Alasan review wajib diisi minimal 3 karakter")
    cand = get_candidate(conn, workspace_id, candidate_id)
    if not cand:
        raise ReviewError("Kandidat tidak ditemukan")
    if cand["lifecycle_status"] == "SUBMITTED":
        raise ReviewError(
            "Kandidat sudah disubmit ke panitia. Catat perubahan lewat hasil organizer di halaman Submissions."
        )

    decision_id = new_id()
    conn.execute(
        "INSERT INTO review_decisions (id, candidate_id, reviewer_id, decision, reason, created_at)"
        " VALUES (?,?,?,?,?,?)",
        (decision_id, candidate_id, reviewer_id, decision, reason.strip(), utcnow()),
    )
    set_lifecycle(conn, candidate_id, _DECISION_TO_STATUS[decision])
    audit(
        conn, workspace_id, reviewer_id, "candidate", candidate_id, "reviewed",
        {"decision": decision, "reason": reason.strip()},
    )
    conn.commit()
    return {
        "id": decision_id,
        "decision": decision,
        "lifecycle_status": _DECISION_TO_STATUS[decision],
    }


def latest_approval(conn: sqlite3.Connection, candidate_id: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM review_decisions WHERE candidate_id = ? ORDER BY created_at DESC LIMIT 1",
        (candidate_id,),
    ).fetchone()
    if not row:
        return None
    data = dict(row)
    return data if data["decision"] == "APPROVE" else None
