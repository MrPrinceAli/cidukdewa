"""Per-workspace discovery engine settings (encrypted search key at rest)."""
from __future__ import annotations

import json
import sqlite3

from ..config import get_settings
from ..db import utcnow
from .ai_settings import decrypt_secret, encrypt_secret

DEFAULT_ADAPTERS = [
    "mirrors", "subdomains", "sequence", "tldswap", "telegram", "crtsh", "pinjol", "phishing", "investasi", "lowongan", "obat",
    "archive",
    "urlscan", "openphish", "phishdb", "urlhaus", "search", "seed",
]

# Adapters added after a workspace may already have saved its adapter list. They
# are switched on for settings saved before they existed, so upgrades need no UI step.
_ADDED_ADAPTERS = {
    "crtsh": "2026-12-03T12:00:00+00:00",
    "mirrors": "2026-12-03T12:00:00+00:00",
    "sequence": "2026-12-03T18:00:00+00:00",
    "tldswap": "2026-12-04T12:00:00+00:00",
    "archive": "2026-12-04T12:00:00+00:00",
    "urlscan": "2026-12-04T12:00:00+00:00",
    "telegram": "2026-12-04T18:00:00+00:00",
    "subdomains": "2026-12-05T00:00:00+00:00",
    "pinjol": "2026-12-05T00:00:00+00:00",
    "phishing": "2026-12-05T00:00:00+00:00",
    "phishdb": "2026-12-05T00:00:00+00:00",
    "investasi": "2026-12-05T06:00:00+00:00",
    "lowongan": "2026-12-05T06:00:00+00:00",
    "obat": "2026-12-05T06:00:00+00:00",
}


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
        "urlhaus_api_key": s.urlhaus_api_key,
    }


def get_discovery_settings(conn: sqlite3.Connection, workspace_id: str) -> dict:
    defaults = _defaults_from_env()
    row = conn.execute(
        "SELECT * FROM workspace_discovery_settings WHERE workspace_id = ?", (workspace_id,)
    ).fetchone()
    if not row:
        return {**defaults, "source": "environment"}
    adapters = json.loads(row["adapters"]) if row["adapters"] else list(DEFAULT_ADAPTERS)
    for name, introduced_at in _ADDED_ADAPTERS.items():
        if name not in adapters and (row["updated_at"] or "") < introduced_at:
            adapters.append(name)
    return {
        "enabled": bool(row["enabled"]),
        "adapters": adapters,
        "queries": _split(row["queries"]) or defaults["queries"],
        "tlds": _split(row["tlds"]) or defaults["tlds"],
        "seed_urls": _split(row["seed_urls"]),
        "auto_inspect": bool(row["auto_inspect"]),
        "interval_minutes": int(row["interval_minutes"] or 0),
        "search_provider": row["search_provider"] or defaults["search_provider"],
        "search_engine_id": row["search_engine_id"] or defaults["search_engine_id"] or "",
        # Workspace keys win; environment keys remain the fallback.
        "api_key": decrypt_secret(row["search_api_key_enc"]) or defaults["api_key"],
        "urlhaus_api_key": decrypt_secret(row["urlhaus_api_key_enc"]) or defaults["urlhaus_api_key"],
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
    urlhaus_api_key: str | None = None,
) -> dict:
    existing = conn.execute(
        "SELECT search_api_key_enc, urlhaus_api_key_enc FROM workspace_discovery_settings WHERE workspace_id = ?",
        (workspace_id,),
    ).fetchone()
    if api_key:
        enc = encrypt_secret(api_key)
    elif existing:
        enc = existing["search_api_key_enc"]
    else:
        enc = None
    if urlhaus_api_key:
        urlhaus_enc = encrypt_secret(urlhaus_api_key)
    elif existing:
        urlhaus_enc = existing["urlhaus_api_key_enc"]
    else:
        urlhaus_enc = None

    conn.execute(
        """INSERT INTO workspace_discovery_settings
           (workspace_id, enabled, adapters, queries, tlds, seed_urls, auto_inspect,
            interval_minutes, search_provider, search_api_key_enc, search_engine_id,
            urlhaus_api_key_enc, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(workspace_id) DO UPDATE SET
             enabled=excluded.enabled, adapters=excluded.adapters, queries=excluded.queries,
             tlds=excluded.tlds, seed_urls=excluded.seed_urls, auto_inspect=excluded.auto_inspect,
             interval_minutes=excluded.interval_minutes, search_provider=excluded.search_provider,
             search_api_key_enc=excluded.search_api_key_enc, search_engine_id=excluded.search_engine_id,
             urlhaus_api_key_enc=excluded.urlhaus_api_key_enc, updated_at=excluded.updated_at""",
        (
            workspace_id, 1 if enabled else 0, json.dumps([a for a in adapters if a]),
            queries or "", tlds or "", seed_urls or "", 1 if auto_inspect else 0,
            max(0, int(interval_minutes)), search_provider or "serpapi", enc,
            search_engine_id or "", urlhaus_enc, utcnow(),
        ),
    )
    conn.commit()
    return get_discovery_settings(conn, workspace_id)


def masked_status(conn: sqlite3.Connection, workspace_id: str) -> dict:
    cfg = get_discovery_settings(conn, workspace_id)
    cfg = dict(cfg)
    cfg["has_api_key"] = bool(cfg.get("api_key"))
    cfg["api_key_masked"] = "••••••••" if cfg.get("api_key") else ""
    cfg["urlhaus_has_key"] = bool(cfg.get("urlhaus_api_key")) or bool(get_settings().urlhaus_api_key)
    cfg["urlscan_has_key"] = bool(get_settings().urlscan_api_key)
    cfg.pop("api_key", None)
    cfg.pop("urlhaus_api_key", None)
    return cfg
