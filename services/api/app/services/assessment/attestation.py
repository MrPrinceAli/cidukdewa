"""One-time, per-workspace attestation for the assessment module.

The operator records the authorization reference and authorizing person once.
After that, assessments run without repeating the authorization block. The
attestation is workspace-scoped and audit-logged; it can be revoked from the
Settings page, which stops new scans until it is recorded again.
"""
from __future__ import annotations

import sqlite3

from ...db import audit, utcnow


def get(conn: sqlite3.Connection, workspace_id: str) -> dict | None:
    row = conn.execute(
        "SELECT workspace_id, attested_by, authorization_ref, attested_at"
        " FROM workspace_attestations WHERE workspace_id = ?",
        (workspace_id,),
    ).fetchone()
    if not row:
        return None
    data = dict(row)
    data.pop("workspace_id", None)
    return data


def save(
    conn: sqlite3.Connection,
    workspace_id: str,
    actor_id: str,
    *,
    authorization_ref: str,
    authorized_by: str,
) -> dict:
    authorization_ref = authorization_ref.strip()
    authorized_by = authorized_by.strip()
    if len(authorization_ref) < 3:
        raise ValueError("Referensi otorisasi minimal 3 karakter")
    if len(authorized_by) < 2:
        raise ValueError("Nama pemberi otorisasi minimal 2 karakter")
    now = utcnow()
    conn.execute(
        """INSERT INTO workspace_attestations
           (workspace_id, attested_by, authorization_ref, attested_at)
           VALUES (?,?,?,?)
           ON CONFLICT(workspace_id) DO UPDATE SET
             attested_by = excluded.attested_by,
             authorization_ref = excluded.authorization_ref,
             attested_at = excluded.attested_at""",
        (workspace_id, authorized_by, authorization_ref, now),
    )
    audit(
        conn, workspace_id, actor_id, "workspace_attestation", workspace_id,
        "workspace_attestation_saved", {"authorization_ref": authorization_ref},
    )
    conn.commit()
    return {
        "attested_by": authorized_by,
        "authorization_ref": authorization_ref,
        "attested_at": now,
    }


def revoke(conn: sqlite3.Connection, workspace_id: str, actor_id: str) -> None:
    conn.execute("DELETE FROM workspace_attestations WHERE workspace_id = ?", (workspace_id,))
    audit(
        conn, workspace_id, actor_id, "workspace_attestation", workspace_id,
        "workspace_attestation_revoked", {},
    )
    conn.commit()