"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Check, Fingerprint, Lock, Radar, ShieldCheck } from "lucide-react";
import { api, ApiError } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("analyst@cidukdewa.local");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await api.login(email, password);
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Gagal masuk");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="relative grid min-h-screen lg:grid-cols-[1.05fr_0.95fr]">
      <div className="pointer-events-none absolute inset-0 -z-10">
        <div className="absolute inset-0 grid-bg opacity-50" />
        <div
          className="absolute -left-24 top-[-10%] h-[460px] w-[460px] rounded-full blur-3xl"
          style={{ background: "radial-gradient(circle, hsl(186 96% 55% / 0.18), transparent 65%)" }}
        />
        <div className="absolute inset-0 noise" />
      </div>

      {/* left art */}
      <aside className="relative hidden flex-col justify-between border-r border-border/60 p-10 lg:flex">
        <div className="flex items-center gap-3">
          <span className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-accent to-[hsl(190_90%_32%)] text-[hsl(190_90%_8%)] shadow-glow">
            <Radar className="h-5 w-5" />
          </span>
          <div className="leading-tight">
            <div className="font-display text-base font-bold">CidukDewa</div>
            <div className="font-mono text-[9px] uppercase tracking-[0.24em] text-muted-foreground">OSINT / CTI</div>
          </div>
        </div>

        <div className="relative">
          <div className="absolute -left-10 top-10 h-72 w-72 rounded-full border border-accent/15" />
          <div className="absolute -left-2 top-20 h-52 w-52 rounded-full border border-accent/15" />
          <h1 className="relative font-display text-4xl font-bold leading-[1.05] tracking-tight">
            Masuk ke ruang kerja
            <br />
            <span className="text-gradient">intelijen.</span>
          </h1>
          <p className="relative mt-4 max-w-md text-sm leading-relaxed text-muted-foreground">
            Satu alur dari sinyal mentah sampai bukti yang tersegel. Aman, teraudit, dan selalu
            dengan keputusan manusia.
          </p>
          <ul className="relative mt-8 space-y-3">
            {[
              { icon: ShieldCheck, t: "Inspeksi publik yang SSRF-safe" },
              { icon: Fingerprint, t: "Evidence tersegel SHA-256" },
              { icon: Lock, t: "Keputusan akhir tetap di tangan analis" },
            ].map((i) => (
              <li key={i.t} className="flex items-center gap-3 text-sm text-muted-foreground">
                <i.icon className="h-4 w-4 text-accent" />
                {i.t}
              </li>
            ))}
          </ul>
        </div>

        <div className="font-mono text-[10px] uppercase tracking-[0.2em] text-muted-foreground">
          Human-in-the-loop · Evidence-first
        </div>
      </aside>

      {/* form */}
      <div className="grid place-items-center p-5 sm:p-8">
        <div className="w-full max-w-sm">
          <div className="mb-8 flex items-center gap-3 lg:hidden">
            <span className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-accent to-[hsl(190_90%_32%)] text-[hsl(190_90%_8%)]">
              <Radar className="h-5 w-5" />
            </span>
            <span className="font-display text-base font-bold">CidukDewa</span>
          </div>

          <div className="rounded-2xl border border-border bg-card/60 p-6 shadow-2xl shadow-black/40 backdrop-blur">
            <div className="mb-1 font-mono text-[10px] uppercase tracking-[0.24em] text-accent">Secure sign-in</div>
            <h2 className="font-display text-2xl font-bold">Selamat datang kembali</h2>
            <p className="mt-1 text-xs text-muted-foreground">Masuk untuk melanjutkan investigasi.</p>

            {error && (
              <div className="mt-4 rounded-md border border-danger/35 bg-danger/10 px-3 py-2 text-xs text-[hsl(0_90%_78%)]">
                {error}
              </div>
            )}

            <form onSubmit={onSubmit} className="mt-5 space-y-4">
              <div>
                <label htmlFor="email" className="mb-1.5 block text-xs font-semibold text-muted-foreground">
                  Email
                </label>
                <input
                  id="email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  autoFocus
                  className="h-10 w-full rounded-md border border-border bg-[hsl(205_45%_5%)] px-3 text-sm text-foreground placeholder:text-muted-foreground/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/30"
                />
              </div>
              <div>
                <label htmlFor="password" className="mb-1.5 block text-xs font-semibold text-muted-foreground">
                  Password
                </label>
                <input
                  id="password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  className="h-10 w-full rounded-md border border-border bg-[hsl(205_45%_5%)] px-3 text-sm text-foreground placeholder:text-muted-foreground/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/30"
                />
              </div>
              <button
                type="submit"
                disabled={loading}
                className="group inline-flex h-10 w-full items-center justify-center gap-2 rounded-md bg-accent text-sm font-semibold text-[hsl(190_90%_8%)] transition-all hover:brightness-110 disabled:opacity-50"
              >
                {loading ? "Memproses..." : "Masuk"}
                {!loading && <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />}
              </button>
            </form>

            <div className="mt-5 flex items-center gap-2 rounded-md border border-border/60 bg-background/40 px-3 py-2 text-[11px] text-muted-foreground">
              <Check className="h-3.5 w-3.5 text-success" />
              Sesi terenkripsi. Kredensial tidak pernah dikirim ke pihak ketiga.
            </div>
          </div>

          <p className="mt-4 text-center text-[11px] text-muted-foreground">
            Mode lokal single-user. Kredensial default diatur lewat environment server.
          </p>
        </div>
      </div>
    </div>
  );
}
