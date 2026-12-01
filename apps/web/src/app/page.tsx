"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, ArrowUpRight, Check, Menu, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { pick, useLang } from "@/lib/i18n";
import { LanguageToggle } from "@/components/language-toggle";

const NAV = [
  { href: "#cara-kerja", id: "Cara kerja", en: "How it works" },
  { href: "#discovery", id: "Discovery", en: "Discovery" },
  { href: "#keamanan", id: "Keamanan", en: "Safety" },
  { href: "#ai", id: "AI", en: "AI" },
];

const SOURCES = [
  "URLhaus",
  "OpenPhish",
  "Targeted search",
  "Seed crawler",
  "Manual CSV",
  "OJK warnings",
  "RDAP",
  "Passive DNS",
];

const STEPS = [
  {
    n: "01",
    idTitle: "Sisir sinyal",
    enTitle: "Sweep the signals",
    idBody: "Mesin membaca feed publik, hasil pencarian terarah, dan tautan dari seed yang Anda tentukan.",
    enBody: "The engine reads public feeds, targeted search results, and seed links you choose.",
  },
  {
    n: "02",
    idTitle: "Inspeksi aman",
    enTitle: "Inspect safely",
    idBody: "GET pasif ke halaman publik. SSRF dicek di setiap request dan setiap redirect.",
    enBody: "Passive GET on public pages. SSRF is checked on every request and every redirect.",
  },
  {
    n: "03",
    idTitle: "Kumpulkan bukti",
    enTitle: "Collect evidence",
    idBody: "Teks dan metadata dibatasi. Hash SHA-256 disimpan. AI merangkum fakta dan celahnya.",
    enBody: "Text and metadata are bounded. SHA-256 is recorded. AI summarizes facts and gaps.",
  },
  {
    n: "04",
    idTitle: "Putuskan",
    enTitle: "Decide",
    idBody: "Analis membaca bukti, menulis alasan, lalu memilih setuju, tolak, atau minta bukti tambahan.",
    enBody: "An analyst reads the evidence, writes a reason, then approves, rejects, or asks for more.",
  },
];

const SAFETY = [
  {
    id: "Loopback, private, link-local, metadata, dan reserved diblokir. IPv4 dan IPv6.",
    en: "Loopback, private, link-local, metadata, and reserved ranges are blocked. IPv4 and IPv6.",
  },
  {
    id: "Resolusi DNS diperiksa ulang sebelum request dan sesudah redirect.",
    en: "DNS is checked again before each request and after each redirect.",
  },
  {
    id: "Redirect, timeout, total waktu, dan ukuran respons dibatasi.",
    en: "Redirects, timeouts, total time, and response size are bounded.",
  },
  {
    id: "Tanpa form, login, download, atau transaksi.",
    en: "No forms, logins, downloads, or transactions.",
  },
  {
    id: "Evidence disimpan privat dengan hash SHA-256.",
    en: "Evidence stays private with SHA-256 hashes.",
  },
  {
    id: "AI tidak pernah menyetujui atau mengirim laporan.",
    en: "AI never approves or sends a report.",
  },
];

function Mark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={cn("h-5 w-5", className)} fill="none" aria-hidden="true">
      <circle cx="16" cy="16" r="11" stroke="currentColor" strokeWidth="1.4" opacity="0.6" />
      <circle cx="16" cy="16" r="6" stroke="currentColor" strokeWidth="1.4" />
      <path d="M16 3v6M16 23v6M3 16h6M23 16h6" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
      <circle cx="16" cy="16" r="2" fill="currentColor" />
      <circle cx="23.5" cy="10" r="1.6" fill="currentColor" />
    </svg>
  );
}

function Kicker({ children, inverse = false }: { children: React.ReactNode; inverse?: boolean }) {
  return (
    <div className={cn("flex items-center gap-3 font-mono text-[10px] uppercase tracking-[0.24em]", inverse ? "text-background/60" : "text-muted-foreground")}>
      <span className="h-1.5 w-1.5 bg-accent" />
      {children}
    </div>
  );
}

function Reveal({ children, delay = 0, className }: { children: React.ReactNode; delay?: number; className?: string }) {
  return (
    <div className={cn("reveal", className)} style={{ transitionDelay: `${delay}ms` }}>
      {children}
    </div>
  );
}

export default function LandingPage() {
  const { lang, t } = useLang();
  const [open, setOpen] = useState(false);
  const L = (id: string, en: string) => t(id, en);

  useEffect(() => {
    const els = Array.from(document.querySelectorAll<HTMLElement>(".reveal"));
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      els.forEach((el) => el.classList.add("is-visible"));
      return;
    }
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            io.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.12, rootMargin: "0px 0px -6% 0px" },
    );
    els.forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, []);

  return (
    <div className="relative min-h-screen overflow-x-hidden">
      <div className="pointer-events-none fixed inset-0 -z-10 grid-paper opacity-60" />

      <div className="border-b border-border">
        <div className="mx-auto flex max-w-[1240px] items-center justify-between px-5 py-2 font-mono text-[10px] uppercase tracking-[0.2em] text-muted-foreground">
          <span>{L("OSINT / CTI · Indonesia", "OSINT / CTI · Indonesia")}</span>
          <span className="hidden sm:block">{L("Berkas no. CD-0001", "File no. CD-0001")}</span>
          <span>{L("Human in the loop", "Human in the loop")}</span>
        </div>
      </div>

      <header className="sticky top-0 z-40 border-b border-foreground/80 bg-background/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-[1240px] items-center justify-between px-5">
          <Link href="/" className="flex items-center gap-3">
            <span className="grid h-8 w-8 place-items-center bg-foreground text-background">
              <Mark />
            </span>
            <span className="font-display text-lg font-bold tracking-tight">CidukDewa</span>
            <span className="hidden font-mono text-[9px] uppercase tracking-[0.2em] text-muted-foreground sm:block">
              {L("Mesin discovery", "Discovery engine")}
            </span>
          </Link>

          <nav className="hidden items-center gap-7 md:flex">
            {NAV.map((item) => (
              <a key={item.href} href={item.href} className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground transition-colors hover:text-foreground">
                {pick(lang, item.id, item.en)}
              </a>
            ))}
          </nav>

          <div className="hidden items-center gap-4 md:flex">
            <LanguageToggle />
            <Link href="/login" className="font-mono text-[10px] uppercase tracking-[0.18em] underline underline-offset-4 hover:text-accent">
              {L("Masuk", "Sign in")}
            </Link>
            <Link href="/dashboard" className="inline-flex items-center gap-2 border border-foreground bg-foreground px-4 py-2 font-mono text-[10px] uppercase tracking-[0.18em] text-background transition-colors hover:border-accent hover:bg-accent">
              {L("Buka Platform", "Open Platform")} <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            aria-label={open ? L("Tutup menu", "Close menu") : L("Buka menu", "Open menu")}
            aria-expanded={open}
            className="grid h-9 w-9 place-items-center border border-foreground/40 md:hidden"
          >
            {open ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>

        {open && (
          <div className="border-t border-border bg-background px-5 py-4 md:hidden">
            <div className="flex flex-col gap-3">
              {NAV.map((item) => (
                <a key={item.href} href={item.href} onClick={() => setOpen(false)} className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted-foreground">
                  {pick(lang, item.id, item.en)}
                </a>
              ))}
              <div className="mt-1 flex items-center gap-3">
                <LanguageToggle />
                <Link href="/login" className="border border-foreground px-4 py-2 font-mono text-[10px] uppercase tracking-[0.18em]">
                  {L("Masuk", "Sign in")}
                </Link>
              </div>
            </div>
          </div>
        )}
      </header>

      <section className="relative mx-auto max-w-[1240px] px-5 pb-16 pt-12 sm:pt-16 lg:pb-24">
        <div className="grid gap-14 lg:grid-cols-12">
          <div className="lg:col-span-7">
            <Reveal>
              <Kicker>{L("01 / Discovery engine", "01 / Discovery engine")}</Kicker>
            </Reveal>
            <Reveal delay={70}>
              <h1 className="mt-6 font-display text-[clamp(3rem,8vw,6.5rem)] font-semibold leading-[0.9] tracking-[-0.04em] text-balance">
                {L("Mesin yang mencari.", "The machine searches.")}
                <br />
                <span className="italic text-accent">{L("Anda", "You")}</span> {L("yang memutuskan.", "decide.")}
              </h1>
            </Reveal>
            <Reveal delay={140}>
              <p className="mt-7 max-w-xl text-base leading-relaxed text-muted-foreground">
                {L(
                  "CidukDewa menyisir feed publik, hasil pencarian terarah, dan tautan dari seed. Kandidat masuk, inspeksi berjalan sendiri, lalu Anda membaca bukti dan memutuskan.",
                  "CidukDewa sweeps public feeds, targeted search results, and seed links. Candidates arrive, inspection runs on its own, then you read the evidence and make the call.",
                )}
              </p>
            </Reveal>
            <Reveal delay={210}>
              <div className="mt-9 flex flex-wrap items-center gap-4">
                <Link href="/dashboard" className="group inline-flex items-center gap-3 border border-foreground bg-foreground px-6 py-3 font-mono text-[11px] uppercase tracking-[0.18em] text-background transition-colors hover:border-accent hover:bg-accent">
                  {L("Buka Discovery Engine", "Open Discovery Engine")}
                  <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
                </Link>
                <a href="#cara-kerja" className="font-mono text-[11px] uppercase tracking-[0.18em] underline underline-offset-4 hover:text-accent">
                  {L("Lihat cara kerja", "See how it works")}
                </a>
              </div>
            </Reveal>
            <Reveal delay={280}>
              <div className="mt-10 grid max-w-lg grid-cols-3 gap-4 border-t border-foreground/25 pt-4 font-mono text-[10px] uppercase tracking-[0.14em] text-muted-foreground">
                <span>{L("Tanpa auto-submit", "No auto-submit")}</span>
                <span>{L("Bukti SHA-256", "SHA-256 evidence")}</span>
                <span>{L("Review manusia", "Human review")}</span>
              </div>
            </Reveal>
          </div>

          <Reveal delay={160} className="lg:col-span-5">
            <div className="relative">
              <div className="absolute -left-3 -top-3 h-full w-full border border-foreground/20" />
              <div className="relative border border-foreground bg-card p-5">
                <div className="flex items-start justify-between border-b border-foreground/20 pb-4">
                  <div>
                    <div className="font-mono text-[9px] uppercase tracking-[0.2em] text-muted-foreground">{L("Berkas / CD-0001", "File / CD-0001")}</div>
                    <div className="mt-1 font-display text-lg font-semibold">{L("Kandidat otomatis", "Auto-found candidate")}</div>
                  </div>
                  <span className="stamp">Auto-found</span>
                </div>

                <div className="relative mx-auto my-5 aspect-square w-full max-w-[260px]">
                  <div className="absolute inset-0 rounded-full border border-foreground/20" />
                  <div className="absolute inset-[14%] rounded-full border border-foreground/20" />
                  <div className="absolute inset-[30%] rounded-full border border-foreground/20" />
                  <div className="absolute left-1/2 top-0 h-full w-px -translate-x-1/2 bg-foreground/10" />
                  <div className="absolute left-0 top-1/2 h-px w-full -translate-y-1/2 bg-foreground/10" />
                  <div className="absolute inset-[6%] radar-sweep" />
                  <div className="absolute left-1/2 top-1/2 h-2 w-2 -translate-x-1/2 -translate-y-1/2 bg-accent" />
                  {[
                    { top: "26%", left: "66%" },
                    { top: "62%", left: "76%" },
                    { top: "70%", left: "34%" },
                    { top: "36%", left: "26%" },
                  ].map((node, i) => (
                    <span key={i} className="absolute h-1.5 w-1.5 bg-foreground" style={{ top: node.top, left: node.left }}>
                      <span className="absolute inset-0 animate-pulse-ring bg-accent" />
                    </span>
                  ))}
                  <div className="absolute bottom-1 left-1/2 -translate-x-1/2 font-mono text-[8px] uppercase tracking-[0.2em] text-muted-foreground">
                    signal field
                  </div>
                </div>

                <div className="space-y-2 border-t border-foreground/20 pt-4 font-mono text-[10px] text-muted-foreground">
                  <div className="flex justify-between"><span>{L("sumber", "source")}</span><span className="text-foreground">urlhaus, openphish, search</span></div>
                  <div className="flex justify-between"><span>{L("domain .id", ".id domains")}</span><span className="text-foreground">42 {L("kandidat", "candidates")}</span></div>
                  <div className="flex justify-between"><span>{L("inspeksi", "inspection")}</span><span className="text-foreground">18 {L("selesai", "done")}</span></div>
                  <div className="flex items-center justify-between"><span>{L("redaksi", "redaction")}</span><span className="flex gap-1"><i className="redact w-8" /><i className="redact w-5" /><i className="redact w-10" /></span></div>
                </div>

                <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-foreground/20 pt-3 font-mono text-[9px] uppercase tracking-[0.12em] text-muted-foreground">
                  <span className="bg-foreground px-2 py-1 text-background">{L("ditemukan", "found")}</span>
                  <span>→</span>
                  <span className="bg-foreground px-2 py-1 text-background">{L("diinspeksi", "inspected")}</span>
                  <span>→</span>
                  <span className="border border-accent px-2 py-1 text-accent">{L("perlu review", "needs review")}</span>
                </div>
              </div>
            </div>
          </Reveal>
        </div>
      </section>

      <section className="border-y border-foreground/80">
        <div className="mx-auto grid max-w-[1240px] gap-8 px-5 py-12 lg:grid-cols-12 lg:py-16">
          <Reveal className="lg:col-span-7">
            <p className="font-display text-3xl font-medium leading-tight sm:text-4xl">
              {L(
                "Kalau analis harus mengetik satu per satu, alat ini cuma formulir.",
                "If an analyst has to type every URL by hand, this is just a form.",
              )}
            </p>
          </Reveal>
          <Reveal delay={90} className="lg:col-span-5">
            <p className="text-sm leading-relaxed text-muted-foreground">
              {L(
                "Tugas mesin adalah menyisir sinyal. Tugas Anda menilai bukti. CidukDewa memisahkan keduanya supaya pekerjaan tetap jujur dan bisa diaudit.",
                "The machine sweeps the signals. You judge the evidence. CidukDewa keeps those jobs separate so the work stays honest and auditable.",
              )}
            </p>
          </Reveal>
        </div>
      </section>

      <section className="overflow-hidden border-b border-border py-4">
        <div className="marquee">
          <div className="marquee-track">
            {[...SOURCES, ...SOURCES].map((s, i) => (
              <span key={i} className="inline-flex items-center gap-3 font-mono text-[11px] uppercase tracking-[0.16em] text-muted-foreground">
                <span className="h-1 w-1 bg-accent" />
                {s}
              </span>
            ))}
          </div>
        </div>
      </section>

      <section id="cara-kerja" className="mx-auto max-w-[1240px] scroll-mt-24 px-5 py-16">
        <Reveal>
          <Kicker>{L("Cara kerja", "How it works")}</Kicker>
          <h2 className="mt-4 max-w-2xl font-display text-3xl font-semibold leading-tight sm:text-5xl">
            {L("Empat langkah, satu rantai bukti.", "Four steps, one chain of evidence.")}
          </h2>
        </Reveal>
        <div className="mt-10 grid gap-px border border-border bg-border sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((step, i) => (
            <Reveal key={step.n} delay={i * 70}>
              <div className="h-full bg-card p-6">
                <div className="font-mono text-[10px] uppercase tracking-[0.2em] text-accent">{step.n}</div>
                <h3 className="mt-6 font-display text-xl font-semibold">{pick(lang, step.idTitle, step.enTitle)}</h3>
                <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{pick(lang, step.idBody, step.enBody)}</p>
              </div>
            </Reveal>
          ))}
        </div>
      </section>

      <section id="discovery" className="scroll-mt-24 bg-foreground text-background">
        <div className="mx-auto grid max-w-[1240px] gap-12 px-5 py-16 lg:grid-cols-12 lg:py-20">
          <div className="lg:col-span-6">
            <Kicker inverse>Discovery engine</Kicker>
            <h2 className="mt-4 font-display text-3xl font-semibold leading-tight text-background sm:text-5xl">
              {L("Anda tidak lagi mengetik URL satu per satu.", "You stop typing URLs one by one.")}
            </h2>
            <p className="mt-5 max-w-lg text-sm leading-relaxed text-background/65">
              {L(
                "Nyalakan adapter, tentukan kata kunci dan TLD, lalu biarkan mesin bekerja. Setiap kandidat membawa asal-usulnya: feed mana, query apa, atau seed mana yang menemukannya.",
                "Turn on adapters, set keywords and TLDs, then let the engine work. Every candidate carries its origin: which feed, which query, or which seed found it.",
              )}
            </p>
            <div className="mt-8 space-y-3">
              {[
                { id: "URLhaus", en: "URLhaus" },
                { id: "OpenPhish", en: "OpenPhish" },
                { id: "Pencarian terarah", en: "Targeted search" },
                { id: "Seed crawler", en: "Seed crawler" },
              ].map((adapter) => (
                <div key={adapter.en} className="flex items-center justify-between border-b border-background/15 pb-3 font-mono text-[11px] uppercase tracking-[0.14em]">
                  <span>{pick(lang, adapter.id, adapter.en)}</span>
                  <span className="flex items-center gap-2 text-background/60">
                    <Check className="h-3.5 w-3.5 text-accent" /> {L("aktif", "active")}
                  </span>
                </div>
              ))}
            </div>
            <Link href="/dashboard" className="group mt-8 inline-flex items-center gap-3 border border-accent bg-accent px-6 py-3 font-mono text-[11px] uppercase tracking-[0.18em] text-white transition-colors hover:border-background hover:bg-background hover:text-foreground">
              {L("Buka Discovery Engine", "Open Discovery Engine")} <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
            </Link>
          </div>

          <Reveal delay={100} className="lg:col-span-6">
            <div className="border border-foreground/20 bg-background p-5 text-foreground">
              <div className="flex items-center justify-between border-b border-foreground/15 pb-3 font-mono text-[9px] uppercase tracking-[0.2em] text-foreground/50">
                <span>run / scan</span>
                <span className="text-accent">live</span>
              </div>
              <div className="mt-4 space-y-2 font-mono text-[11px] leading-relaxed text-foreground/75">
                <p><span className="text-accent">$</span> fetch urlhaus ......... 312</p>
                <p><span className="text-accent">$</span> filter .id ............ 24</p>
                <p><span className="text-accent">$</span> fetch openphish ....... 88</p>
                <p><span className="text-accent">$</span> filter keyword ........ 17</p>
                <p><span className="text-accent">$</span> create candidates ..... 12</p>
                <p><span className="text-accent">$</span> inspect ............... 5</p>
                <p><span className="text-accent">$</span> review queue .......... 5</p>
                <div className="mt-4 border-t border-foreground/15 pt-3 text-foreground/45">
                  <p>{L("adapter gagal", "adapter failures")}: 0</p>
                  <p>{L("duplikat", "duplicates")}: 19</p>
                  <p className="text-accent">{L("status: selesai", "status: done")}</p>
                </div>
              </div>
            </div>
          </Reveal>
        </div>
      </section>

      <section id="keamanan" className="mx-auto max-w-[1240px] scroll-mt-24 px-5 py-16">
        <div className="grid gap-12 lg:grid-cols-12">
          <div className="lg:col-span-6">
            <Kicker>{L("Keamanan", "Safety")}</Kicker>
            <h2 className="mt-4 font-display text-3xl font-semibold leading-tight sm:text-5xl">
              {L("Inspeksi tanpa merusak apa pun.", "Inspect without breaking anything.")}
            </h2>
            <ul className="mt-7 space-y-3">
              {SAFETY.map((item) => (
                <li key={item.en} className="flex gap-3 text-sm leading-relaxed text-muted-foreground">
                  <span className="mt-2 h-1.5 w-1.5 flex-none bg-accent" />
                  {pick(lang, item.id, item.en)}
                </li>
              ))}
            </ul>
          </div>
          <Reveal delay={90} className="lg:col-span-6">
            <div className="border border-foreground bg-foreground p-5 text-background">
              <div className="flex items-center justify-between border-b border-background/15 pb-3 font-mono text-[9px] uppercase tracking-[0.2em] text-background/50">
                <span>worker / guard</span>
                <span className="text-accent">active</span>
              </div>
              <div className="mt-4 space-y-2 font-mono text-[11px] leading-relaxed">
                <p className="text-background/70"><span className="text-accent">$</span> resolve target.example</p>
                <p className="text-background/45">  → 10.0.0.7 (private)</p>
                <p className="text-danger">  ✕ blocked: private range</p>
                <p className="mt-3 text-background/70"><span className="text-accent">$</span> follow redirect #2</p>
                <p className="text-background/45">  → 169.254.169.254</p>
                <p className="text-danger">  ✕ blocked: cloud metadata</p>
                <p className="mt-3 text-background/70"><span className="text-accent">$</span> seal evidence</p>
                <p className="text-success">  ✓ sha256:9f2c...a17b</p>
                <p className="text-success">  ✓ three layers passed</p>
              </div>
            </div>
          </Reveal>
        </div>
      </section>

      <section id="ai" className="border-y border-foreground/80">
        <div className="mx-auto grid max-w-[1240px] gap-12 px-5 py-16 lg:grid-cols-12 lg:py-20">
          <div className="lg:col-span-6">
            <Kicker>{L("AI / manusia", "AI / human")}</Kicker>
            <h2 className="mt-4 font-display text-3xl font-semibold leading-tight sm:text-5xl">
              {L("AI merangkum. Anda menilai.", "AI summarizes. You judge.")}
            </h2>
            <p className="mt-5 max-w-lg text-sm leading-relaxed text-muted-foreground">
              {L(
                "Setiap keluaran AI masuk ke skema ketat. Ia wajib menyebut bukti, memisahkan fakta dari dugaan, dan menandai kontradiksi. AI tidak menyetujui, tidak mengirim, tidak memutuskan.",
                "Every AI output goes through a strict schema. It must cite evidence, separate fact from inference, and flag contradictions. AI does not approve, send, or decide.",
              )}
            </p>
            <div className="mt-7 flex flex-wrap gap-2 font-mono text-[10px] uppercase tracking-[0.14em] text-muted-foreground">
              {[
                { id: "Fakta teramati", en: "Observed facts" },
                { id: "Dugaan", en: "Inference" },
                { id: "Kontradiksi", en: "Contradictions" },
                { id: "Yang hilang", en: "Missing" },
              ].map((tag) => (
                <span key={tag.en} className="border border-border px-2.5 py-1">{pick(lang, tag.id, tag.en)}</span>
              ))}
            </div>
          </div>
          <Reveal delay={90} className="lg:col-span-6">
            <div className="relative border border-foreground bg-card p-5">
              <span className="stamp absolute right-4 top-4">{L("Perlu review", "Needs review")}</span>
              <div className="font-mono text-[9px] uppercase tracking-[0.2em] text-muted-foreground">{L("Hasil triage", "Triage result")}</div>
              <div className="mt-4 space-y-3 text-sm">
                <div className="border-l-2 border-foreground pl-3">
                  <div className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted-foreground">{L("Fakta teramati", "Observed fact")}</div>
                  <p className="mt-1">{L("Halaman menawarkan bonus deposit dan taruhan langsung.", "The page offers deposit bonuses and direct betting.")} <span className="font-mono text-[10px] text-accent">[ev_3f]</span></p>
                </div>
                <div className="border-l-2 border-warning pl-3">
                  <div className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted-foreground">{L("Kontradiksi", "Contradiction")}</div>
                  <p className="mt-1">{L("Sebagian teks menyebut situs berita. Perlu cek manual.", "Part of the text calls it a news site. Check manually.")}</p>
                </div>
                <div className="border-l-2 border-danger pl-3">
                  <div className="font-mono text-[9px] uppercase tracking-[0.16em] text-danger">{L("Bukan putusan hukum", "Not a legal determination")}</div>
                  <p className="mt-1 text-muted-foreground">not_a_legal_determination: true</p>
                </div>
              </div>
            </div>
          </Reveal>
        </div>
      </section>

      <section className="mx-auto max-w-[1240px] px-5 py-16">
        <div className="grid gap-px border border-border bg-border sm:grid-cols-2 lg:grid-cols-4">
          {[
            { v: "0", id: "Tanpa auto-submit", en: "No auto-submit" },
            { v: "3", id: "Lapis proteksi", en: "Protection layers" },
            { v: "SHA-256", id: "Integritas bukti", en: "Evidence integrity" },
            { v: "100%", id: "Keputusan manusia", en: "Human decisions" },
          ].map((m, i) => (
            <Reveal key={m.en} delay={i * 60}>
              <div className="h-full bg-card p-6">
                <div className="font-display text-4xl font-semibold tracking-tight">{m.v}</div>
                <div className="mt-2 font-mono text-[10px] uppercase tracking-[0.16em] text-muted-foreground">{pick(lang, m.id, m.en)}</div>
              </div>
            </Reveal>
          ))}
        </div>
      </section>

      <section className="px-5 pb-20">
        <Reveal>
          <div className="mx-auto max-w-[1240px] border border-foreground bg-foreground px-6 py-14 text-background sm:px-12">
            <div className="grid items-end gap-8 lg:grid-cols-12">
              <div className="lg:col-span-8">
                <Kicker inverse>{L("Mulai", "Start")}</Kicker>
                <h2 className="mt-4 font-display text-3xl font-semibold leading-tight sm:text-5xl">
                  {L("Mulai dari satu mesin, bukan satu URL.", "Start with a machine, not a URL.")}
                </h2>
                <p className="mt-4 max-w-lg text-sm leading-relaxed text-background/65">
                  {L(
                    "Masuk, jalankan discovery, lalu baca bukti yang terkumpul. Poin hanya dihitung dari entri yang dinyatakan VALID oleh panitia.",
                    "Sign in, run discovery, then read the evidence it collected. Points count only for entries the organizer marks VALID.",
                  )}
                </p>
              </div>
              <div className="flex flex-wrap gap-3 lg:col-span-4 lg:justify-end">
                <Link href="/login" className="inline-flex items-center gap-3 border border-accent bg-accent px-6 py-3 font-mono text-[11px] uppercase tracking-[0.18em] text-white transition-colors hover:border-background hover:bg-background hover:text-foreground">
                  {L("Masuk ke Platform", "Sign in to the platform")} <ArrowRight className="h-4 w-4" />
                </Link>
              </div>
            </div>
          </div>
        </Reveal>
      </section>

      <footer className="border-t border-foreground/80">
        <div className="mx-auto grid max-w-[1240px] gap-10 px-5 py-12 md:grid-cols-[1.4fr_1fr_1fr_1fr]">
          <div>
            <div className="flex items-center gap-3">
              <span className="grid h-8 w-8 place-items-center bg-foreground text-background"><Mark /></span>
              <span className="font-display text-lg font-bold">CidukDewa</span>
            </div>
            <p className="mt-4 max-w-xs text-sm leading-relaxed text-muted-foreground">
              {L(
                "Mesin discovery untuk web ilegal Indonesia. Menemukan lebih luas, memeriksa lebih aman, memutuskan dengan bukti.",
                "A discovery engine for illegal websites in Indonesia. Search wider, inspect safer, decide with evidence.",
              )}
            </p>
          </div>
          {[
            {
              h: { id: "Produk", en: "Product" },
              items: [
                { id: "Discovery engine", en: "Discovery engine" },
                { id: "Candidate explorer", en: "Candidate explorer" },
                { id: "Review workspace", en: "Review workspace" },
                { id: "Submission queue", en: "Submission queue" },
              ],
            },
            {
              h: { id: "Prinsip", en: "Principles" },
              items: [
                { id: "Tanpa auto-submit", en: "No auto-submit" },
                { id: "Evidence-first", en: "Evidence-first" },
                { id: "SSRF-safe", en: "SSRF-safe" },
                { id: "Audit trail", en: "Audit trail" },
              ],
            },
            {
              h: { id: "Sumber", en: "Sources" },
              items: [
                { id: "URLhaus", en: "URLhaus" },
                { id: "OpenPhish", en: "OpenPhish" },
                { id: "Search API", en: "Search API" },
                { id: "Seed crawler", en: "Seed crawler" },
              ],
            },
          ].map((col) => (
            <div key={col.h.en}>
              <div className="font-mono text-[10px] uppercase tracking-[0.2em] text-muted-foreground">{pick(lang, col.h.id, col.h.en)}</div>
              <ul className="mt-3 space-y-2 text-sm text-muted-foreground">
                {col.items.map((it) => <li key={it.en}>{pick(lang, it.id, it.en)}</li>)}
              </ul>
            </div>
          ))}
        </div>
        <div className="border-t border-border">
          <div className="mx-auto flex max-w-[1240px] flex-col gap-2 px-5 py-5 font-mono text-[10px] uppercase tracking-[0.14em] text-muted-foreground sm:flex-row sm:items-center sm:justify-between">
            <span>{L("© 2026 CidukDewa · Hackathon Berantas Web Ilegal", "© 2026 CidukDewa · Hackathon: Fighting Illegal Websites in Indonesia")}</span>
            <span>{L("AI alat bantu investigasi, bukan putusan hukum", "AI is an investigative aid, not a legal ruling")}</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
