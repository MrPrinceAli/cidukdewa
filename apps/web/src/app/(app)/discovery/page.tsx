"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, Check, Play, RefreshCw, Save, ShieldCheck } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { DiscoveryScanResult, DiscoveryStatus, Source } from "@/lib/types";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Select } from "@/components/ui/select";
import { Field } from "@/components/ui/label";
import { Table, THead, TBody, TR, TH, TD } from "@/components/ui/table";

const ADAPTERS = [
  { key: "urlhaus", name: "URLhaus", note: "Feed malware publik" },
  { key: "openphish", name: "OpenPhish", note: "Feed phishing publik" },
  { key: "search", name: "Pencarian terarah", note: "Butuh API key" },
  { key: "seed", name: "Seed crawler", note: "Ikuti tautan publik" },
];

export default function DiscoveryPage() {
  const [status, setStatus] = useState<DiscoveryStatus | null>(null);
  const [sources, setSources] = useState<Source[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<DiscoveryScanResult | null>(null);

  const [adapters, setAdapters] = useState<string[]>(["urlhaus", "openphish", "search", "seed"]);
  const [keywords, setKeywords] = useState("");
  const [queries, setQueries] = useState("");
  const [tlds, setTlds] = useState("");
  const [seeds, setSeeds] = useState("");
  const [autoInspect, setAutoInspect] = useState(true);
  const [maxItems, setMaxItems] = useState(60);

  const [provider, setProvider] = useState("serpapi");
  const [engineId, setEngineId] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [interval, setIntervalMin] = useState(0);
  const [enabled, setEnabled] = useState(true);

  const [manualUrl, setManualUrl] = useState("");
  const [manualSource, setManualSource] = useState("");
  const [csv, setCsv] = useState("");
  const [csvSource, setCsvSource] = useState("");

  function load() {
    api
      .discoveryStatus()
      .then((s) => {
        setStatus(s);
        const st = s.settings;
        setAdapters(st.adapters?.length ? st.adapters : ["urlhaus", "openphish", "search", "seed"]);
        setQueries(st.queries.join(", "));
        setTlds(st.tlds.join(", "));
        setSeeds(st.seed_urls.join("\n"));
        setAutoInspect(st.auto_inspect);
        setProvider(st.search_provider || "serpapi");
        setEngineId(st.search_engine_id || "");
        setIntervalMin(st.interval_minutes || 0);
        setEnabled(st.enabled);
      })
      .catch((e) => setError(e.message));
    api.sources().then((r) => setSources(r.sources)).catch(() => undefined);
  }

  useEffect(() => {
    load();
  }, []);

  function toggleAdapter(key: string) {
    setAdapters((prev) => (prev.includes(key) ? prev.filter((a) => a !== key) : [...prev, key]));
  }

  async function runScan() {
    setBusy(true);
    setMsg(null);
    setError(null);
    try {
      const payload: Record<string, unknown> = {
        adapters,
        queries,
        tlds,
        seed_urls: seeds,
        auto_inspect: autoInspect,
        max_items: maxItems,
        search_provider: provider,
        search_engine_id: engineId,
      };
      if (keywords.trim()) payload.keywords = keywords;
      if (apiKey.trim()) payload.api_key = apiKey;
      const res = await api.scanDiscovery(payload);
      setResult(res);
      setMsg(`Scan selesai. ${res.found} sinyal, ${res.created} kandidat baru, ${res.duplicates} duplikat.`);
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Scan gagal");
    } finally {
      setBusy(false);
    }
  }

  async function saveConfig() {
    setBusy(true);
    setMsg(null);
    setError(null);
    try {
      const payload: Record<string, unknown> = {
        enabled,
        adapters,
        queries,
        tlds,
        seed_urls: seeds,
        auto_inspect: autoInspect,
        interval_minutes: interval,
        search_provider: provider,
        search_engine_id: engineId,
      };
      if (apiKey.trim()) payload.api_key = apiKey;
      await api.saveDiscovery(payload);
      setApiKey("");
      setMsg("Konfigurasi discovery tersimpan.");
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Gagal menyimpan konfigurasi");
    } finally {
      setBusy(false);
    }
  }

  async function addManual(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    setError(null);
    try {
      await api.addCandidate(manualUrl, manualSource || undefined);
      setManualUrl("");
      setMsg("Kandidat manual ditambahkan.");
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Gagal menambah kandidat");
    } finally {
      setBusy(false);
    }
  }

  async function importCsv(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    setError(null);
    try {
      const res = await api.importUrls({ csv_text: csv, source_id: csvSource || undefined });
      setMsg(`Import selesai. ${res.accepted} diterima, ${res.rejected.length} ditolak, ${res.duplicates} duplikat.`);
      setCsv("");
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Gagal import CSV");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="font-mono text-[10px] uppercase tracking-[0.24em] text-accent">Discovery engine</div>
          <h1 className="mt-2 font-display text-3xl font-semibold tracking-tight sm:text-4xl">Mesin yang mencari</h1>
          <p className="mt-2 max-w-2xl text-sm text-muted-foreground">
            Nyalakan adapter, tentukan kata kunci dan TLD, lalu jalankan scan. Kandidat masuk dengan
            asal-usulnya, inspeksi berjalan sendiri, dan Anda hanya membaca bukti.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="default" onClick={load} disabled={busy}>
            <RefreshCw className="mr-1.5 h-4 w-4" /> Muat ulang
          </Button>
          <Button variant="primary" onClick={runScan} disabled={busy}>
            <Play className="mr-1.5 h-4 w-4" /> Jalankan Sekarang
          </Button>
        </div>
      </div>

      {msg && <div className="border border-success/40 bg-success/5 px-3 py-2 text-xs text-success">{msg}</div>}
      {error && <div className="border border-danger/40 bg-danger/5 px-3 py-2 text-xs text-danger">{error}</div>}

      <div className="grid gap-4 lg:grid-cols-12">
        {/* run panel */}
        <div className="space-y-4 lg:col-span-7">
          <Card>
            <CardContent className="pt-4">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="font-display text-lg font-semibold">Jalankan scan</h2>
                <span className="font-mono text-[9px] uppercase tracking-wider text-muted-foreground">
                  {adapters.length} adapter aktif
                </span>
              </div>

              <div className="grid gap-2 sm:grid-cols-2">
                {ADAPTERS.map((a) => {
                  const checked = adapters.includes(a.key);
                  return (
                    <button
                      key={a.key}
                      type="button"
                      onClick={() => toggleAdapter(a.key)}
                      className={`flex items-center justify-between border px-3 py-2 text-left text-sm transition-colors ${
                        checked ? "border-foreground bg-foreground text-background" : "border-border bg-card text-muted-foreground hover:border-foreground/40"
                      }`}
                    >
                      <span>
                        <span className="block font-medium">{a.name}</span>
                        <span className={`font-mono text-[9px] uppercase tracking-wider ${checked ? "text-background/60" : "text-muted-foreground"}`}>
                          {a.note}
                        </span>
                      </span>
                      {checked && <Check className="h-4 w-4" />}
                    </button>
                  );
                })}
              </div>

              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <Field label="Kata kunci (pisah koma)" htmlFor="kw">
                  <Input id="kw" value={keywords} onChange={(e) => setKeywords(e.target.value)} placeholder="slot, togel, judi, gacor" />
                </Field>
                <Field label="TLD (pisah koma)" htmlFor="tld">
                  <Input id="tld" value={tlds} onChange={(e) => setTlds(e.target.value)} placeholder=".id, .co.id, .xyz" />
                </Field>
              </div>

              <Field label="Query pencarian (pisah koma)" htmlFor="queries">
                <Textarea id="queries" value={queries} onChange={(e) => setQueries(e.target.value)} placeholder="situs slot gacor, link alternatif togel" />
              </Field>

              <Field label="Seed URL (satu per baris)" htmlFor="seeds">
                <Textarea id="seeds" value={seeds} onChange={(e) => setSeeds(e.target.value)} placeholder="https://contoh.id/daftar-tautan" />
              </Field>

              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Maksimum kandidat" htmlFor="max">
                  <Input id="max" type="number" min={1} max={200} value={maxItems} onChange={(e) => setMaxItems(Number(e.target.value))} />
                </Field>
                <label className="flex items-end gap-2 pb-2 text-xs text-muted-foreground">
                  <input type="checkbox" checked={autoInspect} onChange={(e) => setAutoInspect(e.target.checked)} />
                  Inspeksi otomatis kandidat baru
                </label>
              </div>

              <div className="mt-3 flex flex-wrap gap-2">
                <Button variant="primary" onClick={runScan} disabled={busy}>
                  <Play className="mr-1.5 h-4 w-4" /> {busy ? "Menjalankan..." : "Jalankan Discovery"}
                </Button>
                <Button variant="default" onClick={saveConfig} disabled={busy}>
                  <Save className="mr-1.5 h-4 w-4" /> Simpan konfigurasi
                </Button>
              </div>
            </CardContent>
          </Card>

          {result && (
            <div className="border border-foreground bg-[#0d0d0d] p-5 text-background">
              <div className="flex items-center justify-between border-b border-background/15 pb-3 font-mono text-[9px] uppercase tracking-[0.2em] text-background/50">
                <span>hasil scan / {result.run_id.slice(0, 8)}</span>
                <span className="text-accent">selesai</span>
              </div>
              <div className="mt-4 grid grid-cols-3 gap-3">
                {[
                  { k: "Sinyal", v: result.found },
                  { k: "Kandidat baru", v: result.created },
                  { k: "Duplikat", v: result.duplicates },
                ].map((m) => (
                  <div key={m.k} className="border border-background/15 px-3 py-2">
                    <div className="font-display text-2xl font-semibold">{m.v}</div>
                    <div className="font-mono text-[9px] uppercase tracking-wider text-background/50">{m.k}</div>
                  </div>
                ))}
              </div>
              <div className="mt-4 space-y-1 font-mono text-[11px] text-background/70">
                {Object.entries(result.stats)
                  .filter(([k]) => k !== "_summary")
                  .map(([k, v]) => {
                    const s = v as { found?: number; error?: string };
                    return (
                      <p key={k}>
                        <span className="text-accent">$</span> {k}{" "}
                        {s.error ? <span className="text-red-400">error: {s.error}</span> : <span className="text-background/50">found {s.found ?? 0}</span>}
                      </p>
                    );
                  })}
              </div>
            </div>
          )}
        </div>

        {/* right column */}
        <div className="space-y-4 lg:col-span-5">
          <Card>
            <CardContent className="pt-4">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="font-display text-lg font-semibold">Adapter</h2>
                <ShieldCheck className="h-4 w-4 text-muted-foreground" />
              </div>
              <div className="space-y-2">
                {(status?.adapters ?? []).map((a) => (
                  <div key={a.key} className="border-b border-border pb-2 last:border-0">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-medium">{a.name}</span>
                      <span className={`font-mono text-[9px] uppercase tracking-wider ${a.enabled ? "text-success" : "text-muted-foreground"}`}>
                        {a.enabled ? "aktif" : "nonaktif"}
                      </span>
                    </div>
                    <p className="text-[11px] text-muted-foreground">{a.note}</p>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="pt-4">
              <h2 className="mb-3 font-display text-lg font-semibold">Konfigurasi pencarian</h2>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Provider" htmlFor="provider">
                  <Select id="provider" value={provider} onChange={(e) => setProvider(e.target.value)}>
                    <option value="serpapi">SerpAPI</option>
                    <option value="bing">Bing Web Search</option>
                    <option value="google_cse">Google CSE</option>
                  </Select>
                </Field>
                <Field label="Google CSE ID" htmlFor="engine">
                  <Input id="engine" value={engineId} onChange={(e) => setEngineId(e.target.value)} placeholder="opsional" />
                </Field>
              </div>
              <Field label={status?.settings.has_api_key ? "API key (kosongkan untuk tetap)" : "API key pencarian"} htmlFor="key">
                <Input id="key" type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder={status?.settings.has_api_key ? "••••••••" : "masukkan API key"} />
              </Field>
              <Field label="Interval otomatis (menit, 0 = manual)" htmlFor="interval">
                <Input id="interval" type="number" min={0} value={interval} onChange={(e) => setIntervalMin(Number(e.target.value))} />
              </Field>
              <Button variant="default" onClick={saveConfig} disabled={busy}>
                <Save className="mr-1.5 h-4 w-4" /> Simpan
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="p-0">
              <div className="border-b border-border px-4 py-3">
                <h2 className="font-display text-lg font-semibold">Run terakhir</h2>
              </div>
              {(status?.runs ?? []).length === 0 ? (
                <p className="p-4 text-xs text-muted-foreground">Belum ada scan.</p>
              ) : (
                <Table>
                  <THead>
                    <TR><TH>Waktu</TH><TH>Pemicu</TH><TH>Item</TH><TH>Status</TH></TR>
                  </THead>
                  <TBody>
                    {(status?.runs ?? []).slice(0, 6).map((r) => (
                      <TR key={r.id}>
                        <TD className="text-xs text-muted-foreground">{r.started_at?.slice(0, 16)}</TD>
                        <TD className="font-mono text-[10px] uppercase">{r.trigger}</TD>
                        <TD className="font-mono text-xs">{r.items_found}</TD>
                        <TD className="font-mono text-[10px] uppercase">{r.status}</TD>
                      </TR>
                    ))}
                  </TBody>
                </Table>
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      {/* manual fallback */}
      <Card>
        <CardContent className="pt-4">
          <div className="mb-3 flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-warning" />
            <h2 className="font-display text-lg font-semibold">Cadangan: input manual dan CSV</h2>
          </div>
          <div className="grid gap-6 lg:grid-cols-2">
            <form onSubmit={addManual}>
              <Field label="URL" htmlFor="manual-url">
                <Input id="manual-url" value={manualUrl} onChange={(e) => setManualUrl(e.target.value)} placeholder="https://contoh.id/" required />
              </Field>
              <Field label="Sumber" htmlFor="manual-source">
                <Select id="manual-source" value={manualSource} onChange={(e) => setManualSource(e.target.value)}>
                  <option value="">Manual / tidak ditentukan</option>
                  {sources.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </Select>
              </Field>
              <Button variant="default" disabled={busy}>Tambah Kandidat</Button>
            </form>
            <form onSubmit={importCsv}>
              <Field label="Isi CSV" htmlFor="csv">
                <Textarea id="csv" value={csv} onChange={(e) => setCsv(e.target.value)} placeholder={"url\nhttps://a.id\nhttps://b.id"} />
              </Field>
              <Field label="Sumber" htmlFor="csv-source">
                <Select id="csv-source" value={csvSource} onChange={(e) => setCsvSource(e.target.value)}>
                  <option value="">Manual / tidak ditentukan</option>
                  {sources.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </Select>
              </Field>
              <Button variant="default" disabled={busy || !csv.trim()}>Import CSV</Button>
            </form>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
