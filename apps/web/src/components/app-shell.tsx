"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  LayoutDashboard,
  Radar,
  ListChecks,
  Scale,
  Send,
  Settings2,
  LogOut,
  ShieldCheck,
} from "lucide-react";
import { api } from "@/lib/api";
import type { User } from "@/lib/types";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/discovery", label: "Discovery", icon: Radar },
  { href: "/candidates", label: "Candidate Explorer", icon: ListChecks },
  { href: "/review", label: "Review Workspace", icon: Scale },
  { href: "/submissions", label: "Submission Queue", icon: Send },
  { href: "/settings", label: "Settings", icon: Settings2 },
];

function Mark() {
  return (
    <svg viewBox="0 0 32 32" className="h-5 w-5" fill="none" aria-hidden="true">
      <circle cx="16" cy="16" r="10" stroke="currentColor" strokeWidth="1.5" opacity="0.55" />
      <circle cx="16" cy="16" r="5" stroke="currentColor" strokeWidth="1.5" opacity="0.9" />
      <path d="M16 4v5M16 23v5M4 16h5M23 16h5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      <circle cx="16" cy="16" r="2" fill="currentColor" />
    </svg>
  );
}

export function AppShell({ user, children }: { user: User; children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const current = NAV.find((n) => pathname.startsWith(n.href));

  async function logout() {
    try {
      await api.logout();
    } finally {
      router.push("/login");
    }
  }

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-60 flex-none flex-col border-r border-border/60 bg-[hsl(205_48%_5%)] p-4 md:flex">
        <Link href="/" className="mb-7 flex items-center gap-2.5 px-1.5">
          <span className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-accent to-[hsl(190_90%_32%)] text-[hsl(190_90%_8%)] shadow-glow">
            <Mark />
          </span>
          <span className="leading-tight">
            <span className="block font-display text-sm font-bold tracking-tight">CidukDewa</span>
            <span className="block font-mono text-[9px] uppercase tracking-[0.24em] text-muted-foreground">
              OSINT / CTI
            </span>
          </span>
        </Link>

        <nav className="flex flex-col gap-1">
          {NAV.map((item) => {
            const active = pathname.startsWith(item.href);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "group relative flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm font-medium text-muted-foreground transition-colors hover:bg-card hover:text-foreground",
                  active && "bg-[hsl(199_45%_12%)] text-accent",
                )}
              >
                {active && <span className="absolute left-0 top-1/2 h-5 w-0.5 -translate-y-1/2 rounded-full bg-accent" />}
                <Icon className="h-4 w-4" />
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="mt-auto space-y-3">
          <div className="flex items-center gap-2 rounded-lg border border-border/60 bg-card/50 px-3 py-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full rounded-full bg-success/70 animate-pulse-ring" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-success" />
            </span>
            workspace online
          </div>
          <div className="rounded-lg border border-border/60 bg-card/40 p-3 text-[11px] leading-relaxed text-muted-foreground">
            <ShieldCheck className="mb-1 h-3.5 w-3.5 text-accent" />
            Human-in-the-loop. AI adalah alat bantu investigasi, bukan putusan hukum.
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 border-b border-border/60 bg-background/70 backdrop-blur-xl">
          <div className="flex items-center justify-between px-5 py-3">
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              <span className="font-mono uppercase tracking-wider">Workspace</span>
              <span className="text-border">/</span>
              <span className="font-medium text-foreground">{current?.label ?? "Overview"}</span>
            </div>
            <div className="flex items-center gap-3 text-xs text-muted-foreground">
              <div className="hidden items-center gap-2 sm:flex">
                <div className="grid h-7 w-7 place-items-center rounded-full bg-[hsl(199_40%_18%)] text-accent">
                  {user.email.charAt(0).toUpperCase()}
                </div>
                <div className="leading-tight">
                  <div className="text-foreground">{user.email}</div>
                  <div className="font-mono text-[10px] uppercase tracking-wider">{user.role}</div>
                </div>
              </div>
              <button
                onClick={logout}
                className="inline-flex items-center gap-1.5 rounded-md border border-border px-2.5 py-1.5 font-semibold text-foreground transition-colors hover:bg-card"
              >
                <LogOut className="h-3.5 w-3.5" /> Keluar
              </button>
            </div>
          </div>
          <nav className="flex gap-1 overflow-x-auto border-t border-border/60 px-3 py-2 md:hidden">
            {NAV.map((item) => {
              const active = pathname.startsWith(item.href);
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "inline-flex flex-none items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-muted-foreground",
                    active && "bg-card text-accent",
                  )}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </header>

        <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-6 sm:px-6">{children}</main>
      </div>
    </div>
  );
}
