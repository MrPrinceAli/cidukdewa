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

export function AppShell({ user, children }: { user: User; children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();

  async function logout() {
    try {
      await api.logout();
    } finally {
      router.push("/login");
    }
  }

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-60 flex-none flex-col border-r border-border bg-[hsl(219_42%_7%)] p-4 md:flex">
        <div className="mb-6 flex items-center gap-2.5 px-1.5">
          <div className="grid h-9 w-9 place-items-center rounded-lg bg-gradient-to-br from-accent to-[hsl(190_90%_30%)] text-sm font-extrabold text-[hsl(190_90%_6%)]">
            CD
          </div>
          <div>
            <div className="text-sm font-bold tracking-tight">CidukDewa</div>
            <div className="text-[10px] text-muted-foreground">OSINT &amp; CTI Platform</div>
          </div>
        </div>
        <nav className="flex flex-col gap-1">
          {NAV.map((item) => {
            const active = pathname.startsWith(item.href);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium text-muted-foreground transition-colors hover:bg-card hover:text-foreground",
                  active && "bg-[hsl(212_42%_16%)] text-accent ring-1 ring-[hsl(200_60%_22%)]",
                )}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </Link>
            );
          })}
        </nav>
        <div className="mt-auto rounded-md border border-border/70 bg-card/60 p-3 text-[11px] leading-relaxed text-muted-foreground">
          <ShieldCheck className="mb-1 h-3.5 w-3.5 text-accent" />
          Human-in-the-loop. AI is an investigative aid, not a legal determination.
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-10 flex items-center justify-between border-b border-border bg-background/80 px-6 py-3 backdrop-blur">
          <div className="text-xs text-muted-foreground">Workspace · Default Workspace</div>
          <div className="flex items-center gap-3 text-xs text-muted-foreground">
            <div className="grid h-7 w-7 place-items-center rounded-full bg-[hsl(212_40%_20%)] text-accent">
              {user.email.charAt(0).toUpperCase()}
            </div>
            <div className="hidden sm:block">
              <div className="text-foreground">{user.email}</div>
              <div>{user.role}</div>
            </div>
            <button
              onClick={logout}
              className="inline-flex items-center gap-1 rounded-md border border-border px-2.5 py-1.5 font-semibold text-foreground hover:bg-card"
            >
              <LogOut className="h-3.5 w-3.5" /> Keluar
            </button>
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1400px] flex-1 px-6 py-6">{children}</main>
      </div>
    </div>
  );
}
