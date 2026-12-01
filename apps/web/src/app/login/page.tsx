"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Check, Radar } from "lucide-react";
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
    <div className="grid min-h-screen lg:grid-cols-[1fr_1fr]">
      {/* black panel */}
      <aside className="relative hidden flex-col justify-between bg-foreground p-10 text-background lg:flex">
        <div className="pointer-events-none absolute inset-0 grid-paper opacity-[0.06]" />
        <div className="relative flex items-center gap-3">
          <span className="grid h-8 w-8 place-items-center bg-accent text-white">
            <Radar className="h-4 w-4" />
          </span>
          <span className="font-display text-lg font-bold">CidukDewa</span>
          <span className="font-mono text-[9px] uppercase tracking-[0.2em] text-background/50">OSINT / CTI</span>
        </div>

        <div className="relative">
          <div className="font-mono text-[10px] uppercase tracking-[0.24em] text-accent">Akses analis</div>
          <h1 className="mt-5 font-display text-5xl font-semibold leading-[0.95] tracking-tight">
            Masuk ke
            <br />
            meja kerja.
          </h1>
          <p className="mt-5 max-w-md text-sm leading-relaxed text-background/65">
            Sinyal sudah terkumpul. Sekarang baca bukti, tulis alasan, lalu putuskan. Tidak ada
            keputusan otomatis di sini.
          </p>
          <ul className="mt-8 space-y-3 text-sm text-background/70">
            {["Inspeksi publik yang aman", "Bukti tersegel SHA-256", "Keputusan akhir di tangan analis"].map((t) => (
              <li key={t} className="flex items-center gap-3">
                <Check className="h-4 w-4 text-accent" /> {t}
              </li>
            ))}
          </ul>
        </div>

        <div className="relative font-mono text-[10px] uppercase tracking-[0.2em] text-background/40">
          Berkas no. CD-0001 · Human in the loop
        </div>
      </aside>

      {/* form */}
      <div className="grid place-items-center p-5 sm:p-8">
        <div className="w-full max-w-sm">
          <div className="mb-8 flex items-center gap-3 lg:hidden">
            <span className="grid h-8 w-8 place-items-center bg-foreground text-background"><Radar className="h-4 w-4" /></span>
            <span className="font-display text-lg font-bold">CidukDewa</span>
          </div>

          <div className="font-mono text-[10px] uppercase tracking-[0.24em] text-accent">Secure sign-in</div>
          <h2 className="mt-3 font-display text-3xl font-semibold">Masuk</h2>
          <p className="mt-1 text-sm text-muted-foreground">Gunakan kredensial workspace Anda.</p>

          {error && (
            <div className="mt-4 border border-danger/40 bg-danger/5 px-3 py-2 text-xs text-danger">{error}</div>
          )}

          <form onSubmit={onSubmit} className="mt-6 space-y-4">
            <div>
              <label htmlFor="email" className="mb-1.5 block font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                Email
              </label>
              <input
                id="email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                autoFocus
                className="h-10 w-full rounded-none border border-border bg-card px-3 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-foreground/20"
              />
            </div>
            <div>
              <label htmlFor="password" className="mb-1.5 block font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                Password
              </label>
              <input
                id="password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                className="h-10 w-full rounded-none border border-border bg-card px-3 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-foreground/20"
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="group inline-flex h-10 w-full items-center justify-center gap-2 border border-foreground bg-foreground font-mono text-[11px] uppercase tracking-[0.18em] text-background transition-colors hover:border-accent hover:bg-accent disabled:opacity-50"
            >
              {loading ? "Memproses..." : "Masuk"}
              {!loading && <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />}
            </button>
          </form>

          <p className="mt-5 font-mono text-[10px] uppercase tracking-[0.14em] text-muted-foreground">
            Sesi ditandatangani. Kredensial tidak dikirim ke pihak ketiga.
          </p>
        </div>
      </div>
    </div>
  );
}
