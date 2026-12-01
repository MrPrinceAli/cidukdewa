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

export default function SettingsPage() {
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
      setMsg("Konfigurasi AI tersimpan. Token tidak pernah ditampilkan kembali.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Gagal menyimpan konfigurasi AI");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold">Settings</h1>
        <p className="text-xs text-muted-foreground">
          Konfigurasi workspace, provider AI, dan source registry. Nilai rahasia tidak pernah ditampilkan.
        </p>
      </div>

      {msg && <div className="rounded-md border border-[hsl(161_76%_51%/0.35)] bg-[hsl(161_76%_51%/0.1)] px-3 py-2 text-xs text-[hsl(161_76%_62%)]">{msg}</div>}
      {error && <div className="rounded-md border border-[hsl(0_90%_71%/0.35)] bg-[hsl(0_90%_71%/0.1)] px-3 py-2 text-xs text-[hsl(0_90%_78%)]">{error}</div>}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>AI Provider</CardTitle>{ai && <Badge variant={ai.enabled && ai.has_api_key ? "green" : "amber"}>{ai.enabled && ai.has_api_key ? "enabled" : "disabled"}</Badge>}</CardHeader>
          <CardContent>
            <form onSubmit={save}>
              <Field label="Provider label" htmlFor="provider">
                <Input id="provider" value={provider} onChange={(e) => setProvider(e.target.value)} placeholder="openai-compatible" />
              </Field>
              <Field label="Base URL (OpenAI-compatible, .../v1)" htmlFor="baseurl">
                <Input id="baseurl" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder="https://api.provider.com/v1" />
              </Field>
              <Field label="Model" htmlFor="model">
                <Input id="model" value={model} onChange={(e) => setModel(e.target.value)} placeholder="nama-model" />
              </Field>
              <Field label={ai?.has_api_key ? "Token (biarkan kosong untuk mempertahankan yang tersimpan)" : "Token / API key"} htmlFor="apikey">
                <Input id="apikey" type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder={ai?.has_api_key ? "••••••••" : "masukkan token"} />
              </Field>
              <label className="mb-3 flex items-center gap-2 text-xs text-muted-foreground">
                <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
                Aktifkan analisis AI
              </label>
              <Button variant="primary" disabled={busy}>{busy ? "Menyimpan..." : "Simpan Konfigurasi"}</Button>
            </form>
            {ai && (
              <p className="mt-3 text-[11px] text-muted-foreground">
                Sumber konfigurasi aktif: <strong>{ai.source}</strong>. Token disimpan terenkripsi di server dan tidak pernah dikirim ke browser.
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Workspace &amp; Keamanan</CardTitle></CardHeader>
          <CardContent className="space-y-3 text-xs text-muted-foreground">
            <div className="rounded-md border border-[hsl(45_96%_56%/0.4)] bg-[hsl(45_96%_56%/0.08)] p-3">
              Inspeksi hanya halaman publik via GET pasif. SSRF (loopback/private/link-local/metadata),
              kredensial, port non-standar, IP literal, dan redirect ke jaringan privat diblokir.
              Tidak ada form, login, download, atau transaksi.
            </div>
            <p>Selalu periksa ulang aturan resmi kompetisi sebelum submit. Jangan commit <code>.env</code> atau kredensial.</p>
            <p>Human review wajib. AI tidak pernah menyetujui atau submit otomatis.</p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>Source Registry</CardTitle></CardHeader>
        <CardContent className="p-0">
          <Table>
            <THead><TR><TH>Nama</TH><TH>Tipe</TH><TH>Cakupan</TH><TH>Status</TH></TR></THead>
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
    </div>
  );
}
