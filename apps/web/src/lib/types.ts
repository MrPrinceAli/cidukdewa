export type Category =
  | "ONLINE_GAMBLING"
  | "ILLEGAL_FINANCIAL_SERVICE_SUSPECTED"
  | "PHISHING"
  | "DIGITAL_SCAM"
  | "ILLEGAL_INVESTMENT"
  | "JOB_SCAM"
  | "ILLEGAL_DRUGS"
  | "OTHER_SUSPICIOUS_ACTIVITY"
  | "BENIGN"
  | "UNKNOWN";

export interface ObservedFact {
  claim: string;
  evidence_ids: string[];
  quote_or_observation: string;
}

export interface AIAnalysis {
  category: Category;
  triage_label: string;
  confidence: number;
  observed_facts: ObservedFact[];
  inferences: { statement: string; basis_evidence_ids: string[] }[];
  contradictory_evidence: { description: string; evidence_ids: string[] }[];
  missing_information: { description: string }[];
  benign_explanations_to_check: string[];
  recommended_human_action: string;
  recommended_reporting_channel: string;
  not_a_legal_determination: boolean;
}

export interface Candidate {
  id: string;
  workspace_id: string;
  original_url: string;
  normalized_input_url: string | null;
  hostname: string;
  category: string | null;
  lifecycle_status: string;
  first_seen_at: string;
  last_seen_at: string;
  created_at: string;
  updated_at: string;
  source_name?: string | null;
  review_decision?: string | null;
  organizer_status?: string | null;
  validity?: string | null;
  validity_reason?: string | null;
  signal_score?: number | null;
  signal_category?: string | null;
  trustpositif_status?: string | null;
}

export interface Observation {
  id: string;
  observed_url: string;
  final_url: string | null;
  http_status: number | null;
  content_type: string | null;
  page_title: string | null;
  meta_description: string | null;
  visible_text_excerpt: string | null;
  redirect_chain: string;
  observed_at: string;
  inspection_status: string;
}

export interface Evidence {
  id: string;
  evidence_type: string;
  storage_path: string | null;
  sha256: string | null;
  mime_type: string | null;
  byte_size: number | null;
  captured_at: string;
  description: string | null;
}

export interface Classification {
  id: string;
  model_provider: string;
  model_name: string;
  prompt_version: string;
  category: string;
  triage_label: string;
  confidence: number | null;
  result: string;
  created_at: string;
}

export interface ReviewDecision {
  id: string;
  decision: "APPROVE" | "REJECT" | "NEEDS_MORE_EVIDENCE";
  reason: string;
  created_at: string;
}

export interface Submission {
  id: string;
  contest_normalized_url: string;
  organizer_status: string;
  organizer_reference: string | null;
  submitted_at: string | null;
  created_at: string;
}

export interface CandidateBundle {
  candidate: Candidate;
  sources: { source_name: string | null; source_record_url: string | null; retrieved_at: string }[];
  observations: Observation[];
  evidence: Evidence[];
  classifications: Classification[];
  reviews: ReviewDecision[];
  submissions: Submission[];
}

export interface DashboardSummary {
  total_candidates: number;
  inspected: number;
  awaiting_review: number;
  approved: number;
  ready_to_submit: number;
  submitted: number;
  organizer_valid: number;
  organizer_rejected: number;
  organizer_duplicate: number;
  internal_duplicates: number;
  points: number;
  by_category: { category: string; count: number }[];
  by_source: { source: string; count: number }[];
}

export interface Source {
  id: string;
  name: string;
  source_type: string | null;
  base_url: string | null;
  coverage_description: string | null;
  enabled: boolean;
}

export interface DiscoverySettings {
  enabled: boolean;
  adapters: string[];
  queries: string[];
  tlds: string[];
  seed_urls: string[];
  auto_inspect: boolean;
  interval_minutes: number;
  search_provider: string;
  search_engine_id: string;
  has_api_key: boolean;
  api_key_masked: string;
  urlhaus_has_key: boolean;
  source: "workspace" | "environment";
}

export interface DiscoveryAdapter {
  key: string;
  name: string;
  enabled: boolean;
  note: string;
}

export interface DiscoveryRun {
  id: string;
  status: string;
  started_at: string;
  completed_at: string | null;
  items_found: number;
  trigger: string;
  stats: Record<string, unknown>;
  error_summary: string | null;
}

export interface DiscoveryStatus {
  settings: DiscoverySettings;
  adapters: DiscoveryAdapter[];
  runs: DiscoveryRun[];
}

export interface DiscoveryScanResult {
  run_id: string;
  trigger: string;
  adapters: string[];
  found: number;
  created: number;
  duplicates: number;
  auto_inspect: boolean;
  stats: Record<string, unknown>;
}

export interface QueueItem {
  submission_id: string;
  contest_normalized_url: string;
  organizer_status: string;
  organizer_reference: string | null;
  submitted_at: string | null;
  created_at: string;
  candidate_id: string;
  original_url: string;
  category: string | null;
  hostname: string;
  lifecycle_status: string;
}

export interface AiSettings {
  source: "workspace" | "environment" | "none";
  enabled: boolean;
  provider: string;
  base_url: string;
  model: string;
  has_api_key: boolean;
  api_key_masked: string;
}

export interface User {
  user_id: string;
  workspace_id: string;
  email: string;
  role: string;
}

export type TrustPositifStatus = "blocked" | "not_listed" | null;

export interface VerifyItem {
  id: string;
  original_url: string;
  hostname: string;
  lifecycle_status: string;
  category: string | null;
  signal_score: number;
  signal_category: string | null;
  signal_hits: string[];
  institution_compromise: boolean;
  trustpositif_status: TrustPositifStatus;
  source_name: string | null;
  source_note: string | null;
  created_at: string;
  observation: {
    final_url: string | null;
    http_status: number | null;
    page_title: string | null;
    meta_description: string | null;
    snippet: string;
    inspection_status: string;
    observed_at: string;
    redirects: number;
  } | null;
  screenshot_evidence_id: string | null;
  ai: { category: string | null; triage_label: string | null; confidence: number | null } | null;
  id_probe: {
    status: "reachable" | "unreachable" | "error_page" | "pending";
    nodes: Record<string, { ok: boolean | null; http_status?: string | null; message?: string | null }>;
    checked_at: string | null;
  } | null;
}

export interface TrustPositifInfo {
  ready: boolean;
  building: boolean;
  domains: number | null;
  updated_at: string | null;
  source_last_modified: string | null;
  last_error?: string | null;
  last_error_at?: string | null;
}

export interface VerifyQueue {
  items: VerifyItem[];
  counts: { pending: number; all_unreviewed: number; blocked_hidden: number; reviewed: number };
  trustpositif: TrustPositifInfo;
}

export type Verdict = "illegal" | "not_illegal" | "unsure";

export interface VerifyDecisionResult {
  review: { id: string; decision: string; lifecycle_status: string };
  submission: { status: string; normalized_key?: string; message?: string; already_queued?: boolean } | null;
}

// --- Hunt / Siap Submit ---
export interface ReadyItem {
  candidate_id: string;
  submission_id: string | null;
  key: string;
  url: string;
  hostname: string;
  validity: string | null;
  validity_reason: string | null;
  category: string | null;
  signal_score: number;
  trustpositif: string | null;
  first_seen_at: string | null;
  checked_hours_ago: number | null;
  needs_recheck: boolean;
  organizer_status: string | null;
  submitted_at: string | null;
  stage: "review" | "queued" | "sent";
}

export interface ReadyBatch {
  index: number;
  count: number;
  text: string;
  submission_ids: string[];
  needs_recheck: number;
}

export interface ReadyOverview {
  review: ReadyItem[];
  queued: ReadyItem[];
  batches: ReadyBatch[];
  sent: ReadyItem[];
  counts: {
    review: number;
    queued: number;
    sent: number;
    points: number;
    by_status: Record<string, number>;
    validity: Record<string, number>;
  };
  batch_size: number;
  recheck_hours: number;
  include_blocked: boolean;
  ai_used: string[];
}

// --- One-click hunt (Discovery) ---
export interface HuntJob {
  state: "running" | "stopping" | "done";
  scope: "all" | "gov";
  categories: string[];
  target: number;
  started_at: string;
  finished_at: string | null;
  round: number;
  candidates: number;
  inspected: number;
  valid: number;
  found: { candidate_id: string; hostname: string; category: string; score: number }[];
  log: string[];
  reason: string | null;
}

export interface ScoreItem {
  code: string;
  points: number;
  note: string;
  scope: "cluster" | "domain";
  domain?: string;
}

export interface ClusterMember {
  id: string;
  domain: string;
  hostname: string;
  original_url: string | null;
  validity: string | null;
  validity_reason: string | null;
  signal_score: number | null;
  trustpositif_status: string | null;
}

export interface ClusterSignal {
  class: string;
  kind: string;
  value: string;
  domains: string[];
}

export interface Cluster {
  id: string;
  size: number;
  verified: string[];
  domains: ClusterMember[];
  signals: ClusterSignal[];
  classes: string[];
  handbook_classes: string[];
  independent_classes: number;
  scoring: {
    items: ScoreItem[];
    points: number;
    points_raw: number;
    capped: boolean;
    per_domain: Record<string, ScoreItem[]>;
  };
}

export interface ClusterList {
  clusters: Cluster[];
  total: number;
}

export interface DossierPackage {
  cluster_id: string | null;
  seed_candidate_id: string;
  seed_domain: string;
  size: number;
  verified: number;
  cluster_claim: string[];
  estimate: number;
  items: string[];
}

export interface DossierList {
  packages: DossierPackage[];
  total: number;
}

// --- Authorized assessment (/exploit) ---

export type AssessmentEngagementState = "active" | "scheduled" | "expired" | "revoked";

export interface AssessmentEngagement {
  id: string;
  name: string;
  organization: string;
  authorization_ref: string;
  authorized_by: string;
  scope_note: string;
  targets: string[];
  profile: string;
  valid_from: string;
  valid_to: string;
  status: "active" | "revoked";
  state: AssessmentEngagementState;
  created_at: string;
  revoked_at: string | null;
}

export interface AssessmentCheck {
  key: string;
  name: string;
  note: string;
  workflow: string;
  requests: number;
}

export interface AssessmentAttestation {
  attested_by: string;
  authorization_ref: string;
  attested_at: string;
}

export interface AssessmentWorkflow {
  key: string;
  name: string;
  note: string;
}

export interface AssessmentReference {
  label: string;
  url: string;
}

export interface AssessmentFinding {
  id: string;
  check_id: string;
  title: string;
  severity: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW" | "INFO";
  confidence: "CONFIRMED" | "INDICATOR" | "OBSERVATION";
  endpoint: string | null;
  evidence: Record<string, unknown>;
  references: AssessmentReference[];
  remediation: string;
  created_at: string;
}

export interface AssessmentRequestLog {
  method: string;
  url: string;
  status_code: number | null;
  bytes: number | null;
  duration_ms: number | null;
  outcome: string;
  at: string;
}

export interface AssessmentAiSummary {
  executive_summary?: string;
  risk_rating?: string;
  prioritized_actions?: { priority: number; action: string; rationale: string }[];
  limitations?: string[];
  not_a_penetration_test?: boolean;
  raw?: string;
}

export interface AssessmentScan {
  id: string;
  engagement_id: string;
  target_url: string;
  hostname: string;
  profile: string;
  status: "queued" | "running" | "completed" | "failed";
  checks: string[];
  request_count: number;
  finding_counts: Record<string, number>;
  ai_summary: AssessmentAiSummary | null;
  ai_summary_at: string | null;
  error: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface AssessmentScanDetail {
  scan: AssessmentScan;
  findings: AssessmentFinding[];
  requests: AssessmentRequestLog[];
  check_runs: AssessmentCheckRun[];
  engagement: AssessmentEngagement | null;
}

export interface AssessmentCheckRun {
  check_id: string;
  name: string;
  workflow: string;
  position: number;
  status: "queued" | "running" | "completed" | "failed" | "skipped";
  findings: number;
  detail: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface AssessmentFindingQueueItem extends AssessmentFinding {
  scan_id: string;
  target_url: string;
  hostname: string;
  scan_created_at: string;
  engagement_name: string | null;
  scan_ai: AssessmentAiSummary | null;
  review_status: "PENDING" | "CONFIRMED" | "FALSE_POSITIVE" | "NEEDS_EVIDENCE";
  review_reason: string | null;
  reviewed_at: string | null;
}

export interface AssessmentFindingsQueue {
  findings: AssessmentFindingQueueItem[];
  counts: Record<string, number>;
}

export interface AssessmentAiResult {
  status: "ok" | "disabled" | "error" | "invalid_output" | "not_found";
  summary?: AssessmentAiSummary;
  message?: string;
}
