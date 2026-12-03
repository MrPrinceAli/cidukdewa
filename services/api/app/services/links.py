"""Small link helpers shared by inspection and discovery."""
from __future__ import annotations

import re

# location.href = "...", location.replace("..."), window.open("..."), data-href="..."
_SCRIPT_URL = re.compile(
    r"""(?:location(?:\.href)?\s*=\s*|location\.(?:replace|assign)\(\s*|window\.open\(\s*|data-(?:href|url|link)\s*=\s*)
        ["'](https?://[^"'\s<>]{4,300})["']""",
    re.IGNORECASE | re.VERBOSE,
)


def script_urls(html: str, limit: int = 30) -> list[str]:
    """Absolute URLs that page scripts/attributes redirect or link to."""
    seen: list[str] = []
    for match in _SCRIPT_URL.finditer(html or ""):
        url = match.group(1)
        if url not in seen:
            seen.append(url)
        if len(seen) >= limit:
            break
    return seen


_DIGITS = re.compile(r"\d+")


def sequence_neighbors(host: str, forward: int = 4, backward: int = 2) -> list[str]:
    """Domains that differ only in their serial number: toto78042.com -> toto78043.com ...

    Uses the last digit run of the left-most label that has one, keeps zero
    padding, and never goes below zero.
    """
    labels = host.lower().split(".")
    for idx, label in enumerate(labels[:-1]):
        runs = list(_DIGITS.finditer(label))
        if not runs:
            continue
        run = runs[-1]
        digits = run.group(0)
        if len(digits) > 7:
            return []
        value, width = int(digits), len(digits)
        out: list[str] = []
        for delta in list(range(1, forward + 1)) + [-d for d in range(1, backward + 1)]:
            n = value + delta
            if n < 0:
                continue
            num = str(n).zfill(width) if digits.startswith("0") else str(n)
            new_label = label[: run.start()] + num + label[run.end():]
            out.append(".".join(labels[:idx] + [new_label] + labels[idx + 1:]))
        return out
    return []
