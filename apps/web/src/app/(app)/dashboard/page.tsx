"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import type { Candidate, DashboardSummary } from "@/lib/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusBadge, CategoryBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, THead, TBody, TR, TH, TD } from "@/components/ui/table";

function Metric({ value, label, tone = "" }: { value: number | string; label: string; tone?: string }) {
  return (
    <Card>
      <CardContent className="pt-4">
        <div className={`text-3xl font-bold tracking-tight ${tone}`}>{value}</div>
        <div className="mt-1 text-[11px] uppercase tracking-wider text-muted-foreground">{label}</div>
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

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Dashboard</h1>
          <p className="text-xs text-muted-foreground">
            Metrik intelijen. Poin hanya dihitung dari status organizer <strong>VALID</strong>.
          </p>
        </div>
        <div className="flex gap-2">
          <a href={`${process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}/api/v1/export/candidates.csv`}>
            <Button variant="default">Export CSV</Button>
          </a>
          <Link href="/discovery">
            <Button variant="primary">+ Tambah Kandidat</Button>
          </Link>
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Metric value={summary.total_candidates} label="Kandidat Ditemukan" />
        <Metric value={summary.inspected} label="Sudah Diinspeksi" tone="text-accent" />
        <Metric value={summary.awaiting_review} label="Menunggu Review" tone="text-[hsl(45_96%_60%)]" />
        <Metric value={summary.ready_to_submit} label="Siap Submit" tone="text-[hsl(161_76%_56%)]" />
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Metric value={summary.submitted} label="Terkirim" />
        <Metric value={summary.organizer_valid} label="Valid (Panitia)" tone="text-[hsl(161_76%_56%)]" />
        <Metric value={summary.organizer_rejected} label="Ditolak" tone="text-[hsl(0_90%_75%)]" />
        <Metric value={summary.internal_duplicates} label="Duplikat Internal" tone="text-[hsl(45_96%_60%)]" />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader><CardTitle>Kandidat per Kategori</CardTitle></CardHeader>
          <CardContent>
            {summary.by_category.length === 0 ? (
              <p className="text-xs text-muted-foreground">Belum ada data.</p>
            ) : (
              <div className="space-y-2">
                {summary.by_category.map((row) => (
                  <div key={row.category} className="flex items-center justify-between text-sm">
                    <CategoryBadge category={row.category} />
                    <span className="font-semibold">{row.count}</span>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Kandidat per Sumber</CardTitle></CardHeader>
          <CardContent>
            {summary.by_source.length === 0 ? (
              <p className="text-xs text-muted-foreground">Belum ada data.</p>
            ) : (
              <div className="space-y-2">
                {summary.by_source.map((row) => (
                  <div key={row.source} className="flex items-center justify-between text-sm">
                    <span className="text-muted-foreground">{row.source}</span>
                    <span className="font-semibold">{row.count}</span>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Skor Kompetisi</CardTitle></CardHeader>
          <CardContent>
            <div className="text-5xl font-bold text-[hsl(161_76%_56%)]">{summary.points}</div>
            <div className="mt-1 text-[11px] uppercase tracking-wider text-muted-foreground">
              Poin (organizer VALID)
            </div>
            <p className="mt-3 text-xs text-muted-foreground">
              Hanya entri yang ditandai <strong>VALID</strong> oleh panitia yang dihitung. Submit tetap manual.
            </p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Aktivitas Terbaru</CardTitle>
          <Link href="/candidates" className="text-xs text-accent hover:underline">Lihat semua</Link>
        </CardHeader>
        <CardContent className="p-0">
          {recent.length === 0 ? (
            <p className="p-4 text-xs text-muted-foreground">Belum ada kandidat. Mulai dari Discovery.</p>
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
                    <TD className="max-w-[320px] truncate-1">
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
        </CardContent>
      </Card>
    </div>
  );
}
