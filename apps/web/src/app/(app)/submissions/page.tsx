"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, API_URL } from "@/lib/api";
import type { DashboardSummary, QueueItem } from "@/lib/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { CategoryBadge, OrganizerBadge } from "@/components/ui/badge";
import { Table, THead, TBody, TR, TH, TD } from "@/components/ui/table";
import { useLang } from "@/lib/i18n";

const STATUSES = ["NOT_SUBMITTED", "PENDING", "VALID", "REJECTED", "DUPLICATE", "DISQUALIFIED"];

function QueueRow({ item, onSaved }: { item: QueueItem; onSaved: () => void }) {
  const { t } = useLang();
  const L = (id: string, en: string) => t(id, en);
  const [status, setStatus] = useState(item.organizer_status);
  const [reference, setReference] = useState(item.organizer_reference ?? "");
  const [reason, setReason] = useState("");
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);

  async function save() {
    setBusy(true);
    try {
      await api.recordResult(item.submission_id, {
        organizer_status: status,
        organizer_reference: reference || undefined,
        organizer_reason: reason || undefined,
        submitted: status !== "NOT_SUBMITTED",
      });
      onSaved();
    } finally {
      setBusy(false);
    }
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(item.original_url);
      setCopied(true);
      setTimeout(() => setCopied(false), 1200);
    } catch {
      /* ignore */
    }
  }

  return (
    <TR>
      <TD className="max-w-[300px]">
        <Link href={`/candidates/${item.candidate_id}`} className="block truncate-1 text-accent hover:underline">
          {item.original_url}
        </Link>
        <Button size="sm" variant="ghost" className="mt-1" onClick={copy}>
          {copied ? L("Tersalin", "Copied") : L("Salin URL", "Copy URL")}
        </Button>
      </TD>
      <TD className="font-mono text-xs">{item.contest_normalized_url}</TD>
      <TD><CategoryBadge category={item.category} /></TD>
      <TD><OrganizerBadge status={item.organizer_status} /></TD>
      <TD>
        <div className="flex flex-col gap-1.5">
          <Select value={status} onChange={(e) => setStatus(e.target.value)}>
            {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
          </Select>
          <Input placeholder={L("Referensi entri (opsional)", "Entry reference (optional)")} value={reference} onChange={(e) => setReference(e.target.value)} />
          <Input placeholder={L("Alasan organizer (opsional)", "Organizer reason (optional)")} value={reason} onChange={(e) => setReason(e.target.value)} />
          <Button size="sm" variant="primary" onClick={save} disabled={busy}>{L("Simpan", "Save")}</Button>
        </div>
      </TD>
    </TR>
  );
}

export default function SubmissionsPage() {
  const { t } = useLang();
  const L = (id: string, en: string) => t(id, en);
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  function load() {
    Promise.all([api.queue(), api.dashboard()])
      .then(([q, s]) => {
        setQueue(q.queue);
        setSummary(s);
      })
      .catch((e) => setError(e.message));
  }

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl font-semibold tracking-tight">Submission Queue</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            {L(
              "Hanya kandidat yang disetujui manusia, valid aturan kontes, dan non-duplikat internal.",
              "Only candidates approved by a human, valid under contest rules, and free of internal duplicates.",
            )}
          </p>
        </div>
        <a href={`${API_URL}/api/v1/export/candidates.csv`}>
          <Button variant="default">Export CSV</Button>
        </a>
      </div>

      {error && <div className="border border-danger/40 bg-danger/5 px-3 py-2 text-xs text-danger">{error}</div>}

      {summary && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Card><CardContent className="pt-4"><div className="font-display text-3xl font-semibold text-success">{summary.points}</div><div className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">{L("Poin (VALID)", "Points (VALID)")}</div></CardContent></Card>
          <Card><CardContent className="pt-4"><div className="font-display text-3xl font-semibold text-accent">{summary.ready_to_submit}</div><div className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">{L("Siap Submit", "Ready to submit")}</div></CardContent></Card>
          <Card><CardContent className="pt-4"><div className="font-display text-3xl font-semibold">{summary.submitted}</div><div className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">{L("Terkirim", "Submitted")}</div></CardContent></Card>
          <Card><CardContent className="pt-4"><div className="font-display text-3xl font-semibold text-warning">{summary.organizer_duplicate}</div><div className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">{L("Duplikat Panitia", "Organizer duplicate")}</div></CardContent></Card>
        </div>
      )}

      <Card>
        <CardHeader><CardTitle>{L("Antrean", "Queue")}</CardTitle></CardHeader>
        <CardContent className="p-0">
          {queue.length === 0 ? (
            <p className="p-4 text-xs text-muted-foreground">
              {L(
                "Antrean kosong. Setujui kandidat di Review Workspace lalu klik Siapkan ke Antrean Submit.",
                "The queue is empty. Approve a candidate in Review Workspace, then click Prepare for submission.",
              )}
            </p>
          ) : (
            <Table>
              <THead><TR><TH>URL</TH><TH>Contest key</TH><TH>{L("Kategori", "Category")}</TH><TH>Status</TH><TH>{L("Catat Hasil", "Record result")}</TH></TR></THead>
              <TBody>
                {queue.map((item) => <QueueRow key={item.submission_id} item={item} onSaved={load} />)}
              </TBody>
            </Table>
          )}
        </CardContent>
      </Card>
      <p className="text-[11px] text-muted-foreground">
        {L(
          "Submit dilakukan manual melalui portal resmi. Aplikasi tidak mengotomasi portal panitia. Skor hanya menghitung status organizer VALID.",
          "Submission is done manually through the official portal. The app does not automate the organizer portal. Scores count only organizer VALID status.",
        )}
      </p>
    </div>
  );
}
