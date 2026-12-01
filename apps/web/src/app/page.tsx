"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, ArrowUpRight, Check, Menu, X } from "lucide-react";
import { cn } from "@/lib/utils";

const NAV = [
  { label: "Cara kerja", href: "#cara-kerja" },
  { label: "Discovery", href: "#discovery" },
  { label: "Keamanan", href: "#keamanan" },
  { label: "AI", href: "#ai" },
];

const SOURCES = [
  "URLhaus",
  "OpenPhish",
  "Pencarian terarah",
  "Seed crawler",
  "CSV manual",
  "OJK warnings",
  "RDAP",
  "Passive DNS",
];

const STEPS = [
  {
    n: "01",
    title: "Sisir sinyal",
    body: "Mesin membaca feed publik, hasil pencarian terarah, dan tautan dari seed yang Anda tentukan.",
  },
  {
    n: "02",
    title: "Inspeksi aman",
    body: "GET pasif ke halaman publik. SSRF dicek di setiap request dan setiap redirect.",
  },
  {
    n: "03",
    title: "Kumpulkan bukti",
    body: "Teks dan metadata dibatasi. Hash SHA-256 disimpan. AI merangkum fakta dan celahnya.",
  },
  {
    n: "04",
    title: "Putuskan",
    body: "Analis membaca bukti, menulis alasan, lalu memilih setuju, tolak, atau minta bukti tambahan.",
  },
];

const SAFETY = [
  "Loopback, private, link-local, metadata, dan reserved diblokir. IPv4 dan IPv6.",
  "Resolusi DNS diperiksa ulang sebelum request dan sesudah redirect.",
  "Redirect, timeout, total waktu, dan ukuran respons dibatasi.",
  "Tanpa form, login, download, atau transaksi.",
  "Evidence disimpan privat dengan hash SHA-256.",
  "AI tidak pernah menyetujui atau mengirim laporan.",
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
  const [open, setOpen] = useState(false);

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

      {/* top meta line */}
      <div className="border-b border-border">
        <div className="mx-auto flex max-w-[1240px] items-center justify-between px-5 py-2 font-mono text-[10px] uppercase tracking-[0.2em] text-muted-foreground">
          <span>OSINT / CTI · Indonesia</span>
          <span className="hidden sm:block">Berkas no. CD-0001</span>
          <span>Human in the loop</span>
        </div>
      </div>

      {/* header */}
      <header className="sticky top-0 z-40 border-b border-foreground/80 bg-background/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-[1240px] items-center justify-between px-5">
          <Link href="/" className="flex items-center gap-3">
            <span className="grid h-8 w-8 place-items-center bg-foreground text-background">
              <Mark />
            </span>
            <span className="font-display text-lg font-bold tracking-tight">CidukDewa</span>
            <span className="hidden font-mono text-[9px] uppercase tracking-[0.2em] text-muted-foreground sm:block">
              Mesin discovery
            </span>
          </Link>

          <nav className="hidden items-center gap-7 md:flex">
            {NAV.map((item) => (
              <a key={item.href} href={item.href} className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground transition-colors hover:text-foreground">
                {item.label}
              </a>
            ))}
          </nav>

          <div className="hidden items-center gap-4 md:flex">
            <Link href="/login" className="font-mono text-[10px] uppercase tracking-[0.18em] underline underline-offset-4 hover:text-accent">
              Masuk
            </Link>
            <Link href="/dashboard" className="inline-flex items-center gap-2 border border-foreground bg-foreground px-4 py-2 font-mono text-[10px] uppercase tracking-[0.18em] text-background transition-colors hover:border-accent hover:bg-accent">
              Buka Platform <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            aria-label={open ? "Tutup menu" : "Buka menu"}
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
                  {item.label}
                </a>
              ))}
              <Link href="/login" className="mt-2 border border-foreground px-4 py-2 text-center font-mono text-[10px] uppercase tracking-[0.18em]">
                Masuk
              </Link>
            </div>
          </div>
        )}
      </header>

      {/* hero */}
      <section className="relative mx-auto max-w-[1240px] px-5 pb-16 pt-12 sm:pt-16 lg:pb-24">
        <div className="grid gap-14 lg:grid-cols-12">
          <div className="lg:col-span-7">
            <Reveal>
              <Kicker>01 / Discovery engine</Kicker>
            </Reveal>
            <Reveal delay={70}>
              <h1 className="mt-6 font-display text-[clamp(3rem,8vw,6.5rem)] font-semibold leading-[0.9] tracking-[-0.04em] text-balance">
                Mesin yang mencari.
                <br />
                <span className="italic text-accent">Anda</span> yang memutuskan.
              </h1>
            </Reveal>
            <Reveal delay={140}>
              <p className="mt-7 max-w-xl text-base leading-relaxed text-muted-foreground">
                CidukDewa menyisir feed publik, hasil pencarian terarah, dan tautan dari seed.
                Kandidat masuk, inspeksi berjalan sendiri, lalu Anda membaca bukti dan memutuskan.
              </p>
            </Reveal>
            <Reveal delay={210}>
              <div className="mt-9 flex flex-wrap items-center gap-4">
                <Link href="/dashboard" className="group inline-flex items-center gap-3 border border-foreground bg-foreground px-6 py-3 font-mono text-[11px] uppercase tracking-[0.18em] text-background transition-colors hover:border-accent hover:bg-accent">
                  Buka Discovery Engine
                  <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
                </Link>
                <a href="#cara-kerja" className="font-mono text-[11px] uppercase tracking-[0.18em] underline underline-offset-4 hover:text-accent">
                  Lihat cara kerja
                </a>
              </div>
            </Reveal>
            <Reveal delay={280}>
              <div className="mt-10 grid max-w-lg grid-cols-3 gap-4 border-t border-foreground/25 pt-4 font-mono text-[10px] uppercase tracking-[0.14em] text-muted-foreground">
                <span>Tanpa auto-submit</span>
                <span>Bukti SHA-256</span>
                <span>Review manusia</span>
              </div>
            </Reveal>
          </div>

          {/* dossier card */}
          <Reveal delay={160} className="lg:col-span-5">
            <div className="relative">
              <div className="absolute -left-3 -top-3 h-full w-full border border-foreground/20" />
              <div className="relative border border-foreground bg-card p-5">
                <div className="flex items-start justify-between border-b border-foreground/20 pb-4">
                  <div>
                    <div className="font-mono text-[9px] uppercase tracking-[0.2em] text-muted-foreground">Berkas / CD-0001</div>
                    <div className="mt-1 font-display text-lg font-semibold">Kandidat otomatis</div>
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
                  <div className="flex justify-between"><span>sumber</span><span className="text-foreground">urlhaus, openphish, search</span></div>
                  <div className="flex justify-between"><span>domain .id</span><span className="text-foreground">42 kandidat</span></div>
                  <div className="flex justify-between"><span>inspeksi</span><span className="text-foreground">18 selesai</span></div>
                  <div className="flex items-center justify-between"><span>redaksi</span><span className="flex gap-1"><i className="redact w-8" /><i className="redact w-5" /><i className="redact w-10" /></span></div>
                </div>

                <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-foreground/20 pt-3 font-mono text-[9px] uppercase tracking-[0.12em] text-muted-foreground">
                  <span className="bg-foreground px-2 py-1 text-background">ditemukan</span>
                  <span>→</span>
                  <span className="bg-foreground px-2 py-1 text-background">diinspeksi</span>
                  <span>→</span>
                  <span className="border border-accent px-2 py-1 text-accent">perlu review</span>
                </div>
              </div>
            </div>
          </Reveal>
        </div>
      </section>

      {/* statement */}
      <section className="border-y border-foreground/80">
        <div className="mx-auto grid max-w-[1240px] gap-8 px-5 py-12 lg:grid-cols-12 lg:py-16">
          <Reveal className="lg:col-span-7">
            <p className="font-display text-3xl font-medium leading-tight sm:text-4xl">
              Kalau analis harus mengetik satu per satu, alat ini cuma formulir.
            </p>
          </Reveal>
          <Reveal delay={90} className="lg:col-span-5">
            <p className="text-sm leading-relaxed text-muted-foreground">
              Tugas mesin adalah menyisir sinyal. Tugas Anda menilai bukti. CidukDewa memisahkan
              keduanya supaya pekerjaan tetap jujur dan bisa diaudit.
            </p>
          </Reveal>
        </div>
      </section>

      {/* marquee */}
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

      {/* steps */}
      <section id="cara-kerja" className="mx-auto max-w-[1240px] scroll-mt-24 px-5 py-16">
        <Reveal>
          <Kicker>Cara kerja</Kicker>
          <h2 className="mt-4 max-w-2xl font-display text-3xl font-semibold leading-tight sm:text-5xl">
            Empat langkah, satu rantai bukti.
          </h2>
        </Reveal>
        <div className="mt-10 grid gap-px border border-border bg-border sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((step, i) => (
            <Reveal key={step.n} delay={i * 70}>
              <div className="h-full bg-card p-6">
                <div className="font-mono text-[10px] uppercase tracking-[0.2em] text-accent">{step.n}</div>
                <h3 className="mt-6 font-display text-xl font-semibold">{step.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{step.body}</p>
              </div>
            </Reveal>
          ))}
        </div>
      </section>

      {/* discovery engine (black) */}
      <section id="discovery" className="scroll-mt-24 bg-foreground text-background">
        <div className="mx-auto grid max-w-[1240px] gap-12 px-5 py-16 lg:grid-cols-12 lg:py-20">
          <div className="lg:col-span-6">
            <Kicker inverse>Discovery engine</Kicker>
            <h2 className="mt-4 font-display text-3xl font-semibold leading-tight text-background sm:text-5xl">
              Anda tidak lagi mengetik URL satu per satu.
            </h2>
            <p className="mt-5 max-w-lg text-sm leading-relaxed text-background/65">
              Nyalakan adapter, tentukan kata kunci dan TLD, lalu biarkan mesin bekerja. Setiap
              kandidat membawa asal-usulnya: feed mana, query apa, atau seed mana yang menemukannya.
            </p>
            <div className="mt-8 space-y-3">
              {["URLhaus", "OpenPhish", "Pencarian terarah", "Seed crawler"].map((adapter) => (
                <div key={adapter} className="flex items-center justify-between border-b border-background/15 pb-3 font-mono text-[11px] uppercase tracking-[0.14em]">
                  <span>{adapter}</span>
                  <span className="flex items-center gap-2 text-background/60">
                    <Check className="h-3.5 w-3.5 text-accent" /> aktif
                  </span>
                </div>
              ))}
            </div>
            <Link href="/dashboard" className="group mt-8 inline-flex items-center gap-3 border border-accent bg-accent px-6 py-3 font-mono text-[11px] uppercase tracking-[0.18em] text-white transition-colors hover:border-background hover:bg-background hover:text-foreground">
              Buka Discovery Engine <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
            </Link>
          </div>

          <Reveal delay={100} className="lg:col-span-6">
            <div className="border border-background/20 bg-[#101010] p-5">
              <div className="flex items-center justify-between border-b border-background/15 pb-3 font-mono text-[9px] uppercase tracking-[0.2em] text-background/50">
                <span>run / scan</span>
                <span className="text-accent">live</span>
              </div>
              <div className="mt-4 space-y-2 font-mono text-[11px] leading-relaxed text-background/75">
                <p><span className="text-accent">$</span> fetch urlhaus ......... 312</p>
                <p><span className="text-accent">$</span> filter .id ............ 24</p>
                <p><span className="text-accent">$</span> fetch openphish ....... 88</p>
                <p><span className="text-accent">$</span> filter keyword ........ 17</p>
                <p><span className="text-accent">$</span> create candidates ..... 12</p>
                <p><span className="text-accent">$</span> inspect ............... 5</p>
                <p><span className="text-accent">$</span> review queue .......... 5</p>
                <div className="mt-4 border-t border-background/15 pt-3 text-background/45">
                  <p>adapter gagal: 0</p>
                  <p>duplikat: 19</p>
                  <p className="text-accent">status: selesai</p>
                </div>
              </div>
            </div>
          </Reveal>
        </div>
      </section>

      {/* safety */}
      <section id="keamanan" className="mx-auto max-w-[1240px] scroll-mt-24 px-5 py-16">
        <div className="grid gap-12 lg:grid-cols-12">
          <div className="lg:col-span-6">
            <Kicker>Keamanan</Kicker>
            <h2 className="mt-4 font-display text-3xl font-semibold leading-tight sm:text-5xl">
              Inspeksi tanpa merusak apa pun.
            </h2>
            <ul className="mt-7 space-y-3">
              {SAFETY.map((item) => (
                <li key={item} className="flex gap-3 text-sm leading-relaxed text-muted-foreground">
                  <span className="mt-2 h-1.5 w-1.5 flex-none bg-accent" />
                  {item}
                </li>
              ))}
            </ul>
          </div>
          <Reveal delay={90} className="lg:col-span-6">
            <div className="border border-foreground bg-[#0d0d0d] p-5 text-background">
              <div className="flex items-center justify-between border-b border-background/15 pb-3 font-mono text-[9px] uppercase tracking-[0.2em] text-background/50">
                <span>worker / guard</span>
                <span className="text-accent">active</span>
              </div>
              <div className="mt-4 space-y-2 font-mono text-[11px] leading-relaxed">
                <p className="text-background/70"><span className="text-accent">$</span> resolve target.example</p>
                <p className="text-background/45">  → 10.0.0.7 (private)</p>
                <p className="text-red-400">  ✕ blocked: private range</p>
                <p className="mt-3 text-background/70"><span className="text-accent">$</span> follow redirect #2</p>
                <p className="text-background/45">  → 169.254.169.254</p>
                <p className="text-red-400">  ✕ blocked: cloud metadata</p>
                <p className="mt-3 text-background/70"><span className="text-accent">$</span> seal evidence</p>
                <p className="text-green-400">  ✓ sha256:9f2c...a17b</p>
                <p className="text-green-400">  ✓ tiga lapis lolos</p>
              </div>
            </div>
          </Reveal>
        </div>
      </section>

      {/* ai */}
      <section id="ai" className="border-y border-foreground/80">
        <div className="mx-auto grid max-w-[1240px] gap-12 px-5 py-16 lg:grid-cols-12 lg:py-20">
          <div className="lg:col-span-6">
            <Kicker>AI / manusia</Kicker>
            <h2 className="mt-4 font-display text-3xl font-semibold leading-tight sm:text-5xl">
              AI merangkum. Anda menilai.
            </h2>
            <p className="mt-5 max-w-lg text-sm leading-relaxed text-muted-foreground">
              Setiap keluaran AI masuk ke skema ketat. Ia wajib menyebut bukti, memisahkan fakta dari
              dugaan, dan menandai kontradiksi. AI tidak menyetujui, tidak mengirim, tidak memutuskan.
            </p>
            <div className="mt-7 flex flex-wrap gap-2 font-mono text-[10px] uppercase tracking-[0.14em] text-muted-foreground">
              {["Fakta teramati", "Dugaan", "Kontradiksi", "Yang hilang"].map((t) => (
                <span key={t} className="border border-border px-2.5 py-1">{t}</span>
              ))}
            </div>
          </div>
          <Reveal delay={90} className="lg:col-span-6">
            <div className="relative border border-foreground bg-card p-5">
              <span className="stamp absolute right-4 top-4">Perlu review</span>
              <div className="font-mono text-[9px] uppercase tracking-[0.2em] text-muted-foreground">Hasil triage</div>
              <div className="mt-4 space-y-3 text-sm">
                <div className="border-l-2 border-foreground pl-3">
                  <div className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted-foreground">Fakta teramati</div>
                  <p className="mt-1">Halaman menawarkan bonus deposit dan taruhan langsung. <span className="font-mono text-[10px] text-accent">[ev_3f]</span></p>
                </div>
                <div className="border-l-2 border-warning pl-3">
                  <div className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted-foreground">Kontradiksi</div>
                  <p className="mt-1">Sebagian teks menyebut situs berita. Perlu cek manual.</p>
                </div>
                <div className="border-l-2 border-danger pl-3">
                  <div className="font-mono text-[9px] uppercase tracking-[0.16em] text-danger">Bukan putusan hukum</div>
                  <p className="mt-1 text-muted-foreground">not_a_legal_determination: true</p>
                </div>
              </div>
            </div>
          </Reveal>
        </div>
      </section>

      {/* metrics */}
      <section className="mx-auto max-w-[1240px] px-5 py-16">
        <div className="grid gap-px border border-border bg-border sm:grid-cols-2 lg:grid-cols-4">
          {[
            { v: "0", l: "Auto-submit" },
            { v: "3", l: "Lapis proteksi" },
            { v: "SHA-256", l: "Integritas bukti" },
            { v: "100%", l: "Keputusan manusia" },
          ].map((m, i) => (
            <Reveal key={m.l} delay={i * 60}>
              <div className="h-full bg-card p-6">
                <div className="font-display text-4xl font-semibold tracking-tight">{m.v}</div>
                <div className="mt-2 font-mono text-[10px] uppercase tracking-[0.16em] text-muted-foreground">{m.l}</div>
              </div>
            </Reveal>
          ))}
        </div>
      </section>

      {/* CTA */}
      <section className="px-5 pb-20">
        <Reveal>
          <div className="mx-auto max-w-[1240px] border border-foreground bg-foreground px-6 py-14 text-background sm:px-12">
            <div className="grid items-end gap-8 lg:grid-cols-12">
              <div className="lg:col-span-8">
                <Kicker inverse>Mulai</Kicker>
                <h2 className="mt-4 font-display text-3xl font-semibold leading-tight sm:text-5xl">
                  Mulai dari satu mesin, bukan satu URL.
                </h2>
                <p className="mt-4 max-w-lg text-sm leading-relaxed text-background/65">
                  Masuk, jalankan discovery, lalu baca bukti yang terkumpul. Poin hanya dihitung dari
                  entri yang dinyatakan VALID oleh panitia.
                </p>
              </div>
              <div className="flex flex-wrap gap-3 lg:col-span-4 lg:justify-end">
                <Link href="/login" className="inline-flex items-center gap-3 border border-accent bg-accent px-6 py-3 font-mono text-[11px] uppercase tracking-[0.18em] text-white transition-colors hover:border-background hover:bg-background hover:text-foreground">
                  Masuk ke Platform <ArrowRight className="h-4 w-4" />
                </Link>
              </div>
            </div>
          </div>
        </Reveal>
      </section>

      {/* footer */}
      <footer className="border-t border-foreground/80">
        <div className="mx-auto grid max-w-[1240px] gap-10 px-5 py-12 md:grid-cols-[1.4fr_1fr_1fr_1fr]">
          <div>
            <div className="flex items-center gap-3">
              <span className="grid h-8 w-8 place-items-center bg-foreground text-background"><Mark /></span>
              <span className="font-display text-lg font-bold">CidukDewa</span>
            </div>
            <p className="mt-4 max-w-xs text-sm leading-relaxed text-muted-foreground">
              Mesin discovery untuk web ilegal Indonesia. Menemukan lebih luas, memeriksa lebih aman,
              memutuskan dengan bukti.
            </p>
          </div>
          {[
            { h: "Produk", items: ["Discovery engine", "Candidate explorer", "Review workspace", "Submission queue"] },
            { h: "Prinsip", items: ["Tanpa auto-submit", "Evidence-first", "SSRF-safe", "Audit trail"] },
            { h: "Sumber", items: ["URLhaus", "OpenPhish", "Search API", "Seed crawler"] },
          ].map((col) => (
            <div key={col.h}>
              <div className="font-mono text-[10px] uppercase tracking-[0.2em] text-muted-foreground">{col.h}</div>
              <ul className="mt-3 space-y-2 text-sm text-muted-foreground">
                {col.items.map((it) => <li key={it}>{it}</li>)}
              </ul>
            </div>
          ))}
        </div>
        <div className="border-t border-border">
          <div className="mx-auto flex max-w-[1240px] flex-col gap-2 px-5 py-5 font-mono text-[10px] uppercase tracking-[0.14em] text-muted-foreground sm:flex-row sm:items-center sm:justify-between">
            <span>© {new Date().getFullYear()} CidukDewa · Hackathon Berantas Web Ilegal</span>
            <span>AI alat bantu investigasi, bukan putusan hukum</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
