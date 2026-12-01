"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import type { Source } from "@/lib/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Select } from "@/components/ui/select";
import { Field } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Table, THead, TBody, TR, TH, TD } from "@/components/ui/table";

export default function DiscoveryPage() {
  const router = useRouter();
  const [sources, setSources] = useState<Source[]>([]);
  const [url, setUrl] = useState("");
  const [sourceId, setSourceId] = useState("");
  const [csv, setCsv] = useState("");
  const [csvSourceId, setCsvSourceId] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.sources().then((r) => setSources(r.sources)).catch((e) => setError(e.message));
  }, []);

  async function addUrl(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setMsg(null);
    try {
      const res = await api.addCandidate(url, sourceId || undefined);
      router.push(`/candidates/${res.candidate.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Gagal menambah kandidat");
    } finally {
      setBusy(false);
    }
  }

  async function importCsv(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setMsg(null);
    try {
      const res = await api.importUrls({ csv_text: csv, source_id: csvSourceId || undefined });
      setMsg(`Import selesai: ${res.accepted} diterima, ${res.rejected.length} ditolak, ${res.duplicates} duplikat.`);
      setCsv("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Gagal import CSV");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold">Discovery &amp; Import</h1>
        <p className="text-xs text-muted-foreground">
          Kumpulkan kandidat dari input manual atau CSV. Setiap kandidat menyimpan provenance sumber.
        </p>
      </div>

      {msg && <div className="rounded-md border border-[hsl(161_76%_51%/0.35)] bg-[hsl(161_76%_51%/0.1)] px-3 py-2 text-xs text-[hsl(161_76%_62%)]">{msg}</div>}
      {error && <div className="rounded-md border border-[hsl(0_90%_71%/0.35)] bg-[hsl(0_90%_71%/0.1)] px-3 py-2 text-xs text-[hsl(0_90%_78%)]">{error}</div>}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Tambah Satu URL</CardTitle></CardHeader>
          <CardContent>
            <form onSubmit={addUrl}>
              <Field label="URL" htmlFor="url">
                <Input id="url" type="url" placeholder="https://contoh-domain.tld/path" value={url} onChange={(e) => setUrl(e.target.value)} required />
              </Field>
              <Field label="Sumber" htmlFor="source">
                <Select id="source" value={sourceId} onChange={(e) => setSourceId(e.target.value)}>
                  <option value="">Manual / tidak ditentukan</option>
                  {sources.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </Select>
              </Field>
              <Button variant="primary" disabled={busy}>Tambah Kandidat</Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Import CSV</CardTitle></CardHeader>
          <CardContent>
            <form onSubmit={importCsv}>
              <Field label='Isi CSV (kolom "url" atau kolom pertama)' htmlFor="csv">
                <Textarea id="csv" placeholder={"url\nhttps://a.example.tld\nhttps://b.example.tld/path"} value={csv} onChange={(e) => setCsv(e.target.value)} />
              </Field>
              <Field label="Sumber" htmlFor="csvsource">
                <Select id="csvsource" value={csvSourceId} onChange={(e) => setCsvSourceId(e.target.value)}>
                  <option value="">Manual / tidak ditentukan</option>
                  {sources.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </Select>
              </Field>
              <Button variant="primary" disabled={busy || !csv.trim()}>Import</Button>
            </form>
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
                  <TD>
                    <div className="font-semibold">{s.name}</div>
                    {s.base_url && <div className="font-mono text-[11px] text-muted-foreground">{s.base_url}</div>}
                  </TD>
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
