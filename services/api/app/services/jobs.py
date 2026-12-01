"""Postgres/SQLite-backed job records.

The MVP records jobs and processes them inline from the request (bounded, passive
work) so the demo is immediately usable. The same ``jobs`` table is polled by the
isolated worker in production (see docs/implementation-plan.md); this module keeps
job status/attempts semantics identical to the queue design.
"""
from __future__ import annotations

import json
import sqlite3

from ..db import new_id, utcnow


def enqueue(conn: sqlite3.Connection, workspace_id: str, job_type: str, payload: dict) -> str:
    job_id = new_id()
    now = utcnow()
    conn.execute(
        """INSERT INTO jobs (id, workspace_id, job_type, payload, status, attempts,
           max_attempts, run_after, created_at, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (job_id, workspace_id, job_type, json.dumps(payload), "queued", 0, 3, now, now, now),
    )
    conn.commit()
    return job_id


def mark_running(conn: sqlite3.Connection, job_id: str, worker: str = "inline") -> None:
    conn.execute(
        "UPDATE jobs SET status='running', locked_at=?, locked_by=?, attempts=attempts+1, updated_at=? WHERE id=?",
        (utcnow(), worker, utcnow(), job_id),
    )
    conn.commit()


def mark_finished(conn: sqlite3.Connection, job_id: str, ok: bool, error: str | None = None) -> None:
    conn.execute(
        "UPDATE jobs SET status=?, last_error=?, locked_at=NULL, locked_by=NULL, updated_at=? WHERE id=?",
        ("succeeded" if ok else "failed", error, utcnow(), job_id),
    )
    conn.commit()
