"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import type { User } from "@/lib/types";
import { AppShell } from "@/components/app-shell";
import { useLang } from "@/lib/i18n";
import { BrandMark } from "@/components/brand";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { t } = useLang();
  const [user, setUser] = useState<User | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api
      .me()
      .then((res) => {
        if (active) setUser(res.user);
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiError && err.status === 401) {
          router.replace("/login");
        } else {
          setError("Tidak dapat terhubung ke backend API. Pastikan layanan API berjalan.");
        }
      });
    return () => {
      active = false;
    };
  }, [router]);

  if (error) {
    return (
      <div className="page-enter grid min-h-screen place-items-center p-6">
        <div className="max-w-md border border-danger/40 bg-danger/5 p-5 text-sm text-danger">
          {t("Tidak dapat terhubung ke backend API. Pastikan layanan API berjalan.", "Cannot reach the backend API. Make sure the API service is running.")}
        </div>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="page-enter grid min-h-screen place-items-center bg-background">
        <div className="flex items-center gap-3 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground">
          <BrandMark className="h-5 w-5 text-foreground" />
          {t("Memuat sesi...", "Loading session...")}
        </div>
      </div>
    );
  }

  return <AppShell user={user}>{children}</AppShell>;
}
