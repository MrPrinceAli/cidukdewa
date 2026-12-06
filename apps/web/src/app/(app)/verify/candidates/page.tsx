"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Check,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  FileText,
  Globe2,
  HelpCircle,
  Loader2,
  RefreshCw,
  ShieldAlert,
  SkipForward,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { api, ApiError, API_URL } from "@/lib/api";
import type { Verdict, VerifyItem, VerifyQueue } from "@/lib/types";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { useLang } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const PREVIEW_WINDOW = "cidukdewa-preview";

const CATEGORIES: { value: string; id: string; en: string }[] = [
  { value: "ONLINE_GAMBLING", id: "Judi online", en: "Online gambling" },
  { value: "ILLEGAL_FINANCIAL_SERVICE_SUSPECTED", id: "Pinjol / keuangan ilegal", en: "Illegal lending / finance" },
  { value: "PHISHING", id: "Phishing", en: "Phishing" },
  { value: "DIGITAL_SCAM", id: "Penipuan", en: "Scam" },
  { value: "ILLEGAL_INVESTMENT", id: "Investasi ilegal", en: "Illegal investment" },
  { value: "JOB_SCAM", id: "Lowongan palsu", en: "Fake job" },
  { value: "ILLEGAL_DRUGS", id: "Obat ilegal", en: "Illegal drugs" },
  { value: "OTHER_SUSPICIOUS_ACTIVITY", id: "Lainnya", en: "Other" },
];

const PREFS_KEY = "ciduk_verify_prefs";

type Prefs = {
  hideBlocked: boolean;
  showUnreachable: boolean;
  minScore: number;
  autoOpen: boolean;
  autoQueue: boolean;
};

const DEFAULT_PREFS: Prefs = { hideBlocked: true, showUnreachable: false, minScore: 0, autoOpen: true, autoQueue: true };

function loadPrefs(): Prefs {
  try {
    const raw = window.localStorage.getItem(PREFS_KEY);
    return raw ? { ...DEFAULT_PREFS, ...JSON.parse(raw) } : DEFAULT_PREFS;
  } catch {
    return DEFAULT_PREFS;
  }
}

function scoreVariant(score: number) {
  if (score >= 60) return "red" as const;
  if (score >= 30) return "amber" as const;
  if (score > 0) return "info" as const;
  return "neutral" as const;
}

function escapeRegExp(value: string) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function Highlighted({ text, terms }: { text: string; terms: string[] }) {
  const words = terms.map((t) => t.trim()).filter((t) => t.length >= 3);
  if (!text || words.length === 0) return <>{text}</>;
  const rx = new RegExp(`(${words.map(escapeRegExp).join("|")})`, "gi");
  return (
    <>
      {text.split(rx).map((part, i) =>
        i % 2 === 1 ? (
          <mark key={i} className="bg-accent/25 px-0.5 text-foreground">{part}</mark>
        ) : (
          <span key={i}>{part}</span>
        ),
      )}
    </>
  );
}

export default function VerifyPage() {
  const { lang, t } = useLang();
  const L = (id: string, en: string) => t(id, en);

  const [prefs, setPrefs] = useState<Prefs>(DEFAULT_PREFS);
  const [prefsReady, setPrefsReady] = useState(false);
  const [data, setData] = useState<VerifyQueue | null>(null);
  const [items, setItems] = useState<VerifyItem[]>([]);
  const [index, setIndex] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [inspecting, setInspecting] = useState<Record<string, boolean>>({});
  const [category, setCategory] = useState("ONLINE_GAMBLING");
  const [reason, setReason] = useState("");
  const [popupBlocked, setPopupBlocked] = useState(false);
  const [decidedCount, setDecidedCount] = useState(0);
  const [probing, setProbing] = useState<string | null>(null);
  const [showOpts, setShowOpts] = useState(false);
  const optsRef = useRef<HTMLDivElement>(null);

  // Close the options dropdown on a click outside it or on Escape.
  useEffect(() => {
    if (!showOpts) return;
    const onDown = (e: MouseEvent) => {
      if (optsRef.current && !optsRef.current.contains(e.target as Node)) setShowOpts(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setShowOpts(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [showOpts]);

  const previewRef = useRef<Window | null>(null);
  const inspectQueue = useRef<Set<string>>(new Set());

  const current = items[index] ?? null;

  useEffect(() => {
    setPrefs(loadPrefs());
    setPrefsReady(true);
  }, []);

  useEffect(() => {
    if (!prefsReady) return;
    try {
      window.localStorage.setItem(PREFS_KEY, JSON.stringify(prefs));
    } catch {
      /* storage unavailable: preferences stay for this session only */
    }
  }, [prefs, prefsReady]);

  const load = useCallback(
    async (keepId?: string) => {
      setLoading(true);
      setError(null);
      try {
        const res = await api.verifyQueue({
          include_blocked: !prefs.hideBlocked,
          include_unreachable: prefs.showUnreachable,
          min_score: prefs.minScore,
        });
        setData(res);
        setItems(res.items);
        const keep = keepId ? res.items.findIndex((i) => i.id === keepId) : -1;
        setIndex(keep >= 0 ? keep : 0);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : L("Gagal memuat antrean", "Could not load the queue"));
      } finally {
        setLoading(false);
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [prefs.hideBlocked, prefs.showUnreachable, prefs.minScore],
  );

  useEffect(() => {
    if (prefsReady) load();
  }, [load, prefsReady]);

  // Default category and reason follow the current candidate's signals.
  useEffect(() => {
    if (!current) return;
    setCategory(current.signal_category && current.signal_category !== "BENIGN" ? current.signal_category : "ONLINE_GAMBLING");
    setReason("");
  }, [current?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  // Inspect the current and next two candidates in the background, one at a time,
  // so evidence (title, text, redirects) is ready by the time the analyst gets there.
  const runInspection = useCallback(async (item: VerifyItem) => {
    if (item.observation || inspectQueue.current.has(item.id)) return;
    inspectQueue.current.add(item.id);
    setInspecting((s) => ({ ...s, [item.id]: true }));
    try {
      await api.inspect(item.id);
    } catch {
      // The proxy may give up (~30 s) while the server keeps inspecting; give it a
      // moment, then read whatever was recorded.
      await new Promise((resolve) => setTimeout(resolve, 15000));
    }
    try {
      const updated = await api.verifyItem(item.id);
      setItems((list) => list.map((i) => (i.id === item.id ? updated : i)));
    } catch {
      /* keep the current card */
    } finally {
      setInspecting((s) => ({ ...s, [item.id]: false }));
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      for (const item of items.slice(index, index + 3)) {
        if (cancelled) return;
        await runInspection(item);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [index, items, runInspection]);

  const openPreview = useCallback((url: string) => {
    let win = previewRef.current;
    if (!win || win.closed) {
      win = window.open("about:blank", PREVIEW_WINDOW, "popup=yes,width=1280,height=900,left=60,top=40");
      if (!win) {
        setPopupBlocked(true);
        return;
      }
      // Cut the link back to this tab before the suspicious site loads.
      try {
        win.opener = null;
      } catch {
        /* ignore */
      }
      previewRef.current = win;
    }
    setPopupBlocked(false);
    try {
      win.location.href = url;
    } catch {
      const fallback = window.open(url, PREVIEW_WINDOW, "noopener");
      if (!fallback) setPopupBlocked(true);
    }
  }, []);

  const probeIndonesia = useCallback(async (item: VerifyItem) => {
    setProbing(item.id);
    setError(null);
    try {
      const updated = await api.probeFromIndonesia(item.id);
      setItems((list) => list.map((i) => (i.id === item.id ? updated : i)));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : L("Cek dari Indonesia gagal", "Indonesia check failed"));
    } finally {
      setProbing(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // When our (foreign) server could not load a site, ask the Jakarta probes once:
  // some sites refuse non-Indonesian visitors.
  const autoProbed = useRef<Set<string>>(new Set());
  useEffect(() => {
    if (!current || !current.observation || current.observation.inspection_status === "OK") return;
    if (current.id_probe || autoProbed.current.has(current.id)) return;
    autoProbed.current.add(current.id);
    probeIndonesia(current);
  }, [current, probeIndonesia]);

  const goTo = useCallback(
    (next: number) => {
      if (items.length === 0) return;
      const clamped = Math.max(0, Math.min(items.length - 1, next));
      setIndex(clamped);
      if (prefs.autoOpen && previewRef.current && !previewRef.current.closed) {
        openPreview(items[clamped].original_url);
      }
    },
    [items, prefs.autoOpen, openPreview],
  );

  const defaultReason = useCallback(
    (verdict: Verdict, item: VerifyItem) => {
      const cat = CATEGORIES.find((c) => c.value === category);
      const label = cat ? (lang === "id" ? cat.id : cat.en) : category;
      const hits = item.signal_hits.slice(0, 4).join(", ");
      if (verdict === "illegal") {
        return L(
          `Diperiksa manual: situs ${label.toLowerCase()} aktif.${hits ? ` Indikator: ${hits}.` : ""}`,
          `Checked manually: active ${label.toLowerCase()} site.${hits ? ` Indicators: ${hits}.` : ""}`,
        );
      }
      if (verdict === "not_illegal") return L("Diperiksa manual: bukan situs ilegal.", "Checked manually: not an illegal site.");
      return L("Ragu: perlu bukti tambahan.", "Unsure: needs more evidence.");
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [category, lang],
  );

  const decide = useCallback(
    async (verdict: Verdict) => {
      if (!current || busy) return;
      setBusy(true);
      setError(null);
      setNotice(null);
      const text = reason.trim().length >= 3 ? reason.trim() : defaultReason(verdict, current);
      try {
        const res = await api.verifyDecision(current.id, {
          verdict,
          reason: text,
          category: verdict === "illegal" ? category : undefined,
          prepare: verdict === "illegal" && prefs.autoQueue,
        });
        const sub = res.submission;
        if (verdict === "illegal") {
          setNotice(
            sub?.status === "ready"
              ? L(`Ilegal. Masuk antrean submit: ${sub.normalized_key}`, `Illegal. Queued for submission: ${sub.normalized_key}`)
              : sub?.status === "internal_duplicate" || sub?.status === "error"
                ? L(`Ilegal, tapi tidak masuk antrean: ${sub.message}`, `Illegal, but not queued: ${sub.message}`)
                : L("Ditandai ilegal.", "Marked illegal."),
          );
        } else {
          setNotice(verdict === "not_illegal" ? L("Ditandai bukan ilegal.", "Marked not illegal.") : L("Ditandai ragu.", "Marked unsure."));
        }
        setDecidedCount((n) => n + 1);
        setData((d) =>
          d ? { ...d, counts: { ...d.counts, pending: Math.max(0, d.counts.pending - 1), reviewed: d.counts.reviewed + 1 } } : d,
        );
        const remaining = items.filter((i) => i.id !== current.id);
        const nextIndex = Math.min(index, remaining.length - 1);
        setItems(remaining);
        setIndex(Math.max(0, nextIndex));
        if (prefs.autoOpen && remaining[nextIndex] && previewRef.current && !previewRef.current.closed) {
          openPreview(remaining[nextIndex].original_url);
        }
      } catch (err) {
        setError(err instanceof ApiError ? err.message : L("Gagal menyimpan keputusan", "Could not save the decision"));
      } finally {
        setBusy(false);
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [current, busy, reason, category, prefs.autoQueue, prefs.autoOpen, items, index, openPreview, defaultReason],
  );

  // Keyboard: V illegal, B not illegal, R unsure, S/→ skip, ← back, O open.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const target = e.target as HTMLElement | null;
      if (target && (target.tagName === "TEXTAREA" || target.tagName === "INPUT" || target.tagName === "SELECT")) return;
      if (e.metaKey || e.ctrlKey || e.altKey || !current) return;
      const key = e.key.toLowerCase();
      if (key === "v") decide("illegal");
      else if (key === "b") decide("not_illegal");
      else if (key === "r") decide("unsure");
      else if (key === "s" || key === "arrowright") goTo(index + 1);
      else if (key === "arrowleft") goTo(index - 1);
      else if (key === "o") openPreview(current.original_url);
      else return;
      e.preventDefault();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [current, decide, goTo, index, openPreview]);

  const tp = data?.trustpositif;
  const upcoming = useMemo(() => items.slice(index + 1, index + 31), [items, index]);

  const optionsPanel = (
    <div className="absolute right-0 top-full z-30 mt-2 w-[340px] space-y-3 border border-border bg-background p-4 text-xs text-muted-foreground shadow-xl">
      <p className="font-mono text-[10px] uppercase tracking-wider">{L("Yang ditampilkan", "What to show")}</p>
      <label className="flex items-center gap-2" title={L("Situs yang sudah ada di daftar blokir Komdigi (TrustPositif). Peluang dapat poinnya kecil.", "Sites already on Komdigi's blocklist (TrustPositif). Unlikely to earn points.")}>
        <input type="checkbox" checked={prefs.hideBlocked} onChange={(e) => setPrefs({ ...prefs, hideBlocked: e.target.checked })} />
        {L("Sembunyikan situs yang sudah diblokir pemerintah", "Hide sites the government already blocked")}
      </label>
      <label className="flex items-center gap-2" title={L("Situs yang gagal dibuka saat dicek (mati, error, atau tidak ada).", "Sites that failed to load when checked (down, error or gone).")}>
        <input type="checkbox" checked={prefs.showUnreachable} onChange={(e) => setPrefs({ ...prefs, showUnreachable: e.target.checked })} />
        {L("Tampilkan juga situs yang mati", "Also show dead sites")}
      </label>
      <label className="flex items-center justify-between gap-2" title={L("Skor dari kata kunci di halaman (0-100). Makin tinggi, makin jelas ilegalnya.", "Score from keywords on the page (0-100). Higher means more clearly illegal.")}>
        {L("Tingkat kecurigaan", "Suspicion level")}
        <Select className="h-7 w-36 py-0 text-xs" value={String(prefs.minScore)} onChange={(e) => setPrefs({ ...prefs, minScore: Number(e.target.value) })}>
          {[
            [0, L("Semua", "All")],
            [10, L("Rendah ke atas", "Low and up")],
            [30, L("Sedang ke atas", "Medium and up")],
            [50, L("Tinggi saja", "High only")],
          ].map(([n, label]) => (
            <option key={n} value={n}>{label}</option>
          ))}
        </Select>
      </label>
      <p className="border-t border-border pt-3 font-mono text-[10px] uppercase tracking-wider">{L("Setelah menilai", "After you decide")}</p>
      <label className="flex items-center gap-2" title={L("Jendela situs langsung pindah ke link berikutnya, jadi tidak perlu klik Buka situs lagi.", "The site window jumps to the next link, so no need to press Open site again.")}>
        <input type="checkbox" checked={prefs.autoOpen} onChange={(e) => setPrefs({ ...prefs, autoOpen: e.target.checked })} />
        {L("Langsung buka situs berikutnya", "Open the next site right away")}
      </label>
      <label className="flex items-center gap-2" title={L("Link yang kamu tandai Ilegal langsung masuk batch di halaman Siap Submit. Kirim ke panitia tetap manual.", "Links you mark Illegal go straight into a batch on Ready to Submit. Sending to the organizer stays manual.")}>
        <input type="checkbox" checked={prefs.autoQueue} onChange={(e) => setPrefs({ ...prefs, autoQueue: e.target.checked })} />
        {L("Yang Ilegal langsung masuk Siap Submit", "Illegal links go straight to Ready to Submit")}
      </label>
    </div>
  );

  return (
    // On laptops the whole page fits one screen (viewport minus top bar and page padding);
    // only the evidence text and the up-next list scroll inside their boxes.
    <div className="flex flex-col gap-3 lg:h-[calc(100dvh-7.5rem)]">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h1
          className="font-display text-2xl font-semibold tracking-tight"
          title={L("Satu per satu: buka situsnya, lihat buktinya, lalu putuskan. Sinyal terkuat muncul duluan.", "One at a time: open the site, read the evidence, decide. Strongest signals come first.")}
        >
          {L("Verifikasi", "Verify")}
        </h1>
        <Link
          href="/verify"
          className="border border-accent/40 px-2 py-1 font-mono text-[10px] uppercase tracking-wider text-accent hover:bg-accent/10"
        >
          {L("Validasi temuan", "Findings review")}
        </Link>
        <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
          <span className="border border-border px-2 py-1">{data?.counts.pending ?? 0} {L("menunggu", "pending")}</span>
          <span className="border border-border px-2 py-1">{data?.counts.reviewed ?? 0} {L("sudah diputuskan", "decided")}</span>
          {decidedCount > 0 && <span className="border border-success/40 px-2 py-1 text-success">+{decidedCount} {L("sesi ini", "this session")}</span>}
          {(data?.counts.blocked_hidden ?? 0) > 0 && (
            <span className="border border-border px-2 py-1">{data?.counts.blocked_hidden} {L("disembunyikan (sudah diblokir)", "hidden (already blocked)")}</span>
          )}
        </div>
        <div ref={optsRef} className="relative ml-auto flex items-center gap-1">
          <Button size="sm" variant={showOpts ? "primary" : "default"} onClick={() => setShowOpts((v) => !v)} aria-expanded={showOpts}>
            <SlidersHorizontal className="h-3.5 w-3.5" /> {L("Opsi", "Options")}
          </Button>
          <Button size="sm" variant="ghost" onClick={() => load(current?.id)} disabled={loading}>
            <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} /> {L("Muat ulang", "Reload")}
          </Button>
          {showOpts && optionsPanel}
        </div>
      </div>

      {tp && !tp.ready && (
        <div className="flex flex-wrap items-center gap-3 border border-warning/40 bg-warning/5 px-3 py-1.5 text-xs text-warning">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span className="flex-1">
            {tp.building
              ? L("Server sedang mengunduh daftar situs yang diblokir Komdigi (±10 juta domain, beberapa menit). Setelah selesai, situs yang sudah diblokir otomatis ditandai.", "The server is downloading Komdigi's list of blocked sites (about 10M domains, a few minutes). Once done, already-blocked sites are flagged automatically.")
              : L("Server belum punya daftar situs yang diblokir Komdigi, jadi belum bisa memberi tahu mana yang sudah diblokir. Verify tetap bisa dipakai. Server mencoba mengunduh sendiri tiap 15 menit.", "The server doesn't have Komdigi's list of blocked sites yet, so it can't tell which sites are already blocked. Verify still works. The server retries the download every 15 minutes.")}
            {!tp.building && tp.last_error && (
              <span className="mt-0.5 block font-mono text-[10px] opacity-70">{L("Gagal terakhir", "Last failure")}: {tp.last_error}</span>
            )}
          </span>
          {!tp.building && (
            <Button size="sm" variant="warning" onClick={() => api.trustpositifRefresh().then(() => load(current?.id)).catch(() => undefined)}>
              {L("Unduh sekarang", "Download now")}
            </Button>
          )}
        </div>
      )}
      {popupBlocked && (
        <div className="border border-warning/40 bg-warning/5 px-3 py-1.5 text-xs text-warning">
          {L(
            "Browser memblokir jendela pop-up. Izinkan pop-up untuk situs ini, lalu tekan \"Buka situs\" lagi.",
            "Your browser blocked the pop-up window. Allow pop-ups for this site, then press \"Open site\" again.",
          )}
        </div>
      )}
      {notice && <div className="border border-success/40 bg-success/5 px-3 py-1.5 text-xs text-success">{notice}</div>}
      {error && <div className="border border-danger/40 bg-danger/5 px-3 py-1.5 text-xs text-danger">{error}</div>}

      {loading && !current ? (
        <p className="text-sm text-muted-foreground">{L("Memuat antrean...", "Loading queue...")}</p>
      ) : !current ? (
        <Card>
          <CardContent className="space-y-2 py-10 text-center text-sm text-muted-foreground">
            <p className="font-display text-xl text-foreground">{L("Antrean kosong.", "Queue is empty.")}</p>
            <p>
              {L("Jalankan pencarian di ", "Run a hunt in ")}
              <Link className="text-accent hover:underline" href="/discovery">Discovery</Link>
              {L(" untuk mencari kandidat baru, atau longgarkan filter di Opsi.", " to find new candidates, or loosen the filters under Options.")}
            </p>
          </CardContent>
        </Card>
      ) : (
        <div className="grid min-h-0 flex-1 grid-cols-1 gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_220px]">
          {/* 1. The site: where it is, what state it is in, and how it looks. */}
          <Card className="flex min-h-0 min-w-0 flex-col">
            <CardContent className="flex min-h-0 flex-1 flex-col gap-2.5 p-4">
              <div className="flex items-center justify-between gap-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                <span>{index + 1} / {items.length}</span>
                <div className="flex gap-1">
                  <Button size="sm" variant="ghost" className="h-7 px-2" onClick={() => goTo(index - 1)} disabled={index === 0} aria-label={L("Sebelumnya", "Previous")}>
                    <ChevronLeft className="h-4 w-4" />
                  </Button>
                  <Button size="sm" variant="ghost" className="h-7 px-2" onClick={() => goTo(index + 1)} disabled={index >= items.length - 1} aria-label={L("Berikutnya", "Next")}>
                    <ChevronRight className="h-4 w-4" />
                  </Button>
                </div>
              </div>
              <div className="flex flex-wrap gap-1.5">
                <Badge variant={scoreVariant(current.signal_score)}>{L("skor", "score")} {current.signal_score}</Badge>
                {current.signal_category && <Badge variant="info">{current.signal_category}</Badge>}
                {current.trustpositif_status === "blocked" && <Badge variant="red">{L("sudah diblokir Komdigi", "already blocked")}</Badge>}
                {current.trustpositif_status === "not_listed" && <Badge variant="green">{L("belum diblokir", "not blocked yet")}</Badge>}
                {current.trustpositif_status == null && <Badge>{L("blokir: belum dicek", "block: unchecked")}</Badge>}
                {current.institution_compromise && (
                  <Badge variant="amber"><ShieldAlert className="h-3 w-3" /> {L("situs institusi disusupi?", "compromised institution?")}</Badge>
                )}
                {current.ai?.triage_label && (
                  <Badge variant={current.ai.triage_label === "SUSPECTED" ? "red" : current.ai.triage_label === "LIKELY_BENIGN" ? "green" : "amber"}>
                    AI: {current.ai.triage_label}
                    {current.ai.confidence != null ? ` ${Math.round(current.ai.confidence * 100)}%` : ""}
                  </Badge>
                )}
                {current.id_probe && (
                  <Badge variant={current.id_probe.status === "reachable" ? "green" : current.id_probe.status === "unreachable" ? "red" : "amber"}>
                    <Globe2 className="h-3 w-3" />
                    {current.id_probe.status === "reachable"
                      ? L("online dari Indonesia", "online from Indonesia")
                      : current.id_probe.status === "unreachable"
                        ? L("mati dari Indonesia", "down from Indonesia")
                        : L("halaman error dari Indonesia", "error page from Indonesia")}
                  </Badge>
                )}
                <StatusBadge status={current.lifecycle_status} />
                {current.observation?.http_status != null && <Badge>HTTP {current.observation.http_status}</Badge>}
              </div>
              <div>
                <h2 className="line-clamp-2 break-all font-display text-xl font-semibold leading-tight" title={current.original_url}>{current.original_url}</h2>
                {current.observation?.final_url && current.observation.final_url !== current.original_url && (
                  <p className="mt-0.5 truncate font-mono text-[11px] text-muted-foreground" title={current.observation.final_url}>
                    → {current.observation.final_url} ({current.observation.redirects} redirect)
                  </p>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                <Button size="sm" variant="primary" onClick={() => openPreview(current.original_url)}>
                  <ExternalLink className="h-3.5 w-3.5" /> {L("Buka situs", "Open site")} <kbd className="font-mono text-[11px] opacity-80">(O)</kbd>
                </Button>
                <Button
                  size="sm"
                  variant="default"
                  disabled={probing === current.id}
                  onClick={() => probeIndonesia(current)}
                  title={L("Cek apakah situs bisa dibuka dari jaringan Indonesia", "Check whether the site opens from Indonesian networks")}
                >
                  {probing === current.id ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Globe2 className="h-3.5 w-3.5" />}
                  {L("Cek Indonesia", "Indonesia check")}
                </Button>
                <Link href={`/candidates/${current.id}`} target="_blank" title={L("Detail & semua bukti (tab baru)", "Details & all evidence (new tab)")}>
                  <Button size="sm" variant="default" className="px-2.5" aria-label={L("Detail", "Details")}>
                    <FileText className="h-3.5 w-3.5" />
                  </Button>
                </Link>
              </div>
              <div className="relative min-h-[180px] flex-1 overflow-hidden border border-border bg-foreground/[0.03]">
                {current.screenshot_evidence_id ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    className="absolute inset-0 h-full w-full object-cover object-top"
                    src={`${API_URL}/evidence/${current.screenshot_evidence_id}`}
                    alt={L("tangkapan layar", "screenshot")}
                  />
                ) : (
                  <p className="absolute inset-0 flex items-center justify-center p-4 text-center text-xs text-muted-foreground">
                    {L("Belum ada tangkapan layar. Tekan Buka situs (O) untuk melihatnya langsung.", "No screenshot yet. Press Open site (O) to see it live.")}
                  </p>
                )}
              </div>
              <p className="text-[10px] text-muted-foreground">
                {L("Situs dibuka di jendela terpisah. Jangan isi data apa pun di situs tersebut.", "Sites open in a separate window. Never enter any data on them.")}
              </p>
            </CardContent>
          </Card>

          {/* 2. The evidence and the decision. */}
          <Card className="flex min-h-0 min-w-0 flex-col">
            <CardContent className="flex min-h-0 flex-1 flex-col gap-2.5 p-4">
              <div className="flex min-h-0 flex-1 flex-col gap-2">
                {inspecting[current.id] && !current.observation ? (
                  <p className="flex items-center gap-2 text-xs text-muted-foreground">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" /> {L("Mengambil bukti halaman...", "Collecting page evidence...")}
                  </p>
                ) : !current.observation ? (
                  <p className="text-xs text-muted-foreground">{L("Belum diinspeksi.", "Not inspected yet.")}</p>
                ) : current.observation.inspection_status !== "OK" ? (
                  <p className="text-xs text-danger">
                    {L("Inspeksi otomatis gagal", "Automated inspection failed")} ({current.observation.inspection_status}).{" "}
                    {L("Situs mungkin mati, memblokir server kami, atau hanya bisa dibuka dari Indonesia. Cek manual lewat tombol Buka situs.", "The site may be down, block our server, or only open from Indonesia. Check it manually with Open site.")}
                  </p>
                ) : (
                  <>
                    {current.observation.page_title && (
                      <p className="line-clamp-2 font-display text-base leading-snug">
                        <Highlighted text={current.observation.page_title} terms={current.signal_hits} />
                      </p>
                    )}
                    {current.observation.meta_description && (
                      <p className="line-clamp-2 text-xs text-muted-foreground">
                        <Highlighted text={current.observation.meta_description} terms={current.signal_hits} />
                      </p>
                    )}
                    {current.observation.snippet && (
                      <p className="min-h-[60px] flex-1 overflow-auto border border-border bg-foreground/[0.03] p-2.5 text-xs leading-relaxed text-muted-foreground">
                        <Highlighted text={current.observation.snippet} terms={current.signal_hits} />
                      </p>
                    )}
                  </>
                )}
                <div className="space-y-0.5 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                  {current.signal_hits.length > 0 && (
                    <p className="line-clamp-2">{L("indikator", "indicators")}: {current.signal_hits.join(" · ")}</p>
                  )}
                  {(current.source_name || current.source_note) && (
                    <p className="truncate" title={[current.source_name, current.source_note].filter(Boolean).join(" · ")}>
                      {L("sumber", "source")}: {current.source_name}
                      {current.source_note && <span className="normal-case"> · {current.source_note}</span>}
                    </p>
                  )}
                </div>
              </div>

              <div className="space-y-2 border-t border-border pt-2.5">
                <div className="grid gap-2 sm:grid-cols-[150px_minmax(0,1fr)]">
                  <label className="space-y-1 text-[11px] text-muted-foreground">
                    {L("Kategori", "Category")}
                    <Select className="h-8 text-xs" value={category} onChange={(e) => setCategory(e.target.value)}>
                      {CATEGORIES.map((c) => (
                        <option key={c.value} value={c.value}>{lang === "id" ? c.id : c.en}</option>
                      ))}
                    </Select>
                  </label>
                  <label className="space-y-1 text-[11px] text-muted-foreground">
                    {L("Alasan (opsional, terisi otomatis)", "Reason (optional, auto-filled)")}
                    <Textarea
                      rows={1}
                      className="min-h-8 resize-none py-1.5 text-xs"
                      value={reason}
                      onChange={(e) => setReason(e.target.value)}
                      placeholder={defaultReason("illegal", current)}
                    />
                  </label>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <Button variant="danger" className="whitespace-nowrap px-3" disabled={busy} onClick={() => decide("illegal")}>
                    <Check className="h-4 w-4" /> {L("Ilegal", "Illegal")} <kbd className="font-mono text-xs opacity-80">(V)</kbd>
                  </Button>
                  <Button variant="success" className="whitespace-nowrap px-3" disabled={busy} onClick={() => decide("not_illegal")}>
                    <X className="h-4 w-4" /> {L("Bukan", "Not illegal")} <kbd className="font-mono text-xs opacity-80">(B)</kbd>
                  </Button>
                  <Button variant="warning" className="whitespace-nowrap px-3" disabled={busy} onClick={() => decide("unsure")}>
                    <HelpCircle className="h-4 w-4" /> {L("Ragu", "Unsure")} <kbd className="font-mono text-xs opacity-80">(R)</kbd>
                  </Button>
                  <Button variant="default" className="whitespace-nowrap px-3" disabled={busy || index >= items.length - 1} onClick={() => goTo(index + 1)}>
                    <SkipForward className="h-4 w-4" /> {L("Lewati", "Skip")} <kbd className="font-mono text-xs opacity-80">(S)</kbd>
                  </Button>
                </div>
                <p className="text-[10px] text-muted-foreground">
                  {L("← kembali · → lewati. Kirim ke panitia tetap manual dari Siap Submit.", "← back · → skip. Sending to the organizer stays manual, from Ready to Submit.")}
                </p>
              </div>
            </CardContent>
          </Card>

          {/* 3. What comes next. */}
          <Card className="flex min-h-0 min-w-0 flex-col">
            <CardContent className="flex min-h-0 flex-1 flex-col p-0">
              <div className="border-b border-border px-3 py-2.5 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                {L("Berikutnya", "Up next")}
              </div>
              {upcoming.length === 0 ? (
                <p className="px-3 py-3 text-xs text-muted-foreground">{L("Tidak ada lagi.", "Nothing else.")}</p>
              ) : (
                <ul className="min-h-0 flex-1 overflow-auto">
                  {upcoming.map((item, i) => (
                    <li key={item.id}>
                      <button
                        className="flex w-full items-center gap-2 border-b border-border px-3 py-2 text-left text-xs hover:bg-foreground/5"
                        onClick={() => goTo(index + 1 + i)}
                      >
                        <Badge variant={scoreVariant(item.signal_score)} className="w-9 justify-center">{item.signal_score}</Badge>
                        <span className="truncate-1 flex-1">{item.hostname}</span>
                        {item.trustpositif_status === "blocked" && <span className="h-1.5 w-1.5 bg-danger" title="blocked" />}
                        {inspecting[item.id] && <Loader2 className="h-3 w-3 animate-spin text-muted-foreground" />}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              {tp?.ready && (
                <p className="mt-auto border-t border-border px-3 py-2 font-mono text-[9px] uppercase tracking-wider text-muted-foreground">
                  TrustPositif: {tp.domains?.toLocaleString("id-ID")} {L("domain", "domains")} · {tp.updated_at?.slice(0, 10)}
                </p>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
