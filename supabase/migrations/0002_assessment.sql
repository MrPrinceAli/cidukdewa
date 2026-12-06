-- Authorized assessment module (Exploit page). Postgres mirror of the SQLite
-- tables in services/api/app/db.py. RLS is workspace-scoped like the rest of
-- the schema.

create table if not exists assessment_engagements (
    id uuid primary key default gen_random_uuid(),
    workspace_id uuid not null references workspaces(id) on delete cascade,
    name text not null,
    organization text not null default '',
    authorization_ref text not null,
    authorized_by text not null,
    scope_note text not null default '',
    targets jsonb not null default '[]'::jsonb,
    profile text not null default 'safe',
    valid_from timestamptz not null,
    valid_to timestamptz not null,
    status text not null check (status in ('active','revoked')),
    created_by uuid,
    created_at timestamptz not null default now(),
    revoked_at timestamptz
);

create table if not exists assessment_scans (
    id uuid primary key default gen_random_uuid(),
    workspace_id uuid not null references workspaces(id) on delete cascade,
    engagement_id uuid not null references assessment_engagements(id) on delete cascade,
    target_url text not null,
    hostname text not null,
    profile text not null default 'safe',
    status text not null check (status in ('queued','running','completed','failed')),
    checks jsonb not null default '[]'::jsonb,
    request_count int not null default 0,
    finding_counts jsonb not null default '{}'::jsonb,
    ai_summary jsonb,
    ai_summary_at timestamptz,
    error text,
    started_at timestamptz,
    completed_at timestamptz,
    created_by uuid,
    created_at timestamptz not null default now()
);

create table if not exists assessment_findings (
    id uuid primary key default gen_random_uuid(),
    workspace_id uuid not null references workspaces(id) on delete cascade,
    scan_id uuid not null references assessment_scans(id) on delete cascade,
    check_id text not null,
    title text not null,
    severity text not null check (severity in ('INFO','LOW','MEDIUM','HIGH','CRITICAL')),
    confidence text not null check (confidence in ('CONFIRMED','INDICATOR','OBSERVATION')),
    endpoint text,
    evidence jsonb not null default '{}'::jsonb,
    remediation text not null default '',
    references jsonb not null default '[]'::jsonb,
    review_status text not null default 'PENDING'
        check (review_status in ('PENDING','CONFIRMED','FALSE_POSITIVE','NEEDS_EVIDENCE')),
    review_reason text,
    reviewed_by uuid,
    reviewed_at timestamptz,
    created_at timestamptz not null default now()
);

-- Columns added after the first version of this migration.
alter table assessment_findings add column if not exists review_status text not null default 'PENDING';
alter table assessment_findings add column if not exists review_reason text;
alter table assessment_findings add column if not exists reviewed_by uuid;
alter table assessment_findings add column if not exists reviewed_at timestamptz;
alter table assessment_findings add column if not exists references jsonb not null default '[]'::jsonb;

create table if not exists assessment_check_runs (
    id uuid primary key default gen_random_uuid(),
    workspace_id uuid not null references workspaces(id) on delete cascade,
    scan_id uuid not null references assessment_scans(id) on delete cascade,
    check_id text not null,
    name text not null,
    workflow text not null default 'other',
    position int not null,
    status text not null check (status in ('queued','running','completed','failed','skipped')),
    findings int not null default 0,
    detail text,
    started_at timestamptz,
    completed_at timestamptz
);

alter table assessment_check_runs add column if not exists workflow text not null default 'other';

create table if not exists assessment_requests (
    id uuid primary key default gen_random_uuid(),
    workspace_id uuid not null references workspaces(id) on delete cascade,
    scan_id uuid not null references assessment_scans(id) on delete cascade,
    method text not null,
    url text not null,
    status_code int,
    bytes int,
    duration_ms int,
    outcome text not null,
    at timestamptz not null default now()
);

create index if not exists idx_assessment_eng_ws on assessment_engagements(workspace_id);
create index if not exists idx_assessment_scan_eng on assessment_scans(engagement_id);
create index if not exists idx_assessment_scan_ws on assessment_scans(workspace_id);
create index if not exists idx_assessment_find_scan on assessment_findings(scan_id);
create index if not exists idx_assessment_find_review on assessment_findings(workspace_id, review_status);
create index if not exists idx_assessment_check_scan on assessment_check_runs(scan_id);
create index if not exists idx_assessment_req_scan on assessment_requests(scan_id);

alter table assessment_engagements enable row level security;
alter table assessment_scans enable row level security;
alter table assessment_findings enable row level security;
alter table assessment_check_runs enable row level security;
alter table assessment_requests enable row level security;

drop policy if exists assessment_eng_select on assessment_engagements;
create policy assessment_eng_select on assessment_engagements
    for select using (is_workspace_member(workspace_id));
drop policy if exists assessment_eng_insert on assessment_engagements;
create policy assessment_eng_insert on assessment_engagements
    for insert with check (is_workspace_member(workspace_id));
drop policy if exists assessment_eng_update on assessment_engagements;
create policy assessment_eng_update on assessment_engagements
    for update using (is_workspace_member(workspace_id))
    with check (is_workspace_member(workspace_id));

drop policy if exists assessment_scan_select on assessment_scans;
create policy assessment_scan_select on assessment_scans
    for select using (is_workspace_member(workspace_id));
drop policy if exists assessment_scan_insert on assessment_scans;
create policy assessment_scan_insert on assessment_scans
    for insert with check (is_workspace_member(workspace_id));
drop policy if exists assessment_scan_update on assessment_scans;
create policy assessment_scan_update on assessment_scans
    for update using (is_workspace_member(workspace_id))
    with check (is_workspace_member(workspace_id));

drop policy if exists assessment_finding_all on assessment_findings;
create policy assessment_finding_all on assessment_findings
    for all using (is_workspace_member(workspace_id))
    with check (is_workspace_member(workspace_id));

drop policy if exists assessment_check_all on assessment_check_runs;
create policy assessment_check_all on assessment_check_runs
    for all using (is_workspace_member(workspace_id))
    with check (is_workspace_member(workspace_id));

drop policy if exists assessment_request_all on assessment_requests;
create policy assessment_request_all on assessment_requests
    for all using (is_workspace_member(workspace_id))
    with check (is_workspace_member(workspace_id));