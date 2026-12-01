"""Per-workspace AI provider settings, stored encrypted at rest.

Users enter a base URL, model, and token in the UI. The token is encrypted with a
key derived from ``AI_CONFIG_KEY`` (falling back to ``SESSION_SECRET``) and is
never returned to the client. Environment variables remain a valid fallback.
"""
from __future__ import annotations

import base64
import hashlib
import sqlite3

from cryptography.fernet import Fernet, InvalidToken

from ..config import get_settings
from ..db import utcnow


def _fernet() -> Fernet:
    key = get_settings().ai_config_key.encode("utf-8")
    digest = hashlib.sha256(key).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_secret(value: str | None) -> str:
    if not value:
        return ""
    try:
        return _fernet().decrypt(value.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return ""


def get_workspace_ai_settings(conn: sqlite3.Connection, workspace_id: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM workspace_ai_settings WHERE workspace_id = ?", (workspace_id,)
    ).fetchone()
    if not row:
        return None
    return {
        "provider": row["provider"],
        "base_url": row["base_url"],
        "model": row["model"],
        "api_key": decrypt_secret(row["api_key_enc"]),
        "enabled": bool(row["enabled"]),
        "updated_at": row["updated_at"],
    }


def save_workspace_ai_settings(
    conn: sqlite3.Connection,
    workspace_id: str,
    *,
    provider: str,
    base_url: str,
    model: str,
    api_key: str | None,
    enabled: bool,
) -> dict:
    existing = conn.execute(
        "SELECT api_key_enc FROM workspace_ai_settings WHERE workspace_id = ?", (workspace_id,)
    ).fetchone()
    # An empty api_key on update keeps the previously stored token.
    if api_key:
        enc = encrypt_secret(api_key)
    elif existing:
        enc = existing["api_key_enc"]
    else:
        enc = None

    conn.execute(
        """INSERT INTO workspace_ai_settings
           (workspace_id, provider, base_url, model, api_key_enc, enabled, updated_at)
           VALUES (?,?,?,?,?,?,?)
           ON CONFLICT(workspace_id) DO UPDATE SET
             provider=excluded.provider, base_url=excluded.base_url, model=excluded.model,
             api_key_enc=excluded.api_key_enc, enabled=excluded.enabled, updated_at=excluded.updated_at""",
        (
            workspace_id, provider, base_url.rstrip("/"), model, enc,
            1 if enabled else 0, utcnow(),
        ),
    )
    conn.commit()
    return {
        "provider": provider,
        "base_url": base_url,
        "model": model,
        "enabled": enabled,
        "has_api_key": bool(enc),
        "updated_at": utcnow(),
    }


def masked_status(conn: sqlite3.Connection, workspace_id: str) -> dict:
    settings = get_settings()
    ws_cfg = get_workspace_ai_settings(conn, workspace_id)
    if ws_cfg and ws_cfg["api_key"]:
        return {
            "source": "workspace",
            "enabled": ws_cfg["enabled"],
            "provider": ws_cfg["provider"],
            "base_url": ws_cfg["base_url"],
            "model": ws_cfg["model"],
            "has_api_key": True,
            "api_key_masked": "••••••••",
        }
    return {
        "source": "environment" if settings.ai_api_key else "none",
        "enabled": settings.ai_enabled,
        "provider": settings.ai_provider,
        "base_url": settings.ai_base_url,
        "model": settings.ai_model,
        "has_api_key": settings.ai_enabled,
        "api_key_masked": "••••••••" if settings.ai_enabled else "",
    }
