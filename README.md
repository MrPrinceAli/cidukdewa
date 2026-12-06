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

Every green pipeline on `main` deploys both automatically (GitLab CI jobs `deploy-api`
and `deploy-web`, enabled once the `RAILWAY_TOKEN` and `VERCEL_TOKEN` CI/CD variables are
set). The API runs one always-on instance, so the hunt scheduler keeps scanning in the cloud.

Manual deploy commands:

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

## App flow

The app has four steps plus a list, with Settings at the bottom of the sidebar:

| Menu | What it does |
|---|---|
| **1. Discovery** | Pick the scope (all sites, or government & campus sites), the categories (one, several or all: online gambling, illegal lending, phishing & scams, illegal investment, fake jobs, illegal drugs) and how many VALID sites to find, then press Start. A background hunt runs scan rounds with the matching hunters, inspects the strongest leads and stops at the target, after `HUNT_JOB_MAX_MINUTES` (20), or when the sources run dry. Progress, per-source results and found links show live. |
| **2. Exploit** | Pick a link from Discovery (or paste a URL), choose the non-destructive check workflow, fill the inline authorization fields, and start. The page shows every check and the AI triage step as a live timeline; findings flow to Verify. |
| **3. Verify** | Validate findings from Exploit: CONFIRMED / false positive / needs evidence. Candidate link verification lives at `/verify/candidates`. |
| **4. Siap Submit** | Confirmed links in batches of 20 for the organizer's form, then the organizer's verdict per link. |
| **Daftar** | Every link ever found with its stage (not checked, valid awaiting Verify, queued, sent, organizer verdict) and validity. |
| **Settings** | AI provider, search API keys, hunter plugins, keywords, schedule and manual/CSV intake. |

## Hunting engine (no accounts needed)

Discovery runs without any API key:

| Adapter | What it finds |
|---|---|
| **Mirror Hunter** | Opens domains Komdigi blocked most recently (tail of the TrustPositif list) and collects where they now redirect or link (including `<link rel=amphtml/canonical>` and `og:url`): the operators' new mirrors. |
| **Serial guessing** | `toto78042` → `toto78043`: tries neighbouring serial numbers in DNS (wildcard-safe), drops blocked ones. |
| **TLD hopping** | Same brand under other TLDs (`brand.com` → `brand.xyz`, `.vip`, `.site` …), checked in DNS. Brands come from approved candidates and the newest blocks; hosting platforms (`*.pages.dev`, `*.vercel.app` …) are ignored. |
| **crt.sh** | Newly issued TLS certificates. Each scan queries 10 keywords: learned brand names plus a rotating sample of a 40-word pool. |
| **Institution archive sweep** | Samples random pages of the Wayback Machine index of `.go.id`/`.ac.id`/`.sch.id`/`.desa.id` with a server-side regex for injected gambling paths; one lead per host, newest first, kept with its path as evidence. |
| **Snowball** | After a page scores as suspicious, its outbound links (and canonical/amphtml/og:url) become new candidates. A strong page (score ≥ 50) or link hub also gets its 3 newest leads inspected, `SNOWBALL_DEPTH` hops deep (default 1). Works with the Playwright crawler too. |
| **Subdomain Hunter** | Live subdomains of VALID sites (`wl2.`, `m.`, `amp.` …) from certificate logs (Cert Spotter, crt.sh) and a wildcard-safe DNS sweep of common prefixes. Each subdomain is a separate contest entry. |
| **Pinjol / phishing hunters** | New certificates whose names look like illegal lenders or imitate Indonesian banks/e-wallets; licensed (OJK) lenders and official brand domains are excluded (`app/services/legit.py`). |
| **Investment / job / drug hunters** | New certificates named like robot trading or guaranteed-profit schemes, paid-task "jobs", or abortion-pill and prescription-drug shops; licensed platforms (OJK/Bappebti), real job portals and licensed pharmacies are excluded. |
| **Phishing.Database** | Daily public phishing feed, filtered to Indonesian targets. |
| **Telegram** | Public channel previews (`t.me/s/<handle>`) of handles seen on gambling pages, plus `TELEGRAM_CHANNELS`; keeps links whose text scores as gambling. |
| **OpenPhish** | Public phishing feed, filtered to Indonesian targets. |
| urlscan / URLhaus / Search / Seed | Optional; need a free urlscan.io key, an abuse.ch key, a search API key (Brave, SerpAPI, Bing, Google CSE), or seed URLs. Search rotates `site:go.id`/`ac.id`/`sch.id`/`desa.id` dorks plus pinjol and scam queries. |

Pages whose raw HTML is nearly empty (content built by JavaScript) are rendered in a guarded
headless browser before scoring (`ENABLE_PLAYWRIGHT=1`). When an AI provider is set, its verdict
is a second opinion: a page it calls illegal is VALID from a keyword score of 10. During the
contest window scans run at least every 10 minutes, and the app shows a toast, a tab counter and
(optionally) a browser notification when new VALID links appear.

Adapters run in parallel; the run's stats show each one's count, error, and duration.

Every candidate gets a keyword **signal score** (0-100; also flags compromised `.go.id`/`.ac.id`
sites) and a **TrustPositif status**: the official blocklist (~10M domains) is downloaded daily
and indexed locally as a Bloom filter, so "already blocked" sites can be hidden. Komdigi only serves
the list to Indonesian networks; a cloud host abroad falls back to the public hourly mirror
`github.com/Skiddle-ID/blocklist` (`TRUSTPOSITIF_MIRROR_REPO`).

The **Verify** tab shows unreviewed candidates strongest-first, opens each site in one reused
pop-up window (opener cut before load), and records a decision with one key:
`V` illegal, `B` not illegal, `R` unsure, `S` skip, `O` open. "Illegal" can go straight to the
submission queue; submitting to the organizer stays manual.

The **Exploit** tab is the assessment workspace. It never scans a target without an authorization record: picking a Discovery link (or pasting a URL) still requires the authorization reference, the authorizing person, and the attestation in the same panel, and the server re-checks the engagement before the first request. The scan runs check by check, and the timeline shows each check plus the AI triage step. Findings land under **Verify**, where the analyst decides CONFIRMED / false positive / needs evidence; the candidate review workflow moved to `/verify/candidates`. Defacement, RCE execution, credential attacks, persistence, and data extraction are not part of the module.

## Siap Submit (contest flow)

Rules: https://imphnen.dev/hackaton-anti-judol/info. One Valid link = 1 point; duplicates are
global and first-come; the bulk form takes 20 links per send, 3 seconds apart; submission runs
Sun 6 Dec 00.00 to Mon 7 Dec 00.00 WIB. Scope ("Judol, Pinjol, Etc."): CidukDewa covers online gambling, illegal lending, phishing, scams,
illegal investment, fake jobs and illegal drug sales.

| Step | What happens |
|---|---|
| Validity | Each inspection sets a verdict: `VALID` (live, illegal, not parked, not blocked), `BLOCKED_ID`, `NOT_JUDOL` (not clearly illegal), `PARKED`, `DEAD`, `HUB` (link hub/shortener) or `UNKNOWN`. Only `VALID` links are offered; already-blocked ones are an opt-in. |
| Link form | A gambling site on its own domain is sent as its root (`https://brand.xyz/`); a compromised `.go.id`/`.ac.id` page or a phishing/scam page on a shared host keeps its path. One entry per normalized link, so the team never duplicates itself. |
| 1. Verify | The analyst confirms each link in Verify (review gate, with a reason). |
| 2. Batches | Approved links come in batches of 20 to copy into the organizer's bulk form; "Mark sent" records them as Menunggu penilaian. A link that dies or turns parked before sending leaves the queue. |
| 3. Status | Valid / Ditolak / Duplikat from the organizer are recorded per link on the Siap Submit page. |

"Re-check stale links" re-inspects everything about to be sent that was last checked over 3 hours ago.
Operator clusters (shared trackers, favicon, certificates …) feed the hunters with new mirrors.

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
