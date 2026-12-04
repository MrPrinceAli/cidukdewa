"""Redaction of personal data and credentials (contest rule + privacy).

Kept: what an illegal site prints for deposits (bank/e-wallet number and owner
name, NMID) — passed in ``keep``. Redacted: e-mail addresses, NIK-like 16-digit
numbers, personal phone numbers, and anything that looks like a credential.
Applied to text sent to the AI model.
"""
from __future__ import annotations

import re

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_NIK = re.compile(r"(?<!\d)([1-9]\d{15})(?!\d)")
_PHONE = re.compile(r"(?<!\d)((?:\+?62|0)8\d{7,11})(?!\d)")
_CRED = re.compile(r"(?i)\b(password|passwd|pwd|pass|api[_-]?key|secret|token|otp|pin)\s*[:=]\s*\S+")


def mask_phone(number: str) -> str:
    digits = re.sub(r"\D", "", number)
    return digits[:4] + "*" * max(0, len(digits) - 7) + digits[-3:] if len(digits) > 7 else "*" * len(digits)


def redact(text: str | None, keep: set[str] | None = None) -> str:
    if not text:
        return ""
    keep = {re.sub(r"\D", "", k) for k in (keep or set()) if k}

    def kept(m: re.Match) -> bool:
        return re.sub(r"\D", "", m.group(0)) in keep

    text = _CRED.sub(lambda m: f"{m.group(1)}: [kredensial diredaksi]", text)
    text = _EMAIL.sub("[email diredaksi]", text)
    text = _NIK.sub(lambda m: m.group(0) if kept(m) else "[NIK diredaksi]", text)
    text = _PHONE.sub(lambda m: m.group(0) if kept(m) else mask_phone(m.group(0)), text)
    return text
