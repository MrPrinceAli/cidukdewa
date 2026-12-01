"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import type { DashboardSummary, QueueItem } from "@/lib/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { CategoryBadge, OrganizerBadge } from "@/components/ui/badge";
import { Table, THead, TBody, TR, TH, TD } from "@/components/ui/table";

const STATUSES = ["NOT_SUBMITTED", "PENDING", "VALID", "REJECTED", "DUPLICATE", "DISQUALIFIED"];

function QueueRow({ item, onSaved }: { item: QueueItem; onSaved: () => void }) {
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
        <Link href={`/candidates/${item.candidate_id}`} className="text-accent hover:underline truncate-1 block">
          {item.original_url}
        </Link>
        <Button size="sm" variant="ghost" className="mt-1" onClick={copy}>{copied ? "Tersalin" : "Salin URL"}</Button>
      </TD>
      <TD className="font-mono text-xs">{item.contest_normalized_url}</TD>
      <TD><CategoryBadge category={item.category} /></TD>
      <TD><OrganizerBadge status={item.organizer_status} /></TD>
      <TD>
        <div className="flex flex-col gap-1.5">
          <Select value={status} onChange={(e) => setStatus(e.target.value)}>
            {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
          </Select>
          <Input placeholder="Referensi entri (opsional)" value={reference} onChange={(e) => setReference(e.target.value)} />
          <Input placeholder="Alasan organizer (opsional)" value={reason} onChange={(e) => setReason(e.target.value)} />
          <Button size="sm" variant="primary" onClick={save} disabled={busy}>Simpan</Button>
        </div>
      </TD>
    </TR>
  );
}

export default function SubmissionsPage() {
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
          <h1 className="text-xl font-bold">Submission Queue</h1>
          <p className="text-xs text-muted-foreground">
            Hanya kandidat yang disetujui manusia, valid aturan kontes, dan non-duplikat internal.
          </p>
        </div>
        <a href={`${process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}/api/v1/export/candidates.csv`}>
          <Button variant="default">Export CSV</Button>
        </a>
      </div>

      {error && <div className="rounded-md border border-[hsl(0_90%_71%/0.35)] bg-[hsl(0_90%_71%/0.1)] px-3 py-2 text-xs text-[hsl(0_90%_78%)]">{error}</div>}

      {summary && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Card><CardContent className="pt-4"><div className="text-3xl font-bold text-[hsl(161_76%_56%)]">{summary.points}</div><div className="text-[11px] uppercase tracking-wider text-muted-foreground">Poin (VALID)</div></CardContent></Card>
          <Card><CardContent className="pt-4"><div className="text-3xl font-bold text-accent">{summary.ready_to_submit}</div><div className="text-[11px] uppercase tracking-wider text-muted-foreground">Siap Submit</div></CardContent></Card>
          <Card><CardContent className="pt-4"><div className="text-3xl font-bold">{summary.submitted}</div><div className="text-[11px] uppercase tracking-wider text-muted-foreground">Terkirim</div></CardContent></Card>
          <Card><CardContent className="pt-4"><div className="text-3xl font-bold text-[hsl(45_96%_60%)]">{summary.organizer_duplicate}</div><div className="text-[11px] uppercase tracking-wider text-muted-foreground">Duplikat Panitia</div></CardContent></Card>
        </div>
      )}

      <Card>
        <CardHeader><CardTitle>Antrean</CardTitle></CardHeader>
        <CardContent className="p-0">
          {queue.length === 0 ? (
            <p className="p-4 text-xs text-muted-foreground">
              Antrean kosong. Setujui kandidat di Review Workspace lalu klik &quot;Siapkan ke Antrean Submit&quot;.
            </p>
          ) : (
            <Table>
              <THead><TR><TH>URL</TH><TH>Contest key</TH><TH>Kategori</TH><TH>Status</TH><TH>Catat Hasil</TH></TR></THead>
              <TBody>
                {queue.map((item) => <QueueRow key={item.submission_id} item={item} onSaved={load} />)}
              </TBody>
            </Table>
          )}
        </CardContent>
      </Card>
      <p className="text-[11px] text-muted-foreground">
        Submit dilakukan manual melalui portal resmi. Aplikasi tidak mengotomasi portal panitia. Skor hanya menghitung status organizer VALID.
      </p>
    </div>
  );
}
