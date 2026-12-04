"""One-click hunt: "find me N valid sites of these kinds" (Discovery page).

The analyst picks a scope (all sites, or government & education sites), the
categories (judol, illegal lending, phishing/scams) and how many VALID sites they
want. A background job runs scan rounds with the matching hunters, inspects what
they find (strongest first) and stops when the target is reached, the time limit
passes, or the hunters run dry. Everything found lands in the candidate list;
VALID ones wait in Verify. One job per workspace at a time.
"""
from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from ..db import connect, utcnow

CATEGORIES = {
    "judol": {
        "signal": {"ONLINE_GAMBLING"},
        "adapters": ["mirrors", "subdomains", "sequence", "tldswap", "telegram", "crtsh", "archive", "urlscan", "search"],
        "words": ["slot gacor", "togel", "judi online", "maxwin", "rtp slot", "situs slot"],
    },
    "pinjol": {
        "signal": {"ILLEGAL_FINANCIAL_SERVICE_SUSPECTED"},
        "adapters": ["pinjol", "search"],
        "words": ["pinjaman online cair tanpa jaminan", "pinjol cepat cair modal ktp", "pinjaman dana tunai tanpa bi checking"],
    },
    "scam": {
        "signal": {"PHISHING", "DIGITAL_SCAM"},
        "adapters": ["phishing", "phishdb", "openphish", "urlhaus", "search"],
        "words": ["klaim saldo dana kaget", "verifikasi akun bank diblokir", "undian berhadiah resmi"],
    },
    "investasi": {
        "signal": {"ILLEGAL_INVESTMENT"},
        "adapters": ["investasi", "search"],
        "words": ["investasi profit harian pasti", "robot trading profit per hari", "jaminan profit investasi"],
    },
    "lowongan": {
        "signal": {"JOB_SCAM"},
        "adapters": ["lowongan", "search"],
        "words": ["kerja online dibayar per tugas", "like video dibayar per hari", "komisi per tugas harian"],
    },
    "obat": {
        "signal": {"ILLEGAL_DRUGS"},
        "adapters": ["obat", "search"],
        "words": ["jual cytotec asli", "obat aborsi cod", "jual obat penggugur kandungan"],
    },
}
GOV_ADAPTERS = {"archive", "search", "phishdb", "openphish", "urlhaus", "urlscan"}
GOV_SUFFIXES = ["go.id", "ac.id", "sch.id", "desa.id", "or.id"]
MAX_TARGET = 500

_jobs: dict[str, dict] = {}
_lock = threading.Lock()


class HuntError(ValueError):
    pass


def _plan(scope: str, categories: list[str]) -> tuple[list[str], list[str], set[str]]:
    adapters: list[str] = []
    queries: list[str] = []
    signals: set[str] = set()
    for cat in categories:
        spec = CATEGORIES[cat]
        signals |= spec["signal"]
        adapters += [a for a in spec["adapters"] if a not in adapters]
        if scope == "gov":
            queries += [f"{w} site:{suffix}" for w in spec["words"] for suffix in GOV_SUFFIXES]
        else:
            queries += spec["words"]
    if scope == "gov":
        adapters = [a for a in adapters if a in GOV_ADAPTERS]
    return adapters, queries, signals


def status(workspace_id: str) -> dict | None:
    job = _jobs.get(workspace_id)
    return {k: v for k, v in job.items() if not k.startswith("_")} if job else None


def stop(workspace_id: str) -> dict | None:
    job = _jobs.get(workspace_id)
    if job and job["state"] == "running":
        job["_stop"] = True
        job["state"] = "stopping"
        _log(job, "berhenti setelah sumber yang sedang jalan selesai...")
    return status(workspace_id)


def start(workspace_id: str, user_id: str | None, scope: str, categories: list[str], target: int) -> dict:
    if scope not in {"all", "gov"}:
        raise HuntError("Target harus 'all' atau 'gov'")
    categories = [c for c in dict.fromkeys(categories) if c in CATEGORIES]
    if not categories:
        raise HuntError("Pilih minimal satu kategori")
    target = max(1, min(int(target or 0), MAX_TARGET))
    with _lock:
        current = _jobs.get(workspace_id)
        if current and current["state"] in {"running", "stopping"}:
            raise HuntError("Perburuan masih berjalan. Hentikan dulu atau tunggu selesai.")
        adapters, queries, signals = _plan(scope, categories)
        job = {
            "state": "running", "scope": scope, "categories": categories, "target": target,
            "started_at": utcnow(), "finished_at": None, "round": 0, "candidates": 0, "inspected": 0,
            "valid": 0, "found": [], "log": [], "reason": None,
            "_adapters": adapters, "_queries": queries, "_signals": signals, "_stop": False,
        }
        _jobs[workspace_id] = job
    threading.Thread(target=_run, args=(workspace_id, user_id, job), daemon=True, name="hunt-job").start()
    return status(workspace_id) or {}


def _log(job: dict, text: str) -> None:
    job["log"] = (job["log"] + [f"{time.strftime('%H:%M:%S')} {text}"])[-40:]


def _inspect_one(workspace_id: str, candidate_id: str) -> dict | None:
    from . import inspection

    conn = connect()
    try:
        inspection.inspect_candidate(conn, workspace_id, candidate_id)
        row = conn.execute(
            "SELECT id, hostname, original_url, validity, signal_category, signal_score FROM candidates WHERE id = ?",
            (candidate_id,),
        ).fetchone()
        return dict(row) if row else None
    except Exception:  # noqa: BLE001 - one bad site must not stop the hunt
        return None
    finally:
        conn.close()


def _run(workspace_id: str, user_id: str | None, job: dict) -> None:
    from . import discovery_engine

    deadline = time.monotonic() + 60 * float(os.getenv("HUNT_JOB_MAX_MINUTES", "20"))
    per_round = int(os.getenv("HUNT_JOB_INSPECT_PER_ROUND", "60"))
    dry_rounds = 0
    conn = connect()
    try:
        while True:
            if job["_stop"]:
                job["reason"] = "dihentikan"
                break
            if job["valid"] >= job["target"]:
                job["reason"] = "target tercapai"
                break
            if time.monotonic() > deadline:
                job["reason"] = "batas waktu habis"
                break
            if dry_rounds >= 3:
                job["reason"] = "sumber sedang kering, coba lagi nanti"
                break
            job["round"] += 1
            _log(job, f"putaran {job['round']}: {len(job['_adapters'])} sumber mulai mencari...")

            def progress(adapter: str, found: int, error: str | None) -> None:
                _log(job, f"  {adapter}: " + (f"gagal ({error[:60]})" if error else f"{found} temuan"))

            result = discovery_engine.run_scan(
                conn, workspace_id, user_id, overrides={
                    "adapters": job["_adapters"], "queries": job["_queries"], "auto_inspect": False,
                    "max_items": 200, "only_institutions": job["scope"] == "gov", "on_progress": progress,
                }, trigger="hunt",
            )
            ids = result.get("created_ids", [])
            job["candidates"] += len(ids)
            errors = [k for k, v in result.get("stats", {}).items() if isinstance(v, dict) and v.get("error")]
            _log(job, f"putaran {job['round']}: {len(ids)} kandidat baru"
                      + (f" (sumber error: {', '.join(errors)})" if errors else ""))
            if not ids:
                dry_rounds += 1
                continue
            dry_rounds = 0
            _log(job, f"mengecek {min(len(ids), per_round)} kandidat terkuat...")
            marks = ",".join("?" * len(ids))
            ranked = [r["id"] for r in conn.execute(
                f"SELECT id FROM candidates WHERE id IN ({marks}) ORDER BY signal_score DESC", ids
            ).fetchall()][:per_round]
            with ThreadPoolExecutor(max_workers=6) as pool:
                for row in pool.map(lambda cid: _inspect_one(workspace_id, cid), ranked):
                    job["inspected"] += 1
                    if row and row["validity"] == "VALID" and row["signal_category"] in job["_signals"]:
                        job["valid"] += 1
                        job["found"] = (job["found"] + [{
                            "candidate_id": row["id"], "hostname": row["hostname"],
                            "category": row["signal_category"], "score": row["signal_score"],
                        }])[-MAX_TARGET:]
                        _log(job, f"VALID: {row['hostname']}")
                    if job["_stop"]:
                        break
    except Exception as exc:  # noqa: BLE001
        job["reason"] = f"error: {str(exc)[:120]}"
    finally:
        conn.close()
        job["state"] = "done"
        job["finished_at"] = utcnow()
        _log(job, f"selesai: {job['valid']}/{job['target']} valid ({job['reason']})")
