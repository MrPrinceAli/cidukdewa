-- CidukDewa canonical schema (Supabase / PostgreSQL)
-- Mirrors the local SQLite runtime. Includes indexes and Row Level Security.
create extension if not exists pgcrypto;

-- ===========================================================================
-- Core workspace tables
-- ===========================================================================
create table if not exists workspaces (
    id uuid primary key default gen_random_uuid(),
    name text not null,
    created_at timestamptz not null default now()
);

create table if not exists workspace_members (
    id uuid primary key default gen_random_uuid(),
    workspace_id uuid not null references workspaces(id) on delete cascade,
    user_id uuid not null,
    role text not null check (role in ('owner','analyst','reviewer','submitter')),
    created_at timestamptz not null default now(),
    unique (workspace_id, user_id)
);

create table if not exists sources (
    id uuid primary key default gen_random_uuid(),
    workspace_id uuid references workspaces(id) on delete cascade,
    name text not null,
    source_type text,
    base_url text,
    terms_url text,
    coverage_description text,
    enabled boolean not null default true,
    last_fetched_at timestamptz,
    created_at timestamptz not null default now()
);

create table if not exists discovery_runs (
    id uuid primary key default gen_random_uuid(),
    workspace_id uuid not null references workspaces(id) on delete cascade,
    source_id uuid references sources(id),
    status text not null,
    started_at timestamptz not null default now(),
    completed_at timestamptz,
    items_found int not null default 0,
    error_summary text
);

create table if not exists candidates (
    id uuid primary key default gen_random_uuid(),
    workspace_id uuid not null references workspaces(id) on delete cascade,
    original_url text not null,
    normalized_input_url text,
    hostname text not null,
    category text,
    lifecycle_status text not null,
    first_seen_at timestamptz not null default now(),
    last_seen_at timestamptz not null default now(),
    created_by uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists candidate_sources (
    id uuid primary key default gen_random_uuid(),
    candidate_id uuid not null references candidates(id) on delete cascade,
    source_id uuid references sources(id),
    discovery_run_id uuid references discovery_runs(id),
    source_record_url text,
    source_published_at timestamptz,
    retrieved_at timestamptz not null default now(),
    source_excerpt text
);

create table if not exists observations (
    id uuid primary key default gen_random_uuid(),
    candidate_id uuid not null references candidates(id) on delete cascade,
    observed_url text not null,
    final_url text,
    http_status int,
    content_type text,
    page_title text,
    meta_description text,
    visible_text_excerpt text,
    redirect_chain jsonb not null default '[]'::jsonb,
    dns_summary jsonb not null default '{}'::jsonb,
    observed_at timestamptz not null default now(),
    inspector_version text,
    inspection_status text not null
);

create table if not exists evidence (
    id uuid primary key default gen_random_uuid(),
    candidate_id uuid not null references candidates(id) on delete cascade,
    observation_id uuid references observations(id) on delete set null,
    evidence_type text not null,
    storage_path text,
    sha256 text,
    mime_type text,
    byte_size bigint,
    captured_at timestamptz not null default now(),
    description text,
    created_at timestamptz not null default now()
);

create table if not exists classifications (
    id uuid primary key default gen_random_uuid(),
    candidate_id uuid not null references candidates(id) on delete cascade,
    model_provider text,
    model_name text,
    prompt_version text,
    category text,
    triage_label text,
    confidence numeric,
    result jsonb not null,
    input_evidence_ids uuid[] not null default '{}',
    created_at timestamptz not null default now()
);

create table if not exists review_decisions (
    id uuid primary key default gen_random_uuid(),
    candidate_id uuid not null references candidates(id) on delete cascade,
    reviewer_id uuid,
    decision text not null check (decision in ('APPROVE','REJECT','NEEDS_MORE_EVIDENCE')),
    reason text not null,
    created_at timestamptz not null default now()
);

create table if not exists clusters (
    id uuid primary key default gen_random_uuid(),
    workspace_id uuid not null references workspaces(id) on delete cascade,
    label text,
    description text,
    created_at timestamptz not null default now()
);

create table if not exists candidate_cluster_links (
    candidate_id uuid not null references candidates(id) on delete cascade,
    cluster_id uuid not null references clusters(id) on delete cascade,
    relationship_type text not null,
    supporting_evidence_ids uuid[] default '{}',
    confidence numeric,
    primary key (candidate_id, cluster_id, relationship_type)
);

create table if not exists submissions (
    id uuid primary key default gen_random_uuid(),
    candidate_id uuid not null references candidates(id) on delete cascade,
    contest_normalized_url text not null,
    normalization_version text not null,
    submitted_at timestamptz,
    organizer_reference text,
    organizer_status text not null default 'NOT_SUBMITTED',
    organizer_reason text,
    last_status_checked_at timestamptz,
    created_by uuid,
    created_at timestamptz not null default now()
);

create table if not exists official_reports (
    id uuid primary key default gen_random_uuid(),
    candidate_id uuid not null references candidates(id) on delete cascade,
    channel text,
    external_reference text,
    status text,
    submitted_at timestamptz,
    notes text
);

create table if not exists workspace_ai_settings (
    workspace_id uuid primary key references workspaces(id) on delete cascade,
    provider text not null default 'openai-compatible',
    base_url text not null,
    model text not null,
    api_key_enc text,
    enabled boolean not null default true,
    updated_at timestamptz not null default now()
);

create table if not exists jobs (
    id uuid primary key default gen_random_uuid(),
    workspace_id uuid not null references workspaces(id) on delete cascade,
    job_type text not null,
    payload jsonb not null default '{}'::jsonb,
    status text not null check (status in ('queued','running','succeeded','failed','cancelled')),
    attempts int not null default 0,
    max_attempts int not null default 3,
    locked_at timestamptz,
    locked_by text,
    run_after timestamptz not null default now(),
    last_error text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists audit_events (
    id uuid primary key default gen_random_uuid(),
    workspace_id uuid not null references workspaces(id) on delete cascade,
    actor_id uuid,
    entity_type text not null,
    entity_id uuid not null,
    action text not null,
    details jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

-- ===========================================================================
-- Indexes
-- ===========================================================================
create index if not exists idx_candidates_ws on candidates(workspace_id);
create index if not exists idx_candidates_host on candidates(hostname);
create index if not exists idx_candidates_status on candidates(lifecycle_status);
create index if not exists idx_candidates_created on candidates(created_at);
create index if not exists idx_submissions_norm on submissions(contest_normalized_url);
create index if not exists idx_jobs_lookup on jobs(status, run_after);
create index if not exists idx_evidence_candidate on evidence(candidate_id);
create index if not exists idx_audit_ws on audit_events(workspace_id);
create index if not exists idx_members_user on workspace_members(user_id);

-- ===========================================================================
-- Row Level Security
-- ===========================================================================
-- Helper: is the current auth user a member of this workspace?
create or replace function public.is_workspace_member(ws uuid)
returns boolean
language sql stable security definer set search_path = public as $$
  select exists (
    select 1 from workspace_members m
    where m.workspace_id = ws and m.user_id = auth.uid()
  );
$$;

-- Helper: workspace that owns a candidate (for child-table policies).
create or replace function public.candidate_workspace(cid uuid)
returns uuid
language sql stable security definer set search_path = public as $$
  select workspace_id from candidates where id = cid;
$$;

alter table workspaces enable row level security;
alter table workspace_members enable row level security;
alter table sources enable row level security;
alter table discovery_runs enable row level security;
alter table candidates enable row level security;
alter table candidate_sources enable row level security;
alter table observations enable row level security;
alter table evidence enable row level security;
alter table classifications enable row level security;
alter table review_decisions enable row level security;
alter table clusters enable row level security;
alter table candidate_cluster_links enable row level security;
alter table submissions enable row level security;
alter table official_reports enable row level security;
alter table workspace_ai_settings enable row level security;
alter table jobs enable row level security;
alter table audit_events enable row level security;

-- workspaces: members can read their workspace; owners can update.
create policy ws_select on workspaces for select using (is_workspace_member(id));
create policy ws_update on workspaces for update using (
  exists (select 1 from workspace_members m where m.workspace_id = id and m.user_id = auth.uid() and m.role = 'owner')
);

create policy wm_select on workspace_members for select using (is_workspace_member(workspace_id));
create policy wm_insert on workspace_members for insert with check (
  exists (select 1 from workspace_members m where m.workspace_id = workspace_id and m.user_id = auth.uid() and m.role = 'owner')
);

-- Workspace-scoped tables with a direct workspace_id column.
create policy sources_rw on sources for all
  using (workspace_id is null or is_workspace_member(workspace_id))
  with check (workspace_id is null or is_workspace_member(workspace_id));

create policy runs_rw on discovery_runs for all
  using (is_workspace_member(workspace_id)) with check (is_workspace_member(workspace_id));

create policy candidates_rw on candidates for all
  using (is_workspace_member(workspace_id)) with check (is_workspace_member(workspace_id));

create policy clusters_rw on clusters for all
  using (is_workspace_member(workspace_id)) with check (is_workspace_member(workspace_id));

create policy submissions_rw on submissions for all
  using (is_workspace_member(candidate_workspace(candidate_id)))
  with check (is_workspace_member(candidate_workspace(candidate_id)));

create policy reports_rw on official_reports for all
  using (is_workspace_member(candidate_workspace(candidate_id)))
  with check (is_workspace_member(candidate_workspace(candidate_id)));

create policy ai_settings_rw on workspace_ai_settings for all
  using (is_workspace_member(workspace_id)) with check (is_workspace_member(workspace_id));

create policy jobs_rw on jobs for all
  using (is_workspace_member(workspace_id)) with check (is_workspace_member(workspace_id));

create policy audit_rw on audit_events for all
  using (is_workspace_member(workspace_id)) with check (is_workspace_member(workspace_id));

-- Child tables scoped via their candidate's workspace.
create policy cs_rw on candidate_sources for all
  using (is_workspace_member(candidate_workspace(candidate_id)))
  with check (is_workspace_member(candidate_workspace(candidate_id)));

create policy obs_rw on observations for all
  using (is_workspace_member(candidate_workspace(candidate_id)))
  with check (is_workspace_member(candidate_workspace(candidate_id)));

create policy ev_rw on evidence for all
  using (is_workspace_member(candidate_workspace(candidate_id)))
  with check (is_workspace_member(candidate_workspace(candidate_id)));

create policy cls_rw on classifications for all
  using (is_workspace_member(candidate_workspace(candidate_id)))
  with check (is_workspace_member(candidate_workspace(candidate_id)));

create policy review_rw on review_decisions for all
  using (is_workspace_member(candidate_workspace(candidate_id)))
  with check (is_workspace_member(candidate_workspace(candidate_id)));

create policy ccl_rw on candidate_cluster_links for all
  using (is_workspace_member(candidate_workspace(candidate_id)))
  with check (is_workspace_member(candidate_workspace(candidate_id)));
