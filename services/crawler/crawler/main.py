"""CidukDewa isolated crawler service (FastAPI).

Runs separately from the public API and is intended to run behind egress
restrictions. It exposes a single bounded endpoint and requires a shared secret
when ``WORKER_SHARED_SECRET`` is configured.
"""
from __future__ import annotations

import hmac
import os

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from .inspector import inspect

app = FastAPI(title="CidukDewa Crawler", version="0.1.0")

SHARED_SECRET = os.getenv("WORKER_SHARED_SECRET", "").strip()


class InspectRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    capture_screenshot: bool = True


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "crawler"}


@app.post("/inspect")
def inspect_endpoint(
    body: InspectRequest, x_worker_secret: str | None = Header(default=None)
) -> dict:
    if SHARED_SECRET and not hmac.compare_digest(x_worker_secret or "", SHARED_SECRET):
        raise HTTPException(status_code=401, detail="Worker secret tidak valid")
    return inspect(
        body.url,
        timeout=float(os.getenv("INSPECTION_TIMEOUT_SECONDS", "25")),
        max_redirects=int(os.getenv("MAX_REDIRECTS", "3")),
        max_html_bytes=int(os.getenv("MAX_HTML_BYTES", str(5 * 1024 * 1024))),
        max_total_seconds=float(os.getenv("MAX_TOTAL_NAV_SECONDS", "35")),
        capture_screenshot=body.capture_screenshot,
        max_screenshot_bytes=int(os.getenv("MAX_SCREENSHOT_BYTES", str(5 * 1024 * 1024))),
    )
