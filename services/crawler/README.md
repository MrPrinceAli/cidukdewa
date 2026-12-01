# CidukDewa Crawler

Isolated public-web inspection worker: **FastAPI + Playwright**, with its own
SSRF protections. Runs separately from the public API and should be deployed
behind network egress restrictions.

## Run (local)

```bash
uv venv --python 3.12
source .venv/bin/activate
uv pip install -e ".[dev]"
playwright install chromium   # optional: enables real screenshots
uvicorn crawler.main:app --port 8100
```

Then set `CRAWLER_URL=http://localhost:8100` in the API environment to delegate
inspection to this worker.

## Safety

- http/https only, no credentials, no non-standard ports, no IP literals.
- DNS resolved and checked before every request and redirect.
- Loopback/private/link-local/metadata/reserved ranges blocked (IPv4 + IPv6).
- Bounded redirects, timeout, total navigation time, and response bytes.
- GET only; no forms, logins, downloads, or transactions.
- Fresh browser context per screenshot; downloads disabled.
