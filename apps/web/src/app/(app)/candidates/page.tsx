"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { RefreshCw, Search } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { Candidate } from "@/lib/types";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Table, THead, TBody, TR, TH, TD } from "@/components/ui/table";
import { useLang } from "@/lib/i18n";

type Variant = "green" | "amber" | "red" | "neutral" | "info";
type Stage = { key: string; id: string; en: string; variant: Variant };

// Where a link stands in the flow Discovery -> Verify -> Siap Submit -> organizer.
const STAGES: Record<string, Stage> = {
  won: { key: "won", id: "Valid panitia", en: "Organizer valid", variant: "green" },
  lost: { key: "lost", id: "Ditolak / duplikat", en: "Rejected / duplicate", variant: "red" },
  sent: { key: "sent", id: "Terkirim, menunggu", en: "Sent, pending", variant: "amber" },
  queued: { key: "queued", id: "Antre kirim", en: "Queued to send", variant: "info" },
  toVerify: { key: "toVerify", id: "Valid, belum diverify", en: "Valid, not verified", variant: "green" },
  unsure: { key: "unsure", id: "Ragu", en: "Unsure", variant: "amber" },
  notIllegal: { key: "notIllegal", id: "Bukan ilegal", en: "Not illegal", variant: "neutral" },
  failed: { key: "failed", id: "Tidak lolos", en: "Filtered out", variant: "neutral" },
  unchecked: { key: "unchecked", id: "Belum dicek", en: "Not checked yet", variant: "neutral" },
};
const ORDER = ["toVerify", "queued", "sent", "won", "lost", "unsure", "notIllegal", "failed", "unchecked"];

function stageOf(c: Candidate): Stage {
  const org = c.organizer_status;
  if (org === "VALID") return STAGES.won;
  if (org === "REJECTED" || org === "DUPLICATE" || org === "DISQUALIFIED") return STAGES.lost;
  if (org === "PENDING") return STAGES.sent;
  if (org === "NOT_SUBMITTED") return STAGES.queued;
  if (c.review_decision === "APPROVE") return STAGES.queued;
  if (c.review_decision === "REJECT") return STAGES.notIllegal;
  if (c.review_decision === "NEEDS_MORE_EVIDENCE") return STAGES.unsure;
  if (c.validity === "VALID" || c.validity === "BLOCKED_ID") return STAGES.toVerify;
  if (c.validity && c.validity !== "UNKNOWN") return STAGES.failed;
  return STAGES.unchecked;
}

const VALIDITY_COLOR: Record<string, Variant> = {
  VALID: "green", BLOCKED_ID: "amber", NOT_JUDOL: "neutral", PARKED: "red", DEAD: "red", HUB: "neutral", UNKNOWN: "info",
};

export default function AllLinksPage() {
  const { t } = useLang();
  const L = (id: string, en: string) => t(id, en);
  const [rows, setRows] = useState<Candidate[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<string>("all");
  const [q, setQ] = useState("");

  const load = useCallback(async () => {
    setError(null);
    try {
      setRows((await api.candidates({ limit: 3000 })).candidates);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const withStage = useMemo(() => (rows ?? []).map((c) => ({ c, stage: stageOf(c) })), [rows]);
  const counts = useMemo(() => {
    const out: Record<string, number> = {};
    for (const { stage } of withStage) out[stage.key] = (out[stage.key] ?? 0) + 1;
    return out;
  }, [withStage]);
  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return withStage
      .filter(({ stage }) => filter === "all" || stage.key === filter)
      .filter(({ c }) => !needle || c.original_url.toLowerCase().includes(needle) || c.hostname.includes(needle))
      .sort((a, b) => ORDER.indexOf(a.stage.key) - ORDER.indexOf(b.stage.key) || (b.c.signal_score ?? 0) - (a.c.signal_score ?? 0));
  }, [withStage, filter, q]);

  const tab = (key: string, label: string, n: number) => (
    <button
      key={key}
      onClick={() => setFilter(key)}
      className={`border px-3 py-1.5 font-mono text-[10px] uppercase tracking-wider transition-colors ${
        filter === key ? "border-foreground bg-foreground text-background" : "border-border text-muted-foreground hover:text-foreground"
      }`}
    >
      {label} <span className="opacity-70">{n}</span>
    </button>
  );

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-semibold">{L("Daftar semua link", "All links")}</h1>
          <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
            {L(
              "Semua link yang pernah ditemukan beserta posisinya: valid atau tidak, sudah diverify atau belum, dan status dari panitia.",
              "Every link ever found and where it stands: valid or not, verified or not, and the organizer's status.",
            )}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="relative">
            <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
            <Input className="w-64 pl-8" placeholder={L("Cari domain...", "Search domain...")} value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <Button size="sm" onClick={load}><RefreshCw className="mr-1 h-3.5 w-3.5" />{L("Muat ulang", "Reload")}</Button>
        </div>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {tab("all", L("Semua", "All"), rows?.length ?? 0)}
        {ORDER.map((k) => tab(k, L(STAGES[k].id, STAGES[k].en), counts[k] ?? 0))}
      </div>

      {error && <p className="text-sm text-danger">{error}</p>}

      <Card><CardContent className="pt-4">
        <div className="max-h-[70vh] overflow-auto">
          <Table>
            <THead><TR>
              <TH>Link</TH><TH>{L("Posisi", "Stage")}</TH><TH>{L("Validitas", "Validity")}</TH>
              <TH>{L("Kategori", "Category")}</TH><TH>{L("Skor", "Score")}</TH><TH>{L("Ditemukan", "Found")}</TH>
            </TR></THead>
            <TBody>
              {shown.slice(0, 1000).map(({ c, stage }) => (
                <TR key={c.id}>
                  <TD className="max-w-[380px]">
                    <Link href={`/candidates/${c.id}`} className="block truncate font-mono text-xs hover:underline">{c.original_url}</Link>
                    {c.source_name && <span className="text-[10px] text-muted-foreground">{c.source_name}</span>}
                  </TD>
                  <TD className="whitespace-nowrap"><Badge variant={stage.variant}>{L(stage.id, stage.en)}</Badge></TD>
                  <TD title={c.validity_reason ?? undefined}>
                    <Badge variant={VALIDITY_COLOR[c.validity ?? "UNKNOWN"] ?? "neutral"}>{c.validity ?? "UNKNOWN"}</Badge>
                    {c.validity_reason && <div className="mt-0.5 max-w-[220px] truncate text-[10px] text-muted-foreground">{c.validity_reason}</div>}
                  </TD>
                  <TD className="font-mono text-[10px]">{c.category ?? c.signal_category ?? "-"}</TD>
                  <TD className="text-xs">{c.signal_score ?? 0}</TD>
                  <TD className="text-[11px]">{c.first_seen_at?.slice(5, 16).replace("T", " ")}</TD>
                </TR>
              ))}
              {rows && shown.length === 0 && (
                <TR><TD colSpan={6} className="text-sm text-muted-foreground">{L("Tidak ada link di filter ini.", "No links in this filter.")}</TD></TR>
              )}
            </TBody>
          </Table>
          {shown.length > 1000 && (
            <p className="mt-2 text-xs text-muted-foreground">{L(`Menampilkan 1000 dari ${shown.length}. Persempit dengan filter atau pencarian.`, `Showing 1000 of ${shown.length}. Narrow it with a filter or search.`)}</p>
          )}
        </div>
      </CardContent></Card>
    </div>
  );
}
