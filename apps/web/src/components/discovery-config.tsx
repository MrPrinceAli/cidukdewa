"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, Check, Save, ShieldCheck } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { DiscoveryStatus, Source } from "@/lib/types";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Select } from "@/components/ui/select";
import { Field } from "@/components/ui/label";
import { useLang } from "@/lib/i18n";

const ADAPTERS = [
  { key: "mirrors", id: "Mirror Hunter", en: "Mirror Hunter", idNote: "Domain cadangan situs yang baru diblokir", enNote: "New mirrors of freshly blocked sites" },
  { key: "subdomains", id: "Subdomain Hunter", en: "Subdomain Hunter", idNote: "wl2., m., amp. dari situs VALID (entri terpisah)", enNote: "wl2., m., amp. of VALID sites (separate entries)" },
  { key: "sequence", id: "Tebak nomor seri", en: "Serial guessing", idNote: "toto78042 → toto78043 via DNS", enNote: "toto78042 → toto78043 via DNS" },
  { key: "tldswap", id: "Lompat TLD", en: "TLD hopping", idNote: "brand.com → brand.xyz, .vip, .site", enNote: "brand.com → brand.xyz, .vip, .site" },
  { key: "telegram", id: "Kanal Telegram publik", en: "Public Telegram channels", idNote: "Link alternatif dari t.me/s", enNote: "Mirror links from t.me/s" },
  { key: "crtsh", id: "Sertifikat TLS (crt.sh)", en: "TLS certificates (crt.sh)", idNote: "Domain baru, kata kunci bergilir", enNote: "New domains, rotating keywords" },
  { key: "pinjol", id: "Pemburu pinjol ilegal", en: "Illegal lending hunter", idNote: "Domain pinjol baru, kecuali terdaftar OJK", enNote: "New lending domains, minus OJK-licensed" },
  { key: "phishing", id: "Pemburu phishing", en: "Phishing hunter", idNote: "Domain tiruan bank/e-wallet Indonesia", enNote: "Look-alikes of Indonesian banks/e-wallets" },
  { key: "archive", id: "Arsip situs institusi", en: "Institution archive sweep", idNote: "Wayback .go.id / .ac.id / .sch.id", enNote: "Wayback .go.id / .ac.id / .sch.id" },
  { key: "urlscan", id: "urlscan.io", en: "urlscan.io", idNote: "Butuh URLSCAN_API_KEY", enNote: "Needs URLSCAN_API_KEY" },
  { key: "urlhaus", id: "URLhaus", en: "URLhaus", idNote: "Feed malware publik", enNote: "Public malware feed" },
  { key: "openphish", id: "OpenPhish", en: "OpenPhish", idNote: "Feed phishing publik", enNote: "Public phishing feed" },
  { key: "investasi", id: "Pemburu investasi ilegal", en: "Illegal investment hunter", idNote: "Robot trading / profit harian, kecuali berizin", enNote: "Robot trading / daily profit, minus licensed" },
  { key: "lowongan", id: "Pemburu lowongan palsu", en: "Fake job hunter", idNote: "Kerja online / tugas berbayar", enNote: "Work-from-home / paid-task scams" },
  { key: "obat", id: "Pemburu obat ilegal", en: "Illegal drug hunter", idNote: "Obat aborsi / obat keras tanpa resep", enNote: "Abortion pills / prescription drugs" },
  { key: "phishdb", id: "Phishing.Database", en: "Phishing.Database", idNote: "Feed harian, target Indonesia", enNote: "Daily feed, Indonesian targets" },
  { key: "search", id: "Pencarian terarah", en: "Targeted search", idNote: "Butuh API key", enNote: "API key required" },
  { key: "seed", id: "Seed crawler", en: "Seed crawler", idNote: "Ikuti tautan publik", enNote: "Follow public links" },
];
const DEFAULT_ADAPTERS = ["mirrors", "subdomains", "sequence", "tldswap", "telegram", "crtsh", "pinjol", "phishing", "investasi", "lowongan", "obat", "archive", "urlscan", "openphish", "phishdb", "urlhaus", "search", "seed"];

/** Scan sources ("plugins"), keywords, API keys and the manual/CSV fallback: the
 * Settings side of discovery. The Discovery page itself only starts hunts. */
export function DiscoveryConfig() {
  const { t } = useLang();
  const L = (id: string, en: string) => t(id, en);
  const [status, setStatus] = useState<DiscoveryStatus | null>(null);
  const [sources, setSources] = useState<Source[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [adapters, setAdapters] = useState<string[]>(DEFAULT_ADAPTERS);
  const [keywords, setKeywords] = useState("");
  const [queries, setQueries] = useState("");
  const [tlds, setTlds] = useState("");
  const [seeds, setSeeds] = useState("");
  const [autoInspect, setAutoInspect] = useState(true);

  const [provider, setProvider] = useState("serpapi");
  const [engineId, setEngineId] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [urlhausKey, setUrlhausKey] = useState("");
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
        setAdapters(st.adapters?.length ? st.adapters : DEFAULT_ADAPTERS);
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
      if (urlhausKey.trim()) payload.urlhaus_api_key = urlhausKey;
      await api.saveDiscovery(payload);
      setApiKey("");
      setUrlhausKey("");
      setMsg(L("Konfigurasi discovery tersimpan.", "Discovery settings saved."));
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : L("Gagal menyimpan konfigurasi", "Could not save settings"));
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
      setMsg(L("Kandidat manual ditambahkan.", "Manual candidate added."));
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : L("Gagal menambah kandidat", "Could not add candidate"));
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
      setMsg(L(
        `Import selesai. ${res.accepted} diterima, ${res.rejected.length} ditolak, ${res.duplicates} duplikat.`,
        `Import complete. ${res.accepted} accepted, ${res.rejected.length} rejected, ${res.duplicates} duplicates.`,
      ));
      setCsv("");
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : L("Gagal import CSV", "CSV import failed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5">
      {msg && <div className="border border-success/40 bg-success/5 px-3 py-2 text-xs text-success">{msg}</div>}
      {error && <div className="border border-danger/40 bg-danger/5 px-3 py-2 text-xs text-danger">{error}</div>}

      <div className="grid gap-4 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-7">
          <Card>
            <CardContent className="pt-4">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="font-display text-lg font-semibold">{L("Sumber pencarian (plugin)", "Search sources (plugins)")}</h2>
                <span className="font-mono text-[9px] uppercase tracking-wider text-muted-foreground">
                  {adapters.length} {L("adapter aktif", "active adapters")}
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
                        <span className="block font-medium">{L(a.id, a.en)}</span>
                        <span className={`font-mono text-[9px] uppercase tracking-wider ${checked ? "text-background/60" : "text-muted-foreground"}`}>
                          {L(a.idNote, a.enNote)}
                        </span>
                      </span>
                      {checked && <Check className="h-4 w-4" />}
                    </button>
                  );
                })}
              </div>

              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <Field label={L("Kata kunci (pisah koma)", "Keywords (comma-separated)")} htmlFor="kw">
                  <Input id="kw" value={keywords} onChange={(e) => setKeywords(e.target.value)} placeholder="slot, togel, judi, gacor" />
                </Field>
                <Field label={L("TLD (pisah koma)", "TLDs (comma-separated)")} htmlFor="tld">
                  <Input id="tld" value={tlds} onChange={(e) => setTlds(e.target.value)} placeholder=".id, .co.id, .xyz" />
                </Field>
              </div>

              <Field label={L("Query pencarian (pisah koma)", "Search queries (comma-separated)")} htmlFor="queries">
                <Textarea id="queries" value={queries} onChange={(e) => setQueries(e.target.value)} placeholder={L("situs slot gacor, link alternatif togel", "online betting sites, alternative links")} />
              </Field>

              <Field label={L("Seed URL (satu per baris)", "Seed URLs (one per line)")} htmlFor="seeds">
                <Textarea id="seeds" value={seeds} onChange={(e) => setSeeds(e.target.value)} placeholder="https://example.id/links" />
              </Field>

              <label className="mb-2 flex items-center gap-2 text-xs text-muted-foreground">
                <input type="checkbox" checked={autoInspect} onChange={(e) => setAutoInspect(e.target.checked)} />
                {L("Inspeksi otomatis kandidat baru (scan terjadwal)", "Auto-inspect new candidates (scheduled scans)")}
              </label>

              <div className="mt-3 flex flex-wrap gap-2">
                <Button variant="default" onClick={saveConfig} disabled={busy}>
                  <Save className="mr-1.5 h-4 w-4" /> {L("Simpan konfigurasi", "Save settings")}
                </Button>
              </div>
            </CardContent>
          </Card>

        </div>

        <div className="space-y-4 lg:col-span-5">
          <Card>
            <CardContent className="pt-4">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="font-display text-lg font-semibold">{L("Adapter", "Adapters")}</h2>
                <ShieldCheck className="h-4 w-4 text-muted-foreground" />
              </div>
              <div className="space-y-2">
                {(status?.adapters ?? []).map((a) => (
                  <div key={a.key} className="border-b border-border pb-2 last:border-0">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-medium">{a.name}</span>
                      <span className={`font-mono text-[9px] uppercase tracking-wider ${a.enabled ? "text-success" : "text-muted-foreground"}`}>
                        {a.enabled ? L("aktif", "active") : L("nonaktif", "inactive")}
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
              <h2 className="mb-3 font-display text-lg font-semibold">{L("API pencarian & jadwal", "Search API & schedule")}</h2>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label={L("Provider", "Provider")} htmlFor="provider">
                  <Select id="provider" value={provider} onChange={(e) => setProvider(e.target.value)}>
                    <option value="brave">Brave Search</option>
                    <option value="serpapi">SerpAPI</option>
                    <option value="bing">Bing Web Search</option>
                    <option value="google_cse">Google CSE</option>
                  </Select>
                </Field>
                <Field label="Google CSE ID" htmlFor="engine">
                  <Input id="engine" value={engineId} onChange={(e) => setEngineId(e.target.value)} placeholder="optional" />
                </Field>
              </div>
              <Field label={status?.settings.has_api_key ? L("API key (kosongkan untuk tetap)", "API key (leave empty to keep current)") : L("API key pencarian", "Search API key")} htmlFor="key">
                <Input id="key" type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder={status?.settings.has_api_key ? "••••••••" : L("masukkan API key", "enter API key")} />
              </Field>
              <Field
                label={status?.settings.urlhaus_has_key ? L("URLHaus Auth-Key (kosongkan untuk tetap)", "URLHaus Auth-Key (leave empty to keep current)") : L("URLHaus Auth-Key", "URLHaus Auth-Key")}
                htmlFor="urlhaus-key"
              >
                <Input
                  id="urlhaus-key"
                  type="password"
                  value={urlhausKey}
                  onChange={(e) => setUrlhausKey(e.target.value)}
                  placeholder={status?.settings.urlhaus_has_key ? "••••••••" : "abuse.ch Auth-Key"}
                />
              </Field>
              <p className="mb-3 text-[11px] text-muted-foreground">
                {L("Ambil Auth-Key dari akun abuse.ch, lalu simpan di sini.", "Get an Auth-Key from your abuse.ch account, then save it here.")}
              </p>
              <Field label={L("Interval otomatis (menit, 0 = manual)", "Auto interval (minutes, 0 = manual)")} htmlFor="interval">
                <Input id="interval" type="number" min={0} value={interval} onChange={(e) => setIntervalMin(Number(e.target.value))} />
              </Field>
              <Button variant="default" onClick={saveConfig} disabled={busy}>
                <Save className="mr-1.5 h-4 w-4" /> {L("Simpan", "Save")}
              </Button>
            </CardContent>
          </Card>

        </div>
      </div>

      <Card>
        <CardContent className="pt-4">
          <div className="mb-3 flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-warning" />
            <h2 className="font-display text-lg font-semibold">{L("Tambah link manual / CSV", "Add links manually / CSV")}</h2>
          </div>
          <div className="grid gap-6 lg:grid-cols-2">
            <form onSubmit={addManual}>
              <Field label={L("URL", "URL")} htmlFor="manual-url">
                <Input id="manual-url" value={manualUrl} onChange={(e) => setManualUrl(e.target.value)} placeholder="https://example.id/" required />
              </Field>
              <Field label={L("Sumber", "Source")} htmlFor="manual-source">
                <Select id="manual-source" value={manualSource} onChange={(e) => setManualSource(e.target.value)}>
                  <option value="">{L("Manual / tidak ditentukan", "Manual / unspecified")}</option>
                  {sources.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </Select>
              </Field>
              <Button variant="default" disabled={busy}>{L("Tambah Kandidat", "Add Candidate")}</Button>
            </form>
            <form onSubmit={importCsv}>
              <Field label="CSV" htmlFor="csv">
                <Textarea id="csv" value={csv} onChange={(e) => setCsv(e.target.value)} placeholder={"url\nhttps://a.id\nhttps://b.id"} />
              </Field>
              <Field label={L("Sumber", "Source")} htmlFor="csv-source">
                <Select id="csv-source" value={csvSource} onChange={(e) => setCsvSource(e.target.value)}>
                  <option value="">{L("Manual / tidak ditentukan", "Manual / unspecified")}</option>
                  {sources.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </Select>
              </Field>
              <Button variant="default" disabled={busy || !csv.trim()}>{L("Import CSV", "Import CSV")}</Button>
            </form>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
