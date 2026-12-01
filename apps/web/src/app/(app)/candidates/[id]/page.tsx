"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api, ApiError, API_URL } from "@/lib/api";
import type { AIAnalysis, CandidateBundle } from "@/lib/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Select } from "@/components/ui/select";
import { Field } from "@/components/ui/label";
import { StatusBadge, CategoryBadge, OrganizerBadge } from "@/components/ui/badge";

export default function CandidateDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const [bundle, setBundle] = useState<CandidateBundle | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [decision, setDecision] = useState("APPROVE");
  const [reason, setReason] = useState("");

  const load = useCallback(() => {
    api.candidate(id).then(setBundle).catch((e) => setError(e.message));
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
      setError(err instanceof ApiError ? err.message : "Aksi gagal");
    } finally {
      setBusy(false);
    }
  }

  async function submitReview(e: React.FormEvent) {
    e.preventDefault();
    await run(() => api.review(id, decision, reason), "Keputusan review tersimpan.");
    setReason("");
  }

  if (error) return <div className="text-sm text-[hsl(0_90%_78%)]">{error}</div>;
  if (!bundle) return <div className="text-sm text-muted-foreground">Memuat kandidat...</div>;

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
          <h1 className="break-all text-lg font-bold">{c.original_url}</h1>
          <p className="font-mono text-xs text-muted-foreground">
            {c.hostname} · pertama {c.first_seen_at?.slice(0, 19)} · terakhir {c.last_seen_at?.slice(0, 19)}
          </p>
        </div>
        <Link href="/candidates"><Button variant="default">← Kembali</Button></Link>
      </div>

      {msg && <div className="rounded-md border border-[hsl(161_76%_51%/0.35)] bg-[hsl(161_76%_51%/0.1)] px-3 py-2 text-xs text-[hsl(161_76%_62%)]">{msg}</div>}
      {error && <div className="rounded-md border border-[hsl(0_90%_71%/0.35)] bg-[hsl(0_90%_71%/0.1)] px-3 py-2 text-xs text-[hsl(0_90%_78%)]">{error}</div>}

      <Card>
        <CardContent className="flex flex-wrap items-center gap-2 pt-4">
          <Button variant="primary" disabled={busy} onClick={() => run(() => api.inspect(id), "Inspeksi selesai.")}>Inspeksi Sekarang</Button>
          <Button variant="default" disabled={busy} onClick={() => run(() => api.analyze(id), "Analisis AI selesai.")}>Analisis AI</Button>
          <Button variant="success" disabled={busy} onClick={() => run(() => api.prepareSubmission(id), "Masuk antrean submit.")}>Siapkan ke Antrean Submit</Button>
          <a className="ml-auto" href={`${API_URL}/api/v1/export/evidence/${id}`}><Button variant="default">Export Evidence (JSON)</Button></a>
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Provenance Sumber</CardTitle></CardHeader>
          <CardContent>
            {bundle.sources.length === 0 ? (
              <p className="text-xs text-muted-foreground">Tidak ada provenance sumber.</p>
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
          <CardHeader><CardTitle>Observasi Publik</CardTitle></CardHeader>
          <CardContent>
            {bundle.observations.length === 0 ? (
              <p className="text-xs text-muted-foreground">Belum ada observasi. Jalankan inspeksi.</p>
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
          <CardTitle>Analisis AI Terbaru</CardTitle>
          {bundle.classifications[0] && (
            <span className="text-xs text-muted-foreground">
              {bundle.classifications[0].model_provider}/{bundle.classifications[0].model_name} · {bundle.classifications[0].prompt_version}
            </span>
          )}
        </CardHeader>
        <CardContent>
          {!ai ? (
            <p className="text-xs text-muted-foreground">Belum ada analisis AI. Atur provider di Settings lalu jalankan Analisis AI.</p>
          ) : (
            <div className="space-y-3">
              <div className="flex flex-wrap gap-2">
                <CategoryBadge category={ai.category} />
                <StatusBadge status={ai.triage_label} />
                <span className="inline-flex items-center rounded-full border border-border px-2 py-0.5 text-[11px] text-muted-foreground">confidence {ai.confidence.toFixed(2)}</span>
              </div>
              {ai.observed_facts.length > 0 && (
                <div>
                  <div className="mb-1 text-[11px] uppercase tracking-wider text-muted-foreground">Observed facts</div>
                  <ul className="list-disc space-y-1 pl-5 text-sm">
                    {ai.observed_facts.map((f, i) => (
                      <li key={i}><strong>{f.claim}</strong>{f.quote_or_observation && <> — <em>&quot;{f.quote_or_observation}&quot;</em></>} <span className="text-muted-foreground">[{f.evidence_ids.join(", ")}]</span></li>
                    ))}
                  </ul>
                </div>
              )}
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <div className="mb-1 text-[11px] uppercase tracking-wider text-muted-foreground">Contradictory evidence</div>
                  {ai.contradictory_evidence.length === 0 ? <p className="text-xs text-muted-foreground">Tidak ada.</p> : (
                    <ul className="list-disc space-y-1 pl-5 text-sm">{ai.contradictory_evidence.map((x, i) => <li key={i}>{x.description}</li>)}</ul>
                  )}
                </div>
                <div>
                  <div className="mb-1 text-[11px] uppercase tracking-wider text-muted-foreground">Missing information</div>
                  {ai.missing_information.length === 0 ? <p className="text-xs text-muted-foreground">Tidak ada.</p> : (
                    <ul className="list-disc space-y-1 pl-5 text-sm">{ai.missing_information.map((x, i) => <li key={i}>{x.description}</li>)}</ul>
                  )}
                </div>
              </div>
              <div className="rounded-md border-l-2 border-[hsl(45_96%_56%)] bg-[hsl(45_96%_56%/0.06)] px-3 py-2 text-[11px] text-muted-foreground">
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
              <p className="text-xs text-muted-foreground">Belum ada evidence tersimpan.</p>
            ) : (
              <div className="space-y-3">
                {bundle.evidence.map((e) => (
                  <div key={e.id}>
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <span className="rounded-full border border-[hsl(187_87%_53%/0.3)] bg-[hsl(187_87%_53%/0.12)] px-2 py-0.5 text-[hsl(187_87%_60%)]">{e.evidence_type}</span>
                      <span className="text-muted-foreground">{e.byte_size} B</span>
                      <a className="text-accent hover:underline" href={`${API_URL}/evidence/${e.id}`} target="_blank" rel="noreferrer">lihat berkas</a>
                    </div>
                    <div className="font-mono text-[11px] text-muted-foreground break-all">sha256: {e.sha256}</div>
                    {e.mime_type?.startsWith("image/") && (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img className="mt-2 max-w-full rounded-md border border-border" src={`${API_URL}/evidence/${e.id}`} alt="screenshot" />
                    )}
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Keputusan Review</CardTitle></CardHeader>
          <CardContent>
            <form onSubmit={submitReview}>
              <Field label="Keputusan" htmlFor="decision">
                <Select id="decision" value={decision} onChange={(e) => setDecision(e.target.value)}>
                  <option value="APPROVE">APPROVE (setujui internal)</option>
                  <option value="REJECT">REJECT</option>
                  <option value="NEEDS_MORE_EVIDENCE">NEEDS_MORE_EVIDENCE</option>
                </Select>
              </Field>
              <Field label="Alasan (wajib)" htmlFor="reason">
                <Textarea id="reason" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Jelaskan dasar keputusan berdasarkan evidence..." required />
              </Field>
              <Button variant="success" disabled={busy || reason.trim().length < 3}>Simpan Keputusan</Button>
            </form>
            {bundle.reviews.length > 0 && (
              <div className="mt-4 space-y-2">
                <div className="text-[11px] uppercase tracking-wider text-muted-foreground">Riwayat Review</div>
                {bundle.reviews.map((r) => (
                  <div key={r.id} className="text-sm">
                    <div className="flex items-center gap-2">
                      <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${r.decision === "APPROVE" ? "bg-[hsl(161_76%_51%/0.15)] text-[hsl(161_76%_60%)]" : r.decision === "REJECT" ? "bg-[hsl(0_90%_71%/0.15)] text-[hsl(0_90%_75%)]" : "bg-[hsl(45_96%_56%/0.15)] text-[hsl(45_96%_62%)]"}`}>{r.decision}</span>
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
