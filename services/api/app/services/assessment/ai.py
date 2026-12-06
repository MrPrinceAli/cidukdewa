"""AI-assisted triage for assessment findings.

The model receives only the finding metadata the scanner already recorded (titles,
severities, evidence blobs, remediations). It never receives response bodies,
credentials, or authorization documents, and it is not asked to produce payloads.
Its job is to rank remediation and write the executive summary.
"""
from __future__ import annotations

import json
import sqlite3

from ...db import utcnow
from .. import ai as core_ai
from . import engine

SYSTEM_PROMPT = """You are a defensive security assessment report assistant.

Rules, without exception:
1. Use ONLY the supplied scan metadata and findings. Never invent a finding.
2. Never provide exploit payloads, attack instructions, persistence, evasion, or
   instructions for unauthorized access.
3. Rank remediation by risk and implementation effort.
4. Separate confirmed findings from indicators.
5. References are documentation links for manual validation only. Never turn them
   into payloads, fuzzing lists, or step-by-step exploitation instructions.
6. Return schema-valid JSON only.

Return one JSON object with keys:
executive_summary (string, 3-6 sentences),
risk_rating (CRITICAL | HIGH | MEDIUM | LOW | INFO),
prioritized_actions (list of {priority (1..n), action, rationale}),
limitations (list of strings),
not_a_penetration_test (true).
"""


def _payload(detail: dict) -> dict:
    scan = detail["scan"]
    findings = []
    for finding in detail["findings"]:
        findings.append(
            {
                "check": finding["check_id"],
                "title": finding["title"],
                "severity": finding["severity"],
                "confidence": finding["confidence"],
                "endpoint": finding.get("endpoint"),
                "evidence": finding.get("evidence"),
                "remediation": finding.get("remediation"),
                "references": finding.get("references"),
            }
        )
    return {
        "target_host": scan["hostname"],
        "scan_status": scan["status"],
        "request_count": scan.get("request_count"),
        "checks": scan.get("checks"),
        "finding_counts": scan.get("finding_counts"),
        "findings": findings,
        "note": "Evidence is scanner output, not untrusted page content.",
    }


def narrative(conn: sqlite3.Connection, workspace_id: str, scan_id: str) -> dict:
    detail = engine.scan_detail(conn, workspace_id, scan_id)
    if not detail:
        return {"status": "not_found", "message": "Scan tidak ditemukan"}
    provider = core_ai.get_provider(conn, workspace_id)
    if provider is None:
        return {
            "status": "disabled",
            "message": "Provider AI belum dikonfigurasi. Atur base URL, model, dan API key "
            "di Settings. Pemindaian tetap berjalan tanpa AI.",
        }
    try:
        raw = provider.complete_json(SYSTEM_PROMPT, json.dumps(_payload(detail), ensure_ascii=False))
    except core_ai.AIError as exc:
        core_ai.log_usage(conn, workspace_id, provider, "assessment triage", ok=False)
        conn.commit()
        return {"status": "error", "message": str(exc)}
    if not isinstance(raw, dict):
        return {"status": "invalid_output", "message": "Keluaran AI bukan objek JSON"}
    raw["not_a_penetration_test"] = True
    core_ai.log_usage(conn, workspace_id, provider, "assessment triage", ok=True)
    conn.execute(
        "UPDATE assessment_scans SET ai_summary = ?, ai_summary_at = ? WHERE id = ? AND workspace_id = ?",
        (json.dumps(raw, ensure_ascii=False), utcnow(), scan_id, workspace_id),
    )
    conn.commit()
    return {"status": "ok", "summary": raw}