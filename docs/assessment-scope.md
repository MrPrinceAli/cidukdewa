# Authorized assessment module (`/exploit`)

This module turns the old one-by-one Verify workspace slot into an **authorized,
non-destructive web assessment** workspace. It is an assessment tool, not an
exploitation framework: its purpose is to collect defensible evidence and
remediation guidance for a target the operator is explicitly authorized to test.

## Hard boundary

Included:

- Header/TLS/cookie configuration review
- Reachability of well-known sensitive files (`.env`, `.git`, backups, `phpinfo`,
  server-status, actuator), **content inspected in memory only**
- Admin/login surface discovery, **without credential attempts**
- CORS policy, reflected-input marker, SQL error signature, benign template
  arithmetic, open-redirect indicator
- CMS/XML-RPC surface identification
- Per-request audit log, evidence hashes are not needed because bodies are never
  persisted; evidence is bounded to status, headers, byte counts, parameter names
  and scanner-generated markers
- Markdown technical report and optional AI triage

Excluded by design, in code and in the UI:

- Defacement or any content modification
- RCE validation by command execution
- Credential attacks, brute force, default-password spraying
- File upload, persistence, lateral movement
- Bulk data extraction, database dumping, LFI/RFI content reads
- Auto-scanning of domains discovered by the OSINT pipeline

Deep validation of XSS, SQLi (including time-based), SSRF, LFI/RFI and RCE is
manual work under the engagement's rules of engagement. The scanner reports these
as `INDICATOR` findings and stops there.

## Authorization model

The operator records a **one-time workspace attestation**: the authorization
reference and the authorizing person. It is stored in
`workspace_attestations` (audit-logged) and can be revoked from Settings, which
stops new scans until it is recorded again. The attestation is not per target.

An engagement is valid only when all of the following hold:

| Field | Rule |
|---|---|
| `authorization_ref` | Taken from the workspace attestation |
| `authorized_by` | Taken from the workspace attestation |
| `targets` | At least one host; `example.com` covers apex + subdomains, `*.example.com` covers subdomains only |
| `valid_from` / `valid_to` | Current UTC time must be inside the window |
| `status` | Must not be revoked |

Without an attestation, the first quick-scan still requires the attestation
fields; after they are stored, the Exploit page shows no authorization block at
all. Revoking the attestation (Settings) puts the one-time prompt back.

Every request is preceded by `assessment_scope.authorize_target`. A host outside
the allowlist produces HTTP 403 before any network call. Both allow and deny
decisions are written to `audit_events`. Redirects are followed only when the next
hop's host is covered; an off-scope redirect is recorded and not followed.

## Checks

| Workflow | Key | Requests | What it does |
|---|---|---|---|
| surface | `headers` | 0 (baseline) | HTTPS, HSTS/CSP/XCTO/frame-ancestors/referrer/permissions, cookie flags, server version disclosure |
| surface | `wellknown` | 3 | `security.txt`, `robots.txt` (sensitive paths only), OpenID configuration |
| surface | `integrity` | 1–2 | CMS fingerprint and WordPress XML-RPC reachability; no writes |
| exposure | `exposure` | 8 | GET `/.env`, `/.git/HEAD`, `/.git/config`, `/.DS_Store`, `/server-status`, `/phpinfo.php`, `/backup.zip`, `/actuator/health`; stores status/type/size only |
| exposure | `backup` | 5 | GET common backup names (`.sql`, `.zip`, `.tar.gz`, `.bak`); flags non-HTML archives |
| exposure | `admin` | 5 | GET admin/login paths; classifies reachable login, protected surface, or dashboard markers |
| exposure | `api` | 4 | Detects exposed OpenAPI/Swagger docs and a GraphQL endpoint; no introspection query |
| injection | `cors` | 1 | Sends `Origin: https://example.org`; checks ACAO/ACAC |
| injection | `reflection` | 1 | Appends an alphanumeric marker; reports reflection, not execution |
| injection | `sqli` | 1 | Appends `'` to one parameter; detects DB error signatures, no extraction |
| injection | `ssti` | 1 | Sends `{{7331*3}}`; looks for `21993`; no command execution |
| injection | `redirect` | 1 | Replaces a redirect-like parameter with `https://example.org/...`; reports `Location`, does not follow |
| ai | `ai_triage` | 0 | Runs automatically after the checks when a provider is configured |

Limits (environment):

```
ASSESSMENT_MAX_REQUESTS=40
ASSESSMENT_REQUEST_GAP_SECONDS=0.7
ASSESSMENT_PROBE_TIMEOUT_SECONDS=8
ASSESSMENT_SCAN_DEADLINE_SECONDS=90
```

The per-host delay plus the fixed budget keeps the scan polite; a worker thread
runs it, and the UI polls the scan row until it completes. Each check is recorded
in `assessment_check_runs` with its `workflow` and as `queued → running →
completed/failed/skipped`; the AI triage step is recorded the same way. The Exploit
page renders the timeline grouped by workflow with a per-group progress bar, so
the AI automation's position is always visible.

## Reference knowledge (not executed)

Each finding links to documentation for **manual** validation:

| Check | Reference |
|---|---|
| `cors` | PayloadsAllTheThings — CORS misconfiguration |
| `reflection` | PayloadsAllTheThings — XSS Injection |
| `sqli` | PayloadsAllTheThings — SQL Injection |
| `ssti` | PayloadsAllTheThings — Server Side Template Injection |
| `redirect` | PayloadsAllTheThings — Open Redirect |
| `headers`, `wellknown` | Nuclei `http/misconfiguration` + OWASP WSTG configuration testing |
| `exposure`, `backup` | Nuclei `http/exposures` |
| `admin` | Nuclei `http/exposed-panels` |
| `api` | OWASP WSTG API testing |
| `integrity` | Nuclei `http/technologies` |

`services/api/app/services/assessment/knowledge.py` holds the mapping. No payload
list and no nuclei template is executed: the linker only adds a URL to the finding,
the report, and the AI context, and the AI prompt forbids turning references into
payloads.

## One-click flow (`/exploit`)

The page no longer has a separate registration form. Pick a Discovery candidate
or paste a URL, tick the check workflow, fill the authorization reference and the
authorizing person inline, attest, and press Start. `POST /api/v1/assessment/quick-scan`
reuses an active engagement that already covers the host, or creates one from the
inline fields. The attestation and the authorization reference remain mandatory;
without them the API returns 422 and no request is sent. Removing the separate
form does not remove the scope check.

## Finding review (`/verify`)

Findings start as `PENDING`. Verify lists them with severity, confidence, target,
evidence and remediation, plus the scan's AI summary when available. The analyst
decides `CONFIRMED`, `FALSE_POSITIVE`, or `NEEDS_EVIDENCE` with a reason; the
decision is audited. Only confirmed findings belong in a final report. The old
candidate verification workspace remains available at `/verify/candidates`.

## AI integration

The provider is the existing generic OpenAI-compatible configuration, read from
environment or workspace settings:

```
AI_PROVIDER=openai-compatible
AI_BASE_URL=https://provider.example/v1
AI_MODEL=model-name
AI_API_KEY=...
```

Workspace settings written from **Settings → AI Provider** override the
environment and are stored encrypted (Fernet, `AI_CONFIG_KEY` or
`SESSION_SECRET`). The assessment AI call (`POST /api/v1/assessment/scans/{id}/ai`)
receives only finding metadata. It is instructed to rank remediation and write an
executive summary, never to produce payloads or exploitation steps. The response
is stored as JSON on the scan and included in the UI. With no provider configured,
the scan and report still work; the AI step shows as `skipped` in the timeline.
When a provider is configured, the worker runs triage automatically after the
checks and records the step.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/assessment/checks` | Available non-destructive checks |
| GET | `/api/v1/assessment/engagements` | List engagements with derived state |
| POST | `/api/v1/assessment/engagements` | Register authorization (requires `attestation: true`) |
| POST | `/api/v1/assessment/engagements/{id}/revoke` | Revoke immediately |
| POST | `/api/v1/assessment/quick-scan` | One-step authorize-and-scan; 422 without attestation/reference |
| POST | `/api/v1/assessment/scans` | Start a scan on an existing engagement; 403 outside scope |
| GET | `/api/v1/assessment/scans?engagement_id=` | Scan history |
| GET | `/api/v1/assessment/scans/{id}` | Scan + findings + check timeline + request audit |
| POST | `/api/v1/assessment/scans/{id}/ai` | AI triage (analysis only) |
| GET | `/api/v1/assessment/scans/{id}/report` | Download Markdown report |
| GET | `/api/v1/assessment/findings?review_status=&severity=` | Finding validation queue |
| POST | `/api/v1/assessment/findings/{id}/review` | CONFIRMED / FALSE_POSITIVE / NEEDS_EVIDENCE |

## Operating procedure

1. Obtain written authorization: the reference and the authorizing person.
2. On `/exploit`, pick a Discovery candidate or paste the target, select checks,
   fill the authorization fields, tick the attestation, and press Start.
3. Watch the check timeline. `CONFIRMED` findings were observed directly;
   `INDICATOR` findings need manual validation under the ROE.
4. On `/verify`, adjudicate each finding with a reason. Only confirmed findings
   belong in a final report.
5. Export the report, attach it to the authorized reporting channel, and revoke
   the scope when the window ends.

## Verification

`services/api/tests/test_assessment.py` covers host matching, expired/revoked
engagements, the fail-closed gate (no network call for an out-of-scope host),
header/cookie/DB-error helpers, a full stubbed scan, evidence redaction (response
bodies and secrets never persisted), report content, and API-level 403/422/401
behavior. The suite runs without network access.