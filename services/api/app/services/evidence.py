"""Private evidence storage (mirrors Supabase Storage for the local MVP).

Evidence files are written to a private directory keyed by candidate ID, and
their SHA-256 hash is recorded. Files are never served through public URLs; the
app streams them only through authenticated routes.
"""
from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

from ..config import get_settings
from ..db import new_id, utcnow


def _evidence_root() -> Path:
    root = get_settings().evidence_dir
    root.mkdir(parents=True, exist_ok=True)
    return root


def store_bytes(
    conn: sqlite3.Connection,
    candidate_id: str,
    evidence_type: str,
    data: bytes,
    mime_type: str,
    description: str | None = None,
    observation_id: str | None = None,
    suffix: str = "",
) -> dict:
    root = _evidence_root()
    cdir = root / candidate_id
    cdir.mkdir(parents=True, exist_ok=True)

    digest = hashlib.sha256(data).hexdigest()
    fname = f"{digest[:16]}{suffix}"
    path = cdir / fname
    if not path.exists():
        path.write_bytes(data)

    rel_path = str(path.relative_to(root))
    evidence_id = new_id()
    now = utcnow()
    conn.execute(
        """INSERT INTO evidence
           (id, candidate_id, observation_id, evidence_type, storage_path, sha256,
            mime_type, byte_size, captured_at, description, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (
            evidence_id, candidate_id, observation_id, evidence_type, rel_path, digest,
            mime_type, len(data), now, description, now,
        ),
    )
    return {
        "id": evidence_id,
        "candidate_id": candidate_id,
        "observation_id": observation_id,
        "evidence_type": evidence_type,
        "storage_path": rel_path,
        "sha256": digest,
        "mime_type": mime_type,
        "byte_size": len(data),
        "captured_at": now,
    }


def resolve_private_path(storage_path: str) -> Path:
    """Resolve an evidence storage path, refusing path traversal."""
    root = _evidence_root().resolve()
    target = (root / storage_path).resolve()
    if not str(target).startswith(str(root)):
        raise ValueError("Path evidence tidak valid")
    return target
