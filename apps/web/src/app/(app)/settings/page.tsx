"use client";

import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { AiSettings, Source } from "@/lib/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Table, THead, TBody, TR, TH, TD } from "@/components/ui/table";
import { useLang } from "@/lib/i18n";
import { DiscoveryConfig } from "@/components/discovery-config";

const NETRA = { base_url: "https://api.netraruntime.com/v1", model: "deepseek/deepseek-v4.1-flash:uncensored" };

export default function SettingsPage() {
  const { t } = useLang();
  const L = (id: string, en: string) => t(id, en);
  const [ai, setAi] = useState<AiSettings | null>(null);
  const [sources, setSources] = useState<Source[]>([]);
  const [provider, setProvider] = useState("openai-compatible");
  const [baseUrl, setBaseUrl] = useState("");
  const [model, setModel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [enabled, setEnabled] = useState(true);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function load() {
    api.aiSettings()
      .then((s) => {
        setAi(s);
        setProvider(s.provider || "openai-compatible");
        setBaseUrl(s.base_url || "");
        setModel(s.model || "");
        setEnabled(s.enabled);
      })
      .catch((e) => setError(e.message));
    api.sources().then((r) => setSources(r.sources)).catch(() => undefined);
  }

  useEffect(() => {
    load();
  }, []);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    setError(null);
    try {
      const res = await api.saveAiSettings({
        provider,
        base_url: baseUrl,
        model,
        api_key: apiKey || undefined,
        enabled,
      });
      setAi(res);
      setApiKey("");
      setMsg(L("Konfigurasi AI tersimpan. Token tidak pernah ditampilkan kembali.", "AI settings saved. The token is never shown again."));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : L("Gagal menyimpan konfigurasi AI", "Could not save AI settings"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="font-display text-3xl font-semibold tracking-tight">Settings</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          {L(
            "Konfigurasi workspace, provider AI, dan source registry. Nilai rahasia tidak pernah ditampilkan.",
            "Workspace settings, AI provider, and source registry. Secrets are never displayed.",
          )}
        </p>
      </div>

      {msg && <div className="border border-success/40 bg-success/5 px-3 py-2 text-xs text-success">{msg}</div>}
      {error && <div className="border border-danger/40 bg-danger/5 px-3 py-2 text-xs text-danger">{error}</div>}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>AI Provider</CardTitle>
            {ai && <Badge variant={ai.enabled && ai.has_api_key ? "green" : "amber"}>{ai.enabled && ai.has_api_key ? "enabled" : "disabled"}</Badge>}
          </CardHeader>
          <CardContent>
            <div className="mb-3 border border-info/40 bg-info/5 p-3 text-[11px] text-muted-foreground">
              {L(
                "Hackathon 303 mewajibkan AI Netra (DeepSeek Uncensored). Pakai model lain atau tanpa jejak pemakaian = diskualifikasi. Klik preset lalu tempel API key dari halaman tim.",
                "Hackathon 303 requires Netra AI (DeepSeek Uncensored). Any other model, or no usage trace, means disqualification. Click the preset, then paste the API key from your team page.",
              )}
              <div className="mt-2">
                <button
                  type="button"
                  onClick={() => { setProvider("netra"); setBaseUrl(NETRA.base_url); setModel(NETRA.model); setEnabled(true); }}
                  className="rounded border border-info/50 px-2 py-1 font-medium text-info hover:bg-info/10"
                >
                  {L("Pakai preset Netra", "Use Netra preset")}
                </button>
              </div>
            </div>
            <form onSubmit={save}>
              <Field label={L("Label provider", "Provider label")} htmlFor="provider">
                <Input id="provider" value={provider} onChange={(e) => setProvider(e.target.value)} placeholder="openai-compatible" />
              </Field>
              <Field label="Base URL (OpenAI-compatible, .../v1)" htmlFor="baseurl">
                <Input id="baseurl" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder="https://api.provider.com/v1" />
              </Field>
              <Field label="Model" htmlFor="model">
                <Input id="model" value={model} onChange={(e) => setModel(e.target.value)} placeholder={L("nama-model", "model-name")} />
              </Field>
              <Field
                label={ai?.has_api_key ? L("Token (biarkan kosong untuk mempertahankan yang tersimpan)", "Token (leave empty to keep the stored one)") : L("Token / API key", "Token / API key")}
                htmlFor="apikey"
              >
                <Input id="apikey" type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder={ai?.has_api_key ? "••••••••" : L("masukkan token", "enter token")} />
              </Field>
              <label className="mb-3 flex items-center gap-2 text-xs text-muted-foreground">
                <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
                {L("Aktifkan analisis AI", "Enable AI analysis")}
              </label>
              <Button variant="primary" disabled={busy}>
                {busy ? L("Menyimpan...", "Saving...") : L("Simpan Konfigurasi", "Save settings")}
              </Button>
            </form>
            {ai && (
              <p className="mt-3 text-[11px] text-muted-foreground">
                {L("Sumber konfigurasi aktif: ", "Active config source: ")}
                <strong>{ai.source}</strong>
                {L(
                  ". Token disimpan terenkripsi di server dan tidak pernah dikirim ke browser.",
                  ". Tokens are encrypted on the server and never sent to the browser.",
                )}
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>{L("Workspace & Keamanan", "Workspace & Security")}</CardTitle></CardHeader>
          <CardContent className="space-y-3 text-xs text-muted-foreground">
            <div className="border border-warning/40 bg-warning/5 p-3">
              {L(
                "Inspeksi hanya halaman publik via GET pasif. SSRF (loopback/private/link-local/metadata), kredensial, port non-standar, IP literal, dan redirect ke jaringan privat diblokir. Tidak ada form, login, download, atau transaksi.",
                "Inspection only touches public pages through passive GET. SSRF (loopback/private/link-local/metadata), credentials, non-standard ports, IP literals, and redirects into private networks are blocked. No forms, logins, downloads, or transactions.",
              )}
            </div>
            <p>
              {L(
                "Selalu periksa ulang aturan resmi kompetisi sebelum submit. Jangan commit .env atau kredensial.",
                "Always re-check the official competition rules before submitting. Never commit .env or credentials.",
              )}
            </p>
            <p>
              {L(
                "Human review wajib. AI tidak pernah menyetujui atau submit otomatis.",
                "Human review is required. AI never approves or submits on its own.",
              )}
            </p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>Source Registry</CardTitle></CardHeader>
        <CardContent className="p-0">
          <Table>
            <THead><TR><TH>{L("Nama", "Name")}</TH><TH>{L("Tipe", "Type")}</TH><TH>{L("Cakupan", "Coverage")}</TH><TH>Status</TH></TR></THead>
            <TBody>
              {sources.map((s) => (
                <TR key={s.id}>
                  <TD><div className="font-semibold">{s.name}</div>{s.base_url && <div className="font-mono text-[11px] text-muted-foreground">{s.base_url}</div>}</TD>
                  <TD className="text-xs">{s.source_type ?? "-"}</TD>
                  <TD className="max-w-[420px] text-xs text-muted-foreground">{s.coverage_description ?? "-"}</TD>
                  <TD><Badge variant={s.enabled ? "green" : "neutral"}>{s.enabled ? "enabled" : "disabled"}</Badge></TD>
                </TR>
              ))}
            </TBody>
          </Table>
        </CardContent>
      </Card>

      <div className="border-t border-border pt-6">
        <h2 className="mb-1 font-display text-2xl font-semibold">{L("Sumber, API & plugin pencarian", "Search sources, APIs & plugins")}</h2>
        <p className="mb-4 max-w-3xl text-sm text-muted-foreground">
          {L(
            "Yang dipakai scan terjadwal dan tombol Start di Discovery. Isi API key search (Brave, SerpAPI, Bing, Google) agar perburuan situs pemerintah maksimal.",
            "Used by scheduled scans and the Discovery Start button. Add a search API key (Brave, SerpAPI, Bing, Google) for the best government-site hunts.",
          )}
        </p>
        <DiscoveryConfig />
      </div>
    </div>
  );
}
