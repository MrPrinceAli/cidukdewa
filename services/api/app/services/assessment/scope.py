"""Fail-closed authorization scope for the assessment module.

A scan target is accepted only when its hostname is covered by an *active*
engagement: status ``active``, the current time inside ``valid_from..valid_to``,
and the host matching one of the engagement's registered targets. There is no
implicit scope and nothing is imported from Discovery or Candidates; the analyst
must register each authorized target explicitly.

Every allow/deny decision is written to ``audit_events`` so the authorization
check itself is auditable.
"""
from __future__ import annotations

import ipaddress
import json
import re
import sqlite3
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from ...db import audit, new_id, utcnow

MAX_TARGETS = 50
_DOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$")


class ScopeError(ValueError):
    """Invalid engagement data."""


class ScopeViolation(ScopeError):
    """Target is not covered by an active engagement."""


def normalize_host(value: str) -> str:
    """Return a bare lowercase hostname from a URL or host string."""
    raw = str(value or "").strip().lower()
    if not raw:
        raise ScopeError("Target kosong")
    if "://" in raw:
        try:
            host = (urlsplit(raw).hostname or "").strip().lower()
        except ValueError as exc:
            raise ScopeError(f"Target tidak valid: {value}") from exc
    else:
        candidate = raw.split("/", 1)[0].split("?", 1)[0].rsplit("@", 1)[-1]
        try:
            ipaddress.ip_address(candidate.strip("[]"))
            return candidate.strip("[]").lower()
        except ValueError:
            pass
        host = candidate
        if host.startswith("[") and "]" in host:
            host = host[1 : host.index("]")]
        elif ":" in host:
            host = host.split(":", 1)[0]
    host = host.strip().strip(".")
    if not host:
        raise ScopeError(f"Target tidak valid: {value}")
    try:
        ipaddress.ip_address(host)
        return host
    except ValueError:
        pass
    if "." not in host or not _DOMAIN_RE.match(host):
        raise ScopeError(f"Target harus berupa domain atau IP publik: {value}")
    return host


def parse_targets(value: list[str] | str | None) -> list[str]:
    """Normalize a target list. Accepts a list or a newline/comma-separated string.

    ``example.com`` covers the apex and its subdomains. ``*.example.com`` covers
    subdomains only. IP addresses must match exactly.
    """
    if value is None:
        entries: list[str] = []
    elif isinstance(value, str):
        entries = [item.strip() for item in value.replace("\n", ",").split(",")]
    else:
        entries = [str(item).strip() for item in value]
    cleaned: list[str] = []
    for entry in entries:
        if not entry:
            continue
        if entry.startswith("*."):
            host = normalize_host(entry[2:])
            target = f"*.{host}"
        else:
            target = normalize_host(entry)
        if target not in cleaned:
            cleaned.append(target)
    if not cleaned:
        raise ScopeError("Minimal satu target harus didaftarkan")
    if len(cleaned) > MAX_TARGETS:
        raise ScopeError(f"Maksimal {MAX_TARGETS} target per engagement")
    return cleaned


def host_matches(entry: str, host: str) -> bool:
    host = host.strip().lower().strip(".")
    if entry.startswith("*."):
        suffix = entry[2:]
        return host.endswith("." + suffix)
    return host == entry or host.endswith("." + entry)


def _parse_dt(value: str, *, end_of_day: bool = False) -> datetime:
    raw = str(value or "").strip()
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ScopeError(f"Tanggal tidak valid: {value}") from exc
    if len(raw) == 10 and end_of_day:
        dt = dt.replace(hour=23, minute=59, second=59)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _now(at: datetime | None = None) -> datetime:
    return (at or datetime.now(UTC)).astimezone(UTC)


def engagement_state(row: sqlite3.Row | dict, at: datetime | None = None) -> str:
    status = row["status"]
    if status == "revoked":
        return "revoked"
    now = _now(at)
    try:
        start = _parse_dt(row["valid_from"])
        end = _parse_dt(row["valid_to"], end_of_day=True)
    except ScopeError:
        return "expired"
    if now < start:
        return "scheduled"
    if now > end:
        return "expired"
    return "active"


def _targets(row: sqlite3.Row | dict) -> list[str]:
    try:
        parsed = json.loads(row["targets"] or "[]")
    except (TypeError, ValueError):
        return []
    return [str(item) for item in parsed]


def public_engagement(row: sqlite3.Row | dict) -> dict:
    data = dict(row)
    data["targets"] = _targets(row)
    data["state"] = engagement_state(row)
    data.pop("workspace_id", None)
    return data


def create_engagement(
    conn: sqlite3.Connection,
    workspace_id: str,
    created_by: str,
    payload: dict,
) -> dict:
    name = str(payload.get("name", "")).strip()
    authorization_ref = str(payload.get("authorization_ref", "")).strip()
    authorized_by = str(payload.get("authorized_by", "")).strip()
    if len(name) < 2:
        raise ScopeError("Nama engagement minimal 2 karakter")
    if len(authorization_ref) < 3:
        raise ScopeError("Referensi otorisasi wajib diisi (nomor surat / tiket / kontrak)")
    if len(authorized_by) < 2:
        raise ScopeError("Nama pemberi otorisasi wajib diisi")
    targets = parse_targets(payload.get("targets"))

    valid_from_raw = str(payload.get("valid_from") or datetime.now(UTC).date().isoformat()).strip()
    default_to = (datetime.now(UTC) + timedelta(days=30)).date().isoformat()
    valid_to_raw = str(payload.get("valid_to") or default_to).strip()
    start = _parse_dt(valid_from_raw)
    end = _parse_dt(valid_to_raw, end_of_day=True)
    if end <= start:
        raise ScopeError("valid_to harus setelah valid_from")

    row_id = new_id()
    now = utcnow()
    conn.execute(
        """INSERT INTO assessment_engagements
           (id, workspace_id, name, organization, authorization_ref, authorized_by,
            scope_note, targets, profile, valid_from, valid_to, status, created_by,
            created_at, revoked_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL)""",
        (
            row_id,
            workspace_id,
            name,
            str(payload.get("organization", "")).strip(),
            authorization_ref,
            authorized_by,
            str(payload.get("scope_note", "")).strip(),
            json.dumps(targets),
            "safe",
            start.isoformat(),
            end.isoformat(),
            "active",
            created_by,
            now,
        ),
    )
    audit(
        conn,
        workspace_id,
        created_by,
        "assessment_engagement",
        row_id,
        "assessment_engagement_created",
        {"authorization_ref": authorization_ref, "targets": targets,
         "valid_from": start.isoformat(), "valid_to": end.isoformat()},
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM assessment_engagements WHERE id = ? AND workspace_id = ?",
        (row_id, workspace_id),
    ).fetchone()
    return public_engagement(row)


def list_engagements(conn: sqlite3.Connection, workspace_id: str) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM assessment_engagements WHERE workspace_id = ? ORDER BY created_at DESC",
        (workspace_id,),
    ).fetchall()
    return [public_engagement(row) for row in rows]


def get_engagement(conn: sqlite3.Connection, workspace_id: str, engagement_id: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM assessment_engagements WHERE id = ? AND workspace_id = ?",
        (engagement_id, workspace_id),
    ).fetchone()
    return public_engagement(row) if row else None


def revoke_engagement(
    conn: sqlite3.Connection, workspace_id: str, engagement_id: str, actor_id: str
) -> dict | None:
    row = conn.execute(
        "SELECT * FROM assessment_engagements WHERE id = ? AND workspace_id = ?",
        (engagement_id, workspace_id),
    ).fetchone()
    if not row:
        return None
    conn.execute(
        "UPDATE assessment_engagements SET status = 'revoked', revoked_at = ? WHERE id = ?",
        (utcnow(), engagement_id),
    )
    audit(
        conn, workspace_id, actor_id, "assessment_engagement", engagement_id,
        "assessment_engagement_revoked", {},
    )
    conn.commit()
    return get_engagement(conn, workspace_id, engagement_id)


def active_engagement(
    conn: sqlite3.Connection,
    workspace_id: str,
    host: str,
    at: datetime | None = None,
) -> dict | None:
    rows = conn.execute(
        "SELECT * FROM assessment_engagements WHERE workspace_id = ? AND status = 'active'"
        " ORDER BY created_at DESC",
        (workspace_id,),
    ).fetchall()
    for row in rows:
        if engagement_state(row, at) != "active":
            continue
        if any(host_matches(target, host) for target in _targets(row)):
            return public_engagement(row)
    return None


def authorize_target(
    conn: sqlite3.Connection,
    workspace_id: str,
    target: str,
    *,
    actor_id: str | None = None,
    scan_id: str | None = None,
) -> dict:
    """Return the covering engagement or raise :class:`ScopeViolation`.

    This is the single gate every assessment request depends on.
    """
    host = normalize_host(target)
    engagement = active_engagement(conn, workspace_id, host)
    details = {"host": host, "scan_id": scan_id}
    if engagement is None:
        audit(
            conn, workspace_id, actor_id, "assessment_target", host,
            "assessment_scope_blocked", details,
        )
        # Persist the denial even though the caller will raise and close.
        conn.commit()
        raise ScopeViolation(
            f"Target {host} tidak tercakup engagement aktif. Daftarkan engagement "
            "dengan referensi otorisasi dan tanggal berlaku sebelum menguji."
        )
    audit(
        conn, workspace_id, actor_id, "assessment_target", host,
        "assessment_scope_allowed",
        {**details, "engagement_id": engagement["id"]},
    )
    return engagement


def is_host_covered(engagement: dict, host: str) -> bool:
    try:
        clean = normalize_host(host)
    except ScopeError:
        return False
    return any(host_matches(target, clean) for target in engagement.get("targets", []))