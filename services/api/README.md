# CidukDewa API

FastAPI backend for the CidukDewa OSINT / cyber threat-intelligence platform.

It owns: candidate registry, discovery/CSV import, safe public-web inspection
(inline fallback or delegation to the isolated crawler), private evidence storage,
configurable AI analysis, human review gate, contest normalization and submission
queue, dashboard metrics, and a JSON API under `/api/v1`.

## Run

```bash
uv venv --python 3.12
source .venv/bin/activate
uv pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000
```

## Test

```bash
pytest
```

See the repository root `README.md` and `docs/` for full-stack instructions.
