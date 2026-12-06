import type { AiSettings, CandidateBundle, Candidate, DashboardSummary, QueueItem, Source, User } from "./types";

// Empty string means "same origin", so a Vercel rewrite/proxy can forward
// `/api` and `/evidence` to the backend (keeping cookies first-party).
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    credentials: "include",
    ...init,
    headers: {
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...(init?.headers || {}),
    },
  });
  const text = await res.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }
  if (!res.ok) {
    const message =
      (data as { detail?: string } | null)?.detail || `Permintaan gagal (${res.status})`;
    throw new ApiError(res.status, message);
  }
  return data as T;
}

export const api = {
  login: (email: string, password: string) =>
    request<{ user: User }>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  logout: () => request<{ status: string }>("/api/v1/auth/logout", { method: "POST" }),
  me: () => request<{ user: User }>("/api/v1/me"),
  dashboard: () => request<DashboardSummary>("/api/v1/dashboard/summary"),
  sources: () => request<{ sources: Source[] }>("/api/v1/sources"),
  createSource: (payload: Record<string, unknown>) =>
    request<{ id: string }>("/api/v1/sources", { method: "POST", body: JSON.stringify(payload) }),
  addCandidate: (url: string, source_id?: string) =>
    request<{ candidate: Candidate }>("/api/v1/candidates", {
      method: "POST",
      body: JSON.stringify({ url, source_id }),
    }),
  importUrls: (payload: { urls?: string[]; csv_text?: string; source_id?: string }) =>
    request<{ accepted: number; rejected: { url: string; reason: string }[]; duplicates: number }>(
      "/api/v1/discovery/import",
      { method: "POST", body: JSON.stringify(payload) },
    ),
  candidates: (params: { status?: string; category?: string; q?: string; limit?: number }) => {
    const search = new URLSearchParams();
    if (params.limit) search.set("limit", String(params.limit));
    if (params.status) search.set("status", params.status);
    if (params.category) search.set("category", params.category);
    if (params.q) search.set("q", params.q);
    const qs = search.toString();
    return request<{ candidates: Candidate[] }>(`/api/v1/candidates${qs ? `?${qs}` : ""}`);
  },
  candidate: (id: string) => request<CandidateBundle>(`/api/v1/candidates/${id}`),
  inspect: (id: string) => request<Record<string, unknown>>(`/api/v1/candidates/${id}/inspect`, { method: "POST" }),
  analyze: (id: string) => request<Record<string, unknown>>(`/api/v1/candidates/${id}/analyze`, { method: "POST" }),
  review: (id: string, decision: string, reason: string) =>
    request<Record<string, unknown>>(`/api/v1/candidates/${id}/review`, {
      method: "POST",
      body: JSON.stringify({ decision, reason }),
    }),
  prepareSubmission: (id: string) =>
    request<{ status: string; normalized_key?: string; submission_id?: string; message?: string }>(
      `/api/v1/candidates/${id}/prepare-submission`,
      { method: "POST" },
    ),
  queue: () => request<{ queue: QueueItem[] }>("/api/v1/submissions/queue"),
  recordResult: (id: string, payload: Record<string, unknown>) =>
    request<Record<string, unknown>>(`/api/v1/submissions/${id}/record-result`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  discoveryStatus: () => request<import("./types").DiscoveryStatus>("/api/v1/discovery/status"),
  saveDiscovery: (payload: Record<string, unknown>) =>
    request<{ settings: import("./types").DiscoverySettings; adapters: import("./types").DiscoveryAdapter[] }>(
      "/api/v1/settings/discovery",
      { method: "PUT", body: JSON.stringify(payload) },
    ),
  scanDiscovery: (payload: Record<string, unknown>) =>
    request<import("./types").DiscoveryScanResult>("/api/v1/discovery/scan", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  discoveryRuns: () => request<{ runs: import("./types").DiscoveryRun[] }>("/api/v1/discovery/runs"),
  verifyQueue: (params: { include_blocked?: boolean; include_unreachable?: boolean; min_score?: number; limit?: number }) => {
    const search = new URLSearchParams();
    if (params.include_blocked) search.set("include_blocked", "true");
    if (params.include_unreachable) search.set("include_unreachable", "true");
    if (params.min_score) search.set("min_score", String(params.min_score));
    search.set("limit", String(params.limit ?? 150));
    return request<import("./types").VerifyQueue>(`/api/v1/verify/queue?${search.toString()}`);
  },
  probeFromIndonesia: (id: string) =>
    request<import("./types").VerifyItem>(`/api/v1/verify/${id}/probe-id`, { method: "POST" }),
  verifyItem: (id: string) => request<import("./types").VerifyItem>(`/api/v1/verify/item/${id}`),
  verifyDecision: (
    id: string,
    payload: { verdict: import("./types").Verdict; reason: string; category?: string; prepare: boolean },
  ) =>
    request<import("./types").VerifyDecisionResult>(`/api/v1/verify/${id}/decision`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  trustpositifRefresh: () =>
    request<import("./types").TrustPositifInfo>("/api/v1/trustpositif/refresh", { method: "POST" }),
  huntJobStart: (payload: { scope: "all" | "gov"; categories: string[]; target: number }) =>
    request<import("./types").HuntJob>("/api/v1/discovery/hunt", { method: "POST", body: JSON.stringify(payload) }),
  huntJobStatus: () => request<{ job: import("./types").HuntJob | null }>("/api/v1/discovery/hunt"),
  huntJobStop: () => request<{ job: import("./types").HuntJob | null }>("/api/v1/discovery/hunt/stop", { method: "POST" }),
  huntClusters: (limit = 100) =>
    request<import("./types").ClusterList>(`/api/v1/hunt/clusters?limit=${limit}`),
  dossierPackages: () =>
    request<import("./types").DossierList>("/api/v1/hunt/dossier"),
  downloadDossier: async (candidateId: string, team: string, contact: string) => {
    const q = `team=${encodeURIComponent(team)}&contact=${encodeURIComponent(contact)}`;
    const res = await fetch(`${API_URL}/api/v1/hunt/dossier/${candidateId}/download?${q}`, {
      credentials: "include",
    });
    if (!res.ok) throw new ApiError(res.status, `Gagal mengunduh dossier (${res.status})`);
    const blob = await res.blob();
    const cd = res.headers.get("Content-Disposition") || "";
    const name = /filename="?([^"]+)"?/.exec(cd)?.[1] || "submission.zip";
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
  huntPulse: () =>
    request<{ new_valid: number; latest: string | null; contest_interval: number }>("/api/v1/hunt/pulse"),
  huntReady: (includeBlocked = false) =>
    request<import("./types").ReadyOverview>(`/api/v1/hunt/ready?include_blocked=${includeBlocked}`),
  huntRevalidate: () =>
    request<{ validity_counts: Record<string, number> }>("/api/v1/hunt/revalidate", { method: "POST" }),
  huntRecheck: (include_blocked = false, only_stale = true) =>
    request<{ started: number }>("/api/v1/hunt/recheck", {
      method: "POST",
      body: JSON.stringify({ include_blocked, only_stale }),
    }),
  huntApprove: (candidate_ids: string[], reason: string) =>
    request<{ queued: number; skipped: { candidate_id: string; reason: string }[] }>("/api/v1/hunt/approve", {
      method: "POST",
      body: JSON.stringify({ candidate_ids, reason }),
    }),
  huntMarkSent: (submission_ids: string[]) =>
    request<{ marked: number }>("/api/v1/hunt/mark-sent", { method: "POST", body: JSON.stringify({ submission_ids }) }),
  aiSettings: () => request<AiSettings>("/api/v1/settings/ai"),
  saveAiSettings: (payload: {
    provider: string;
    base_url: string;
    model: string;
    api_key?: string;
    enabled: boolean;
  }) => request<AiSettings>("/api/v1/settings/ai", { method: "PUT", body: JSON.stringify(payload) }),
  assessmentEngagements: () =>
    request<{ engagements: import("./types").AssessmentEngagement[] }>("/api/v1/assessment/engagements"),
  createAssessmentEngagement: (payload: Record<string, unknown>) =>
    request<{ engagement: import("./types").AssessmentEngagement }>("/api/v1/assessment/engagements", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  revokeAssessmentEngagement: (id: string) =>
    request<{ engagement: import("./types").AssessmentEngagement }>(
      `/api/v1/assessment/engagements/${id}/revoke`,
      { method: "POST" },
    ),
  assessmentChecks: () =>
    request<{
      checks: import("./types").AssessmentCheck[];
      workflows: import("./types").AssessmentWorkflow[];
    }>("/api/v1/assessment/checks"),
  assessmentAttestation: () =>
    request<{ attestation: import("./types").AssessmentAttestation | null }>(
      "/api/v1/assessment/attestation",
    ),
  saveAssessmentAttestation: (authorizationRef: string, authorizedBy: string) =>
    request<{ attestation: import("./types").AssessmentAttestation }>(
      "/api/v1/assessment/attestation",
      {
        method: "POST",
        body: JSON.stringify({
          authorization_ref: authorizationRef,
          authorized_by: authorizedBy,
          attestation: true,
        }),
      },
    ),
  quickAssessmentScan: (payload: Record<string, unknown>) =>
    request<{ scan: import("./types").AssessmentScan; engagement: import("./types").AssessmentEngagement }>(
      "/api/v1/assessment/quick-scan",
      { method: "POST", body: JSON.stringify(payload) },
    ),
  startAssessmentScan: (payload: { engagement_id: string; target_url: string; checks: string[] }) =>
    request<{ scan: import("./types").AssessmentScan }>("/api/v1/assessment/scans", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  assessmentScans: (engagementId?: string) =>
    request<{ scans: import("./types").AssessmentScan[] }>(
      `/api/v1/assessment/scans${engagementId ? `?engagement_id=${encodeURIComponent(engagementId)}` : ""}`,
    ),
  assessmentScan: (id: string) => request<import("./types").AssessmentScanDetail>(`/api/v1/assessment/scans/${id}`),
  assessmentAi: (id: string) =>
    request<import("./types").AssessmentAiResult>(`/api/v1/assessment/scans/${id}/ai`, { method: "POST" }),
  assessmentFindings: (params: { review_status?: string; severity?: string; limit?: number }) => {
    const search = new URLSearchParams();
    if (params.review_status) search.set("review_status", params.review_status);
    if (params.severity) search.set("severity", params.severity);
    search.set("limit", String(params.limit ?? 120));
    return request<import("./types").AssessmentFindingsQueue>(`/api/v1/assessment/findings?${search.toString()}`);
  },
  reviewAssessmentFinding: (id: string, decision: string, reason: string) =>
    request<{ finding: import("./types").AssessmentFindingQueueItem }>(
      `/api/v1/assessment/findings/${id}/review`,
      { method: "POST", body: JSON.stringify({ decision, reason }) },
    ),
  downloadAssessmentReport: async (id: string) => {
    const res = await fetch(`${API_URL}/api/v1/assessment/scans/${id}/report`, { credentials: "include" });
    if (!res.ok) throw new ApiError(res.status, `Gagal mengunduh laporan (${res.status})`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `assessment-${id.slice(0, 8)}.md`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};
