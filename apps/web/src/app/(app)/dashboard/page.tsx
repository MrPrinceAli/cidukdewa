"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowUpRight,
  Download,
  Gauge,
  Plus,
  Radar,
  Scale,
  ScanSearch,
  Send,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import { api, API_URL } from "@/lib/api";
import type { Candidate, DashboardSummary } from "@/lib/types";
import { Card, CardContent } from "@/components/ui/card";
import { StatusBadge, CategoryBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, THead, TBody, TR, TH, TD } from "@/components/ui/table";

function Metric({
  icon: Icon,
  value,
  label,
  note,
  tone = "accent",
  pct,
}: {
  icon: React.ComponentType<{ className?: string }>;
  value: number | string;
  label: string;
  note?: string;
  tone?: "accent" | "warning" | "success" | "danger";
  pct?: number;
}) {
  const toneMap = {
    accent: { text: "text-accent", bar: "bg-accent", icon: "border-accent/30 bg-accent/10" },
    warning: { text: "text-warning", bar: "bg-warning", icon: "border-warning/30 bg-warning/10" },
    success: { text: "text-success", bar: "bg-success", icon: "border-success/30 bg-success/10" },
    danger: { text: "text-danger", bar: "bg-danger", icon: "border-danger/30 bg-danger/10" },
  }[tone];

  return (
    <Card className="group relative overflow-hidden">
      <CardContent className="pt-4">
        <div className="flex items-start justify-between">
          <div>
            <div className="text-[11px] uppercase tracking-[0.14em] text-muted-foreground">{label}</div>
            <div className={`mt-2 font-display text-3xl font-bold leading-none ${toneMap.text}`}>{value}</div>
          </div>
          <div className={`grid h-9 w-9 place-items-center rounded-lg border ${toneMap.icon}`}>
            <Icon className={`h-4 w-4 ${toneMap.text}`} />
          </div>
        </div>
        {note && <div className="mt-2 text-[11px] text-muted-foreground">{note}</div>}
        {typeof pct === "number" && (
          <div className="mt-3 h-1 w-full overflow-hidden rounded-full bg-border/60">
            <div className={`h-full rounded-full ${toneMap.bar}`} style={{ width: `${Math.min(100, Math.max(3, pct))}%` }} />
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export default function DashboardPage() {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [recent, setRecent] = useState<Candidate[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.dashboard(), api.candidates({})])
      .then(([s, c]) => {
        setSummary(s);
        setRecent(c.candidates.slice(0, 8));
      })
      .catch((e) => setError(e.message));
  }, []);

  if (error) return <div className="text-sm text-[hsl(0_90%_78%)]">{error}</div>;
  if (!summary) return <div className="text-sm text-muted-foreground">Memuat dashboard...</div>;

  const total = Math.max(summary.total_candidates, 1);
  const pct = (n: number) => Math.round((n / total) * 100);
  const maxCategory = Math.max(1, ...summary.by_category.map((c) => c.count));
  const maxSource = Math.max(1, ...summary.by_source.map((s) => s.count));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="mb-2 inline-flex items-center gap-2 rounded-full border border-border bg-card/50 px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
            <span className="h-1.5 w-1.5 rounded-full bg-success" /> Command Center
          </div>
          <h1 className="font-display text-2xl font-bold tracking-tight sm:text-3xl">Ringkasan Operasi</h1>
          <p className="mt-1 text-xs text-muted-foreground">
            Metrik intelijen. Poin hanya dihitung dari status organizer <strong className="text-success">VALID</strong>.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <a href={`${API_URL}/api/v1/export/candidates.csv`}>
            <Button variant="default">
              <Download className="mr-1.5 h-4 w-4" /> Export CSV
            </Button>
          </a>
          <Link href="/discovery">
            <Button variant="primary">
              <Plus className="mr-1.5 h-4 w-4" /> Tambah Kandidat
            </Button>
          </Link>
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Metric icon={Radar} value={summary.total_candidates} label="Kandidat Ditemukan" note="Discovery terkumpul" tone="accent" />
        <Metric icon={ScanSearch} value={summary.inspected} label="Sudah Diinspeksi" note={`${pct(summary.inspected)}% dari kandidat`} tone="accent" pct={pct(summary.inspected)} />
        <Metric icon={Scale} value={summary.awaiting_review} label="Menunggu Review" note="Butuh keputusan analis" tone="warning" pct={pct(summary.awaiting_review)} />
        <Metric icon={Send} value={summary.ready_to_submit} label="Siap Submit" note="Lolos gate + validasi" tone="success" pct={pct(summary.ready_to_submit)} />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-1">
          <CardContent className="pt-4">
            <div className="flex items-center justify-between">
              <div>
                <div className="text-[11px] uppercase tracking-[0.14em] text-muted-foreground">Skor Kompetisi</div>
                <div className="mt-2 font-display text-5xl font-bold leading-none text-success">{summary.points}</div>
                <div className="mt-1 text-[11px] text-muted-foreground">Poin (organizer VALID)</div>
              </div>
              <div className="grid h-11 w-11 place-items-center rounded-xl border border-success/30 bg-success/10">
                <TrendingUp className="h-5 w-5 text-success" />
              </div>
            </div>
            <div className="mt-4 grid grid-cols-3 gap-2 border-t border-border/60 pt-4 text-center">
              <div>
                <div className="font-display text-lg font-semibold">{summary.submitted}</div>
                <div className="text-[10px] uppercase tracking-wider text-muted-foreground">Terkirim</div>
              </div>
              <div>
                <div className="font-display text-lg font-semibold text-success">{summary.organizer_valid}</div>
                <div className="text-[10px] uppercase tracking-wider text-muted-foreground">Valid</div>
              </div>
              <div>
                <div className="font-display text-lg font-semibold text-danger">{summary.organizer_rejected}</div>
                <div className="text-[10px] uppercase tracking-wider text-muted-foreground">Ditolak</div>
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="pt-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-display text-sm font-semibold">Kandidat per Kategori</h2>
              <Gauge className="h-4 w-4 text-muted-foreground" />
            </div>
            {summary.by_category.length === 0 ? (
              <p className="text-xs text-muted-foreground">Belum ada data.</p>
            ) : (
              <div className="space-y-2.5">
                {summary.by_category.slice(0, 5).map((row) => (
                  <div key={row.category}>
                    <div className="mb-1 flex items-center justify-between gap-2">
                      <CategoryBadge category={row.category} />
                      <span className="font-mono text-xs text-muted-foreground">{row.count}</span>
                    </div>
                    <div className="h-1 w-full overflow-hidden rounded-full bg-border/60">
                      <div className="h-full rounded-full bg-accent" style={{ width: `${Math.max(4, (row.count / maxCategory) * 100)}%` }} />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardContent className="pt-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-display text-sm font-semibold">Kandidat per Sumber</h2>
              <ShieldCheck className="h-4 w-4 text-muted-foreground" />
            </div>
            {summary.by_source.length === 0 ? (
              <p className="text-xs text-muted-foreground">Belum ada data.</p>
            ) : (
              <div className="space-y-2.5">
                {summary.by_source.slice(0, 5).map((row) => (
                  <div key={row.source}>
                    <div className="mb-1 flex items-center justify-between gap-2">
                      <span className="truncate-1 text-xs text-muted-foreground">{row.source}</span>
                      <span className="font-mono text-xs text-muted-foreground">{row.count}</span>
                    </div>
                    <div className="h-1 w-full overflow-hidden rounded-full bg-border/60">
                      <div className="h-full rounded-full bg-warning" style={{ width: `${Math.max(4, (row.count / maxSource) * 100)}%` }} />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardContent className="p-0">
          <div className="flex items-center justify-between px-4 py-3">
            <h2 className="font-display text-sm font-semibold">Aktivitas Terbaru</h2>
            <Link href="/candidates" className="inline-flex items-center gap-1 text-xs text-accent hover:underline">
              Lihat semua <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          <div className="border-t border-border/60">
            {recent.length === 0 ? (
              <p className="p-4 text-xs text-muted-foreground">
                Belum ada kandidat. Mulai dari <Link href="/discovery" className="text-accent">Discovery</Link>.
              </p>
            ) : (
              <Table>
                <THead>
                  <TR>
                    <TH>URL</TH><TH>Host</TH><TH>Kategori</TH><TH>Status</TH><TH>Dibuat</TH>
                  </TR>
                </THead>
                <TBody>
                  {recent.map((c) => (
                    <TR key={c.id}>
                      <TD className="max-w-[340px] truncate-1">
                        <Link href={`/candidates/${c.id}`} className="text-accent hover:underline">{c.original_url}</Link>
                      </TD>
                      <TD className="font-mono text-xs text-muted-foreground">{c.hostname}</TD>
                      <TD><CategoryBadge category={c.category} /></TD>
                      <TD><StatusBadge status={c.lifecycle_status} /></TD>
                      <TD className="text-xs text-muted-foreground">{c.created_at?.slice(0, 19)}</TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
