# CidukDewa

OSINT, Cyber Threat Intelligence, Evidence Management & Reporting platform for
finding, safely inspecting, verifying, and preparing reports on websites **suspected**
of illegal activity. Built for the *Hackathon Berantas Web Ilegal di Indo*.

> Find broadly. Inspect safely. Verify skeptically. Report responsibly.

## Live (production)

- **Frontend:** https://cidukdewa.vercel.app (Vercel project `cidukdewa`, scope `viclatess`)
- **API:** FastAPI on Railway (service `cidukdewa-api`), reached through the Vercel
  rewrite proxy (`API_PROXY_TARGET`), so browser calls are same-origin.
- **Database:** SQLite on a persistent Railway volume mounted at `/data`
  (`SQLITE_PATH=/data/cidukdewa.db`, `EVIDENCE_DIR=/data/evidence`).
- **AI:** OpenAI-compatible provider configured via Railway env (`AI_BASE_URL`,
  `AI_MODEL`, `AI_API_KEY`). Model currently `lucif-flash`.
- The isolated Playwright crawler is not deployed; inspection runs inline in the API
  (page metadata and bounded text, no screenshots in cloud). Deploy `services/crawler`
  later and set `CRAWLER_URL` to enable isolated screenshots.

Deploy commands used:

```bash
# backend
cd services/api && railway up --service api --ci -y
# frontend (after setting API_PROXY_TARGET in Vercel)
cd apps/web && vercel --prod -y -p cidukdewa --scope viclatess
```

CidukDewa is **not** a hacking, scanning, or takedown tool. It collects public
information only, keeps a human in the loop, and never auto-submits anything.

## Stack

| Layer | Technology |
|---|---|
| Frontend | **Next.js 14 (App Router) + TypeScript + Tailwind CSS + shadcn-style UI** |
| Backend API | **Python FastAPI** (candidate registry, review, submissions, AI orchestration) |
| Crawler | **Python FastAPI + Playwright** (isolated public-web inspection, SSRF-safe) |
| Gateway | **Rust + Axum** (reverse proxy, per-IP rate limiting, health) |
| Database | SQLite locally; **Supabase PostgreSQL + RLS** for deployment (`supabase/migrations`) |
| AI | Any **OpenAI-compatible** provider (base URL + token), configured via env or the Settings UI |

## Architecture

```mermaid
flowchart LR
  B[Analyst Browser] --> W[Next.js Web UI]
  W --> G[Rust Axum Gateway]
  G --> A[FastAPI API]
  A --> DB[(SQLite / Supabase Postgres)]
  A --> ST[(Private Evidence Storage)]
  A -->|CRAWLER_URL| C[FastAPI + Playwright Crawler]
  C --> PUB[Public Web Targets only]
  A -->|base_url + token| LLM[OpenAI-compatible LLM]
```

The API can inspect inline (single-process local dev) or delegate to the isolated
crawler via `CRAWLER_URL`. Both paths share identical SSRF protections.

## Repository layout

```text
apps/web/                 Next.js + Tailwind + shadcn-style UI
services/api/             FastAPI backend (+ tests)
services/crawler/         FastAPI + Playwright crawler (+ tests)
services/gateway/         Rust + Axum gateway
supabase/migrations/      Postgres schema + RLS
docs/                     implementation plan, threat model, source registry
docker-compose.yml        run the whole stack
CIDUKDEWA_PRD.md          source product requirements
```

## Quickstart (local, no external services)

Run the three services in separate terminals.

**1. Backend API** (port 8000):

```bash
cd services/api
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000
```

**2. Frontend** (port 3000):

```bash
cd apps/web
cp .env.local.example .env.local      # NEXT_PUBLIC_API_URL=http://localhost:8000
npm install
npm run dev
```

Open http://localhost:3000. Default local login:

- Email: `analyst@cidukdewa.local`
- Password: `cidukdewa123`

**3. Optional — isolated crawler** (port 8100) and **gateway** (port 8080):

```bash
# crawler
cd services/crawler
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -e ".[dev]"
playwright install chromium            # enables real screenshots
uvicorn crawler.main:app --port 8100

# gateway (separate terminal)
cd services/gateway
UPSTREAM_URL=http://localhost:8000 GATEWAY_PORT=8080 cargo run
```

Set `CRAWLER_URL=http://localhost:8100` in the API environment to route
inspection through the crawler.

## AI provider configuration

The platform works without an LLM key: intake, inspection, evidence, review, and
the submission queue all function. To enable AI analysis, supply any
OpenAI-compatible provider. Two options:

- **Environment**: set `AI_BASE_URL`, `AI_MODEL`, `AI_API_KEY` (plus optional
  `AI_PROVIDER`) in the API environment.
- **Settings UI**: open **Settings**, enter base URL, model, and token, then save.
  The token is **encrypted at rest** (Fernet, keyed by `AI_CONFIG_KEY` /
  `SESSION_SECRET`) and never returned to the browser.

## Hunting engine (no accounts needed)

Discovery runs without any API key:

| Adapter | What it finds |
|---|---|
| **Mirror Hunter** | Opens domains Komdigi blocked most recently (tail of the TrustPositif list) and collects where they now redirect or link: the operators' new mirrors. |
| **Snowball** | After a page scores as suspicious, its outbound links to other suspicious sites become new candidates (one hop per inspection). |
| **crt.sh** | Newly issued TLS certificates for gambling keywords (crt.sh is often overloaded; failures are isolated). |
| **OpenPhish** | Public phishing feed, filtered to Indonesian targets. |
| URLhaus / Search / Seed | Optional; need an abuse.ch key, a search API key, or seed URLs. |

Every candidate gets a keyword **signal score** (0-100; also flags compromised `.go.id`/`.ac.id`
sites) and a **TrustPositif status**: the official blocklist (~10M domains) is downloaded daily
and indexed locally as a Bloom filter, so "already blocked" sites can be hidden.

The **Verify** tab shows unreviewed candidates strongest-first, opens each site in one reused
pop-up window (opener cut before load), and records a decision with one key:
`V` illegal, `B` not illegal, `R` unsure, `S` skip, `O` open. "Illegal" can go straight to the
submission queue; submitting to the organizer stays manual.

## Tests

```bash
cd services/api && pytest        # contest normalization, SSRF, review gate, dedupe, API flow, AI safety
cd services/crawler && pytest    # crawler SSRF + extraction
cd services/gateway && cargo test
cd apps/web && npm run build     # type-check + production build
```

## Safety invariants (release blockers)

- URL inspection is **GET-only** on public HTTP/HTTPS; no forms, logins, downloads,
  or transactions.
- SSRF protection: loopback, private, link-local, multicast, reserved, unspecified,
  cloud-metadata ranges (IPv4 + IPv6) are blocked; DNS is re-checked on every
  request and redirect; credentials, ports, and IP literals are rejected.
- Bounded redirects, timeout, total navigation time, and response bytes.
- AI output is validated against a strict schema, must cite evidence IDs, and is
  forced to `not_a_legal_determination = true`.
- Page content is treated as untrusted data (prompt-injection defense).
- **No auto-approval or auto-submission.** Human approval is required before the
  submission queue; submission to the organizer portal is manual.
- Points count only organizer-confirmed `VALID` entries.
- Evidence is stored privately with SHA-256 hashes and served only through
  authenticated routes.

## Deployment

- **Frontend**: Vercel (set `NEXT_PUBLIC_API_URL` to the public API/gateway URL).
- **Database/Storage**: Supabase; apply `supabase/migrations/0001_init.sql`
  (schema + RLS) and use a private storage bucket for evidence.
- **Crawler**: deploy the `services/crawler` container behind egress restrictions.
- **API**: container or serverless; keep `SUPABASE_SERVICE_ROLE_KEY`, LLM tokens,
  and `WORKER_SHARED_SECRET` server-side only.

See `docs/implementation-plan.md` and `docs/threat-model.md` for detail, and
`CIDUKDEWA_PRD.md` for the full product requirements.

## Known MVP limitations

- Local runtime uses SQLite; the Postgres/Supabase adapter is provided as schema +
  RLS but the API's DB layer currently targets SQLite for the local demo.
- Local auth is a single-user dev login; production should use Supabase Auth.
- Browser inspection runs inline by default; use `CRAWLER_URL` for isolation.
- Jobs run inline when triggered; the `jobs` table supports a dedicated worker.
