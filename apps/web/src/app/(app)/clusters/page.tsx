"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { RefreshCw, Network, Info, Download } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { Cluster, DossierPackage } from "@/lib/types";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { useLang } from "@/lib/i18n";

const VALID_VARIANT: Record<string, "green" | "amber" | "red" | "neutral"> = {
  VALID: "green",
  BLOCKED_ID: "amber",
  NOT_JUDOL: "neutral",
  PARKED: "neutral",
  DEAD: "neutral",
  UNKNOWN: "neutral",
  HUB: "neutral",
};

const SIGNAL_LABEL: Record<string, string> = {
  tracker: "Tracker/ID iklan",
  favicon: "Favicon",
  cert: "Sertifikat TLS",
  apk: "APK / paket",
  infra: "IP / infrastruktur",
  pattern: "Pola nama",
  redirect: "Redirect",
  contact: "Kontak CS",
};

function pointsVariant(p: number): "green" | "amber" | "neutral" {
  if (p >= 20) return "green";
  if (p >= 10) return "amber";
  return "neutral";
}

export default function ClustersPage() {
  const { t } = useLang();
  const L = (id: string, en: string) => t(id, en);
  const [clusters, setClusters] = useState<Cluster[] | null>(null);
  const [pkgByCluster, setPkgByCluster] = useState<Record<string, DossierPackage>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [team, setTeam] = useState("");
  const [contact, setContact] = useState("");
  const [downloading, setDownloading] = useState<string | null>(null);

  const load = useCallback(() => {
    setBusy(true);
    setError(null);
    Promise.all([api.huntClusters(), api.dossierPackages().catch(() => ({ packages: [] as DossierPackage[], total: 0 }))])
      .then(([cl, pk]) => {
        setClusters(cl.clusters);
        const map: Record<string, DossierPackage> = {};
        for (const p of pk.packages) if (p.cluster_id) map[p.cluster_id] = p;
        setPkgByCluster(map);
      })
      .catch((e) => setError(e instanceof ApiError ? e.message : String(e)))
      .finally(() => setBusy(false));
  }, []);

  useEffect(() => {
    load();
    setTeam(localStorage.getItem("cd_team") || "");
    setContact(localStorage.getItem("cd_contact") || "");
  }, [load]);

  async function download(pkg: DossierPackage) {
    setDownloading(pkg.seed_candidate_id);
    setError(null);
    try {
      localStorage.setItem("cd_team", team);
      localStorage.setItem("cd_contact", contact);
      await api.downloadDossier(pkg.seed_candidate_id, team || "Tim CidukDewa", contact);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setDownloading(null);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-semibold">{L("3. Klaster", "3. Clusters")}</h1>
          <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
            {L(
              "Situs judol yang terbukti dikelola operator yang sama, dikelompokkan dari sinyal bersama (tracker, favicon, sertifikat, APK, IP, pola nama). Poin lomba dihitung per klaster, maksimal 20. Semua dari data publik.",
              "Gambling sites shown to share one operator, grouped by common signals (tracker, favicon, certificate, APK, IP, name pattern). Contest points are counted per cluster, capped at 20. All from public data.",
            )}
          </p>
        </div>
        <Button variant="ghost" size="sm" onClick={load} disabled={busy}>
          <RefreshCw className={`h-4 w-4 ${busy ? "animate-spin" : ""}`} />
          {L("Muat ulang", "Reload")}
        </Button>
      </div>

      {error && <div className="border border-danger/40 bg-danger/5 px-3 py-2 text-xs text-danger">{error}</div>}

      {clusters && clusters.length > 0 && (
        <Card><CardContent className="flex flex-wrap items-end gap-3 py-4">
          <div className="min-w-0">
            <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-muted-foreground">{L("Nama tim", "Team name")}</label>
            <Input value={team} onChange={(e) => setTeam(e.target.value)} placeholder="Tim CidukDewa" className="w-48" />
          </div>
          <div className="min-w-0">
            <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-muted-foreground">{L("Kontak", "Contact")}</label>
            <Input value={contact} onChange={(e) => setContact(e.target.value)} placeholder="ketua@tim.id" className="w-56" />
          </div>
          <p className="text-[11px] text-muted-foreground">
            {L("Dipakai pada dossier.pdf & claims.json saat diunduh.", "Used in dossier.pdf & claims.json on download.")}
          </p>
        </CardContent></Card>
      )}

      {clusters && clusters.length === 0 && (
        <Card><CardContent className="flex items-center gap-2 py-10 text-sm text-muted-foreground">
          <Info className="h-4 w-4" />
          {L(
            "Belum ada klaster. Klaster muncul setelah ada >=2 domain judol terverifikasi yang berbagi sinyal. Jalankan Discovery dan Verify dulu.",
            "No clusters yet. A cluster appears once >=2 verified gambling domains share a signal. Run Discovery and Verify first.",
          )}
        </CardContent></Card>
      )}

      {clusters?.map((c) => {
        const sc = c.scoring ?? { items: [], points: 0, points_raw: 0, capped: false, per_domain: {} };
        return (
        <Card key={c.id}>
          <CardContent className="space-y-4 pt-5">
            <div className="flex flex-wrap items-center gap-2 border-b border-border pb-3">
              <Network className="h-4 w-4 text-muted-foreground" />
              <span className="font-mono text-sm font-semibold">{c.id}</span>
              <Badge variant={pointsVariant(sc.points)}>
                ~{sc.points} {L("poin", "pts")}
                {sc.capped && ` (cap 20, raw ${sc.points_raw})`}
              </Badge>
              <Badge variant="neutral">{c.size} {L("domain", "domains")}</Badge>
              <Badge variant="green">{c.verified.length} {L("terverifikasi", "verified")}</Badge>
              <Badge variant="info">{c.independent_classes} {L("kelas sinyal independen", "independent signal classes")}</Badge>
              {pkgByCluster[c.id] && (
                <Button
                  variant="primary" size="sm" className="ml-auto"
                  disabled={downloading === pkgByCluster[c.id].seed_candidate_id}
                  onClick={() => download(pkgByCluster[c.id])}
                >
                  <Download className="h-4 w-4" />
                  {downloading === pkgByCluster[c.id].seed_candidate_id
                    ? L("Menyiapkan...", "Preparing...")
                    : L("Unduh dossier .zip", "Download dossier .zip")}
                </Button>
              )}
            </div>
            {pkgByCluster[c.id] && (
              <p className="-mt-1 text-[11px] text-muted-foreground">
                {L("Seed domain: ", "Seed domain: ")}<span className="font-mono">{pkgByCluster[c.id].seed_domain}</span>
                {" · claims.json + dossier.pdf"}
              </p>
            )}

            <div className="grid gap-4 lg:grid-cols-2">
              <section>
                <p className="mb-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                  {L("Domain dalam klaster", "Domains in cluster")}
                </p>
                <ul className="space-y-1.5">
                  {c.domains.map((m) => (
                    <li key={m.id} className="flex items-center gap-2 text-sm">
                      <Badge variant={VALID_VARIANT[m.validity ?? "UNKNOWN"] ?? "neutral"}>{m.validity ?? "?"}</Badge>
                      <Link href={`/candidates/${m.id}`} className="truncate font-mono text-xs hover:underline">
                        {m.domain}
                      </Link>
                      {m.trustpositif_status === "blocked" && (
                        <span className="shrink-0 text-[10px] text-amber-400">TrustPositif</span>
                      )}
                    </li>
                  ))}
                </ul>
              </section>

              <section>
                <p className="mb-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                  {L("Sinyal bersama", "Shared signals")}
                </p>
                <ul className="space-y-1.5">
                  {c.signals.map((s, i) => (
                    <li key={i} className="text-xs">
                      <span className="font-medium text-foreground">{SIGNAL_LABEL[s.class] ?? s.class}</span>
                      <span className="text-muted-foreground"> · {s.kind} · </span>
                      <span className="font-mono">{s.value.length > 44 ? s.value.slice(0, 44) + "…" : s.value}</span>
                      <span className="text-muted-foreground"> ({s.domains.length})</span>
                    </li>
                  ))}
                  {c.signals.length === 0 && (
                    <li className="text-xs text-muted-foreground">{L("Tidak ada detail sinyal.", "No signal details.")}</li>
                  )}
                </ul>
              </section>
            </div>

            <section>
              <p className="mb-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                {L("Perkiraan item bukti (data publik)", "Estimated evidence items (public data)")}
              </p>
              <div className="flex flex-wrap gap-1.5">
                {sc.items.map((it) => (
                  <span
                    key={it.code}
                    title={it.note}
                    className="inline-flex items-center gap-1 rounded border border-border bg-foreground/5 px-2 py-0.5 text-[11px]"
                  >
                    <span className="font-mono">{it.code}</span>
                    <span className="text-muted-foreground">+{it.points}</span>
                  </span>
                ))}
              </div>
              <p className="mt-2 text-[11px] text-muted-foreground">
                {L(
                  "Perkiraan, bukan skor final — juri yang menetapkan. DEEP_* (akses tanpa izin) tidak pernah dihitung.",
                  "An estimate, not the final score — the jury decides. DEEP_* (unauthorized access) is never counted.",
                )}
              </p>
            </section>
          </CardContent>
        </Card>
        );
      })}
    </div>
  );
}
