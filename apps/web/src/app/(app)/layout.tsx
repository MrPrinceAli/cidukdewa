"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import type { User } from "@/lib/types";
import { AppShell } from "@/components/app-shell";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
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
      <div className="grid min-h-screen place-items-center p-6">
        <div className="max-w-md rounded-lg border border-[hsl(0_90%_71%/0.35)] bg-[hsl(0_90%_71%/0.1)] p-5 text-sm text-[hsl(0_90%_80%)]">
          {error}
        </div>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="grid min-h-screen place-items-center text-sm text-muted-foreground">
        Memuat sesi...
      </div>
    );
  }

  return <AppShell user={user}>{children}</AppShell>;
}
