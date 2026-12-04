"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowRight, Building2, Globe2, Play, Square } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { HuntJob } from "@/lib/types";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { useLang } from "@/lib/i18n";
import { DewaChase } from "@/components/dewa-chase";

const SCOPES = [
  { key: "all" as const, icon: Globe2, id: "Semua situs", en: "All sites", idNote: "Domain ilegal di mana saja, sesuai kategori", enNote: "Illegal domains anywhere, by category" },
  { key: "gov" as const, icon: Building2, id: "Situs pemerintah & kampus", en: "Government & campus sites", idNote: ".go.id, .ac.id, .sch.id, .desa.id yang disusupi", enNote: "Hijacked .go.id, .ac.id, .sch.id, .desa.id" },
];
const CATEGORIES = [
  { key: "judol", id: "Judi online", en: "Online gambling" },
  { key: "pinjol", id: "Pinjol ilegal", en: "Illegal lending" },
  { key: "scam", id: "Phishing & penipuan", en: "Phishing & scams" },
  { key: "investasi", id: "Investasi ilegal", en: "Illegal investment" },
  { key: "lowongan", id: "Lowongan palsu", en: "Fake jobs" },
  { key: "obat", id: "Obat ilegal", en: "Illegal drugs" },
];
const ALL_CATS = CATEGORIES.map((c) => c.key);
const PRESETS = [10, 20, 50, 100];
const CAT_LABEL: Record<string, string> = {
  ONLINE_GAMBLING: "Judol", ILLEGAL_FINANCIAL_SERVICE_SUSPECTED: "Pinjol", PHISHING: "Phishing", DIGITAL_SCAM: "Scam",
  ILLEGAL_INVESTMENT: "Investasi", JOB_SCAM: "Lowongan", ILLEGAL_DRUGS: "Obat",
};

export default function DiscoveryPage() {
  const { t } = useLang();
  const L = (id: string, en: string) => t(id, en);
  const [scope, setScope] = useState<"all" | "gov">("all");
  const [cats, setCats] = useState<string[]>(["judol"]);
  const [target, setTarget] = useState(20);
  const [job, setJob] = useState<HuntJob | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const logRef = useRef<HTMLDivElement>(null);

  const running = job?.state === "running" || job?.state === "stopping";

  const poll = useCallback(async () => {
    try {
      setJob((await api.huntJobStatus()).job);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    poll();
  }, [poll]);

  useEffect(() => {
    if (!running) return;
    const id = window.setInterval(poll, 2500);
    return () => window.clearInterval(id);
  }, [running, poll]);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [job?.log.length]);

  const toggleCat = (key: string) =>
    setCats((cur) => (cur.includes(key) ? cur.filter((c) => c !== key) : [...cur, key]));
  const allOn = ALL_CATS.every((k) => cats.includes(k));
  const toggleAll = () => setCats(allOn ? [] : ALL_CATS);

  const start = async () => {
    setError(null);
    setBusy(true);
    try {
      setJob(await api.huntJobStart({ scope, categories: cats, target }));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const stop = async () => {
    setBusy(true);
    try {
      setJob((await api.huntJobStop()).job);
    } finally {
      setBusy(false);
    }
  };

  const pct = job ? Math.min(100, Math.round((job.valid / Math.max(1, job.target)) * 100)) : 0;
  const choice = (active: boolean) =>
    `border px-4 py-3 text-left transition-colors ${active ? "border-foreground bg-foreground text-background" : "border-border hover:border-foreground/50"}`;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="font-display text-2xl font-semibold">{L("1. Discovery", "1. Discovery")}</h1>
        <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
          {L(
            "Pilih mau berburu apa dan berapa banyak, lalu klik Mulai. Situs yang lolos cek otomatis langsung masuk Daftar dan antre di Verify.",
            "Pick what to hunt and how many, then press Start. Sites that pass the automatic check go straight to All links and wait in Verify.",
          )}
        </p>
      </div>

      <Card><CardContent className="space-y-5 pt-5">
        <section>
          <p className="mb-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">{L("Target situs", "Where")}</p>
          <div className="grid gap-2 sm:grid-cols-2">
            {SCOPES.map((s) => (
              <button key={s.key} disabled={running} onClick={() => setScope(s.key)} className={choice(scope === s.key)}>
                <span className="flex items-center gap-2 text-sm font-medium"><s.icon className="h-4 w-4" />{L(s.id, s.en)}</span>
                <span className="mt-0.5 block text-xs opacity-70">{L(s.idNote, s.enNote)}</span>
              </button>
            ))}
          </div>
          {scope === "gov" && (
            <p className="mt-2 text-xs text-muted-foreground">
              {L("Situs pemerintah paling banyak ditemukan lewat pencarian. Isi API key pencarian (Brave/Google) di ", "Government sites are found mostly through search. Add a search API key (Brave/Google) in ")}
              <Link href="/settings" className="underline">{L("Pengaturan", "Settings")}</Link>.
            </p>
          )}
        </section>

        <section>
          <p className="mb-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">{L("Kategori (boleh lebih dari satu)", "Categories (pick one or more)")}</p>
          <div className="flex flex-wrap gap-2">
            <button disabled={running} onClick={toggleAll} className={`${choice(allOn)} py-2 text-sm font-medium`}>
              {L("Semua kategori", "All categories")}
            </button>
            {CATEGORIES.map((c) => (
              <button key={c.key} disabled={running} onClick={() => toggleCat(c.key)} className={`${choice(cats.includes(c.key))} py-2 text-sm`}>
                {L(c.id, c.en)}
              </button>
            ))}
          </div>
        </section>

        <section>
          <p className="mb-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">{L("Jumlah situs valid yang dicari", "How many valid sites to find")}</p>
          <div className="flex flex-wrap items-center gap-2">
            {PRESETS.map((n) => (
              <button key={n} disabled={running} onClick={() => setTarget(n)} className={`${choice(target === n)} py-2 text-sm`}>{n}</button>
            ))}
            <Input
              type="number" min={1} max={500} disabled={running} className="w-24"
              value={target} onChange={(e) => setTarget(Math.max(1, Math.min(500, Number(e.target.value) || 1)))}
            />
          </div>
        </section>

        <div className="flex flex-wrap items-center gap-3 border-t border-border pt-4">
          {!running ? (
            <Button variant="primary" size="lg" onClick={start} disabled={busy || cats.length === 0}>
              <Play className="h-4 w-4" />{L("Mulai berburu", "Start hunting")}
            </Button>
          ) : (
            <Button variant="danger" size="lg" onClick={stop} disabled={busy || job?.state === "stopping"}>
              <Square className="h-4 w-4" />{job?.state === "stopping" ? L("Menghentikan...", "Stopping...") : L("Hentikan", "Stop")}
            </Button>
          )}
          {cats.length === 0 && <span className="text-xs text-danger">{L("Pilih minimal satu kategori.", "Pick at least one category.")}</span>}
          {error && <span className="text-xs text-danger">{error}</span>}
        </div>
      </CardContent></Card>

      {job && (
        <Card><CardContent className="space-y-4 pt-5">
          {running && <DewaChase fast label={L("Ciduk lagi ngejar dewa...", "Scoop is chasing the gods...")} />}

          <div>
            <div className="flex items-baseline justify-between gap-3">
              <p className="font-display text-xl font-semibold">
                {job.valid} / {job.target} <span className="text-sm font-normal text-muted-foreground">{L("situs valid", "valid sites")}</span>
              </p>
              <Badge variant={running ? "info" : job.valid >= job.target ? "green" : "neutral"}>
                {running ? L("berjalan", "running") : job.reason ?? L("selesai", "done")}
              </Badge>
            </div>
            <div className="mt-2 h-2 w-full bg-border">
              <div className="h-2 bg-foreground transition-all duration-500" style={{ width: `${pct}%` }} />
            </div>
            <p className="mt-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
              {L("putaran", "round")} {job.round} · {job.candidates} {L("kandidat", "candidates")} · {job.inspected} {L("dicek", "checked")}
            </p>
          </div>

          <div ref={logRef} className="max-h-40 overflow-auto border border-border bg-muted/5 p-2 font-mono text-[11px] leading-relaxed text-muted-foreground">
            {job.log.length ? job.log.map((line, i) => <div key={i}>{line}</div>) : L("Menyiapkan pemburu...", "Warming up the hunters...")}
          </div>

          {job.found.length > 0 && (
            <div>
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm font-medium">{L("Ketemu, sudah antre di Verify", "Found, waiting in Verify")}</p>
                <div className="flex gap-2">
                  <Link href="/candidates"><Button size="sm">{L("Lihat Daftar", "All links")}</Button></Link>
                  <Link href="/verify"><Button size="sm" variant="primary">{L("Ke Verify", "Go to Verify")}<ArrowRight className="h-3.5 w-3.5" /></Button></Link>
                </div>
              </div>
              <ul className="divide-y divide-border border border-border">
                {[...job.found].reverse().map((f) => (
                  <li key={f.candidate_id} className="flex items-center justify-between gap-3 px-3 py-2">
                    <Link href={`/candidates/${f.candidate_id}`} className="truncate font-mono text-xs hover:underline">{f.hostname}</Link>
                    <span className="flex shrink-0 items-center gap-2">
                      <Badge variant="info">{CAT_LABEL[f.category] ?? f.category}</Badge>
                      <span className="text-[11px] text-muted-foreground">{L("skor", "score")} {f.score}</span>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </CardContent></Card>
      )}
    </div>
  );
}
