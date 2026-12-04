"""Background AI pre-labelling of freshly inspected candidates.

Runs the normal (schema-validated, evidence-citing) AI analysis for inspected
candidates whose keyword score is high enough, one at a time on a single worker
thread. The label only re-orders the verification queue (likely-benign sites
sink to the bottom); the analyst still decides every candidate.
"""
from __future__ import annotations

import os
import queue
import threading

_jobs: queue.Queue[tuple[str, str, bool]] = queue.Queue(maxsize=1000)
_lock = threading.Lock()
_worker: threading.Thread | None = None


def enabled() -> bool:
    return os.getenv("AI_AUTO_TRIAGE", "1").strip().lower() not in {"0", "false", "no", "off"}


def min_score() -> int:
    try:
        return int(os.getenv("AI_AUTO_TRIAGE_MIN_SCORE", "10"))
    except ValueError:
        return 10


def enqueue(workspace_id: str, candidate_id: str, score: int) -> bool:
    if not enabled() or score < min_score():
        return False
    return _put(workspace_id, candidate_id, force=False)


def request_analysis(workspace_id: str, candidate_id: str) -> bool:
    """Analyst-requested (re-)analysis; runs in the background because a model
    call can outlast proxy timeouts (~30 s)."""
    return _put(workspace_id, candidate_id, force=True)


def _put(workspace_id: str, candidate_id: str, *, force: bool) -> bool:
    _ensure_worker()
    try:
        _jobs.put_nowait((workspace_id, candidate_id, force))
        return True
    except queue.Full:
        return False


def _ensure_worker() -> None:
    global _worker
    with _lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_run, daemon=True, name="ai-triage")
            _worker.start()


def _run() -> None:
    from ..db import connect
    from . import ai

    conn = connect()
    try:
        while True:
            workspace_id, candidate_id, force = _jobs.get()
            try:
                if ai.get_provider(conn, workspace_id) is None:
                    continue
                done = conn.execute(
                    "SELECT 1 FROM classifications WHERE candidate_id = ? LIMIT 1", (candidate_id,)
                ).fetchone()
                if force or not done:
                    ai.analyze_candidate(conn, workspace_id, candidate_id)
            except Exception:  # noqa: BLE001 - one failure must not stop the worker
                pass
            finally:
                _jobs.task_done()
    finally:
        conn.close()
