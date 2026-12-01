"""Dashboard metrics (PRD section 7.9)."""
from __future__ import annotations

import sqlite3


def dashboard_summary(conn: sqlite3.Connection, workspace_id: str) -> dict:
    def scalar(sql: str, params: tuple = ()) -> int:
        row = conn.execute(sql, params).fetchone()
        return int(row[0]) if row and row[0] is not None else 0

    total = scalar("SELECT COUNT(*) FROM candidates WHERE workspace_id = ?", (workspace_id,))
    inspected = scalar(
        "SELECT COUNT(*) FROM candidates WHERE workspace_id = ? AND lifecycle_status IN"
        " ('INSPECTED','AI_ANALYZED','NEEDS_REVIEW','HUMAN_APPROVED','READY_TO_SUBMIT','SUBMITTED')",
        (workspace_id,),
    )
    awaiting_review = scalar(
        "SELECT COUNT(*) FROM candidates WHERE workspace_id = ? AND lifecycle_status = 'NEEDS_REVIEW'",
        (workspace_id,),
    )
    approved = scalar(
        "SELECT COUNT(*) FROM candidates WHERE workspace_id = ? AND lifecycle_status IN"
        " ('HUMAN_APPROVED','READY_TO_SUBMIT','SUBMITTED')",
        (workspace_id,),
    )
    ready = scalar(
        "SELECT COUNT(*) FROM candidates WHERE workspace_id = ? AND lifecycle_status = 'READY_TO_SUBMIT'",
        (workspace_id,),
    )
    submitted = scalar(
        "SELECT COUNT(DISTINCT s.candidate_id) FROM submissions s JOIN candidates c ON c.id = s.candidate_id"
        " WHERE c.workspace_id = ? AND s.submitted_at IS NOT NULL",
        (workspace_id,),
    )

    def status_count(status: str) -> int:
        return scalar(
            "SELECT COUNT(*) FROM submissions s JOIN candidates c ON c.id = s.candidate_id"
            " WHERE c.workspace_id = ? AND s.organizer_status = ?",
            (workspace_id, status),
        )

    valid = status_count("VALID")
    rejected = status_count("REJECTED")
    duplicate = status_count("DUPLICATE")
    internal_dupes = scalar(
        "SELECT COUNT(*) FROM candidates WHERE workspace_id = ? AND lifecycle_status = 'INTERNAL_DUPLICATE'",
        (workspace_id,),
    )

    by_category = [
        {"category": r[0] or "UNKNOWN", "count": r[1]}
        for r in conn.execute(
            "SELECT category, COUNT(*) FROM candidates WHERE workspace_id = ? GROUP BY category"
            " ORDER BY COUNT(*) DESC",
            (workspace_id,),
        ).fetchall()
    ]
    by_source = [
        {"source": r[0] or "Manual/Unspecified", "count": r[1]}
        for r in conn.execute(
            "SELECT s.name, COUNT(DISTINCT cs.candidate_id) FROM candidate_sources cs"
            " LEFT JOIN sources s ON s.id = cs.source_id"
            " JOIN candidates c ON c.id = cs.candidate_id WHERE c.workspace_id = ?"
            " GROUP BY cs.source_id ORDER BY COUNT(DISTINCT cs.candidate_id) DESC",
            (workspace_id,),
        ).fetchall()
    ]

    return {
        "total_candidates": total,
        "inspected": inspected,
        "awaiting_review": awaiting_review,
        "approved": approved,
        "ready_to_submit": ready,
        "submitted": submitted,
        "organizer_valid": valid,
        "organizer_rejected": rejected,
        "organizer_duplicate": duplicate,
        "internal_duplicates": internal_dupes,
        "points": valid,  # points count ONLY organizer-confirmed VALID entries
        "by_category": by_category,
        "by_source": by_source,
    }
