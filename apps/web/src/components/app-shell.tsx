"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ListChecks, Radar, Settings2, LogOut, ScanEye, Trophy, Network, Crosshair } from "lucide-react";
import { api } from "@/lib/api";
import type { User } from "@/lib/types";
import { cn } from "@/lib/utils";
import { pick, useLang } from "@/lib/i18n";
import { LanguageToggle } from "@/components/language-toggle";
import { BrandMark } from "@/components/brand";
import { NewLinkNotifier } from "@/components/new-link-notifier";

// The workflow: find -> assess -> verify -> cluster -> send.
const NAV = [
  { href: "/discovery", id: "1. Discovery", en: "1. Discovery", icon: Radar },
  { href: "/exploit", id: "2. Exploit", en: "2. Exploit", icon: Crosshair },
  { href: "/verify", id: "3. Verify", en: "3. Verify", icon: ScanEye },
  { href: "/clusters", id: "4. Klaster", en: "4. Clusters", icon: Network },
  { href: "/hunt", id: "5. Siap Submit", en: "5. Ready to Submit", icon: Trophy },
  { href: "/candidates", id: "Daftar", en: "All links", icon: ListChecks },
];
const SETTINGS = { href: "/settings", id: "Pengaturan", en: "Settings", icon: Settings2 };

export function AppShell({ user, children }: { user: User; children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { lang, t } = useLang();
  const current = [...NAV, SETTINGS].find((n) => pathname.startsWith(n.href));

  async function logout() {
    try {
      await api.logout();
    } finally {
      router.push("/login");
    }
  }

  return (
    <div className="flex min-h-screen">
      <NewLinkNotifier />
      <aside className="sticky top-0 hidden h-screen w-60 flex-none flex-col border-r border-foreground/15 bg-background p-4 md:flex">
        <Link href="/" className="mb-7 flex items-center gap-2.5 px-1">
          <span className="grid h-8 w-8 place-items-center">
            <BrandMark className="h-full w-full" />
          </span>
          <span className="leading-tight">
            <span className="block font-display text-base font-bold tracking-tight">CidukDewa</span>
            <span className="block font-mono text-[9px] uppercase tracking-[0.2em] text-muted-foreground">OSINT / CTI</span>
          </span>
        </Link>

        <nav className="flex flex-col gap-0.5">
          {NAV.map((item) => {
            const active = pathname.startsWith(item.href);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center gap-2.5 border border-transparent px-3 py-2.5 text-sm text-muted-foreground transition-colors hover:border-foreground/20 hover:text-foreground",
                  active && "border-foreground bg-foreground text-background hover:bg-foreground hover:text-background",
                )}
              >
                <Icon className="h-4 w-4" />
                {pick(lang, item.id, item.en)}
              </Link>
            );
          })}
        </nav>

        <div className="mt-auto space-y-3">
          <Link
            href={SETTINGS.href}
            className={cn(
              "flex items-center gap-2.5 border border-transparent px-3 py-2 text-xs text-muted-foreground transition-colors hover:border-foreground/20 hover:text-foreground",
              pathname.startsWith(SETTINGS.href) && "border-foreground/40 text-foreground",
            )}
          >
            <Settings2 className="h-3.5 w-3.5" />
            {pick(lang, SETTINGS.id, SETTINGS.en)}
          </Link>
          <div className="flex items-center gap-2 border border-border px-3 py-2 font-mono text-[9px] uppercase tracking-wider text-muted-foreground">
            <span className="h-1.5 w-1.5 bg-success" /> {pick(lang, "workspace online", "workspace online")}
          </div>
          <div className="border border-border p-3 font-mono text-[10px] leading-relaxed text-muted-foreground">
            {t("AI alat bantu. Keputusan tetap di tangan analis.", "AI is an aid. Decisions stay with the analyst.")}
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 border-b border-foreground/80 bg-background/95 backdrop-blur">
          <div className="flex items-center justify-between px-5 py-3">
            <div className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.16em] text-muted-foreground">
              <span>Workspace</span>
              <span className="text-border">/</span>
              <span className="text-foreground">{current ? pick(lang, current.id, current.en) : "Overview"}</span>
            </div>
            <div className="flex items-center gap-3 text-xs text-muted-foreground">
              <LanguageToggle />
              <div className="hidden items-center gap-2 sm:flex">
                <div className="grid h-7 w-7 place-items-center border border-foreground bg-foreground font-mono text-[10px] text-background">
                  {user.email.charAt(0).toUpperCase()}
                </div>
                <div className="leading-tight">
                  <div className="text-foreground">{user.email}</div>
                  <div className="font-mono text-[9px] uppercase tracking-wider">{user.role}</div>
                </div>
              </div>
              <button
                onClick={logout}
                className="inline-flex items-center gap-1.5 border border-foreground/30 px-2.5 py-1.5 font-mono text-[10px] uppercase tracking-wider text-foreground transition-colors hover:bg-foreground hover:text-background"
              >
                <LogOut className="h-3.5 w-3.5" /> Keluar
              </button>
            </div>
          </div>
          <nav className="flex gap-1 overflow-x-auto border-t border-border px-3 py-2 md:hidden">
            {[...NAV, SETTINGS].map((item) => {
              const active = pathname.startsWith(item.href);
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "inline-flex flex-none items-center gap-1.5 border border-transparent px-2.5 py-1.5 font-mono text-[10px] uppercase tracking-wider text-muted-foreground",
                    active && "border-foreground bg-foreground text-background",
                  )}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {pick(lang, item.id, item.en)}
                </Link>
              );
            })}
          </nav>
        </header>

        <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-6 sm:px-6">
          <div key={pathname} className="page-soft">
            {children}
          </div>
        </main>
      </div>
    </div>
  );
}
