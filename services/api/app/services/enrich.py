"""Evidence enrichment for VALID candidates: RDAP, ASN, archive permalink, Indonesia probe.

All lookups are public, read-only services:
  RDAP (rdap.org bootstrap)   registrar, registration date, nameservers, abuse contact
  ipinfo.io                   ASN / network owner of the site's IP
  Wayback Machine             "Save Page Now" permalink (falls back to the latest capture)
  check-host.net              reachability from Jakarta nodes (id_probe)

They run one candidate at a time on a background worker so free services are
not hammered. Results are merged into page_facts.
"""
from __future__ import annotations

import os
import queue
import threading
from urllib.parse import quote

import httpx

from ..db import connect, utcnow

UA = "CidukDewa/0.1 (OSINT evidence; public lookups)"
_jobs: queue.Queue[tuple[str, str, bool]] = queue.Queue(maxsize=2000)
_queued: set[str] = set()
_lock = threading.Lock()
_worker: threading.Thread | None = None


def auto_enabled() -> bool:
    return os.getenv("HUNT_AUTO_ENRICH", "1").strip().lower() not in {"0", "false", "no", "off"}


def _vcard(entity: dict, field: str) -> str | None:
    for item in (entity.get("vcardArray") or [None, []])[1]:
        if isinstance(item, list) and len(item) >= 4 and item[0] == field:
            return str(item[3])
    return None


def rdap(domain: str, client: httpx.Client | None = None) -> dict:
    own = client is None
    client = client or httpx.Client(timeout=20, headers={"User-Agent": UA, "Accept": "application/rdap+json"},
                                    follow_redirects=True)
    try:
        resp = client.get(f"https://rdap.org/domain/{quote(domain)}")
        if resp.status_code == 404:
            return {"status": "not_found"}
        resp.raise_for_status()
        data = resp.json()
    finally:
        if own:
            client.close()
    out: dict = {"status": "ok", "source": str(resp.url)}
    for event in data.get("events", []):
        if event.get("eventAction") == "registration":
            out["registered"] = event.get("eventDate")
        if event.get("eventAction") == "expiration":
            out["expires"] = event.get("eventDate")
    out["nameservers"] = sorted({(n.get("ldhName") or "").lower() for n in data.get("nameservers", [])} - {""})
    for entity in data.get("entities", []):
        roles = entity.get("roles") or []
        if "registrar" in roles:
            out["registrar"] = _vcard(entity, "fn") or entity.get("handle")
            for sub in entity.get("entities", []):
                if "abuse" in (sub.get("roles") or []):
                    out["abuse_email"] = _vcard(sub, "email")
                    out["abuse_phone"] = _vcard(sub, "tel")
    out["status_codes"] = data.get("status", [])
    return out


def asn(ip: str, client: httpx.Client | None = None) -> dict:
    token = os.getenv("IPINFO_TOKEN", "").strip()
    own = client is None
    client = client or httpx.Client(timeout=15, headers={"User-Agent": UA})
    try:
        resp = client.get(f"https://ipinfo.io/{quote(ip)}/json", params={"token": token} if token else None)
        resp.raise_for_status()
        data = resp.json()
    finally:
        if own:
            client.close()
    return {"ip": ip, "org": data.get("org"), "country": data.get("country"), "city": data.get("city")}


def archive(url: str, client: httpx.Client | None = None) -> dict:
    """Ask the Wayback Machine to capture the page now; fall back to the newest capture."""
    own = client is None
    client = client or httpx.Client(timeout=90, headers={"User-Agent": UA}, follow_redirects=True)
    try:
        try:
            resp = client.get(f"https://web.archive.org/save/{url}")
            location = resp.headers.get("content-location") or ""
            final = str(resp.url)
            if location.startswith("/web/"):
                return {"permalink": f"https://web.archive.org{location}", "fresh": True, "at": utcnow()}
            if "/web/" in final and resp.status_code < 400:
                return {"permalink": final, "fresh": True, "at": utcnow()}
        except httpx.HTTPError:
            pass
        resp = client.get("https://archive.org/wayback/available", params={"url": url})
        resp.raise_for_status()
        snap = (resp.json().get("archived_snapshots") or {}).get("closest") or {}
        if snap.get("available"):
            return {"permalink": snap.get("url"), "fresh": False, "at": snap.get("timestamp")}
        return {"permalink": None}
    finally:
        if own:
            client.close()


def enrich_candidate(conn, workspace_id: str, candidate_id: str, *, archive_page: bool = True) -> dict:
    from . import fingerprints, id_probe, validity

    cand = conn.execute(
        "SELECT * FROM candidates WHERE id = ? AND workspace_id = ?", (candidate_id, workspace_id)
    ).fetchone()
    if not cand:
        raise ValueError("Kandidat tidak ditemukan")
    facts = fingerprints.load_facts(conn, candidate_id)
    domain = cand["registrable_domain"] or cand["hostname"]
    extra: dict = {}
    try:
        extra["rdap"] = rdap(domain)
    except Exception as exc:  # noqa: BLE001
        extra["rdap"] = {"status": "error", "error": str(exc)[:120]}
    ips = (facts.get("server") or {}).get("ips") or []
    if ips:
        try:
            extra["asn"] = asn(ips[0])
        except Exception as exc:  # noqa: BLE001
            extra["asn"] = {"error": str(exc)[:120]}
    if archive_page:
        try:
            extra["archive"] = archive(facts.get("final_url") or cand["original_url"])
        except Exception as exc:  # noqa: BLE001
            extra["archive"] = {"permalink": None, "error": str(exc)[:120]}
    extra["enriched_at"] = utcnow()
    fingerprints.merge_facts(conn, workspace_id, candidate_id, extra)
    nameservers = (extra.get("rdap") or {}).get("nameservers") or []
    if nameservers:
        # NS pair: a weak infrastructure signal (never links domains on its own).
        conn.execute(
            "INSERT OR IGNORE INTO fingerprints (id, workspace_id, candidate_id, domain, kind, value, signal_class,"
            " weak, observed_at) VALUES (lower(hex(randomblob(16))),?,?,?,?,?,?,?,?)",
            (workspace_id, candidate_id, domain, "ns_pair", ",".join(nameservers[:4]), "infra", 1, utcnow()),
        )
    conn.commit()
    if id_probe.enabled() and os.getenv("HUNT_AUTO_PROBE", "1").strip().lower() not in {"0", "false", "no", "off"}:
        try:
            id_probe.probe_candidate(conn, workspace_id, candidate_id)
            validity.refresh(conn, candidate_id)
            conn.commit()
        except Exception:  # noqa: BLE001
            pass
    return extra


def enqueue(workspace_id: str, candidate_id: str, *, force: bool = False) -> bool:
    if not force and not auto_enabled():
        return False
    with _lock:
        if candidate_id in _queued:
            return False
        _queued.add(candidate_id)
    _ensure_worker()
    try:
        _jobs.put_nowait((workspace_id, candidate_id, True))
        return True
    except queue.Full:
        with _lock:
            _queued.discard(candidate_id)
        return False


def _ensure_worker() -> None:
    global _worker
    with _lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_run, daemon=True, name="hunt-enrich")
            _worker.start()


def _run() -> None:
    conn = connect()
    try:
        while True:
            workspace_id, candidate_id, archive_page = _jobs.get()
            try:
                enrich_candidate(conn, workspace_id, candidate_id, archive_page=archive_page)
            except Exception:  # noqa: BLE001
                pass
            finally:
                with _lock:
                    _queued.discard(candidate_id)
                _jobs.task_done()
    finally:
        conn.close()
