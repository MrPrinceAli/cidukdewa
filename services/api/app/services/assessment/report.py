"""Technical report generation for an assessment scan (Markdown)."""
from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime

from . import engine

_LIMITATIONS = """\
- Scanner ini hanya melakukan request GET yang non-destruktif. Tidak ada defacement,
  perubahan konten, upload file, percobaan kredensial, persistence, ekstraksi data,
  atau eksekusi perintah.
- Temuan berlabel INDICATOR belum dikonfirmasi sebagai eksploitatif. Validasi lanjutan
  (XSS, SQLi, SQLi time-based, SSRF, LFI/RFI, RCE) adalah pekerjaan manual di bawah
  rules of engagement engagement ini dan tidak dijalankan oleh platform.
- Isi respons tidak disimpan. Bukti yang tersimpan terbatas pada status code, header,
  ukuran byte, nama parameter, dan marker yang dibuat scanner.
- Hasil scan adalah snapshot pada waktu tertentu dan dapat berubah.
"""


def _fmt_evidence(evidence: dict) -> str:
    if not evidence:
        return "-"
    return json.dumps(evidence, ensure_ascii=False, indent=2)


def build_markdown(conn: sqlite3.Connection, workspace_id: str, scan_id: str) -> str | None:
    detail = engine.scan_detail(conn, workspace_id, scan_id)
    if not detail:
        return None
    scan = detail["scan"]
    engagement = detail["engagement"] or {}
    findings = detail["findings"]
    requests = detail["requests"]
    generated = datetime.now(UTC).isoformat(timespec="seconds")

    lines: list[str] = []
    lines.append(f"# Laporan Assessment: {scan['hostname']}")
    lines.append("")
    lines.append(f"- Target: `{scan['target_url']}`")
    lines.append(f"- Scan ID: `{scan['id']}`")
    lines.append(f"- Status: **{scan['status']}**")
    lines.append(f"- Mulai: {scan.get('started_at') or '-'}")
    lines.append(f"- Selesai: {scan.get('completed_at') or '-'}")
    lines.append(f"- Request terkirim: {scan.get('request_count') or 0}")
    lines.append(f"- Dibuat: {generated}")
    lines.append("")
    lines.append("## Otorisasi dan scope")
    lines.append("")
    lines.append(f"- Engagement: {engagement.get('name', '-')}")
    lines.append(f"- Organisasi: {engagement.get('organization') or '-'}")
    lines.append(f"- Referensi otorisasi: `{engagement.get('authorization_ref', '-')}`")
    lines.append(f"- Diberikan oleh: {engagement.get('authorized_by', '-')}")
    lines.append(f"- Berlaku: {engagement.get('valid_from', '-')} s/d {engagement.get('valid_to', '-')}")
    lines.append(f"- Target terdaftar: {', '.join(engagement.get('targets', [])) or '-'}")
    if engagement.get("scope_note"):
        lines.append(f"- Catatan scope: {engagement['scope_note']}")
    lines.append("")
    lines.append("## Ringkasan temuan")
    lines.append("")
    counts = scan.get("finding_counts") or {}
    lines.append("| Severity | Jumlah |")
    lines.append("|---|---|")
    for level in ("CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"):
        lines.append(f"| {level} | {counts.get(level, 0)} |")
    lines.append("")
    if not findings:
        lines.append("Tidak ada temuan pada pemeriksaan ini.")
        lines.append("")
    else:
        lines.append("| Severity | Keyakinan | Temuan | Endpoint |")
        lines.append("|---|---|---|---|")
        for finding in findings:
            lines.append(
                f"| {finding['severity']} | {finding['confidence']} | {finding['title']} "
                f"| `{finding.get('endpoint') or '-'}` |"
            )
        lines.append("")
        lines.append("## Detail temuan")
        lines.append("")
        for index, finding in enumerate(findings, start=1):
            lines.append(f"### {index}. {finding['title']} [{finding['severity']} | {finding['confidence']}]")
            lines.append("")
            lines.append(f"- Endpoint: `{finding.get('endpoint') or '-'}`")
            lines.append(f"- Check: `{finding['check_id']}`")
            lines.append(f"- Waktu: {finding['created_at']}")
            lines.append("")
            lines.append("**Bukti**")
            lines.append("")
            lines.append("```json")
            lines.append(_fmt_evidence(finding.get("evidence") or {}))
            lines.append("```")
            lines.append("")
            lines.append(f"**Rekomendasi:** {finding.get('remediation') or '-'}")
            lines.append("")
            references = finding.get("references") or []
            if references:
                lines.append("**Referensi manual (tidak dijalankan otomatis):**")
                lines.append("")
                for reference in references:
                    if isinstance(reference, dict):
                        lines.append(f"- [{reference.get('label') or reference.get('url')}]({reference.get('url')})")
                lines.append("")

    lines.append("## Audit request")
    lines.append("")
    if requests:
        lines.append("| Waktu | Metode | Path | Status | Byte | ms | Hasil |")
        lines.append("|---|---|---|---|---|---|---|")
        for request in requests:
            lines.append(
                f"| {request['at']} | {request['method']} | `{request['url']}` "
                f"| {request.get('status_code') or '-'} | {request.get('bytes') or '-'} "
                f"| {request.get('duration_ms') or '-'} | {request['outcome']} |"
            )
    else:
        lines.append("Tidak ada request tercatat.")
    lines.append("")
    lines.append("## Batasan")
    lines.append("")
    lines.append(_LIMITATIONS)
    if scan.get("error"):
        lines.append(f"Catatan scan: {scan['error']}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"