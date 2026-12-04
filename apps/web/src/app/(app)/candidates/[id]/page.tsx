"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api, ApiError, API_URL } from "@/lib/api";
import type { AIAnalysis, CandidateBundle } from "@/lib/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Select } from "@/components/ui/select";
import { Field } from "@/components/ui/label";
import { Badge, StatusBadge, CategoryBadge, OrganizerBadge } from "@/components/ui/badge";
import { useLang } from "@/lib/i18n";

export default function CandidateDetailPage() {
  const { t } = useLang();
  const L = (id: string, en: string) => t(id, en);
  const params = useParams<{ id: string }>();
  const id = params.id;
  const [bundle, setBundle] = useState<CandidateBundle | null>(null);
  // loadError replaces the page (nothing to show); action errors appear as a banner.
  const [loadError, setLoadError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const loaded = useRef(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [decision, setDecision] = useState("APPROVE");
  const [reason, setReason] = useState("");

  const load = useCallback(() => {
    api
      .candidate(id)
      .then((b) => {
        loaded.current = true;
        setBundle(b);
        setLoadError(null);
      })
      .catch((e) => {
        // Keep showing the last loaded data if a refresh fails.
        if (loaded.current) setError(e.message);
        else setLoadError(e.message);
      });
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  async function run(fn: () => Promise<unknown>, successMsg: string) {
    setBusy(true);
    setMsg(null);
    setError(null);
    try {
      const res = (await fn()) as { message?: string; status?: string };
      setMsg(res?.message || successMsg);
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : L("Aksi gagal", "Action failed"));
    } finally {
      setBusy(false);
    }
  }

  async function submitReview(e: React.FormEvent) {
    e.preventDefault();
    await run(() => api.review(id, decision, reason), L("Keputusan review tersimpan.", "Review decision saved."));
    setReason("");
  }

  if (loadError) return <div className="text-sm text-danger">{loadError}</div>;
  if (!bundle) return <div className="text-sm text-muted-foreground">{L("Memuat kandidat...", "Loading candidate...")}</div>;

  const c = bundle.candidate;
  let ai: AIAnalysis | null = null;
  if (bundle.classifications.length > 0) {
    try {
      ai = JSON.parse(bundle.classifications[0].result) as AIAnalysis;
    } catch {
      ai = null;
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="mb-1.5 flex flex-wrap gap-2">
            <StatusBadge status={c.lifecycle_status} />
            <CategoryBadge category={c.category} />
          </div>
          <h1 className="break-all font-display text-xl font-semibold">{c.original_url}</h1>
          <p className="font-mono text-xs text-muted-foreground">
            {c.hostname} · {L("pertama", "first seen")} {c.first_seen_at?.slice(0, 19)} · {L("terakhir", "last seen")} {c.last_seen_at?.slice(0, 19)}
          </p>
        </div>
        <Link href="/candidates"><Button variant="default">← {L("Daftar", "All links")}</Button></Link>
      </div>

      {msg && <div className="border border-success/40 bg-success/5 px-3 py-2 text-xs text-success">{msg}</div>}
      {error && <div className="border border-danger/40 bg-danger/5 px-3 py-2 text-xs text-danger">{error}</div>}

      <Card>
        <CardContent className="flex flex-wrap items-center gap-2 pt-4">
          <Button variant="primary" disabled={busy} onClick={() => run(() => api.inspect(id), L("Inspeksi selesai.", "Inspection complete."))}>
            {L("Inspeksi Sekarang", "Inspect now")}
          </Button>
          <Button variant="default" disabled={busy} onClick={() => run(() => api.analyze(id), L("Analisis AI selesai.", "AI analysis complete."))}>
            {L("Analisis AI", "Analyze with AI")}
          </Button>
          <Button variant="success" disabled={busy} onClick={() => run(() => api.prepareSubmission(id), L("Masuk antrean submit.", "Added to the submission queue."))}>
            {L("Siapkan ke Antrean Submit", "Prepare for submission")}
          </Button>
          <a className="ml-auto" href={`${API_URL}/api/v1/export/evidence/${id}`}>
            <Button variant="default">Export Evidence (JSON)</Button>
          </a>
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>{L("Provenance Sumber", "Source provenance")}</CardTitle></CardHeader>
          <CardContent>
            {bundle.sources.length === 0 ? (
              <p className="text-xs text-muted-foreground">{L("Tidak ada provenance sumber.", "No source provenance.")}</p>
            ) : (
              <div className="space-y-2">
                {bundle.sources.map((s, i) => (
                  <div key={i} className="text-sm">
                    <div className="font-semibold">{s.source_name ?? "Manual"}</div>
                    <div className="font-mono text-[11px] text-muted-foreground">{s.source_record_url ?? "-"}</div>
                    <div className="text-[11px] text-muted-foreground">{s.retrieved_at?.slice(0, 19)}</div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>{L("Observasi Publik", "Public observations")}</CardTitle></CardHeader>
          <CardContent>
            {bundle.observations.length === 0 ? (
              <p className="text-xs text-muted-foreground">{L("Belum ada observasi. Jalankan inspeksi.", "No observations yet. Run an inspection.")}</p>
            ) : (
              <div className="space-y-3">
                {bundle.observations.map((o) => (
                  <div key={o.id}>
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <StatusBadge status={o.inspection_status === "OK" ? "INSPECTED" : o.inspection_status === "UNSAFE" ? "UNSAFE_TO_INSPECT" : "UNREACHABLE"} />
                      <span className="text-muted-foreground">{o.observed_at?.slice(0, 19)}</span>
                      {o.http_status && <span className="text-muted-foreground">HTTP {o.http_status}</span>}
                    </div>
                    {o.page_title && <div className="mt-1 font-semibold">{o.page_title}</div>}
                    {o.meta_description && <div className="text-xs text-muted-foreground">{o.meta_description}</div>}
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>{L("Analisis AI Terbaru", "Latest AI analysis")}</CardTitle>
          {bundle.classifications[0] && (
            <span className="text-xs text-muted-foreground">
              {bundle.classifications[0].model_provider}/{bundle.classifications[0].model_name} · {bundle.classifications[0].prompt_version}
            </span>
          )}
        </CardHeader>
        <CardContent>
          {!ai ? (
            <p className="text-xs text-muted-foreground">
              {L("Belum ada analisis AI. Atur provider di Settings lalu jalankan Analisis AI.", "No AI analysis yet. Set a provider in Settings, then run Analyze with AI.")}
            </p>
          ) : (
            <div className="space-y-3">
              <div className="flex flex-wrap gap-2">
                <CategoryBadge category={ai.category} />
                <StatusBadge status={ai.triage_label} />
                <span className="inline-flex items-center border border-border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                  {L("keyakinan", "confidence")} {ai.confidence.toFixed(2)}
                </span>
              </div>
              {ai.observed_facts.length > 0 && (
                <div>
                  <div className="mb-1 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">{L("Fakta teramati", "Observed facts")}</div>
                  <ul className="list-disc space-y-1 pl-5 text-sm">
                    {ai.observed_facts.map((f, i) => (
                      <li key={i}>
                        <strong>{f.claim}</strong>
                        {f.quote_or_observation && <>: <em>&quot;{f.quote_or_observation}&quot;</em></>}{" "}
                        <span className="text-muted-foreground">[{f.evidence_ids.join(", ")}]</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <div className="mb-1 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">{L("Bukti kontradiktif", "Contradictory evidence")}</div>
                  {ai.contradictory_evidence.length === 0 ? <p className="text-xs text-muted-foreground">{L("Tidak ada.", "None.")}</p> : (
                    <ul className="list-disc space-y-1 pl-5 text-sm">{ai.contradictory_evidence.map((x, i) => <li key={i}>{x.description}</li>)}</ul>
                  )}
                </div>
                <div>
                  <div className="mb-1 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">{L("Informasi yang hilang", "Missing information")}</div>
                  {ai.missing_information.length === 0 ? <p className="text-xs text-muted-foreground">{L("Tidak ada.", "None.")}</p> : (
                    <ul className="list-disc space-y-1 pl-5 text-sm">{ai.missing_information.map((x, i) => <li key={i}>{x.description}</li>)}</ul>
                  )}
                </div>
              </div>
              <div className="border-l-2 border-warning bg-warning/5 px-3 py-2 text-[11px] text-muted-foreground">
                not_a_legal_determination: {String(ai.not_a_legal_determination)}
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Evidence</CardTitle></CardHeader>
          <CardContent>
            {bundle.evidence.length === 0 ? (
              <p className="text-xs text-muted-foreground">{L("Belum ada evidence tersimpan.", "No evidence stored yet.")}</p>
            ) : (
              <div className="space-y-3">
                {bundle.evidence.map((e) => (
                  <div key={e.id}>
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <Badge variant="cyan">{e.evidence_type}</Badge>
                      <span className="text-muted-foreground">{e.byte_size} B</span>
                      <a className="text-accent hover:underline" href={`${API_URL}/evidence/${e.id}`} target="_blank" rel="noreferrer">
                        {L("lihat berkas", "view file")}
                      </a>
                    </div>
                    <div className="break-all font-mono text-[11px] text-muted-foreground">sha256: {e.sha256}</div>
                    {e.mime_type?.startsWith("image/") && (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img className="mt-2 max-w-full border border-border" src={`${API_URL}/evidence/${e.id}`} alt={L("tangkapan layar", "screenshot")} />
                    )}
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>{L("Keputusan Review", "Review decision")}</CardTitle></CardHeader>
          <CardContent>
            <form onSubmit={submitReview}>
              <Field label={L("Keputusan", "Decision")} htmlFor="decision">
                <Select id="decision" value={decision} onChange={(e) => setDecision(e.target.value)}>
                  <option value="APPROVE">{L("APPROVE (setujui internal)", "APPROVE (internal approval)")}</option>
                  <option value="REJECT">REJECT</option>
                  <option value="NEEDS_MORE_EVIDENCE">NEEDS_MORE_EVIDENCE</option>
                </Select>
              </Field>
              <Field label={L("Alasan (wajib)", "Reason (required)")} htmlFor="reason">
                <Textarea id="reason" value={reason} onChange={(e) => setReason(e.target.value)} placeholder={L("Jelaskan dasar keputusan berdasarkan evidence...", "Explain the decision based on the evidence...")} required />
              </Field>
              <Button variant="success" disabled={busy || reason.trim().length < 3}>{L("Simpan Keputusan", "Save decision")}</Button>
            </form>
            {bundle.reviews.length > 0 && (
              <div className="mt-4 space-y-2">
                <div className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">{L("Riwayat Review", "Review history")}</div>
                {bundle.reviews.map((r) => (
                  <div key={r.id} className="text-sm">
                    <div className="flex items-center gap-2">
                      <Badge variant={r.decision === "APPROVE" ? "green" : r.decision === "REJECT" ? "red" : "amber"}>{r.decision}</Badge>
                      <span className="text-xs text-muted-foreground">{r.created_at?.slice(0, 19)}</span>
                    </div>
                    <div className="text-muted-foreground">{r.reason}</div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {bundle.submissions.length > 0 && (
        <Card>
          <CardHeader><CardTitle>Submission</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            {bundle.submissions.map((s) => (
              <div key={s.id} className="flex flex-wrap items-center gap-3 text-sm">
                <span className="font-mono text-xs">{s.contest_normalized_url}</span>
                <OrganizerBadge status={s.organizer_status} />
                <span className="text-xs text-muted-foreground">{s.organizer_reference ?? "-"}</span>
              </div>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
