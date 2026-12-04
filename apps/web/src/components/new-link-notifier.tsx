"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { BellRing, X } from "lucide-react";
import { api } from "@/lib/api";
import { useLang } from "@/lib/i18n";

const POLL_MS = 60_000;
const BASE_TITLE = "CidukDewa";

/** Polls for new VALID links and tells the analyst right away (toast, tab title, and a
 * browser notification when allowed): during the contest the first team to send a link
 * gets the point. */
export function NewLinkNotifier() {
  const { t } = useLang();
  const last = useRef<number | null>(null);
  const [toast, setToast] = useState<number | null>(null);
  const [pending, setPending] = useState(0);

  useEffect(() => {
    let alive = true;
    async function tick() {
      try {
        const pulse = await api.huntPulse();
        if (!alive) return;
        setPending(pulse.new_valid);
        const before = last.current;
        last.current = pulse.new_valid;
        const added = before === null ? 0 : pulse.new_valid - before;
        if (added > 0) {
          setToast(added);
          if (typeof Notification !== "undefined" && Notification.permission === "granted") {
            new Notification(t(`${added} link VALID baru`, `${added} new VALID links`), {
              body: t("Buka Siap Submit dan kirim sebelum tim lain.", "Open Ready to Submit and send before other teams."),
              tag: "cidukdewa-new-valid",
            });
          }
        }
      } catch {
        /* offline or logged out: try again next tick */
      }
    }
    tick();
    const id = window.setInterval(tick, POLL_MS);
    return () => {
      alive = false;
      window.clearInterval(id);
    };
  }, [t]);

  const pathname = usePathname();
  useEffect(() => {
    // Next.js rewrites the title on navigation: re-apply the counter afterwards.
    const apply = () => {
      const clean = document.title.replace(/^\(\d+\)\s*/, "") || BASE_TITLE;
      const want = pending > 0 ? `(${pending}) ${clean}` : clean;
      if (document.title !== want) document.title = want;
    };
    apply();
    const id = window.setTimeout(apply, 300);
    return () => window.clearTimeout(id);
  }, [pending, pathname]);

  if (!toast) return null;
  return (
    <div className="page-soft fixed bottom-5 right-5 z-50 flex max-w-sm items-start gap-3 border border-success/50 bg-background p-4 shadow-2xl">
      <BellRing className="mt-0.5 h-4 w-4 shrink-0 text-success" />
      <div className="text-sm">
        <p className="font-semibold">{t(`${toast} link VALID baru!`, `${toast} new VALID links!`)}</p>
        <Link href="/hunt" onClick={() => setToast(null)} className="text-xs text-accent hover:underline">
          {t("Buka Siap Submit →", "Open Ready to Submit →")}
        </Link>
      </div>
      <button onClick={() => setToast(null)} aria-label="close" className="text-muted-foreground hover:text-foreground">
        <X className="h-4 w-4" />
      </button>
    </div>
  );
}

export function useNotificationPermission(): [NotificationPermission | "unsupported", () => void] {
  const [perm, setPerm] = useState<NotificationPermission | "unsupported">("unsupported");
  useEffect(() => {
    setPerm(typeof Notification === "undefined" ? "unsupported" : Notification.permission);
  }, []);
  return [perm, () => {
    if (typeof Notification !== "undefined") Notification.requestPermission().then(setPerm);
  }];
}
