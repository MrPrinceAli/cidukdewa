"""Candidate registry operations."""
from __future__ import annotations

import sqlite3
from urllib.parse import urlsplit

from ..db import audit, new_id, rows_to_dicts, utcnow, row_to_dict


class IntakeError(ValueError):
    pass


def normalize_input_url(url: str) -> str:
    """General-purpose canonical form (NOT the contest key).

    Lowercases the host, drops credentials, fragment, and default ports while
    preserving path and query. Used for internal de-duplication before
    inspection, and stored in ``normalized_input_url``.
    """
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    path = parts.path or ""
    path = path.rstrip("/") or ""
    query = f"?{parts.query}" if parts.query else ""
    return f"{host}{path}{query}"


def validate_intake_url(url: str) -> tuple[str, str]:
    """Validate an intake URL. Returns (normalized_input_url, hostname)."""
    if not isinstance(url, str) or not url.strip():
        raise IntakeError("URL kosong")
    raw = url.strip()
    if len(raw) > 2048:
        raise IntakeError("URL terlalu panjang")
    try:
        parts = urlsplit(raw)
    except ValueError as exc:
        raise IntakeError(f"URL tidak dapat diurai: {exc}") from exc
    scheme = (parts.scheme or "").lower()
    if scheme not in {"http", "https"}:
        raise IntakeError("Hanya skema http/https yang diterima")
    if parts.username is not None or parts.password is not None:
        raise IntakeError("URL tidak boleh memuat kredensial")
    host = (parts.hostname or "").strip().lower()
    if not host:
        raise IntakeError("URL tidak memiliki hostname")
    return normalize_input_url(raw), host


def _resolve_source(conn: sqlite3.Connection, source_id: str | None) -> str | None:
    if source_id:
        row = conn.execute("SELECT id FROM sources WHERE id = ?", (source_id,)).fetchone()
        if not row:
            raise IntakeError("Sumber tidak ditemukan")
        return source_id
    return None


def add_candidate(
    conn: sqlite3.Connection,
    workspace_id: str,
    user_id: str | None,
    url: str,
    source_id: str | None = None,
    discovery_run_id: str | None = None,
    note: str | None = None,
) -> dict:
    """Insert a candidate, de-duplicating by normalized input URL within a workspace."""
    normalized, host = validate_intake_url(url)
    source_id = _resolve_source(conn, source_id)

    existing = conn.execute(
        "SELECT * FROM candidates WHERE workspace_id = ? AND normalized_input_url = ?",
        (workspace_id, normalized),
    ).fetchone()

    now = utcnow()
    if existing:
        conn.execute(
            "UPDATE candidates SET last_seen_at = ?, updated_at = ? WHERE id = ?",
            (now, now, existing["id"]),
        )
        if source_id:
            _link_source(conn, existing["id"], source_id, discovery_run_id, url, note)
        audit(conn, workspace_id, user_id, "candidate", existing["id"], "rediscovered", {"url": url})
        conn.commit()
        return {**row_to_dict(existing), "deduplicated": True}

    cid = new_id()
    conn.execute(
        """INSERT INTO candidates
           (id, workspace_id, original_url, normalized_input_url, hostname, category,
            lifecycle_status, first_seen_at, last_seen_at, created_by, created_at, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (cid, workspace_id, url.strip(), normalized, host, None, "DISCOVERED", now, now, user_id, now, now),
    )
    if source_id:
        _link_source(conn, cid, source_id, discovery_run_id, url, note)
    audit(conn, workspace_id, user_id, "candidate", cid, "created", {"url": url})
    conn.commit()
    return {**row_to_dict(conn.execute("SELECT * FROM candidates WHERE id = ?", (cid,)).fetchone()), "deduplicated": False}


def _link_source(
    conn: sqlite3.Connection,
    candidate_id: str,
    source_id: str,
    discovery_run_id: str | None,
    url: str,
    note: str | None,
) -> None:
    conn.execute(
        """INSERT INTO candidate_sources
           (id, candidate_id, source_id, discovery_run_id, source_record_url,
            retrieved_at, source_excerpt)
           VALUES (?,?,?,?,?,?,?)""",
        (new_id(), candidate_id, source_id, discovery_run_id, url, utcnow(), note),
    )


def list_candidates(
    conn: sqlite3.Connection,
    workspace_id: str,
    *,
    status: str | None = None,
    category: str | None = None,
    source_id: str | None = None,
    search: str | None = None,
    limit: int = 200,
) -> list[dict]:
    sql = [
        "SELECT c.*, s.name AS source_name,",
        " (SELECT rd.decision FROM review_decisions rd WHERE rd.candidate_id = c.id ORDER BY rd.created_at DESC LIMIT 1) AS review_decision,",
        " (SELECT sub.organizer_status FROM submissions sub WHERE sub.candidate_id = c.id ORDER BY sub.created_at DESC LIMIT 1) AS organizer_status",
        "FROM candidates c",
        "LEFT JOIN candidate_sources cs ON cs.candidate_id = c.id",
        "LEFT JOIN sources s ON s.id = cs.source_id",
        "WHERE c.workspace_id = ?",
    ]
    params: list = [workspace_id]
    if status:
        sql.append("AND c.lifecycle_status = ?")
        params.append(status)
    if category:
        sql.append("AND c.category = ?")
        params.append(category)
    if source_id:
        sql.append("AND cs.source_id = ?")
        params.append(source_id)
    if search:
        sql.append("AND (c.original_url LIKE ? OR c.hostname LIKE ?)")
        params.extend([f"%{search}%", f"%{search}%"])
    sql.append("GROUP BY c.id ORDER BY c.created_at DESC LIMIT ?")
    params.append(limit)
    rows = conn.execute(" ".join(sql), params).fetchall()
    return rows_to_dicts(rows)


def get_candidate(conn: sqlite3.Connection, workspace_id: str, candidate_id: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM candidates WHERE workspace_id = ? AND id = ?",
        (workspace_id, candidate_id),
    ).fetchone()
    return row_to_dict(row)


def set_lifecycle(conn: sqlite3.Connection, candidate_id: str, status: str, category: str | None = None) -> None:
    now = utcnow()
    if category is not None:
        conn.execute(
            "UPDATE candidates SET lifecycle_status = ?, category = ?, updated_at = ? WHERE id = ?",
            (status, category, now, candidate_id),
        )
    else:
        conn.execute(
            "UPDATE candidates SET lifecycle_status = ?, updated_at = ? WHERE id = ?",
            (status, now, candidate_id),
        )


def candidate_bundle(conn: sqlite3.Connection, workspace_id: str, candidate_id: str) -> dict | None:
    cand = get_candidate(conn, workspace_id, candidate_id)
    if not cand:
        return None
    sources = rows_to_dicts(
        conn.execute(
            """SELECT cs.*, s.name AS source_name, s.source_type, s.coverage_description
               FROM candidate_sources cs LEFT JOIN sources s ON s.id = cs.source_id
               WHERE cs.candidate_id = ? ORDER BY cs.retrieved_at DESC""",
            (candidate_id,),
        ).fetchall()
    )
    observations = rows_to_dicts(
        conn.execute(
            "SELECT * FROM observations WHERE candidate_id = ? ORDER BY observed_at DESC",
            (candidate_id,),
        ).fetchall()
    )
    evidence = rows_to_dicts(
        conn.execute(
            "SELECT * FROM evidence WHERE candidate_id = ? ORDER BY captured_at DESC",
            (candidate_id,),
        ).fetchall()
    )
    classifications = rows_to_dicts(
        conn.execute(
            "SELECT * FROM classifications WHERE candidate_id = ? ORDER BY created_at DESC",
            (candidate_id,),
        ).fetchall()
    )
    reviews = rows_to_dicts(
        conn.execute(
            "SELECT * FROM review_decisions WHERE candidate_id = ? ORDER BY created_at DESC",
            (candidate_id,),
        ).fetchall()
    )
    submissions = rows_to_dicts(
        conn.execute(
            "SELECT * FROM submissions WHERE candidate_id = ? ORDER BY created_at DESC",
            (candidate_id,),
        ).fetchall()
    )
    return {
        "candidate": cand,
        "sources": sources,
        "observations": observations,
        "evidence": evidence,
        "classifications": classifications,
        "reviews": reviews,
        "submissions": submissions,
    }
