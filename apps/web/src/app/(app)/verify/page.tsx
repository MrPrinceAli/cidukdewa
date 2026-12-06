"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  CheckCircle2,
  ExternalLink,
  HelpCircle,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { AssessmentFindingQueueItem, AssessmentFindingsQueue } from "@/lib/types";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { useLang } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const SEVERITY_VARIANT: Record<string, "red" | "amber" | "info" | "neutral"> = {
  CRITICAL: "red",
  HIGH: "red",
  MEDIUM: "amber",
  LOW: "info",
  INFO: "neutral",
};

const REVIEW_VARIANT: Record<string, "amber" | "red" | "green" | "info"> = {
  PENDING: "amber",
  CONFIRMED: "red",
  FALSE_POSITIVE: "green",
  NEEDS_EVIDENCE: "info",
};

type Decision = "CONFIRMED" | "FALSE_POSITIVE" | "NEEDS_EVIDENCE";

export default function VerifyFindingsPage() {
  const { t } = useLang();
  const L = (id: string, en: string) => t(id, en);

  const [queue, setQueue] = useState<AssessmentFindingsQueue | null>(null);
  const [items, setItems] = useState<AssessmentFindingQueueItem[]>([]);
  const [severity, setSeverity] = useState("");
  const [status, setStatus] = useState("PENDING");
  const [selectedId, setSelectedId] = useState("");
  const [reason, setReason] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [decided, setDecided] = useState(0);

  const selected = useMemo(
    () => items.find((item) => item.id === selectedId) ?? null,
    [items, selectedId],
  );

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.assessmentFindings({
        review_status: status || undefined,
        severity: severity || undefined,
        limit: 150,
      });
      setQueue(res);
      setItems(res.findings);
      setSelectedId((current) =>
        res.findings.some((item) => item.id === current) ? current : res.findings[0]?.id ?? "",
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : L("Gagal memuat temuan", "Could not load findings"));
    } finally {
      setLoading(false);
    }
  }, [status, severity]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    setReason("");
  }, [selectedId]);

  const defaultReason = (decision: Decision, item: AssessmentFindingQueueItem) => {
    if (decision === "CONFIRMED") {
      return L(
        `Diverifikasi manual: indikator ${item.check_id} terkonfirmasi pada ${item.endpoint ?? item.hostname}.`,
        `Manually verified: ${item.check_id} indicator confirmed at ${item.endpoint ?? item.hostname}.`,
      );
    }
    if (decision === "FALSE_POSITIVE") {
      return L(
        "Bukan temuan: perilaku yang teramati adalah konfigurasi yang sah / false positive.",
        "Not a finding: the observed behavior is legitimate configuration / a false positive.",
      );
    }
    return L("Perlu bukti tambahan sebelum dinyatakan valid.", "Needs more evidence before it can be validated.");
  };

  async function decide(decision: Decision) {
    if (!selected || busy) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    const text = reason.trim().length >= 3 ? reason.trim() : defaultReason(decision, selected);
    try {
      await api.reviewAssessmentFinding(selected.id, decision, text);
      const updated = items.map((item) =>
        item.id === selected.id
          ? { ...item, review_status: decision, review_reason: text, reviewed_at: new Date().toISOString() }
          : item,
      );
      setQueue((current) => current ? { ...current, counts: { ...current.counts, [decision]: (current.counts[decision] ?? 0) + 1, PENDING: Math.max(0, (current.counts.PENDING ?? 0) - 1) } } : current);
      setItems(updated);
      setDecided((value) => value + 1);
      const next = updated.find((item) => item.id !== selected.id && item.review_status === "PENDING");
      setSelectedId(next?.id ?? selected.id);
      setReason("");
      setNotice(
        decision === "CONFIRMED"
          ? L("Temuan dinyatakan valid.", "Finding marked valid.")
          : decision === "FALSE_POSITIVE"
            ? L("Temuan diketepikan sebagai false positive.", "Finding dismissed as a false positive.")
            : L("Temuan ditandai perlu bukti tambahan.", "Finding marked as needing more evidence."),
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : L("Gagal menyimpan keputusan", "Could not save the decision"));
    } finally {
      setBusy(false);
    }
  }

  // V valid, F false positive, R needs evidence.
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      if (target && (target.tagName === "TEXTAREA" || target.tagName === "INPUT" || target.tagName === "SELECT")) return;
      if (event.metaKey || event.ctrlKey || event.altKey || !selected) return;
      const key = event.key.toLowerCase();
      if (key === "v") decide("CONFIRMED");
      else if (key === "f") decide("FALSE_POSITIVE");
      else if (key === "r") decide("NEEDS_EVIDENCE");
      else return;
      event.preventDefault();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }); // re-bound on every render so decide() sees fresh state

  const counts = queue?.counts ?? {};

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <div className="flex-1">
          <h1 className="font-display text-2xl font-semibold tracking-tight">
            {L("Verify", "Verify")}
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {L(
              "Validasi temuan dari Exploit. Keputusan analis yang menentukan apakah temuan masuk laporan akhir.",
              "Validate findings from Exploit. The analyst decides whether a finding goes into the final report.",
            )}
          </p>
        </div>
        <Link
          href="/verify/candidates"
          className="border border-border px-2.5 py-1.5 font-mono text-[10px] uppercase tracking-wider text-muted-foreground hover:border-foreground/40 hover:text-foreground"
        >
          {L("Verifikasi kandidat →", "Candidate verification →")}
        </Link>
        <Button size="sm" variant="ghost" onClick={load} disabled={loading}>
          <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} /> {L("Muat ulang", "Reload")}
        </Button>
      </div>

      <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
        <button
          className={cn("border px-2 py-1", status === "PENDING" && "border-foreground bg-foreground text-background")}
          onClick={() => setStatus("PENDING")}
        >
          {counts.PENDING ?? 0} {L("menunggu", "pending")}
        </button>
        <button
          className={cn("border px-2 py-1", status === "CONFIRMED" && "border-foreground bg-foreground text-background")}
          onClick={() => setStatus("CONFIRMED")}
        >
          {counts.CONFIRMED ?? 0} {L("valid", "valid")}
        </button>
        <button
          className={cn("border px-2 py-1", status === "FALSE_POSITIVE" && "border-foreground bg-foreground text-background")}
          onClick={() => setStatus("FALSE_POSITIVE")}
        >
          {counts.FALSE_POSITIVE ?? 0} {L("false positive", "false positive")}
        </button>
        <button
          className={cn("border px-2 py-1", status === "NEEDS_EVIDENCE" && "border-foreground bg-foreground text-background")}
          onClick={() => setStatus("NEEDS_EVIDENCE")}
        >
          {counts.NEEDS_EVIDENCE ?? 0} {L("perlu bukti", "needs evidence")}
        </button>
        {decided > 0 && <span className="border border-success/40 px-2 py-1 text-success">+{decided} {L("sesi ini", "this session")}</span>}
        <Select
          className="ml-auto h-7 w-32 py-0 text-xs"
          value={severity}
          onChange={(event) => setSeverity(event.target.value)}
        >
          <option value="">{L("Semua severity", "All severities")}</option>
          {["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"].map((level) => (
            <option key={level} value={level}>{level}</option>
          ))}
        </Select>
      </div>

      {error && <div className="border border-danger/40 bg-danger/5 px-3 py-1.5 text-xs text-danger">{error}</div>}
      {notice && <div className="border border-success/40 bg-success/5 px-3 py-1.5 text-xs text-success">{notice}</div>}

      {loading && !queue ? (
        <p className="text-sm text-muted-foreground">{L("Memuat temuan...", "Loading findings...")}</p>
      ) : items.length === 0 ? (
        <Card>
          <CardContent className="space-y-2 py-10 text-center text-sm text-muted-foreground">
            <p className="font-display text-xl text-foreground">
              {L("Tidak ada temuan pada filter ini.", "No findings under this filter.")}
            </p>
            <p>
              {L("Jalankan assessment di ", "Run an assessment in ")}
              <Link className="text-accent hover:underline" href="/exploit">Exploit</Link>
              {L(" untuk mengisi antrean validasi.", " to fill the validation queue.")}
            </p>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-3 lg:grid-cols-[360px_minmax(0,1fr)]">
          <Card className="flex min-h-0 flex-col">
            <CardContent className="max-h-[calc(100dvh-16rem)] overflow-auto p-0">
              <ul>
                {items.map((item) => (
                  <li key={item.id}>
                    <button
                      className={cn(
                        "w-full border-b border-border px-3 py-2.5 text-left transition-colors hover:bg-foreground/5",
                        item.id === selectedId && "bg-foreground/5",
                      )}
                      onClick={() => setSelectedId(item.id)}
                    >
                      <div className="flex items-center gap-1.5">
                        <Badge variant={SEVERITY_VARIANT[item.severity] ?? "neutral"}>{item.severity}</Badge>
                        <Badge variant={REVIEW_VARIANT[item.review_status] ?? "neutral"}>{item.review_status}</Badge>
                      </div>
                      <p className="mt-1 line-clamp-2 text-xs">{item.title}</p>
                      <p className="mt-0.5 truncate font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                        {item.hostname} · {item.check_id}
                      </p>
                    </button>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>

          {selected && (
            <Card className="flex min-h-0 flex-col">
              <CardContent className="flex min-h-0 flex-1 flex-col gap-3 p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant={SEVERITY_VARIANT[selected.severity] ?? "neutral"}>{selected.severity}</Badge>
                  <Badge variant={selected.confidence === "CONFIRMED" ? "green" : selected.confidence === "INDICATOR" ? "amber" : "neutral"}>
                    {selected.confidence}
                  </Badge>
                  <Badge variant={REVIEW_VARIANT[selected.review_status] ?? "neutral"}>{selected.review_status}</Badge>
                  <span className="ml-auto font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                    {selected.check_id}
                  </span>
                </div>

                <div>
                  <h2 className="font-display text-lg font-semibold leading-snug">{selected.title}</h2>
                  <p className="mt-1 truncate font-mono text-[11px] text-muted-foreground" title={selected.endpoint ?? ""}>
                    {selected.endpoint ?? "-"}
                  </p>
                  <p className="mt-1 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                    {selected.target_url} · {selected.scan_created_at.slice(0, 16).replace("T", " ")}
                  </p>
                </div>

                <pre className="max-h-64 min-h-[80px] flex-1 overflow-auto border border-border bg-foreground/[0.03] p-2.5 font-mono text-[10px] leading-relaxed">
{JSON.stringify(selected.evidence, null, 2)}
                </pre>

                <div className="border border-border p-2.5 text-xs">
                  <p className="mb-1 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                    {L("Rekomendasi perbaikan", "Remediation")}
                  </p>
                  <p>{selected.remediation}</p>
                </div>

                {!!selected.references?.length && (
                  <div className="border border-border p-2.5 text-xs">
                    <p className="mb-1 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                      {L("Referensi manual (tidak dijalankan otomatis)", "Manual references (not executed)")}
                    </p>
                    <ul className="space-y-1">
                      {selected.references.map((reference) => (
                        <li key={reference.url}>
                          <a
                            href={reference.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-accent hover:underline"
                          >
                            {reference.label}
                          </a>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {selected.scan_ai?.executive_summary && (
                  <div className="border border-border p-2.5 text-xs">
                    <div className="flex items-center gap-2">
                      <ShieldCheck className="h-3.5 w-3.5 text-accent" />
                      <span className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">AI triage</span>
                      {selected.scan_ai.risk_rating && (
                        <Badge variant={SEVERITY_VARIANT[selected.scan_ai.risk_rating] ?? "neutral"}>{selected.scan_ai.risk_rating}</Badge>
                      )}
                    </div>
                    <p className="mt-1.5 leading-relaxed">{selected.scan_ai.executive_summary}</p>
                  </div>
                )}

                {selected.review_status !== "PENDING" && selected.review_reason && (
                  <div className="border border-border p-2.5 text-xs text-muted-foreground">
                    <span className="font-mono text-[10px] uppercase tracking-wider">{L("Keputusan sebelumnya", "Previous decision")}: </span>
                    {selected.review_reason}
                  </div>
                )}

                <div className="space-y-2 border-t border-border pt-3">
                  <Textarea
                    rows={2}
                    className="resize-none text-xs"
                    value={reason}
                    onChange={(event) => setReason(event.target.value)}
                    placeholder={L("Alasan (terisi otomatis bila kosong)", "Reason (auto-filled when empty)")}
                  />
                  <div className="grid grid-cols-3 gap-2">
                    <Button variant="danger" size="sm" disabled={busy} onClick={() => decide("CONFIRMED")}>
                      <CheckCircle2 className="h-4 w-4" /> {L("Valid", "Valid")}
                      <kbd className="font-mono text-[10px] opacity-80">(V)</kbd>
                    </Button>
                    <Button variant="success" size="sm" disabled={busy} onClick={() => decide("FALSE_POSITIVE")}>
                      <XCircle className="h-4 w-4" /> {L("Bukan temuan", "False positive")}
                      <kbd className="font-mono text-[10px] opacity-80">(F)</kbd>
                    </Button>
                    <Button variant="warning" size="sm" disabled={busy} onClick={() => decide("NEEDS_EVIDENCE")}>
                      <HelpCircle className="h-4 w-4" /> {L("Perlu bukti", "Needs evidence")}
                      <kbd className="font-mono text-[10px] opacity-80">(R)</kbd>
                    </Button>
                  </div>
                  <div className="flex items-center justify-between text-[10px] text-muted-foreground">
                    <span>{L("Hanya temuan CONFIRMED yang layak masuk laporan akhir.", "Only CONFIRMED findings belong in the final report.")}</span>
                    <Link href="/exploit" className="inline-flex items-center gap-1 text-accent hover:underline">
                      <ExternalLink className="h-3 w-3" /> {L("Buka Exploit", "Open Exploit")}
                    </Link>
                  </div>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}