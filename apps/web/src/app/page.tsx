"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Check,
  ChevronRight,
  Cpu,
  Fingerprint,
  Globe,
  Lock,
  Menu,
  Radar,
  ScanSearch,
  Scale,
  Send,
  ShieldCheck,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";

const NAV = [
  { label: "Platform", href: "#platform" },
  { label: "Alur Kerja", href: "#workflow" },
  { label: "Keamanan", href: "#safety" },
  { label: "Intelligence", href: "#ai" },
];

const SOURCES = [
  "OJK Warnings",
  "URLhaus",
  "OpenPhish",
  "urlscan.io",
  "Aduan Konten",
  "RDAP",
  "Passive DNS",
  "Manual CSV",
];

const FEATURES = [
  {
    icon: Radar,
    title: "Discovery yang luas",
    desc: "Input manual, import CSV, dan registry sumber dengan provenance yang jelas untuk setiap kandidat.",
    span: "lg:col-span-2",
    accent: "cyan",
  },
  {
    icon: ScanSearch,
    title: "Inspeksi publik & pasif",
    desc: "GET-only, bounded, tanpa form, login, atau download. Metadata dan teks dibatasi, bukan penjelajahan bebas.",
    span: "",
    accent: "amber",
  },
  {
    icon: Fingerprint,
    title: "Evidence ledger",
    desc: "Setiap artefak disegel SHA-256, disimpan privat, dan hanya bisa diakses lewat rute terautentikasi.",
    span: "",
    accent: "cyan",
  },
  {
    icon: Cpu,
    title: "AI triage terstruktur",
    desc: "Keluaran skema ketat, wajib sitasi evidence, dan selalu bertanda not-a-legal-determination.",
    span: "lg:col-span-2",
    accent: "amber",
  },
  {
    icon: Users,
    title: "Gerbang review manusia",
    desc: "Tidak ada auto-approve. Keputusan butuh alasan dan jejak audit.",
    span: "",
    accent: "cyan",
  },
  {
    icon: Send,
    title: "Siap kontes",
    desc: "Normalisasi URL sesuai aturan panitia, cek duplikat internal, dan antrean submit yang rapi.",
    span: "",
    accent: "amber",
  },
];

const STEPS = [
  { icon: Radar, title: "Discover", desc: "Kumpulkan kandidat dari sumber resmi dan feed." },
  { icon: ScanSearch, title: "Inspect", desc: "Observasi publik yang aman dan terbatas." },
  { icon: Cpu, title: "Analyze", desc: "AI menyusun fakta, kontradiksi, dan ketidakpastian." },
  { icon: Users, title: "Review", desc: "Analis memutuskan dengan alasan dan bukti." },
  { icon: Send, title: "Submit", desc: "URL dinormalisasi lalu dimasukkan ke antrean." },
  { icon: Activity, title: "Track", desc: "Pantau status organizer dan hitung poin VALID." },
];

const SAFETY = [
  "Blocking loopback, private, link-local, metadata, dan reserved (IPv4 & IPv6)",
  "DNS diperiksa ulang di setiap request dan setiap redirect",
  "Redirect, timeout, total navigation time, dan bytes dibatasi",
  "Tanpa form, login, download, transaksi, atau interaksi akun",
  "Evidence privat dengan hash SHA-256 dan path traversal guard",
  "AI tidak pernah menyetujui atau submit otomatis",
];

function Mark({ className }: { className?: string }) {
  return (
    <span className={cn("relative grid place-items-center rounded-xl", className)}>
      <svg viewBox="0 0 32 32" className="h-6 w-6" fill="none" aria-hidden="true">
        <circle cx="16" cy="16" r="11" stroke="currentColor" strokeWidth="1.4" opacity="0.55" />
        <circle cx="16" cy="16" r="6" stroke="currentColor" strokeWidth="1.4" opacity="0.85" />
        <path d="M16 3v6M16 23v6M3 16h6M23 16h6" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
        <circle cx="16" cy="16" r="2.2" fill="currentColor" />
        <circle cx="23.5" cy="10" r="1.6" fill="currentColor" />
      </svg>
    </span>
  );
}

function SectionLabel({ children }: { children: React.ReactNode }) {
  return (
    <div className="mb-4 flex items-center gap-3">
      <span className="h-px w-8 bg-accent/60" />
      <span className="font-mono text-[11px] uppercase tracking-[0.28em] text-accent">{children}</span>
    </div>
  );
}

function Reveal({
  children,
  delay = 0,
  className,
}: {
  children: React.ReactNode;
  delay?: number;
  className?: string;
}) {
  return (
    <div className={cn("reveal", className)} style={{ transitionDelay: `${delay}ms` }}>
      {children}
    </div>
  );
}

export default function LandingPage() {
  const [menuOpen, setMenuOpen] = useState(false);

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
      { threshold: 0.12, rootMargin: "0px 0px -8% 0px" },
    );
    els.forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, []);

  return (
    <div className="relative min-h-screen overflow-x-hidden">
      {/* ambient background */}
      <div className="pointer-events-none fixed inset-0 -z-10">
        <div className="absolute inset-0 grid-bg opacity-60" />
        <div
          className="absolute -left-32 top-[-10%] h-[520px] w-[520px] rounded-full blur-2xl"
          style={{ background: "radial-gradient(circle, hsl(186 96% 55% / 0.18), transparent 65%)" }}
        />
        <div
          className="absolute right-[-12%] top-[18%] h-[560px] w-[560px] rounded-full blur-3xl"
          style={{ background: "radial-gradient(circle, hsl(40 100% 58% / 0.14), transparent 62%)" }}
        />
        <div className="absolute inset-0 noise" />
      </div>

      {/* nav */}
      <header className="sticky top-0 z-40 border-b border-border/60 bg-background/70 backdrop-blur-xl">
        <div className="mx-auto flex h-16 w-full max-w-7xl items-center justify-between px-5">
          <Link href="/" className="group flex items-center gap-3" aria-label="CidukDewa beranda">
            <span className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-accent to-[hsl(190_90%_32%)] text-[hsl(190_90%_8%)] shadow-glow">
              <Mark />
            </span>
            <span className="leading-tight">
              <span className="block font-display text-base font-bold tracking-tight">CidukDewa</span>
              <span className="block font-mono text-[9px] uppercase tracking-[0.24em] text-muted-foreground">
                OSINT / CTI
              </span>
            </span>
          </Link>

          <nav className="hidden items-center gap-1 md:flex">
            {NAV.map((item) => (
              <a
                key={item.href}
                href={item.href}
                className="rounded-md px-3 py-2 text-sm text-muted-foreground transition-colors hover:bg-card hover:text-foreground"
              >
                {item.label}
              </a>
            ))}
          </nav>

          <div className="hidden items-center gap-2 md:flex">
            <Link
              href="/login"
              className="rounded-md px-3 py-2 text-sm font-medium text-muted-foreground transition-colors hover:text-foreground"
            >
              Masuk
            </Link>
            <Link
              href="/dashboard"
              className="group inline-flex items-center gap-2 rounded-md bg-accent px-4 py-2 text-sm font-semibold text-[hsl(190_90%_8%)] transition-all hover:brightness-110"
            >
              Mulai Investigasi
              <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
            </Link>
          </div>

          <button
            type="button"
            onClick={() => setMenuOpen((v) => !v)}
            aria-label={menuOpen ? "Tutup menu" : "Buka menu"}
            aria-expanded={menuOpen}
            className="grid h-9 w-9 place-items-center rounded-md border border-border text-foreground md:hidden"
          >
            {menuOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>

        {menuOpen && (
          <div className="border-t border-border/60 bg-background/95 px-5 py-4 md:hidden">
            <div className="flex flex-col gap-1">
              {NAV.map((item) => (
                <a
                  key={item.href}
                  href={item.href}
                  onClick={() => setMenuOpen(false)}
                  className="rounded-md px-3 py-2.5 text-sm text-muted-foreground hover:bg-card hover:text-foreground"
                >
                  {item.label}
                </a>
              ))}
              <div className="mt-2 flex gap-2">
                <Link href="/login" className="flex-1 rounded-md border border-border px-3 py-2 text-center text-sm font-medium">
                  Masuk
                </Link>
                <Link href="/dashboard" className="flex-1 rounded-md bg-accent px-3 py-2 text-center text-sm font-semibold text-[hsl(190_90%_8%)]">
                  Mulai
                </Link>
              </div>
            </div>
          </div>
        )}
      </header>

      {/* hero */}
      <section className="relative mx-auto w-full max-w-7xl px-5 pb-16 pt-14 sm:pt-20 lg:pb-24">
        <div className="grid items-center gap-14 lg:grid-cols-[1.05fr_0.95fr]">
          <div>
            <Reveal>
              <div className="inline-flex items-center gap-2 rounded-full border border-accent/30 bg-accent/5 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.22em] text-accent">
                <span className="relative flex h-2 w-2">
                  <span className="absolute inline-flex h-full w-full rounded-full bg-accent/70 animate-pulse-ring" />
                  <span className="relative inline-flex h-2 w-2 rounded-full bg-accent" />
                </span>
                OSINT × Cyber Threat Intelligence
              </div>
            </Reveal>

            <Reveal delay={80}>
              <h1 className="mt-6 font-display text-[clamp(2.6rem,6vw,5rem)] font-bold leading-[0.94] tracking-[-0.03em] text-balance">
                Temukan yang
                <br className="hidden sm:block" /> tersembunyi.
                <br />
                <span className="text-gradient">Buktikan</span> yang nyata.
              </h1>
            </Reveal>

            <Reveal delay={160}>
              <p className="mt-6 max-w-xl text-[15px] leading-relaxed text-muted-foreground sm:text-base">
                CidukDewa mengubah pencarian situs mencurigakan menjadi alur intelijen yang rapi:
                discovery yang luas, inspeksi publik yang aman, bukti yang tersegel, AI sebagai
                analis, dan keputusan akhir tetap di tangan manusia.
              </p>
            </Reveal>

            <Reveal delay={240}>
              <div className="mt-8 flex flex-wrap items-center gap-3">
                <Link
                  href="/dashboard"
                  className="group inline-flex items-center gap-2 rounded-md bg-accent px-5 py-3 text-sm font-semibold text-[hsl(190_90%_8%)] transition-all hover:brightness-110"
                >
                  Mulai Investigasi
                  <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
                </Link>
                <a
                  href="#workflow"
                  className="inline-flex items-center gap-2 rounded-md border border-border bg-card/60 px-5 py-3 text-sm font-medium text-foreground transition-colors hover:bg-card"
                >
                  Lihat Alur Kerja
                  <ChevronRight className="h-4 w-4" />
                </a>
              </div>
            </Reveal>

            <Reveal delay={320}>
              <div className="mt-8 flex flex-wrap items-center gap-x-5 gap-y-2 font-mono text-[11px] text-muted-foreground">
                <span className="inline-flex items-center gap-1.5"><ShieldCheck className="h-3.5 w-3.5 text-success" /> SSRF-safe by design</span>
                <span className="inline-flex items-center gap-1.5"><Lock className="h-3.5 w-3.5 text-accent" /> Evidence sealed</span>
                <span className="inline-flex items-center gap-1.5"><Users className="h-3.5 w-3.5 text-warning" /> Human-in-the-loop</span>
              </div>
            </Reveal>
          </div>

          {/* console */}
          <Reveal delay={200} className="relative">
            <div
              className="absolute -inset-6 blur-2xl"
              style={{ background: "radial-gradient(circle at 60% 20%, hsl(186 96% 55% / 0.18), transparent 60%)" }}
            />
            <div className="relative card-glass rounded-2xl p-4 shadow-2xl shadow-black/50 scanline">
              <div className="mb-4 flex items-center justify-between">
                <div className="flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-full bg-danger/70" />
                  <span className="h-2.5 w-2.5 rounded-full bg-warning/70" />
                  <span className="h-2.5 w-2.5 rounded-full bg-success/70" />
                </div>
                <span className="font-mono text-[10px] text-muted-foreground">cidukdewa://signal</span>
                <span className="rounded-full border border-warning/30 bg-warning/10 px-2 py-0.5 font-mono text-[9px] uppercase tracking-wider text-warning">
                  Demo Preview
                </span>
              </div>

              <div className="relative mx-auto aspect-square w-full max-w-[400px]">
                <div className="absolute inset-0 rounded-full border border-accent/15" />
                <div className="absolute inset-[12%] rounded-full border border-accent/15" />
                <div className="absolute inset-[26%] rounded-full border border-accent/15" />
                <div className="absolute inset-[40%] rounded-full border border-accent/20" />
                <div className="absolute left-1/2 top-0 h-full w-px -translate-x-1/2 bg-gradient-to-b from-transparent via-accent/15 to-transparent" />
                <div className="absolute top-1/2 left-0 h-px w-full -translate-y-1/2 bg-gradient-to-r from-transparent via-accent/15 to-transparent" />
                <div className="absolute inset-[6%] radar-sweep" />
                <div
                  className="absolute left-1/2 top-1/2 h-2 w-2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-accent"
                  style={{ boxShadow: "0 0 18px 6px hsl(186 96% 55% / 0.35)" }}
                />
                {[
                  { top: "20%", left: "68%" },
                  { top: "62%", left: "78%" },
                  { top: "74%", left: "34%" },
                  { top: "34%", left: "24%" },
                  { top: "48%", left: "58%" },
                ].map((node, i) => (
                  <span
                    key={i}
                    className="absolute h-1.5 w-1.5 rounded-full bg-accent"
                    style={{ top: node.top, left: node.left }}
                  >
                    <span className="absolute inset-0 rounded-full bg-accent animate-pulse-ring" />
                  </span>
                ))}
                <div className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 text-center">
                  <div className="font-mono text-[9px] uppercase tracking-[0.3em] text-muted-foreground">scan</div>
                </div>
              </div>

              <div className="mt-4 grid grid-cols-3 gap-2 border-t border-border/60 pt-4">
                {[
                  { k: "Targets", v: "128" },
                  { k: "Sealed", v: "96%" },
                  { k: "Reviewed", v: "24" },
                ].map((m) => (
                  <div key={m.k} className="rounded-lg border border-border/60 bg-background/40 px-3 py-2">
                    <div className="font-display text-lg font-semibold leading-none">{m.v}</div>
                    <div className="mt-1 font-mono text-[9px] uppercase tracking-wider text-muted-foreground">{m.k}</div>
                  </div>
                ))}
              </div>
            </div>

            {/* floating cards */}
            <div className="absolute -left-6 bottom-16 hidden w-48 animate-float rounded-xl border border-border bg-card/95 p-3 shadow-xl lg:block">
              <div className="flex items-center gap-2 font-mono text-[10px] text-danger">
                <ShieldCheck className="h-3.5 w-3.5" /> SSRF BLOCKED
              </div>
              <p className="mt-1 text-[11px] text-muted-foreground">10.0.0.7 ditolak sebelum request.</p>
            </div>
            <div className="absolute -right-4 top-16 hidden w-52 animate-float-slow rounded-xl border border-border bg-card/95 p-3 shadow-xl lg:block">
              <div className="flex items-center gap-2 font-mono text-[10px] text-accent">
                <Fingerprint className="h-3.5 w-3.5" /> EVIDENCE SEALED
              </div>
              <p className="mt-1 font-mono text-[10px] text-muted-foreground">sha256:9f2c…a17b</p>
            </div>
            <div className="absolute -right-2 bottom-6 hidden w-56 animate-float rounded-xl border border-warning/30 bg-card/95 p-3 shadow-xl lg:block">
              <div className="flex items-center gap-2 font-mono text-[10px] text-warning">
                <Scale className="h-3.5 w-3.5" /> NEEDS_REVIEW
              </div>
              <p className="mt-1 text-[11px] text-muted-foreground">AI tidak menyetujui. Menunggu analis.</p>
            </div>
          </Reveal>
        </div>
      </section>

      {/* marquee */}
      <section className="border-y border-border/60 bg-card/30 py-5">
        <div className="mx-auto mb-3 max-w-7xl px-5">
          <span className="font-mono text-[10px] uppercase tracking-[0.28em] text-muted-foreground">
            Sinyal yang kami baca
          </span>
        </div>
        <div className="marquee">
          <div className="marquee-track">
            {[...SOURCES, ...SOURCES].map((s, i) => (
              <span key={i} className="inline-flex items-center gap-2 font-mono text-sm text-muted-foreground">
                <Globe className="h-3.5 w-3.5 text-accent/60" />
                {s}
              </span>
            ))}
          </div>
        </div>
      </section>

      {/* metrics */}
      <section className="mx-auto w-full max-w-7xl px-5 py-16">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { v: "0", label: "Auto-approval", note: "Keputusan selalu manusia" },
            { v: "3", label: "Lapisan keamanan", note: "App, DNS, egress" },
            { v: "SHA-256", label: "Integritas bukti", note: "Setiap artefak disegel" },
            { v: "6", label: "Tahap alur kerja", note: "Discover → Track" },
          ].map((m, i) => (
            <Reveal key={m.label} delay={i * 70}>
              <div className="group relative overflow-hidden rounded-xl border border-border bg-card/50 p-5 transition-colors hover:border-accent/40">
                <div className="font-display text-3xl font-bold tracking-tight">{m.v}</div>
                <div className="mt-2 text-sm font-medium">{m.label}</div>
                <div className="mt-1 text-xs text-muted-foreground">{m.note}</div>
                <div className="absolute -right-6 -top-6 h-16 w-16 rounded-full bg-accent/10 blur-xl transition-opacity group-hover:opacity-100" />
              </div>
            </Reveal>
          ))}
        </div>
      </section>

      {/* features */}
      <section id="platform" className="mx-auto w-full max-w-7xl scroll-mt-20 px-5 py-16">
        <Reveal>
          <SectionLabel>Platform</SectionLabel>
          <div className="flex flex-wrap items-end justify-between gap-4">
            <h2 className="max-w-2xl font-display text-3xl font-bold leading-tight sm:text-4xl">
              Satu ruang kerja untuk intelijen yang bisa dipertanggungjawabkan.
            </h2>
            <p className="max-w-sm text-sm text-muted-foreground">
              Dari sinyal mentah sampai laporan siap submit, semuanya tercatat, tersegel, dan bisa
              diaudit.
            </p>
          </div>
        </Reveal>

        <div className="mt-10 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f, i) => {
            const Icon = f.icon;
            const accent = f.accent === "amber" ? "text-warning" : "text-accent";
            const ring = f.accent === "amber" ? "hover:border-warning/40" : "hover:border-accent/40";
            return (
              <Reveal key={f.title} delay={i * 60} className={f.span}>
                <div className={cn("group relative h-full overflow-hidden rounded-xl border border-border bg-card/50 p-6 transition-all", ring)}>
                  <div className="mb-4 inline-flex h-11 w-11 items-center justify-center rounded-lg border border-border bg-background/60">
                    <Icon className={cn("h-5 w-5", accent)} />
                  </div>
                  <h3 className="font-display text-lg font-semibold">{f.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{f.desc}</p>
                  <div className="pointer-events-none absolute inset-x-0 bottom-0 h-px bg-gradient-to-r from-transparent via-accent/40 to-transparent opacity-0 transition-opacity group-hover:opacity-100" />
                </div>
              </Reveal>
            );
          })}
        </div>
      </section>

      {/* workflow */}
      <section id="workflow" className="mx-auto w-full max-w-7xl scroll-mt-20 px-5 py-16">
        <Reveal>
          <SectionLabel>Alur Kerja</SectionLabel>
          <h2 className="max-w-2xl font-display text-3xl font-bold leading-tight sm:text-4xl">
            Enam langkah. Satu rantai bukti.
          </h2>
        </Reveal>

        <div className="mt-10 grid gap-4 md:grid-cols-3 lg:grid-cols-6">
          {STEPS.map((s, i) => {
            const Icon = s.icon;
            return (
              <Reveal key={s.title} delay={i * 60}>
                <div className="relative h-full rounded-xl border border-border bg-card/40 p-5">
                  <div className="mb-3 flex items-center justify-between">
                    <span className="font-mono text-[10px] text-accent">0{i + 1}</span>
                    <Icon className="h-4 w-4 text-muted-foreground" />
                  </div>
                  <h3 className="font-display text-base font-semibold">{s.title}</h3>
                  <p className="mt-1 text-xs leading-relaxed text-muted-foreground">{s.desc}</p>
                </div>
              </Reveal>
            );
          })}
        </div>
      </section>

      {/* safety */}
      <section id="safety" className="mx-auto w-full max-w-7xl scroll-mt-20 px-5 py-16">
        <div className="overflow-hidden rounded-2xl border border-border bg-gradient-to-br from-[hsl(207_40%_8%)] to-[hsl(207_50%_4%)]">
          <div className="grid lg:grid-cols-2">
            <div className="p-8 sm:p-10">
              <SectionLabel>Keamanan</SectionLabel>
              <h2 className="font-display text-3xl font-bold leading-tight sm:text-4xl">
                Keamanan bukan fitur.
                <br />
                <span className="text-gradient">Itu fondasi.</span>
              </h2>
              <p className="mt-4 text-sm leading-relaxed text-muted-foreground">
                Inspeksi hanya pada halaman publik dengan GET pasif. Tidak ada form, login,
                download, atau transaksi. SSRF dicek berlapis, dan bukti dijaga privat.
              </p>
              <ul className="mt-6 space-y-3">
                {SAFETY.map((s) => (
                  <li key={s} className="flex gap-3 text-sm">
                    <Check className="mt-0.5 h-4 w-4 flex-none text-success" />
                    <span className="text-muted-foreground">{s}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="relative border-t border-border/60 p-6 lg:border-l lg:border-t-0">
              <div className="absolute inset-0 dot-grid opacity-30" />
              <div className="relative rounded-xl border border-border bg-background/80 p-4 font-mono text-[11px] leading-relaxed">
                <div className="mb-3 flex items-center justify-between text-muted-foreground">
                  <span>worker · inspect</span>
                  <span className="text-danger">GUARD ACTIVE</span>
                </div>
                <div className="space-y-1.5">
                  <p><span className="text-muted-foreground">$</span> resolve target.example</p>
                  <p className="text-muted-foreground">  → 10.0.0.7 (private)</p>
                  <p className="text-danger">  ✕ BLOCKED: private range</p>
                  <p className="mt-3"><span className="text-muted-foreground">$</span> follow redirect #2</p>
                  <p className="text-muted-foreground">  → 169.254.169.254 (metadata)</p>
                  <p className="text-danger">  ✕ BLOCKED: cloud metadata</p>
                  <p className="mt-3"><span className="text-muted-foreground">$</span> seal evidence</p>
                  <p className="text-success">  ✓ sha256:9f2c…a17b · private</p>
                  <p className="text-success">  ✓ 3 layers passed</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ai */}
      <section id="ai" className="mx-auto w-full max-w-7xl scroll-mt-20 px-5 py-16">
        <div className="grid items-center gap-12 lg:grid-cols-2">
          <Reveal>
            <SectionLabel>Intelligence</SectionLabel>
            <h2 className="font-display text-3xl font-bold leading-tight sm:text-4xl">
              AI sebagai analis.
              <br />
              Manusia sebagai hakim.
            </h2>
            <p className="mt-4 max-w-lg text-sm leading-relaxed text-muted-foreground">
              Setiap keluaran AI divalidasi skema, wajib menyitir evidence, memisahkan observasi
              dari inferensi, dan menyebut kontradiksi serta informasi yang hilang. AI tidak pernah
              menyetujui atau mengirim laporan.
            </p>
            <div className="mt-6 flex flex-wrap gap-2">
              {["Observed facts", "Inferences", "Contradictions", "Missing info", "Benign checks"].map((t) => (
                <span key={t} className="rounded-full border border-border bg-card/60 px-3 py-1 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                  {t}
                </span>
              ))}
            </div>
          </Reveal>

          <Reveal delay={120}>
            <div className="rounded-xl border border-border bg-card/60 p-5">
              <div className="mb-4 flex items-center justify-between">
                <span className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">classification result</span>
                <span className="rounded-full border border-warning/30 bg-warning/10 px-2 py-0.5 font-mono text-[9px] text-warning">NEEDS_REVIEW</span>
              </div>
              <div className="space-y-3 text-sm">
                <div className="rounded-lg border border-border/60 bg-background/40 p-3">
                  <div className="mb-1 font-mono text-[10px] uppercase tracking-wider text-accent">Observed fact</div>
                  <p className="text-muted-foreground">
                    Halaman menampilkan ajakan taruhan dan bonus deposit.
                    <span className="ml-1 font-mono text-[10px] text-accent">[ev_3f]</span>
                  </p>
                </div>
                <div className="rounded-lg border border-border/60 bg-background/40 p-3">
                  <div className="mb-1 font-mono text-[10px] uppercase tracking-wider text-warning">Contradictory evidence</div>
                  <p className="text-muted-foreground">Sebagian teks menyebut situs berita, perlu dicek manual.</p>
                </div>
                <div className="rounded-lg border border-danger/30 bg-danger/5 p-3">
                  <div className="mb-1 font-mono text-[10px] uppercase tracking-wider text-danger">not_a_legal_determination: true</div>
                  <p className="text-muted-foreground">Triage bukan putusan hukum. Analis memutuskan.</p>
                </div>
              </div>
            </div>
          </Reveal>
        </div>
      </section>

      {/* CTA */}
      <section className="mx-auto w-full max-w-7xl px-5 py-16">
        <Reveal>
          <div className="relative overflow-hidden rounded-2xl border border-accent/25 bg-gradient-to-br from-[hsl(200_60%_12%)] via-[hsl(205_50%_7%)] to-[hsl(38_60%_8%)] p-8 sm:p-14">
            <div className="absolute -right-20 -top-20 h-72 w-72 rounded-full bg-accent/15 blur-3xl" />
            <div className="absolute -bottom-24 -left-10 h-72 w-72 rounded-full bg-warning/10 blur-3xl" />
            <div className="relative max-w-2xl">
              <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-border bg-background/40 px-3 py-1 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                <Sparkles className="h-3 w-3 text-accent" /> Siap untuk kompetisi
              </div>
              <h2 className="font-display text-3xl font-bold leading-tight sm:text-5xl">
                Siap memberantas
                <br />
                web ilegal?
              </h2>
              <p className="mt-4 max-w-lg text-sm leading-relaxed text-muted-foreground">
                Masuk ke platform, mulai dari satu URL, dan biarkan rantai bukti bekerja. Poin hanya
                dihitung dari entri yang dinyatakan VALID oleh panitia.
              </p>
              <div className="mt-7 flex flex-wrap gap-3">
                <Link
                  href="/login"
                  className="group inline-flex items-center gap-2 rounded-md bg-accent px-5 py-3 text-sm font-semibold text-[hsl(190_90%_8%)] transition-all hover:brightness-110"
                >
                  Masuk ke Platform
                  <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
                </Link>
                <a
                  href="#platform"
                  className="inline-flex items-center gap-2 rounded-md border border-border bg-background/40 px-5 py-3 text-sm font-medium text-foreground hover:bg-card"
                >
                  Jelajahi fitur
                </a>
              </div>
            </div>
          </div>
        </Reveal>
      </section>

      {/* footer */}
      <footer className="border-t border-border/60 bg-background/60">
        <div className="mx-auto grid w-full max-w-7xl gap-10 px-5 py-12 md:grid-cols-[1.4fr_1fr_1fr_1fr]">
          <div>
            <div className="flex items-center gap-3">
              <span className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-accent to-[hsl(190_90%_32%)] text-[hsl(190_90%_8%)]">
                <Mark />
              </span>
              <span className="font-display text-base font-bold">CidukDewa</span>
            </div>
            <p className="mt-4 max-w-xs text-sm leading-relaxed text-muted-foreground">
              OSINT dan cyber threat intelligence untuk menemukan, memverifikasi, dan melaporkan
              situs yang diduga ilegal secara bertanggung jawab.
            </p>
          </div>
          {[
            { h: "Platform", items: ["Discovery", "Candidate Explorer", "Review Workspace", "Submission Queue"] },
            { h: "Prinsip", items: ["Human-in-the-loop", "Evidence-first", "SSRF-safe", "No auto-submit"] },
            { h: "Sumber", items: ["OJK Warnings", "URLhaus", "OpenPhish", "Manual CSV"] },
          ].map((col) => (
            <div key={col.h}>
              <div className="mb-3 font-mono text-[10px] uppercase tracking-[0.22em] text-muted-foreground">{col.h}</div>
              <ul className="space-y-2 text-sm text-muted-foreground">
                {col.items.map((it) => (
                  <li key={it}>{it}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
        <div className="border-t border-border/60">
          <div className="mx-auto flex w-full max-w-7xl flex-col items-start justify-between gap-2 px-5 py-5 text-xs text-muted-foreground sm:flex-row sm:items-center">
            <span>© {new Date().getFullYear()} CidukDewa. Dibangun untuk Hackathon Berantas Web Ilegal.</span>
            <span className="inline-flex items-center gap-1.5">
              <AlertTriangle className="h-3.5 w-3.5 text-warning" />
              AI adalah alat bantu investigasi, bukan putusan hukum.
            </span>
          </div>
        </div>
      </footer>
    </div>
  );
}
