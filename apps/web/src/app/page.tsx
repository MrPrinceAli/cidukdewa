"use client";

import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { pick, useLang } from "@/lib/i18n";
import { LanguageToggle } from "@/components/language-toggle";
import { BrandMark } from "@/components/brand";
import { Badge } from "@/components/ui/badge";

const NAV = [
  { href: "#how", id: "Cara kerja", en: "How it works" },
  { href: "#principles", id: "Prinsip", en: "Principles" },
  { href: "#start", id: "Mulai", en: "Get started" },
];

const SAMPLE_ROWS = [
  { domain: "slot-gacor-01.id", source: "OpenPhish", id: "Perlu review", en: "Needs review", variant: "amber" as const },
  { domain: "togel-online.id", source: "Search", id: "Ditemukan", en: "Discovered", variant: "neutral" as const },
  { domain: "bandar-bola.id", source: "Seed", id: "Diinspeksi", en: "Inspected", variant: "green" as const },
  { domain: "pinjol-cepat.id", source: "OpenPhish", id: "Perlu review", en: "Needs review", variant: "amber" as const },
];

const STEPS = [
  {
    n: "01",
    idTitle: "Temukan",
    enTitle: "Discover",
    idBody: "Feed publik, pencarian terarah, blocklist TrustPositif Komdigi, dan seed berjalan terjadwal.",
    enBody: "Public feeds, targeted search, the TrustPositif (Komdigi) blocklist, and seed links run on a schedule.",
  },
  {
    n: "02",
    idTitle: "Periksa",
    enTitle: "Inspect",
    idBody: "GET pasif ke halaman publik, SSRF dicek tiap lompatan. AI (DeepSeek via Netra) mengklasifikasi kategori; tiap bukti di-hash.",
    enBody: "Passive GET on public pages, SSRF checked on every hop. AI (DeepSeek via Netra) classifies the category; every artifact is hashed.",
  },
  {
    n: "03",
    idTitle: "Klaster & skor",
    enTitle: "Cluster & score",
    idBody: "Domain dikelompokkan jadi jaringan operator; poin diperkirakan per item bukti handbook, dibatasi per klaster.",
    enBody: "Domains are grouped into operator networks; points are estimated per handbook evidence item, capped per cluster.",
  },
  {
    n: "04",
    idTitle: "Putuskan & susun berkas",
    enTitle: "Decide & package",
    idBody: "Analis membaca bukti lalu menetapkan VALID. Berkas dossier.pdf + claims.json tersusun siap submit — tanpa auto-submit.",
    enBody: "Your analyst reads the evidence and marks it VALID. A dossier.pdf + claims.json package is assembled, ready to submit — never auto-submitted.",
  },
];

const PRINCIPLES = [
  {
    idTitle: "Bukti dulu",
    enTitle: "Evidence first",
    idBody: "Setiap artefak di-hash dan disimpan privat.",
    enBody: "Every artifact is hashed and stored privately.",
  },
  {
    idTitle: "Aman sejak awal",
    enTitle: "Safe by design",
    idBody: "Tanpa form, login, download, atau transaksi.",
    enBody: "No forms, logins, downloads, or transactions.",
  },
  {
    idTitle: "Bisa diaudit",
    enTitle: "Auditable",
    idBody: "Keputusan manusia selalu punya alasan tertulis.",
    enBody: "Human decisions always carry a written reason.",
  },
];

export default function LandingPage() {
  const { lang, t } = useLang();
  const L = (id: string, en: string) => t(id, en);

  return (
    <div className="page-soft min-h-screen bg-background">
      <header className="sticky top-0 z-40 border-b border-foreground/10 bg-background/85 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-[1120px] items-center justify-between px-6">
          <Link href="/" className="flex items-center gap-2.5">
            <span className="grid h-8 w-8 place-items-center">
              <BrandMark className="h-full w-full" />
            </span>
            <span className="font-display text-lg font-bold tracking-tight">CidukDewa</span>
            <span className="hidden font-mono text-[9px] uppercase tracking-[0.2em] text-muted-foreground sm:block">
              OSINT / CTI
            </span>
          </Link>

          <nav className="hidden items-center gap-8 md:flex">
            {NAV.map((item) => (
              <a key={item.href} href={item.href} className="text-sm text-muted-foreground transition-colors hover:text-foreground">
                {pick(lang, item.id, item.en)}
              </a>
            ))}
          </nav>

          <div className="flex items-center gap-3">
            <LanguageToggle />
            <Link href="/login" className="hidden text-sm text-muted-foreground transition-colors hover:text-foreground sm:block">
              {L("Masuk", "Sign in")}
            </Link>
            <Link href="/discovery" className="inline-flex items-center gap-2 bg-foreground px-4 py-2 text-sm font-medium text-background transition-colors hover:bg-accent">
              {L("Buka platform", "Open platform")} <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        </div>
      </header>

      <main>
        <section className="mx-auto max-w-[1120px] px-6 py-20 lg:py-28">
          <div className="grid gap-16 lg:grid-cols-[1.1fr_0.9fr] lg:items-center">
            <div>
              <div className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.22em] text-muted-foreground">
                <span className="h-1.5 w-1.5 bg-accent" />
                {L("Discovery engine untuk web ilegal", "Discovery engine for illegal websites")}
              </div>
              <h1 className="mt-6 max-w-xl font-display text-[clamp(2.6rem,5vw,4.5rem)] font-semibold leading-[1.02] tracking-[-0.03em] text-balance">
                {L("Mesin menemukan.", "The machine finds.")}
                <br />
                {L("Anda memutuskan.", "You decide.")}
              </h1>
              <p className="mt-6 max-w-xl text-base leading-relaxed text-muted-foreground">
                {L(
                  "CidukDewa menyisir feed publik, pencarian terarah, dan tautan seed untuk menemukan situs yang diduga ilegal. Inspeksi berjalan aman, bukti tersegel, dan setiap keputusan tetap di tangan analis.",
                  "CidukDewa sweeps public feeds, targeted search, and seed links to surface suspected illegal sites. Inspection runs safely, evidence is sealed, and every decision stays with your analyst.",
                )}
              </p>
              <div className="mt-9 flex flex-wrap items-center gap-5">
                <Link href="/discovery" className="group inline-flex items-center gap-2 bg-foreground px-5 py-3 text-sm font-medium text-background transition-colors hover:bg-accent">
                  {L("Buka platform", "Open platform")}
                  <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
                </Link>
                <a href="#how" className="text-sm text-muted-foreground underline underline-offset-4 transition-colors hover:text-foreground">
                  {L("Lihat cara kerja", "See how it works")}
                </a>
              </div>
              <div className="mt-10 flex flex-wrap items-center gap-x-6 gap-y-2 border-t border-foreground/10 pt-5 font-mono text-[10px] uppercase tracking-[0.14em] text-muted-foreground">
                <span>{L("Tanpa auto-submit", "No auto-submit")}</span>
                <span className="h-3 w-px bg-foreground/15" />
                <span>{L("Bukti SHA-256", "SHA-256 evidence")}</span>
                <span className="h-3 w-px bg-foreground/15" />
                <span>{L("Review manusia", "Human review")}</span>
              </div>
            </div>

            <div className="border border-foreground/15 bg-card">
              <div className="flex items-center justify-between border-b border-foreground/10 px-5 py-3.5">
                <span className="font-display text-sm font-semibold">{L("Discovery", "Discovery")}</span>
                <span className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted-foreground">
                  {L("Contoh tampilan", "Sample view")}
                </span>
              </div>
              <div className="grid grid-cols-[1.4fr_0.8fr_0.9fr] border-b border-foreground/10 px-5 py-2.5 font-mono text-[9px] uppercase tracking-[0.14em] text-muted-foreground">
                <span>Domain</span>
                <span>Source</span>
                <span>{L("Status", "Status")}</span>
              </div>
              <div>
                {SAMPLE_ROWS.map((row) => (
                  <div key={row.domain} className="grid grid-cols-[1.4fr_0.8fr_0.9fr] items-center border-b border-foreground/10 px-5 py-3.5 last:border-0">
                    <span className="truncate font-mono text-xs text-foreground">{row.domain}</span>
                    <span className="text-xs text-muted-foreground">{row.source}</span>
                    <span><Badge variant={row.variant}>{pick(lang, row.id, row.en)}</Badge></span>
                  </div>
                ))}
              </div>
              <div className="flex items-center justify-between border-t border-foreground/10 px-5 py-3 font-mono text-[9px] uppercase tracking-[0.14em] text-muted-foreground">
                <span>{L("4 kandidat", "4 candidates")}</span>
                <span className="text-success">{L("2 perlu review", "2 need review")}</span>
              </div>
            </div>
          </div>
        </section>

        <section id="how" className="mx-auto max-w-[1120px] scroll-mt-24 px-6 py-16">
          <div className="border-t border-foreground/15 pt-10">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <h2 className="font-display text-2xl font-semibold sm:text-3xl">
                {L("Empat langkah sederhana.", "Four simple steps.")}
              </h2>
              <p className="max-w-md text-sm text-muted-foreground">
                {L("Mesin menyisir sinyal. Analis menilai bukti.", "The engine sweeps signals. The analyst judges evidence.")}
              </p>
            </div>
            <div className="mt-10 grid gap-10 sm:grid-cols-2 lg:grid-cols-4">
              {STEPS.map((step) => (
                <div key={step.n}>
                  <div className="font-mono text-[10px] uppercase tracking-[0.2em] text-accent">{step.n}</div>
                  <h3 className="mt-3 font-display text-xl font-semibold">{pick(lang, step.idTitle, step.enTitle)}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{pick(lang, step.idBody, step.enBody)}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section id="principles" className="mx-auto max-w-[1120px] scroll-mt-24 px-6 pb-16">
          <div className="grid gap-8 border-t border-foreground/15 pt-10 sm:grid-cols-3">
            {PRINCIPLES.map((item) => (
              <div key={item.enTitle}>
                <h3 className="text-sm font-semibold">{pick(lang, item.idTitle, item.enTitle)}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{pick(lang, item.idBody, item.enBody)}</p>
              </div>
            ))}
          </div>
        </section>

        <section id="start" className="mx-auto max-w-[1120px] scroll-mt-24 px-6 pb-20">
          <div className="flex flex-wrap items-center justify-between gap-6 border border-foreground bg-foreground px-8 py-10 text-background sm:px-10">
            <div>
              <h2 className="font-display text-2xl font-semibold sm:text-3xl">
                {L("Mulai dari bukti.", "Start with evidence.")}
              </h2>
              <p className="mt-2 max-w-lg text-sm text-background/60">
                {L(
                  "Masuk, jalankan discovery, lalu baca bukti yang terkumpul. Poin hanya dihitung dari entri yang dinyatakan VALID.",
                  "Sign in, run discovery, then read the evidence it collected. Points count only for entries marked VALID.",
                )}
              </p>
            </div>
            <Link href="/login" className="inline-flex items-center gap-2 bg-background px-5 py-3 text-sm font-medium text-foreground transition-colors hover:bg-accent hover:text-white">
              {L("Masuk ke platform", "Sign in to the platform")} <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </section>
      </main>

      <footer className="border-t border-foreground/15">
        <div className="mx-auto flex max-w-[1120px] flex-col gap-6 px-6 py-10 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-2.5">
            <span className="grid h-7 w-7 place-items-center"><BrandMark className="h-full w-full" /></span>
            <span className="font-display text-sm font-bold">CidukDewa</span>
          </div>
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm text-muted-foreground">
            {NAV.map((item) => (
              <a key={item.href} href={item.href} className="transition-colors hover:text-foreground">{pick(lang, item.id, item.en)}</a>
            ))}
            <Link href="/login" className="transition-colors hover:text-foreground">{L("Masuk", "Sign in")}</Link>
          </div>
        </div>
        <div className="border-t border-foreground/10">
          <div className="mx-auto flex max-w-[1120px] flex-col gap-2 px-6 py-5 font-mono text-[9px] uppercase tracking-[0.14em] text-muted-foreground sm:flex-row sm:items-center sm:justify-between">
            <span>© 2026 CidukDewa</span>
            <span>{L("AI alat bantu investigasi, bukan putusan hukum", "AI is an investigative aid, not a legal ruling")}</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
