"""Reachability check from Indonesian networks (check-host.net Jakarta nodes).

Our server sits outside Indonesia, and some illegal sites refuse foreign visitors
or show them different content. This asks two Jakarta probe nodes to fetch the
URL. Note: those nodes are in data centers and are NOT behind ISP DNS filtering,
so "blocked by ISPs" still comes from the TrustPositif list; this check answers
"is the site online when visited from Indonesia?".

Only used on demand (one URL at a time) to stay polite to the free service.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time

import httpx

from ..db import utcnow

API = os.getenv("ID_PROBE_API", "https://check-host.net")
NODES = ("id1.node.check-host.net", "id2.node.check-host.net")
HEADERS = {"Accept": "application/json", "User-Agent": "CidukDewa/0.1 (reachability check)"}


class ProbeError(RuntimeError):
    pass


def enabled() -> bool:
    return os.getenv("ID_PROBE_ENABLED", "1").strip().lower() not in {"0", "false", "no", "off"}


def _summarize(raw: dict) -> dict:
    nodes: dict = {}
    for node, value in (raw or {}).items():
        if not value or not isinstance(value, list) or not value[0]:
            nodes[node] = {"ok": None}
            continue
        row = value[0]
        ok = bool(row[0]) if isinstance(row, list) and row else False
        nodes[node] = {
            "ok": ok,
            "seconds": round(float(row[1]), 2) if ok and len(row) > 1 and row[1] is not None else None,
            "message": row[2] if len(row) > 2 else None,
            "http_status": row[3] if len(row) > 3 else None,
            "ip": row[4] if len(row) > 4 else None,
        }
    answered = [n for n in nodes.values() if n.get("ok") is not None]
    if not answered:
        status = "pending"
    elif any(n["ok"] and str(n.get("http_status") or "").startswith(("2", "3")) for n in answered):
        status = "reachable"
    elif any(n["ok"] for n in answered):
        status = "error_page"
    else:
        status = "unreachable"
    return {"status": status, "nodes": nodes}


def probe(url: str, *, wait_seconds: float = 20.0, client: httpx.Client | None = None) -> dict:
    own = client is None
    client = client or httpx.Client(timeout=15, headers=HEADERS)
    try:
        params = [("host", url)] + [("node", n) for n in NODES]
        start = client.get(f"{API}/check-http", params=params)
        start.raise_for_status()
        request_id = start.json().get("request_id")
        if not request_id:
            raise ProbeError("check-host tidak memberi request_id")
        deadline = time.monotonic() + wait_seconds
        summary = {"status": "pending", "nodes": {}}
        while time.monotonic() < deadline:
            time.sleep(2.5)
            res = client.get(f"{API}/check-result/{request_id}")
            res.raise_for_status()
            summary = _summarize(res.json())
            if summary["status"] != "pending" and all(v.get("ok") is not None for v in summary["nodes"].values()):
                break
        return summary
    except httpx.HTTPError as exc:
        raise ProbeError(f"Layanan cek Indonesia tidak merespons: {type(exc).__name__}") from exc
    finally:
        if own:
            client.close()


def probe_candidate(conn: sqlite3.Connection, workspace_id: str, candidate_id: str) -> dict:
    row = conn.execute(
        "SELECT original_url FROM candidates WHERE id = ? AND workspace_id = ?",
        (candidate_id, workspace_id),
    ).fetchone()
    if not row:
        raise ProbeError("Kandidat tidak ditemukan")
    if not enabled():
        raise ProbeError("Cek dari Indonesia dinonaktifkan (ID_PROBE_ENABLED=0)")
    summary = probe(row["original_url"])
    conn.execute(
        "UPDATE candidates SET id_probe_status = ?, id_probe_detail = ?, id_probe_at = ? WHERE id = ?",
        (summary["status"], json.dumps(summary["nodes"]), utcnow(), candidate_id),
    )
    conn.commit()
    return summary
