"""SQLite persistence layer for the local MVP.

The canonical, deployable schema (Postgres + RLS) lives in
``supabase/migrations/0001_init.sql``. This module mirrors the same concepts in
SQLite so the MVP runs with zero external infrastructure. Swapping to Postgres is
a matter of implementing ``Database`` against a DSN; query shapes stay the same.

All data is workspace-scoped. Every query used by the app filters by
``workspace_id`` so a user can never read another workspace's records.
"""
from __future__ import annotations

import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path

from .config import get_settings

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL DEFAULT 'owner',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workspaces (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workspace_members (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    role TEXT NOT NULL CHECK (role IN ('owner','analyst','reviewer','submitter')),
    created_at TEXT NOT NULL,
    UNIQUE (workspace_id, user_id)
);

CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    workspace_id TEXT REFERENCES workspaces(id),
    name TEXT NOT NULL,
    source_type TEXT,
    base_url TEXT,
    terms_url TEXT,
    coverage_description TEXT,
    enabled INTEGER NOT NULL DEFAULT 1,
    last_fetched_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS discovery_runs (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(id),
    source_id TEXT REFERENCES sources(id),
    status TEXT NOT NULL,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    items_found INTEGER NOT NULL DEFAULT 0,
    error_summary TEXT,
    trigger TEXT,
    stats TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS candidates (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(id),
    original_url TEXT NOT NULL,
    normalized_input_url TEXT,
    hostname TEXT NOT NULL,
    category TEXT,
    lifecycle_status TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    created_by TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    signal_score INTEGER NOT NULL DEFAULT 0,
    signal_category TEXT,
    signal_hits TEXT NOT NULL DEFAULT '[]',
    institution_compromise INTEGER NOT NULL DEFAULT 0,
    trustpositif_status TEXT,
    trustpositif_checked_at TEXT,
    id_probe_status TEXT,
    id_probe_detail TEXT,
    id_probe_at TEXT,
    registrable_domain TEXT,
    validity TEXT,
    validity_reason TEXT,
    validated_at TEXT
);

CREATE TABLE IF NOT EXISTS candidate_sources (
    id TEXT PRIMARY KEY,
    candidate_id TEXT NOT NULL REFERENCES candidates(id),
    source_id TEXT REFERENCES sources(id),
    discovery_run_id TEXT REFERENCES discovery_runs(id),
    source_record_url TEXT,
    source_published_at TEXT,
    retrieved_at TEXT NOT NULL,
    source_excerpt TEXT
);

CREATE TABLE IF NOT EXISTS observations (
    id TEXT PRIMARY KEY,
    candidate_id TEXT NOT NULL REFERENCES candidates(id),
    observed_url TEXT NOT NULL,
    final_url TEXT,
    http_status INTEGER,
    content_type TEXT,
    page_title TEXT,
    meta_description TEXT,
    visible_text_excerpt TEXT,
    redirect_chain TEXT NOT NULL DEFAULT '[]',
    dns_summary TEXT NOT NULL DEFAULT '{}',
    observed_at TEXT NOT NULL,
    inspector_version TEXT,
    inspection_status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence (
    id TEXT PRIMARY KEY,
    candidate_id TEXT NOT NULL REFERENCES candidates(id),
    observation_id TEXT REFERENCES observations(id),
    evidence_type TEXT NOT NULL,
    storage_path TEXT,
    sha256 TEXT,
    mime_type TEXT,
    byte_size INTEGER,
    captured_at TEXT NOT NULL,
    description TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS classifications (
    id TEXT PRIMARY KEY,
    candidate_id TEXT NOT NULL REFERENCES candidates(id),
    model_provider TEXT,
    model_name TEXT,
    prompt_version TEXT,
    category TEXT,
    triage_label TEXT,
    confidence REAL,
    result TEXT NOT NULL,
    input_evidence_ids TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS review_decisions (
    id TEXT PRIMARY KEY,
    candidate_id TEXT NOT NULL REFERENCES candidates(id),
    reviewer_id TEXT,
    decision TEXT NOT NULL CHECK (decision IN ('APPROVE','REJECT','NEEDS_MORE_EVIDENCE')),
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS submissions (
    id TEXT PRIMARY KEY,
    candidate_id TEXT NOT NULL REFERENCES candidates(id),
    contest_normalized_url TEXT NOT NULL,
    normalization_version TEXT NOT NULL,
    submitted_at TEXT,
    organizer_reference TEXT,
    organizer_status TEXT NOT NULL DEFAULT 'NOT_SUBMITTED',
    organizer_reason TEXT,
    last_status_checked_at TEXT,
    created_by TEXT,
    created_at TEXT NOT NULL
);

-- One-time per-workspace attestation for the assessment module. Recorded once
-- by the operator; scans afterwards carry no per-target authorization block.
CREATE TABLE IF NOT EXISTS workspace_attestations (
    workspace_id TEXT PRIMARY KEY REFERENCES workspaces(id),
    attested_by TEXT NOT NULL,
    authorization_ref TEXT NOT NULL,
    attested_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workspace_discovery_settings (
    workspace_id TEXT PRIMARY KEY REFERENCES workspaces(id),
    enabled INTEGER NOT NULL DEFAULT 1,
    adapters TEXT NOT NULL DEFAULT '["urlhaus","openphish","search","seed"]',
    queries TEXT NOT NULL DEFAULT '',
    tlds TEXT NOT NULL DEFAULT '',
    seed_urls TEXT NOT NULL DEFAULT '',
    auto_inspect INTEGER NOT NULL DEFAULT 1,
    interval_minutes INTEGER NOT NULL DEFAULT 0,
    search_provider TEXT NOT NULL DEFAULT 'serpapi',
    search_api_key_enc TEXT,
    search_engine_id TEXT,
    urlhaus_api_key_enc TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workspace_ai_settings (
    workspace_id TEXT PRIMARY KEY REFERENCES workspaces(id),
    provider TEXT NOT NULL DEFAULT 'openai-compatible',
    base_url TEXT NOT NULL,
    model TEXT NOT NULL,
    api_key_enc TEXT,
    enabled INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(id),
    job_type TEXT NOT NULL,
    payload TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL CHECK (status IN ('queued','running','succeeded','failed','cancelled')),
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    locked_at TEXT,
    locked_by TEXT,
    run_after TEXT NOT NULL,
    last_error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(id),
    actor_id TEXT,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    action TEXT NOT NULL,
    details TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

-- Operator fingerprints observed on a candidate's public page (tracker IDs,
-- favicon hash, certificate, APK, naming pattern, infrastructure). Shared
-- values link domains into clusters; weak ones (IP/NS) never link alone.
CREATE TABLE IF NOT EXISTS fingerprints (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(id),
    candidate_id TEXT NOT NULL REFERENCES candidates(id),
    domain TEXT NOT NULL,
    kind TEXT NOT NULL,
    value TEXT NOT NULL,
    signal_class TEXT NOT NULL,
    weak INTEGER NOT NULL DEFAULT 0,
    observed_at TEXT NOT NULL,
    UNIQUE (candidate_id, kind, value)
);

-- Structured facts extracted from the latest public observation (legal claims,
-- publicly displayed payment details, ads, mirrors, server fingerprint, RDAP...).
CREATE TABLE IF NOT EXISTS page_facts (
    candidate_id TEXT PRIMARY KEY REFERENCES candidates(id),
    workspace_id TEXT NOT NULL REFERENCES workspaces(id),
    facts TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL
);

-- Every model call (which models the team actually used, for the write-up).
CREATE TABLE IF NOT EXISTS ai_usage (
    id TEXT PRIMARY KEY,
    workspace_id TEXT,
    provider TEXT,
    model TEXT,
    base_url TEXT,
    purpose TEXT NOT NULL,
    ok INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

-- --- Authorized web-assessment module -------------------------------------
-- An engagement is an explicit authorization record: who authorized it, under
-- which reference, for which exact hosts, and until when. The assessment engine
-- is fail-closed: a request is only sent when its host matches an active row.
CREATE TABLE IF NOT EXISTS assessment_engagements (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(id),
    name TEXT NOT NULL,
    organization TEXT NOT NULL DEFAULT '',
    authorization_ref TEXT NOT NULL,
    authorized_by TEXT NOT NULL,
    scope_note TEXT NOT NULL DEFAULT '',
    targets TEXT NOT NULL DEFAULT '[]',
    profile TEXT NOT NULL DEFAULT 'safe',
    valid_from TEXT NOT NULL,
    valid_to TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active','revoked')),
    created_by TEXT,
    created_at TEXT NOT NULL,
    revoked_at TEXT
);

CREATE TABLE IF NOT EXISTS assessment_scans (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(id),
    engagement_id TEXT NOT NULL REFERENCES assessment_engagements(id),
    target_url TEXT NOT NULL,
    hostname TEXT NOT NULL,
    profile TEXT NOT NULL DEFAULT 'safe',
    status TEXT NOT NULL CHECK (status IN ('queued','running','completed','failed')),
    checks TEXT NOT NULL DEFAULT '[]',
    request_count INTEGER NOT NULL DEFAULT 0,
    finding_counts TEXT NOT NULL DEFAULT '{}',
    ai_summary TEXT,
    ai_summary_at TEXT,
    error TEXT,
    started_at TEXT,
    completed_at TEXT,
    created_by TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assessment_findings (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(id),
    scan_id TEXT NOT NULL REFERENCES assessment_scans(id),
    check_id TEXT NOT NULL,
    title TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('INFO','LOW','MEDIUM','HIGH','CRITICAL')),
    confidence TEXT NOT NULL CHECK (confidence IN ('CONFIRMED','INDICATOR','OBSERVATION')),
    endpoint TEXT,
    evidence TEXT NOT NULL DEFAULT '{}',
    remediation TEXT NOT NULL DEFAULT '',
    reference_links TEXT NOT NULL DEFAULT '[]',
    review_status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (review_status IN ('PENDING','CONFIRMED','FALSE_POSITIVE','NEEDS_EVIDENCE')),
    review_reason TEXT,
    reviewed_by TEXT,
    reviewed_at TEXT,
    created_at TEXT NOT NULL
);

-- Step-by-step progress for the Exploit page: one row per check plus the AI
-- triage step, updated by the scan worker as it runs.
CREATE TABLE IF NOT EXISTS assessment_check_runs (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(id),
    scan_id TEXT NOT NULL REFERENCES assessment_scans(id),
    check_id TEXT NOT NULL,
    name TEXT NOT NULL,
    workflow TEXT NOT NULL DEFAULT 'other',
    position INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('queued','running','completed','failed','skipped')),
    findings INTEGER NOT NULL DEFAULT 0,
    detail TEXT,
    started_at TEXT,
    completed_at TEXT
);

-- One row per outbound request, for the assessment audit trail and report.
CREATE TABLE IF NOT EXISTS assessment_requests (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(id),
    scan_id TEXT NOT NULL REFERENCES assessment_scans(id),
    method TEXT NOT NULL,
    url TEXT NOT NULL,
    status_code INTEGER,
    bytes INTEGER,
    duration_ms INTEGER,
    outcome TEXT NOT NULL,
    at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_assessment_eng_ws ON assessment_engagements(workspace_id);
CREATE INDEX IF NOT EXISTS idx_assessment_scan_eng ON assessment_scans(engagement_id);
CREATE INDEX IF NOT EXISTS idx_assessment_scan_ws ON assessment_scans(workspace_id);
CREATE INDEX IF NOT EXISTS idx_assessment_find_scan ON assessment_findings(scan_id);
CREATE INDEX IF NOT EXISTS idx_assessment_check_scan ON assessment_check_runs(scan_id);
CREATE INDEX IF NOT EXISTS idx_assessment_req_scan ON assessment_requests(scan_id);
CREATE INDEX IF NOT EXISTS idx_fp_value ON fingerprints(workspace_id, kind, value);
CREATE INDEX IF NOT EXISTS idx_fp_domain ON fingerprints(workspace_id, domain);
CREATE INDEX IF NOT EXISTS idx_candidates_ws ON candidates(workspace_id);
CREATE INDEX IF NOT EXISTS idx_candidates_host ON candidates(hostname);
CREATE INDEX IF NOT EXISTS idx_candidates_status ON candidates(lifecycle_status);
CREATE INDEX IF NOT EXISTS idx_candidates_created ON candidates(created_at);
CREATE INDEX IF NOT EXISTS idx_submissions_norm ON submissions(contest_normalized_url);
CREATE INDEX IF NOT EXISTS idx_jobs_lookup ON jobs(status, run_after);
CREATE INDEX IF NOT EXISTS idx_evidence_candidate ON evidence(candidate_id);
CREATE INDEX IF NOT EXISTS idx_audit_ws ON audit_events(workspace_id);
"""


def utcnow() -> str:
    """Return the current UTC time as an ISO-8601 string."""
    return datetime.now(UTC).isoformat()


def new_id() -> str:
    return str(uuid.uuid4())


_CORRUPT_MARKERS = ("file is not a database", "database disk image is malformed", "file is encrypted")


def _quarantine_corrupt_db(path: Path) -> None:
    """Move a corrupt SQLite file (and its -wal/-shm siblings) aside so a fresh DB
    can be created. A corrupt file on a persistent volume otherwise crash-loops the
    service on every start; losing an unreadable file loses nothing recoverable."""
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(path) + suffix)
        if p.exists():
            try:
                p.rename(p.with_name(f"{p.name}.corrupt-{stamp}"))
            except OSError:
                p.unlink(missing_ok=True)
    print(f"[db] corrupt database quarantined, recreating: {path}")


def _open(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")  # reads the header: raises on a corrupt file
    return conn


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    settings = get_settings()
    path = db_path or settings.sqlite_path
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        return _open(path)
    except sqlite3.DatabaseError as exc:
        if path != Path(":memory:") and any(m in str(exc).lower() for m in _CORRUPT_MARKERS):
            _quarantine_corrupt_db(path)
            return _open(path)
        raise


def _migrate(conn: sqlite3.Connection) -> None:
    """Add columns introduced after the first release, without dropping data."""
    cols = {row[1] for row in conn.execute("PRAGMA table_info(discovery_runs)").fetchall()}
    if cols:
        if "trigger" not in cols:
            conn.execute("ALTER TABLE discovery_runs ADD COLUMN trigger TEXT")
        if "stats" not in cols:
            conn.execute("ALTER TABLE discovery_runs ADD COLUMN stats TEXT NOT NULL DEFAULT '{}'")
    ccols = {row[1] for row in conn.execute("PRAGMA table_info(candidates)").fetchall()}
    if ccols:
        for name, ddl in (
            ("signal_score", "INTEGER NOT NULL DEFAULT 0"),
            ("signal_category", "TEXT"),
            ("signal_hits", "TEXT NOT NULL DEFAULT '[]'"),
            ("institution_compromise", "INTEGER NOT NULL DEFAULT 0"),
            ("trustpositif_status", "TEXT"),
            ("trustpositif_checked_at", "TEXT"),
            ("id_probe_status", "TEXT"),
            ("id_probe_detail", "TEXT"),
            ("id_probe_at", "TEXT"),
            ("registrable_domain", "TEXT"),
            ("validity", "TEXT"),
            ("validity_reason", "TEXT"),
            ("validated_at", "TEXT"),
        ):
            if name not in ccols:
                conn.execute(f"ALTER TABLE candidates ADD COLUMN {name} {ddl}")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_candidates_score ON candidates(signal_score)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_candidates_regdom ON candidates(registrable_domain)")
    dcols = {row[1] for row in conn.execute("PRAGMA table_info(workspace_discovery_settings)").fetchall()}
    if dcols and "urlhaus_api_key_enc" not in dcols:
        conn.execute("ALTER TABLE workspace_discovery_settings ADD COLUMN urlhaus_api_key_enc TEXT")
    fcols = {row[1] for row in conn.execute("PRAGMA table_info(assessment_findings)").fetchall()}
    if fcols:
        for name, ddl in (
            ("review_status", "TEXT NOT NULL DEFAULT 'PENDING'"),
            ("review_reason", "TEXT"),
            ("reviewed_by", "TEXT"),
            ("reviewed_at", "TEXT"),
            ("reference_links", "TEXT NOT NULL DEFAULT '[]'"),
        ):
            if name not in fcols:
                conn.execute(f"ALTER TABLE assessment_findings ADD COLUMN {name} {ddl}")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_assessment_find_review"
            " ON assessment_findings(workspace_id, review_status)"
        )
    rcols = {row[1] for row in conn.execute("PRAGMA table_info(assessment_check_runs)").fetchall()}
    if rcols and "workflow" not in rcols:
        conn.execute(
            "ALTER TABLE assessment_check_runs ADD COLUMN workflow TEXT NOT NULL DEFAULT 'other'"
        )


def init_db(db_path: Path | None = None) -> None:
    """Create the schema and seed a default workspace + local user."""
    conn = connect(db_path)
    try:
        conn.executescript(SCHEMA)
        _migrate(conn)
        _seed(conn)
        conn.commit()
    finally:
        conn.close()


def _seed(conn: sqlite3.Connection) -> None:
    settings = get_settings()
    existing = conn.execute("SELECT id FROM workspaces LIMIT 1").fetchone()
    if existing:
        return
    ws_id = new_id()
    user_id = new_id()
    now = utcnow()
    conn.execute("INSERT INTO workspaces (id, name, created_at) VALUES (?,?,?)", (ws_id, "Default Workspace", now))
    conn.execute(
        "INSERT INTO users (id, email, role, created_at) VALUES (?,?,?,?)",
        (user_id, settings.dev_user_email, "owner", now),
    )
    conn.execute(
        "INSERT INTO workspace_members (id, workspace_id, user_id, role, created_at) VALUES (?,?,?,?,?)",
        (new_id(), ws_id, user_id, "owner", now),
    )
    # Built-in source entries covering the PRD's initial source categories.
    builtins = [
        ("Official OJK / regulator warnings", "official", "https://www.ojk.go.id", "Official regulator warnings and licensed-entity lists. A warning list is not an illegality oracle."),
        ("URLhaus (malware indicators)", "threat_feed", "https://urlhaus.abuse.ch", "Malware-related URL indicators only. Not a gambling database, not a legal verdict."),
        ("OpenPhish (phishing indicators)", "threat_feed", "https://openphish.com", "Phishing indicators only. Respect feed terms and license."),
        ("Manual analyst import", "manual", "", "URLs submitted manually or via CSV by team members."),
    ]
    for name, stype, base, coverage in builtins:
        conn.execute(
            "INSERT INTO sources (id, workspace_id, name, source_type, base_url, coverage_description, enabled, created_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (new_id(), None, name, stype, base, coverage, 1, now),
        )


def get_default_workspace(conn: sqlite3.Connection) -> sqlite3.Row:
    return conn.execute("SELECT * FROM workspaces ORDER BY created_at LIMIT 1").fetchone()


def get_default_user(conn: sqlite3.Connection) -> sqlite3.Row:
    return conn.execute("SELECT * FROM users ORDER BY created_at LIMIT 1").fetchone()


def row_to_dict(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row is not None else None


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict]:
    return [dict(r) for r in rows]


def audit(conn: sqlite3.Connection, workspace_id: str, actor_id: str | None, entity_type: str, entity_id: str, action: str, details: dict | None = None) -> None:
    import json

    conn.execute(
        "INSERT INTO audit_events (id, workspace_id, actor_id, entity_type, entity_id, action, details, created_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (new_id(), workspace_id, actor_id, entity_type, entity_id, action, json.dumps(details or {}), utcnow()),
    )
