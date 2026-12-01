"""Discovery runs and CSV/manual import."""
from __future__ import annotations

import csv
import io
import sqlite3

from ..db import audit, new_id, utcnow
from .candidates import IntakeError, add_candidate

MAX_IMPORT_ROWS = 5000


def create_discovery_run(conn: sqlite3.Connection, workspace_id: str, source_id: str | None) -> str:
    run_id = new_id()
    conn.execute(
        "INSERT INTO discovery_runs (id, workspace_id, source_id, status, started_at, items_found)"
        " VALUES (?,?,?,?,?,?)",
        (run_id, workspace_id, source_id, "running", utcnow(), 0),
    )
    conn.commit()
    return run_id


def complete_discovery_run(
    conn: sqlite3.Connection, run_id: str, status: str, items_found: int, error: str | None = None
) -> None:
    conn.execute(
        "UPDATE discovery_runs SET status = ?, completed_at = ?, items_found = ?, error_summary = ? WHERE id = ?",
        (status, utcnow(), items_found, error, run_id),
    )
    conn.commit()


def parse_csv_urls(csv_text: str) -> list[str]:
    """Extract URLs from a CSV. Uses the first column, or a 'url' named column."""
    if not csv_text or not csv_text.strip():
        return []
    reader = csv.reader(io.StringIO(csv_text))
    rows = list(reader)
    if not rows:
        return []

    header = [c.strip().lower() for c in rows[0]]
    col = 0
    start = 0
    if "url" in header:
        col = header.index("url")
        start = 1

    urls: list[str] = []
    for row in rows[start : start + MAX_IMPORT_ROWS]:
        if not row:
            continue
        value = row[col].strip() if col < len(row) else ""
        if value:
            urls.append(value)
    return urls


def import_urls(
    conn: sqlite3.Connection,
    workspace_id: str,
    user_id: str | None,
    urls: list[str],
    source_id: str | None,
    csv_text: str | None = None,
) -> dict:
    """Import a batch of URLs with provenance. Returns a summary."""
    collected: list[str] = list(urls or [])
    if csv_text:
        collected.extend(parse_csv_urls(csv_text))

    # De-duplicate within the batch, preserving order.
    seen: set[str] = set()
    unique: list[str] = []
    for u in collected:
        u = u.strip()
        if u and u not in seen:
            seen.add(u)
            unique.append(u)

    run_id = create_discovery_run(conn, workspace_id, source_id)
    accepted: list[str] = []
    rejected: list[dict] = []
    duplicates = 0

    for url in unique:
        try:
            result = add_candidate(
                conn, workspace_id, user_id, url, source_id=source_id, discovery_run_id=run_id
            )
        except IntakeError as exc:
            rejected.append({"url": url, "reason": str(exc)})
            continue
        accepted.append(result["id"])
        if result.get("deduplicated"):
            duplicates += 1

    complete_discovery_run(conn, run_id, "completed", len(accepted))
    audit(
        conn, workspace_id, user_id, "discovery_run", run_id, "completed",
        {"accepted": len(accepted), "rejected": len(rejected), "duplicates": duplicates},
    )
    conn.commit()
    return {
        "run_id": run_id,
        "accepted": len(accepted),
        "rejected": rejected,
        "duplicates": duplicates,
        "candidate_ids": accepted,
    }
