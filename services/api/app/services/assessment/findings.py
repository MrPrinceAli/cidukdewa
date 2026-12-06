"""Finding triage queue for the Verify page.

The assessment engine writes findings with ``review_status = PENDING``. The
analyst confirms, rejects, or asks for more evidence; only confirmed findings
should feed a final report.
"""
from __future__ import annotations

import json
import sqlite3

from ...db import audit, utcnow

REVIEW_STATUSES = ("PENDING", "CONFIRMED", "FALSE_POSITIVE", "NEEDS_EVIDENCE")
DECISIONS = ("CONFIRMED", "FALSE_POSITIVE", "NEEDS_EVIDENCE")
SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO")

_SEVERITY_SORT = (
    "CASE f.severity WHEN 'CRITICAL' THEN 0 WHEN 'HIGH' THEN 1 WHEN 'MEDIUM' THEN 2 "
    "WHEN 'LOW' THEN 3 ELSE 4 END"
)


def _public(row: sqlite3.Row) -> dict:
    data = dict(row)
    data.pop("workspace_id", None)
    raw_refs = data.pop("reference_links", None)
    try:
        data["references"] = json.loads(raw_refs) if raw_refs else []
    except ValueError:
        data["references"] = []
    for key in ("evidence", "ai_summary"):
        raw = data.get(key)
        if isinstance(raw, str):
            try:
                data[key] = json.loads(raw) if raw else None
            except ValueError:
                data[key] = None
        if key == "ai_summary":
            data["scan_ai"] = data.pop(key, None)
    return data


def queue(
    conn: sqlite3.Connection,
    workspace_id: str,
    *,
    review_status: str | None = None,
    severity: str | None = None,
    limit: int = 100,
) -> dict:
    where = ["f.workspace_id = ?"]
    params: list = [workspace_id]
    if review_status in REVIEW_STATUSES:
        where.append("f.review_status = ?")
        params.append(review_status)
    if severity in SEVERITIES:
        where.append("f.severity = ?")
        params.append(severity)
    limit = max(1, min(int(limit or 100), 300))
    rows = conn.execute(
        f"""SELECT f.*, s.target_url, s.hostname, s.created_at AS scan_created_at,
                   s.ai_summary, e.name AS engagement_name
            FROM assessment_findings f
            JOIN assessment_scans s ON s.id = f.scan_id
            LEFT JOIN assessment_engagements e ON e.id = s.engagement_id
            WHERE {' AND '.join(where)}
            ORDER BY {_SEVERITY_SORT}, f.created_at DESC
            LIMIT ?""",
        (*params, limit),
    ).fetchall()
    items = [_public(row) for row in rows]

    counts = {status: 0 for status in REVIEW_STATUSES}
    for row in conn.execute(
        "SELECT review_status, COUNT(*) AS c FROM assessment_findings"
        " WHERE workspace_id = ? GROUP BY review_status",
        (workspace_id,),
    ).fetchall():
        if row["review_status"] in counts:
            counts[row["review_status"]] = row["c"]
    return {"findings": items, "counts": counts}


def review(
    conn: sqlite3.Connection,
    workspace_id: str,
    finding_id: str,
    *,
    actor_id: str,
    decision: str,
    reason: str,
) -> dict | None:
    if decision not in DECISIONS:
        raise ValueError("Keputusan harus CONFIRMED, FALSE_POSITIVE, atau NEEDS_EVIDENCE")
    reason = reason.strip()
    if len(reason) < 3:
        raise ValueError("Alasan minimal 3 karakter")
    row = conn.execute(
        "SELECT * FROM assessment_findings WHERE id = ? AND workspace_id = ?",
        (finding_id, workspace_id),
    ).fetchone()
    if not row:
        return None
    now = utcnow()
    conn.execute(
        """UPDATE assessment_findings
           SET review_status = ?, review_reason = ?, reviewed_by = ?, reviewed_at = ?
           WHERE id = ?""",
        (decision, reason, actor_id, now, finding_id),
    )
    audit(
        conn, workspace_id, actor_id, "assessment_finding", finding_id,
        "assessment_finding_reviewed", {"decision": decision, "reason": reason},
    )
    conn.commit()
    updated = conn.execute(
        "SELECT * FROM assessment_findings WHERE id = ?", (finding_id,)
    ).fetchone()
    data = _public(updated)
    data["review_status"] = decision
    data["review_reason"] = reason
    data["reviewed_at"] = now
    return data