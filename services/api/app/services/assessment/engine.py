"""Scan orchestration for the authorized assessment module.

The engine enforces three limits on every scan: the scope guard (active
engagement, host allowlist), a hard request budget, and a per-host delay. Each
request is written to ``assessment_requests`` before the next one starts, so the
audit trail survives a crash or a provider timeout mid-scan.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from urllib.parse import urlsplit, urlunsplit

import httpx

from ...db import audit, connect, new_id, utcnow
from . import checks, probes, scope

MAX_REQUESTS_DEFAULT = 40
REQUEST_GAP_DEFAULT = 0.7
SCAN_DEADLINE_DEFAULT = 90.0
PROBE_TIMEOUT_DEFAULT = 8.0


class ScanError(RuntimeError):
    pass


class BudgetExceeded(RuntimeError):
    pass


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _scan_url_for_log(url: str) -> str:
    """Drop the query string from the audit log.

    Probe parameters are scanner-generated, but a user-supplied target URL may
    carry a session token. The report records parameter names separately.
    """
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def available_workflows() -> list[dict]:
    return [{"key": key, **entry} for key, entry in checks.WORKFLOWS.items()]


def available_checks() -> list[dict]:
    return [
        {
            "key": key,
            "name": entry["name"],
            "note": entry["note"],
            "workflow": entry.get("workflow", "other"),
            "requests": entry["requests"],
        }
        for key, entry in checks.CHECK_REGISTRY.items()
    ]


def _public_scan(row: sqlite3.Row | dict) -> dict:
    data = dict(row)
    for key in ("checks", "finding_counts"):
        raw = data.get(key)
        if isinstance(raw, str):
            try:
                data[key] = json.loads(raw)
            except ValueError:
                data[key] = [] if key == "checks" else {}
    data.pop("workspace_id", None)
    data.pop("created_by", None)
    if data.get("ai_summary"):
        try:
            data["ai_summary"] = json.loads(data["ai_summary"])
        except ValueError:
            data["ai_summary"] = {"raw": data["ai_summary"]}
    return data


def get_scan(conn: sqlite3.Connection, workspace_id: str, scan_id: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM assessment_scans WHERE id = ? AND workspace_id = ?",
        (scan_id, workspace_id),
    ).fetchone()
    return _public_scan(row) if row else None


def list_scans(
    conn: sqlite3.Connection, workspace_id: str, engagement_id: str | None = None, limit: int = 25
) -> list[dict]:
    if engagement_id:
        rows = conn.execute(
            "SELECT * FROM assessment_scans WHERE workspace_id = ? AND engagement_id = ?"
            " ORDER BY created_at DESC LIMIT ?",
            (workspace_id, engagement_id, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM assessment_scans WHERE workspace_id = ? ORDER BY created_at DESC LIMIT ?",
            (workspace_id, limit),
        ).fetchall()
    return [_public_scan(row) for row in rows]


class _ProbeSession:
    def __init__(
        self,
        conn: sqlite3.Connection,
        workspace_id: str,
        scan_id: str,
        engagement: dict,
        *,
        max_requests: int,
        request_gap: float,
        timeout_seconds: float,
        deadline_seconds: float,
    ) -> None:
        self.conn = conn
        self.workspace_id = workspace_id
        self.scan_id = scan_id
        self.engagement = engagement
        self.targets = list(engagement.get("targets") or [])
        self.max_requests = max(1, max_requests)
        self.request_gap = max(0.0, request_gap)
        self.timeout_seconds = timeout_seconds
        self.deadline_seconds = deadline_seconds
        self.count = 0
        self._last_request = 0.0
        self._deadline = time.monotonic() + deadline_seconds
        self.client = httpx.Client(verify=True, headers=probes.BASE_HEADERS)

    def close(self) -> None:
        self.client.close()

    def _record(self, url: str, result: probes.ProbeResult | None, outcome: str) -> None:
        self.conn.execute(
            """INSERT INTO assessment_requests
               (id, workspace_id, scan_id, method, url, status_code, bytes, duration_ms, outcome, at)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                new_id(), self.workspace_id, self.scan_id, "GET", _scan_url_for_log(url),
                result.status if result else None,
                result.body_bytes if result else None,
                result.duration_ms if result else None,
                outcome, utcnow(),
            ),
        )
        self.conn.commit()

    def get(
        self,
        url: str,
        extra_headers: dict[str, str] | None = None,
        max_redirects: int = 2,
    ) -> probes.ProbeResult:
        if self.count >= self.max_requests:
            raise BudgetExceeded(f"Batas {self.max_requests} request tercapai")
        if time.monotonic() > self._deadline:
            raise ScanError("Batas waktu scan tercapai")
        self.count += 1
        wait = self.request_gap - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()
        try:
            result = probes.scoped_get(
                self.client,
                url,
                targets=self.targets,
                extra_headers=extra_headers,
                max_redirects=max_redirects,
                timeout_seconds=self.timeout_seconds,
                deadline_seconds=self.timeout_seconds + 2,
            )
        except Exception as exc:  # noqa: BLE001 - recorded, then re-raised
            self._record(url, None, f"error:{type(exc).__name__}")
            raise
        outcome = "ok" if result.status is not None else f"error:{result.error or 'unknown'}"
        if result.scope_stopped:
            outcome = "redirect_scope_stopped"
        self._record(url, result, outcome[:120])
        return result


def _persist_findings(
    conn: sqlite3.Connection, scan: dict, findings: list[checks.FindingDraft]
) -> dict[str, int]:
    counts = checks.severity_counts(findings)
    for finding in findings:
        conn.execute(
            """INSERT INTO assessment_findings
               (id, workspace_id, scan_id, check_id, title, severity, confidence,
                endpoint, evidence, remediation, reference_links, review_status, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?, 'PENDING', ?)""",
            (
                new_id(), scan["workspace_id"], scan["id"], finding.check_id, finding.title,
                finding.severity, finding.confidence, finding.endpoint,
                json.dumps(finding.evidence, ensure_ascii=False)[:8000],
                finding.remediation,
                json.dumps(finding.references, ensure_ascii=False)[:4000],
                utcnow(),
            ),
        )
    return counts


def _add_check_run(
    conn: sqlite3.Connection,
    scan: dict,
    *,
    check_id: str,
    name: str,
    workflow: str,
    position: int,
    status: str = "queued",
    detail: str | None = None,
) -> None:
    conn.execute(
        """INSERT INTO assessment_check_runs
           (id, workspace_id, scan_id, check_id, name, workflow, position, status, findings,
            detail, started_at, completed_at)
           VALUES (?,?,?,?,?,?,?,?,0,?,?,?)""",
        (
            new_id(), scan["workspace_id"], scan["id"], check_id, name, workflow, position,
            status, detail,
            utcnow() if status == "running" else None,
            utcnow() if status in ("completed", "failed", "skipped") else None,
        ),
    )


def _set_check_run(
    conn: sqlite3.Connection, scan_id: str, check_id: str, **fields
) -> None:
    if not fields:
        return
    assignments = ", ".join(f"{key} = ?" for key in fields)
    conn.execute(
        f"UPDATE assessment_check_runs SET {assignments} WHERE scan_id = ? AND check_id = ?",
        (*fields.values(), scan_id, check_id),
    )


def _run_ai_step(conn: sqlite3.Connection, scan: dict, position: int) -> None:
    """Run AI triage after the checks and record it as a visible workflow step."""
    from .. import ai as core_ai

    provider = core_ai.get_provider(conn, scan["workspace_id"])
    if provider is None:
        _add_check_run(
            conn, scan, check_id="ai_triage", name="AI triage", workflow="ai",
            position=position, status="skipped", detail="Provider AI belum dikonfigurasi",
        )
        conn.commit()
        return
    _add_check_run(
        conn, scan, check_id="ai_triage", name="AI triage", workflow="ai",
        position=position, status="running",
        detail=f"{provider.provider_name} / {provider.model_name}",
    )
    conn.commit()
    try:
        from . import ai as assessment_ai

        result = assessment_ai.narrative(conn, scan["workspace_id"], scan["id"])
        if result.get("status") == "ok":
            summary = result.get("summary") or {}
            _set_check_run(
                conn, scan["id"], "ai_triage", status="completed", completed_at=utcnow(),
                detail=f"Risk {summary.get('risk_rating', '-')} · "
                f"{len(summary.get('prioritized_actions') or [])} action",
            )
        else:
            _set_check_run(
                conn, scan["id"], "ai_triage", status="failed", completed_at=utcnow(),
                detail=str(result.get("message") or result.get("status"))[:300],
            )
    except Exception as exc:  # noqa: BLE001 - AI must never fail the scan
        _set_check_run(
            conn, scan["id"], "ai_triage", status="failed", completed_at=utcnow(),
            detail=f"{type(exc).__name__}: {exc}"[:300],
        )
    conn.commit()


def _execute(scan_id: str) -> None:
    conn = connect()
    session: _ProbeSession | None = None
    try:
        row = conn.execute("SELECT * FROM assessment_scans WHERE id = ?", (scan_id,)).fetchone()
        if row is None:
            return
        scan = dict(row)
        engagement = scope.get_engagement(conn, scan["workspace_id"], scan["engagement_id"])
        if not engagement:
            raise ScanError("Engagement tidak ditemukan")
        state = engagement["state"]
        if state != "active":
            raise ScanError(f"Engagement tidak aktif (state={state}); scan dibatalkan")

        conn.execute(
            "UPDATE assessment_scans SET status = 'running', started_at = ? WHERE id = ?",
            (utcnow(), scan_id),
        )
        conn.commit()

        try:
            stored_checks = json.loads(scan["checks"] or "[]")
        except ValueError:
            stored_checks = []
        selected = [key for key in stored_checks if key in checks.CHECK_REGISTRY]
        selected = selected or list(checks.DEFAULT_CHECKS)
        for position, key in enumerate(selected):
            _add_check_run(
                conn, scan, check_id=key, name=checks.CHECK_REGISTRY[key]["name"],
                workflow=checks.CHECK_REGISTRY[key].get("workflow", "other"),
                position=position, status="queued",
            )
        conn.commit()

        session = _ProbeSession(
            conn,
            scan["workspace_id"],
            scan_id,
            engagement,
            max_requests=_env_int("ASSESSMENT_MAX_REQUESTS", MAX_REQUESTS_DEFAULT),
            request_gap=_env_float("ASSESSMENT_REQUEST_GAP_SECONDS", REQUEST_GAP_DEFAULT),
            timeout_seconds=_env_float("ASSESSMENT_PROBE_TIMEOUT_SECONDS", PROBE_TIMEOUT_DEFAULT),
            deadline_seconds=_env_float("ASSESSMENT_SCAN_DEADLINE_SECONDS", SCAN_DEADLINE_DEFAULT),
        )

        baseline = session.get(scan["target_url"])
        if baseline.status is None:
            raise ScanError(f"Target tidak merespons: {baseline.error or 'tanpa status'}")

        ctx = checks.CheckContext(
            target_url=scan["target_url"],
            engagement=engagement,
            probe=session.get,
            baseline=baseline,
        )
        findings: list[checks.FindingDraft] = []
        budget_note: str | None = None
        for position, key in enumerate(selected):
            entry = checks.CHECK_REGISTRY.get(key)
            if not entry:
                continue
            _set_check_run(
                conn, scan_id, key, status="running", started_at=utcnow()
            )
            conn.commit()
            try:
                found = entry["run"](ctx)
                for item in found:
                    item.references = checks.references_for(key)
                findings.extend(found)
                _set_check_run(
                    conn, scan_id, key, status="completed", findings=len(found),
                    completed_at=utcnow(),
                )
                conn.commit()
            except BudgetExceeded as exc:
                budget_note = str(exc)
                _set_check_run(
                    conn, scan_id, key, status="completed", completed_at=utcnow(),
                    detail=budget_note,
                )
                for rest in selected[position + 1 :]:
                    _set_check_run(
                        conn, scan_id, rest, status="skipped", completed_at=utcnow(),
                        detail="Batas request tercapai",
                    )
                conn.commit()
                break
            except Exception as exc:  # noqa: BLE001 - one failing check must not abort the scan
                _set_check_run(
                    conn, scan_id, key, status="failed", completed_at=utcnow(),
                    detail=f"{type(exc).__name__}: {exc}"[:300],
                )
                conn.commit()
                continue

        counts = _persist_findings(conn, scan, findings)
        conn.execute(
            """UPDATE assessment_scans
               SET status = 'completed', completed_at = ?, request_count = ?,
                   finding_counts = ?, error = ?
               WHERE id = ?""",
            (utcnow(), session.count, json.dumps(counts), budget_note, scan_id),
        )
        audit(
            conn, scan["workspace_id"], scan.get("created_by"), "assessment_scan", scan_id,
            "assessment_scan_completed",
            {"findings": len(findings), "requests": session.count, "counts": counts},
        )
        conn.commit()
        _run_ai_step(conn, scan, len(selected))
    except Exception as exc:  # noqa: BLE001 - the scan is the unit of failure
        message = str(exc)[:500]
        try:
            conn.execute(
                "UPDATE assessment_scans SET status = 'failed', completed_at = ?, error = ? WHERE id = ?",
                (utcnow(), message, scan_id),
            )
            conn.execute(
                """UPDATE assessment_check_runs SET status = 'failed', completed_at = ?, detail = ?
                   WHERE scan_id = ? AND status IN ('queued','running')""",
                (utcnow(), message[:300], scan_id),
            )
            conn.commit()
        except sqlite3.Error:
            pass
    finally:
        if session is not None:
            session.close()
            try:
                conn.execute(
                    "UPDATE assessment_scans SET request_count = ? WHERE id = ? AND request_count = 0",
                    (session.count, scan_id),
                )
                conn.commit()
            except sqlite3.Error:
                pass
        conn.close()


def start_scan(
    conn: sqlite3.Connection,
    workspace_id: str,
    user_id: str,
    *,
    engagement_id: str,
    target_url: str,
    selected_checks: list[str] | None = None,
    run_async: bool = True,
) -> dict:
    engagement = scope.get_engagement(conn, workspace_id, engagement_id)
    if not engagement:
        raise scope.ScopeError("Engagement tidak ditemukan")
    if engagement["state"] != "active":
        raise scope.ScopeViolation(
            f"Engagement {engagement['state']}; daftarkan engagement aktif sebelum menguji"
        )
    target = str(target_url or "").strip()
    if "://" not in target:
        target = "https://" + target
    authorized = scope.authorize_target(conn, workspace_id, target, actor_id=user_id)
    host = scope.normalize_host(target)

    chosen = [key for key in (selected_checks or []) if key in checks.CHECK_REGISTRY]
    if not chosen:
        chosen = list(checks.DEFAULT_CHECKS)

    scan_id = new_id()
    conn.execute(
        """INSERT INTO assessment_scans
           (id, workspace_id, engagement_id, target_url, hostname, profile, status, checks,
            request_count, finding_counts, created_by, created_at)
           VALUES (?,?,?,?,?,?,?,?,0,'{}',?,?)""",
        (
            scan_id, workspace_id, engagement["id"], target, host, "safe", "queued",
            json.dumps(chosen), user_id, utcnow(),
        ),
    )
    audit(
        conn, workspace_id, user_id, "assessment_scan", scan_id, "assessment_scan_started",
        {"engagement_id": engagement["id"], "target": target, "checks": chosen,
         "authorization_ref": authorized["authorization_ref"]},
    )
    conn.commit()

    if run_async:
        threading.Thread(target=_execute, args=(scan_id,), daemon=True).start()
    else:
        _execute(scan_id)

    result = get_scan(conn, workspace_id, scan_id)
    if result is None:
        raise ScanError("Scan tidak dapat dibaca setelah dibuat")
    return result


def scan_detail(conn: sqlite3.Connection, workspace_id: str, scan_id: str) -> dict | None:
    scan = get_scan(conn, workspace_id, scan_id)
    if not scan:
        return None
    findings = [
        dict(row)
        for row in conn.execute(
            "SELECT * FROM assessment_findings WHERE scan_id = ? ORDER BY"
            " CASE severity WHEN 'CRITICAL' THEN 0 WHEN 'HIGH' THEN 1 WHEN 'MEDIUM' THEN 2"
            " WHEN 'LOW' THEN 3 ELSE 4 END, created_at",
            (scan_id,),
        ).fetchall()
    ]
    for finding in findings:
        try:
            finding["evidence"] = json.loads(finding.get("evidence") or "{}")
        except ValueError:
            finding["evidence"] = {}
        try:
            finding["references"] = json.loads(finding.pop("reference_links", None) or "[]")
        except ValueError:
            finding["references"] = []
        finding.pop("workspace_id", None)
    requests = [
        dict(row)
        for row in conn.execute(
            "SELECT method, url, status_code, bytes, duration_ms, outcome, at"
            " FROM assessment_requests WHERE scan_id = ? ORDER BY at",
            (scan_id,),
        ).fetchall()
    ]
    check_runs = [
        dict(row)
        for row in conn.execute(
            "SELECT check_id, name, workflow, position, status, findings, detail,"
            " started_at, completed_at"
            " FROM assessment_check_runs WHERE scan_id = ? ORDER BY position",
            (scan_id,),
        ).fetchall()
    ]
    engagement = scope.get_engagement(conn, workspace_id, scan["engagement_id"])
    return {
        "scan": scan,
        "findings": findings,
        "requests": requests,
        "check_runs": check_runs,
        "engagement": engagement,
    }