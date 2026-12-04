"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, BellRing, Copy, RefreshCw, Send, ShieldCheck } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { ReadyItem, ReadyOverview } from "@/lib/types";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Badge, OrganizerBadge } from "@/components/ui/badge";
import { Table, THead, TBody, TR, TH, TD } from "@/components/ui/table";
import { useLang } from "@/lib/i18n";
import { useNotificationPermission } from "@/components/new-link-notifier";

// Contest window (https://imphnen.dev/hackaton-anti-judol/info).
const SUBMIT_OPENS = Date.parse("2026-12-06T00:00:00+07:00");
const SUBMIT_CLOSES = Date.parse("2026-12-07T00:00:00+07:00");

function useNow(intervalMs = 1000) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), intervalMs);
    return () => window.clearInterval(id);
  }, [intervalMs]);
  return now;
}

function countdown(ms: number, day = "h") {
  const s = Math.max(0, Math.floor(ms / 1000));
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  return `${d ? `${d}${day} ` : ""}${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

function Stat({ label, value, hint }: { label: string; value: number | string; hint?: string }) {
  return (
    <Card><CardContent className="pt-4">
      <p className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">{label}</p>
      <p className="font-display text-3xl font-semibold">{value}</p>
      {hint && <p className="text-[10px] text-muted-foreground">{hint}</p>}
    </CardContent></Card>
  );
}

function Checked({ item, hour }: { item: ReadyItem; hour: string }) {
  if (item.checked_hours_ago === null) return <Badge variant="red">-</Badge>;
  const label = item.checked_hours_ago < 1 ? `${Math.round(item.checked_hours_ago * 60)}m` : `${item.checked_hours_ago}${hour}`;
  return <Badge variant={item.needs_recheck ? "amber" : "green"}>{label}</Badge>;
}

export default function ReadyPage() {
  const { t } = useLang();
  const L = (id: string, en: string) => t(id, en);
  const now = useNow();
  const [data, setData] = useState<ReadyOverview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [includeBlocked, setIncludeBlocked] = useState(false);
  const [copied, setCopied] = useState<number | null>(null);
  const [notifyPerm, askNotify] = useNotificationPermission();

  const load = useCallback(async () => {
    setError(null);
    try {
      setData(await api.huntReady(includeBlocked));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    }
  }, [includeBlocked]);

  useEffect(() => {
    load();
  }, [load]);

  async function run(fn: () => Promise<string>) {
    setBusy(true);
    setNote(null);
    try {
      setNote(await fn());
      await load();
    } catch (e) {
      setNote(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function copy(index: number, text: string) {
    await navigator.clipboard.writeText(text);
    setCopied(index);
    window.setTimeout(() => setCopied(null), 2000);
  }

  const open = now >= SUBMIT_OPENS && now < SUBMIT_CLOSES;
  const phase = now < SUBMIT_OPENS
    ? L(`Submit dibuka dalam ${countdown(SUBMIT_OPENS - now)}`, `Submission opens in ${countdown(SUBMIT_OPENS - now, "d")}`)
    : open
      ? L(`SUBMIT DIBUKA, tutup dalam ${countdown(SUBMIT_CLOSES - now)}`, `SUBMISSION OPEN, closes in ${countdown(SUBMIT_CLOSES - now, "d")}`)
      : L("Submit sudah ditutup", "Submission closed");

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-semibold">{L("Siap Submit", "Ready to Submit")}</h1>
          <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
            {L(
              "1 link Valid = 1 poin. Duplikat berlaku antar semua tim: yang duluan tercatat yang dapat poin, jadi kirim secepatnya begitu submit dibuka. Form panitia menerima maks 20 link per kiriman, jeda 3 detik.",
              "1 Valid link = 1 point. Duplicates are global: the first team to record a link gets it, so send as soon as submission opens. The organizer form takes up to 20 links per send, 3 seconds apart.",
            )}{" "}
            <a href="https://imphnen.dev/hackaton-anti-judol/info" target="_blank" rel="noreferrer noopener" className="text-accent hover:underline">
              {L("Aturan resmi", "Official rules")}
            </a>
          </p>
        </div>
        <div className="flex flex-col items-end gap-2">
          <Badge variant={open ? "green" : "amber"} className="px-3 py-1.5 font-mono text-xs">{phase}</Badge>
          {notifyPerm === "default" && (
            <Button size="sm" variant="ghost" onClick={askNotify}>
              <BellRing className="mr-1 h-3.5 w-3.5" />{L("Aktifkan notifikasi link baru", "Enable new-link notifications")}
            </Button>
          )}
          {notifyPerm === "granted" && (
            <span className="text-[10px] text-muted-foreground">{L("Notifikasi browser aktif", "Browser notifications on")}</span>
          )}
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-4">
        <Link href="/verify" className="block"><Stat label={L("Menunggu di Verify", "Waiting in Verify")} value={data?.counts.review ?? "-"} hint={L("VALID, belum diputuskan → buka Verify", "VALID, not decided yet → open Verify")} /></Link>
        <Stat label={L("1. Antre kirim", "1. Queued")} value={data?.counts.queued ?? "-"} hint={L(`${data?.batches.length ?? 0} batch`, `${data?.batches.length ?? 0} batches`)} />
        <Stat label={L("2. Terkirim", "2. Sent")} value={data?.counts.sent ?? "-"} hint={Object.entries(data?.counts.by_status ?? {}).map(([k, v]) => `${k} ${v}`).join(", ") || undefined} />
        <Stat label={L("Poin (Valid panitia)", "Points (organizer Valid)")} value={data?.counts.points ?? "-"} />
      </div>

      <Card><CardContent className="space-y-2 pt-4">
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" disabled={busy} onClick={() => run(async () => {
            const r = await api.huntRecheck(includeBlocked, true);
            return L(
              `${r.started} link dicek ulang di latar (yang terakhir dicek > ${data?.recheck_hours ?? 3} jam). Muat ulang beberapa saat lagi.`,
              `${r.started} links re-checking in the background (last checked > ${data?.recheck_hours ?? 3} h). Reload shortly.`,
            );
          })}><RefreshCw className="mr-1 h-3.5 w-3.5" />{L("Cek ulang link basi", "Re-check stale links")}</Button>
          <Button size="sm" disabled={busy} onClick={() => run(async () => {
            const r = await api.huntRevalidate();
            return L("Validitas dihitung ulang: ", "Validity recomputed: ") + Object.entries(r.validity_counts).map(([k, v]) => `${k} ${v}`).join(", ");
          })}><ShieldCheck className="mr-1 h-3.5 w-3.5" />{L("Hitung ulang validitas", "Recompute validity")}</Button>
          <Button size="sm" variant="ghost" disabled={busy} onClick={() => run(async () => L("Dimuat ulang.", "Reloaded."))}>
            {L("Muat ulang", "Reload")}
          </Button>
          <label className="ml-auto flex items-center gap-2 text-xs">
            <input type="checkbox" checked={includeBlocked} onChange={(e) => setIncludeBlocked(e.target.checked)} />
            {L("Ikutkan yang sudah diblokir Komdigi (masih aktif)", "Include sites already blocked by Komdigi (still live)")}
          </label>
        </div>
        {note && <p className="text-xs text-muted-foreground">{note}</p>}
        {data && (
          <p className="text-[11px] text-muted-foreground">
            {L("Validitas semua kandidat: ", "Validity of all candidates: ")}
            {Object.entries(data.counts.validity).map(([k, v]) => `${k} ${v}`).join(" · ")}
            {data.ai_used.length > 0 && <> · AI: {data.ai_used.join(", ")}</>}
          </p>
        )}
      </CardContent></Card>

      {error && <p className="text-sm text-danger">{error}</p>}

      {/* 2. Batches */}
      <Card><CardContent className="space-y-3 pt-4">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="font-display text-lg font-semibold">{L("1. Batch untuk form panitia", "1. Batches for the organizer form")}</h2>
          <span className="text-xs text-muted-foreground">
            {L(
              "Salin satu batch, tempel di mode banyak-sekaligus, kirim, lalu tandai terkirim. Jeda 3 detik antar kiriman.",
              "Copy a batch, paste it into bulk mode, send, then mark it sent. Wait 3 seconds between sends.",
            )}
          </span>
        </div>
        {!open && (data?.batches.length ?? 0) > 0 && (
          <p className="flex items-center gap-1.5 text-xs text-amber-600">
            <AlertTriangle className="h-3.5 w-3.5" />
            {L("Submit belum dibuka. Siapkan batch sekarang, kirim tepat saat dibuka.", "Submission is not open yet. Prepare now, send the moment it opens.")}
          </p>
        )}
        <div className="grid gap-3 lg:grid-cols-2">
          {(data?.batches ?? []).map((b) => (
            <div key={b.index} className="space-y-2 border border-border p-3">
              <div className="flex items-center gap-2">
                <span className="font-mono text-xs font-semibold">Batch {b.index}</span>
                <Badge>{b.count} link</Badge>
                {b.needs_recheck > 0 && <Badge variant="amber">{L(`${b.needs_recheck} perlu cek ulang`, `${b.needs_recheck} need re-check`)}</Badge>}
                <div className="ml-auto flex gap-1.5">
                  <Button size="sm" onClick={() => copy(b.index, b.text)}>
                    <Copy className="mr-1 h-3.5 w-3.5" />{copied === b.index ? L("Tersalin", "Copied") : L("Salin", "Copy")}
                  </Button>
                  <Button size="sm" variant="primary" disabled={busy} onClick={() => run(async () => {
                    const r = await api.huntMarkSent(b.submission_ids);
                    return L(`Batch ${b.index}: ${r.marked} link ditandai terkirim.`, `Batch ${b.index}: ${r.marked} links marked sent.`);
                  })}><Send className="mr-1 h-3.5 w-3.5" />{L("Tandai terkirim", "Mark sent")}</Button>
                </div>
              </div>
              <Textarea readOnly rows={Math.min(b.count, 8)} value={b.text} className="font-mono text-[11px]" />
            </div>
          ))}
          {data && data.batches.length === 0 && (
            <p className="text-sm text-muted-foreground">{L("Antrean kosong. Tandai link sebagai Ilegal di Verify, otomatis masuk ke sini.", "Queue is empty. Mark links Illegal in Verify and they land here.")}</p>
          )}
        </div>
      </CardContent></Card>

      {/* 2. Sent */}
      <Card><CardContent className="space-y-3 pt-4">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="font-display text-lg font-semibold">{L("2. Status di panitia", "2. Organizer status")}</h2>
          <span className="text-xs text-muted-foreground">
            {L("Samakan dengan dashboard tim di web lomba.", "Match it with your team dashboard on the contest site.")}
          </span>
        </div>
        <div className="max-h-[420px] overflow-auto">
          <Table>
            <THead><TR><TH>Link</TH><TH>Status</TH><TH>{L("Dikirim", "Sent")}</TH><TH>{L("Ubah status", "Set status")}</TH></TR></THead>
            <TBody>
              {(data?.sent ?? []).map((i) => (
                <TR key={i.key}>
                  <TD className="max-w-[360px] truncate font-mono text-xs">{i.key}</TD>
                  <TD><OrganizerBadge status={i.organizer_status} /></TD>
                  <TD className="text-[11px]">{i.submitted_at?.slice(5, 16).replace("T", " ") ?? "-"}</TD>
                  <TD>
                    <div className="flex gap-1">
                      {([["VALID", "Valid", "Valid"], ["REJECTED", "Ditolak", "Rejected"], ["DUPLICATE", "Duplikat", "Duplicate"]] as const).map(([code, id, en]) => (
                        <Button key={code} size="sm" variant={i.organizer_status === code ? "primary" : "ghost"} disabled={busy || !i.submission_id}
                          onClick={() => run(async () => {
                            await api.recordResult(i.submission_id as string, { organizer_status: code, submitted: true });
                            return L(`${i.key}: ${id}`, `${i.key}: ${en}`);
                          })}>
                          {L(id, en)}
                        </Button>
                      ))}
                    </div>
                  </TD>
                </TR>
              ))}
              {data && data.sent.length === 0 && (
                <TR><TD colSpan={4} className="text-sm text-muted-foreground">{L("Belum ada yang dikirim.", "Nothing sent yet.")}</TD></TR>
              )}
            </TBody>
          </Table>
        </div>
      </CardContent></Card>
    </div>
  );
}
