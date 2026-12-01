# Implementation Plan

Status date: 1 December 2026.

## Architecture decision

The PRD allows two MVP shapes (§8.3). This repository implements the requested
multi-service stack:

- **Next.js** frontend (App Router, TypeScript, Tailwind, shadcn-style primitives).
- **FastAPI** backend for CRUD, auth, review, submissions, AI orchestration.
- **FastAPI + Playwright** isolated crawler for public-web inspection.
- **Rust + Axum** gateway (reverse proxy, per-IP rate limiting, health).
- **SQLite** for the local runtime; **Supabase Postgres + RLS** migration for deployment.

Rationale: keeps browser inspection out of the public API process, keeps the
frontend isolated from secrets, and gives a deployable Postgres/RLS target, while
remaining fully runnable locally with no external accounts.

## Milestones

### Milestone 0 — Foundation ✅
- Monorepo scaffold (`apps/web`, `services/{api,crawler,gateway}`, `supabase`).
- Config via environment; `.env.example`; secrets never committed.
- Local SQLite schema mirroring the Postgres model; Supabase migration + RLS.

### Milestone 1 — Intake & candidate registry ✅
- Manual URL intake + CSV import with provenance (`candidate_sources`).
- Internal de-duplication by normalized input URL before inspection.
- Discovery runs and audit events.

### Milestone 2 — Contest validation & normalization ✅
- `normalize_contest_url()` implementing exactly the organizer rules.
- `validate_contest_url()` enforcing scheme/length/credentials/port/IP/localhost.
- Unit tests cover all documented examples and edge cases.

### Milestone 3 — Safe inspection & evidence ✅
- SSRF-safe inspection (inline and crawler), bounded redirects/time/bytes.
- Observations recorded even when unreachable/blocked.
- Private evidence storage with SHA-256; authenticated retrieval only.
- Optional Playwright screenshots in the crawler.

### Milestone 4 — AI analysis ✅
- OpenAI-compatible provider interface (base URL + token).
- Per-workspace encrypted provider settings + env fallback.
- Strict Pydantic schema; evidence IDs required; disclaimer forced.
- AI never approves or submits; moves candidate to `NEEDS_REVIEW`.

### Milestone 5 — Review, submission, dashboard ✅
- Human review gate with mandatory reason.
- Contest validation + internal duplicate check before queue.
- Manual organizer result recording; points = count(VALID) only.
- Dashboard metrics and CSV/JSON exports.

### Milestone 6 — Gateway & deployment ✅ (foundation)
- Rust Axum gateway: proxy, rate limit, health.
- Docker Compose for all services; GitLab CI (tests, security tests, builds).
- Threat model and operational docs.

## Verification performed

- `services/api`: pytest — normalization, SSRF, review gate, dedupe, full API
  flow, AI safety, encrypted settings.
- `services/crawler`: pytest — SSRF + extraction safety.
- `services/gateway`: `cargo check` (compiles).
- `apps/web`: `next build` (type-check + lint + static generation).
- End-to-end smoke: API auth + candidate intake + dashboard over HTTP; gateway
  proxying `/api/v1/*`; Next.js serving login/dashboard routes.

## Next steps (post-MVP)

1. Enable the Postgres adapter in the API DB layer (SQLite → asyncpg/Supabase).
2. Move auth to Supabase Auth and enforce RLS end-to-end.
3. Promote inline jobs to a long-running worker polling the `jobs` table.
4. External source adapters (OJK, URLhaus, OpenPhish, urlscan) with rate limits.
5. Evidence package export (zip + manifest) and official-report tracking UI.
6. P1 correlation graph (Cytoscape.js) and passive DNS/RDAP enrichment.
