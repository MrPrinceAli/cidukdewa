"""Per-workspace discovery engine settings (encrypted search key at rest)."""
from __future__ import annotations

import json
import sqlite3

from ..config import get_settings
from ..db import utcnow
from .ai_settings import decrypt_secret, encrypt_secret

DEFAULT_ADAPTERS = ["urlhaus", "openphish", "search", "seed"]


def _split(value: str | None) -> list[str]:
    if not value:
        return []
    raw = value.replace("\n", ",")
    return [item.strip() for item in raw.split(",") if item.strip()]


def _defaults_from_env() -> dict:
    s = get_settings()
    return {
        "enabled": s.discovery_enabled,
        "adapters": list(DEFAULT_ADAPTERS),
        "queries": _split(s.discovery_queries),
        "tlds": _split(s.discovery_tlds),
        "seed_urls": _split(s.discovery_seed_urls),
        "auto_inspect": s.discovery_auto_inspect,
        "interval_minutes": s.discovery_interval_minutes,
        "search_provider": s.search_provider,
        "search_engine_id": s.search_engine_id,
        "api_key": s.search_api_key,
    }


def get_discovery_settings(conn: sqlite3.Connection, workspace_id: str) -> dict:
    defaults = _defaults_from_env()
    row = conn.execute(
        "SELECT * FROM workspace_discovery_settings WHERE workspace_id = ?", (workspace_id,)
    ).fetchone()
    if not row:
        return {**defaults, "source": "environment"}
    return {
        "enabled": bool(row["enabled"]),
        "adapters": json.loads(row["adapters"]) if row["adapters"] else list(DEFAULT_ADAPTERS),
        "queries": _split(row["queries"]) or defaults["queries"],
        "tlds": _split(row["tlds"]) or defaults["tlds"],
        "seed_urls": _split(row["seed_urls"]),
        "auto_inspect": bool(row["auto_inspect"]),
        "interval_minutes": int(row["interval_minutes"] or 0),
        "search_provider": row["search_provider"] or defaults["search_provider"],
        "search_engine_id": row["search_engine_id"] or "",
        "api_key": decrypt_secret(row["search_api_key_enc"]),
        "source": "workspace",
    }


def save_discovery_settings(
    conn: sqlite3.Connection,
    workspace_id: str,
    *,
    enabled: bool,
    adapters: list[str],
    queries: str,
    tlds: str,
    seed_urls: str,
    auto_inspect: bool,
    interval_minutes: int,
    search_provider: str,
    search_engine_id: str,
    api_key: str | None,
) -> dict:
    existing = conn.execute(
        "SELECT search_api_key_enc FROM workspace_discovery_settings WHERE workspace_id = ?",
        (workspace_id,),
    ).fetchone()
    if api_key:
        enc = encrypt_secret(api_key)
    elif existing:
        enc = existing["search_api_key_enc"]
    else:
        enc = None

    conn.execute(
        """INSERT INTO workspace_discovery_settings
           (workspace_id, enabled, adapters, queries, tlds, seed_urls, auto_inspect,
            interval_minutes, search_provider, search_api_key_enc, search_engine_id, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(workspace_id) DO UPDATE SET
             enabled=excluded.enabled, adapters=excluded.adapters, queries=excluded.queries,
             tlds=excluded.tlds, seed_urls=excluded.seed_urls, auto_inspect=excluded.auto_inspect,
             interval_minutes=excluded.interval_minutes, search_provider=excluded.search_provider,
             search_api_key_enc=excluded.search_api_key_enc, search_engine_id=excluded.search_engine_id,
             updated_at=excluded.updated_at""",
        (
            workspace_id, 1 if enabled else 0, json.dumps([a for a in adapters if a]),
            queries or "", tlds or "", seed_urls or "", 1 if auto_inspect else 0,
            max(0, int(interval_minutes)), search_provider or "serpapi", enc,
            search_engine_id or "", utcnow(),
        ),
    )
    conn.commit()
    return get_discovery_settings(conn, workspace_id)


def masked_status(conn: sqlite3.Connection, workspace_id: str) -> dict:
    cfg = get_discovery_settings(conn, workspace_id)
    cfg = dict(cfg)
    cfg["has_api_key"] = bool(cfg.get("api_key"))
    cfg["api_key_masked"] = "••••••••" if cfg.get("api_key") else ""
    cfg["urlhaus_has_key"] = bool(get_settings().urlhaus_api_key)
    cfg.pop("api_key", None)
    return cfg
