"use client";

import { useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { useLang } from "@/lib/i18n";
import { BrandMark } from "@/components/brand";

// Ciduk (the blue scoop) chasing a running Dewa. Pure SVG + CSS (see globals.css, .chase*).
const INK = "#0b1020";
const BLUE = "#3b82f6";
const BLUE_DARK = "#1e3a8a";
const GOLD = "#f5b301";
const SKIN = "#f1c9a5";

export function Dewa() {
  return (
    <svg viewBox="0 0 56 74" width="56" height="74" aria-hidden="true">
      {/* sweat */}
      <path className="chase-sweat" d="M6 14 q3 5 0 7 q-3 -2 0 -7z" fill="#7dd3fc" stroke={INK} strokeWidth="1.2" />
      <path className="chase-sweat chase-sweat-2" d="M11 6 q2.5 4 0 6 q-2.5 -2 0 -6z" fill="#7dd3fc" stroke={INK} strokeWidth="1.2" />
      {/* legs */}
      <g className="chase-leg chase-leg-a">
        <rect x="21" y="50" width="6" height="15" rx="3" fill={SKIN} stroke={INK} strokeWidth="2" />
        <ellipse cx="26" cy="66" rx="5.5" ry="2.6" fill="#8b5a2b" stroke={INK} strokeWidth="1.8" />
      </g>
      <g className="chase-leg chase-leg-b">
        <rect x="29" y="50" width="6" height="15" rx="3" fill={SKIN} stroke={INK} strokeWidth="2" />
        <ellipse cx="34" cy="66" rx="5.5" ry="2.6" fill="#8b5a2b" stroke={INK} strokeWidth="1.8" />
      </g>
      {/* back arm */}
      <g className="chase-arm chase-arm-b">
        <path d="M18 38 L9 47" stroke={INK} strokeWidth="6" strokeLinecap="round" />
        <path d="M18 38 L9 47" stroke={SKIN} strokeWidth="3.5" strokeLinecap="round" />
      </g>
      {/* robe */}
      <path d="M15 34 Q28 28 41 34 L44 54 Q28 59 12 54 Z" fill="#ffffff" stroke={INK} strokeWidth="2.4" strokeLinejoin="round" />
      <path d="M16 45 Q28 49 42 45" stroke={GOLD} strokeWidth="2.4" fill="none" strokeLinecap="round" />
      {/* front arm, waving in panic */}
      <g className="chase-arm chase-arm-a">
        <path d="M38 37 L49 29" stroke={INK} strokeWidth="6" strokeLinecap="round" />
        <path d="M38 37 L49 29" stroke={SKIN} strokeWidth="3.5" strokeLinecap="round" />
      </g>
      {/* hair cloud */}
      <g fill="#ffffff" stroke={INK} strokeWidth="2">
        <circle cx="20" cy="16" r="7" />
        <circle cx="22" cy="9" r="6.5" />
        <circle cx="30" cy="7" r="6.5" />
        <circle cx="37" cy="12" r="6" />
        <circle cx="19" cy="24" r="6" />
      </g>
      {/* face */}
      <circle cx="31" cy="19" r="9" fill={SKIN} stroke={INK} strokeWidth="2" />
      {/* sunglasses */}
      <rect x="25" y="15" width="7" height="5" rx="2" fill={INK} />
      <rect x="33.5" y="15" width="6.5" height="5" rx="2" fill={INK} />
      <path d="M31.5 16.5 h2.5" stroke={INK} strokeWidth="1.6" />
      {/* beard */}
      <path d="M22 22 Q24 38 32 37 Q41 36 41 22 Q36 27 31 26 Q26 27 22 22 Z" fill="#ffffff" stroke={INK} strokeWidth="2" strokeLinejoin="round" />
      <path d="M29 28 q3 2 6 0" stroke={INK} strokeWidth="1.6" fill="none" strokeLinecap="round" />
      {/* laurel */}
      <g fill={GOLD} stroke={INK} strokeWidth="1.2">
        <ellipse cx="38" cy="7" rx="2.2" ry="4" transform="rotate(35 38 7)" />
        <ellipse cx="42" cy="10" rx="2.2" ry="4" transform="rotate(60 42 10)" />
        <ellipse cx="34" cy="4" rx="2" ry="3.6" transform="rotate(10 34 4)" />
      </g>
    </svg>
  );
}

export function Ciduk() {
  return (
    <svg viewBox="0 0 82 60" width="82" height="60" aria-hidden="true">
      {/* handle */}
      <path d="M30 27 L7 7" stroke={INK} strokeWidth="11" strokeLinecap="round" />
      <path d="M30 27 L7 7" stroke={BLUE} strokeWidth="7" strokeLinecap="round" />
      <circle cx="10" cy="10" r="1.8" fill={INK} />
      {/* legs */}
      <g className="chase-leg chase-leg-a">
        <path d="M42 44 L40 54" stroke={INK} strokeWidth="3" strokeLinecap="round" />
        <ellipse cx="42" cy="55" rx="4.5" ry="2.3" fill={INK} />
      </g>
      <g className="chase-leg chase-leg-b">
        <path d="M56 44 L54 54" stroke={INK} strokeWidth="3" strokeLinecap="round" />
        <ellipse cx="56" cy="55" rx="4.5" ry="2.3" fill={INK} />
      </g>
      {/* bowl */}
      <path d="M24 24 L74 24 Q74 47 49 47 Q24 47 24 24 Z" fill={BLUE} stroke={INK} strokeWidth="2.6" strokeLinejoin="round" />
      <ellipse cx="49" cy="24" rx="25" ry="5" fill={BLUE_DARK} stroke={INK} strokeWidth="2.4" />
      <path d="M30 31 Q32 40 40 43" stroke="#93c5fd" strokeWidth="2.2" fill="none" strokeLinecap="round" />
      {/* determined eyes */}
      <ellipse cx="50" cy="34" rx="4.2" ry="4.6" fill="#ffffff" stroke={INK} strokeWidth="1.6" />
      <ellipse cx="62" cy="34" rx="4.2" ry="4.6" fill="#ffffff" stroke={INK} strokeWidth="1.6" />
      <circle className="chase-pupil" cx="52" cy="35" r="2" fill={INK} />
      <circle className="chase-pupil" cx="64" cy="35" r="2" fill={INK} />
      <path d="M45 28 L54 30.5" stroke={INK} strokeWidth="2.2" strokeLinecap="round" />
      <path d="M58 30.5 L67 28" stroke={INK} strokeWidth="2.2" strokeLinecap="round" />
      {/* sparks */}
      <g className="chase-spark" fill={GOLD} stroke={INK} strokeWidth="1.2" strokeLinejoin="round">
        <path d="M74 6 L79 3 L77 12 Z" />
        <path d="M66 4 L69 0 L70 9 Z" />
      </g>
    </svg>
  );
}

export function DewaChase({ label, fast = false, className = "" }: {
  label?: string;
  fast?: boolean;
  className?: string;
}) {
  return (
    <div className={`chase ${fast ? "chase-fast" : ""} ${className}`} role="img" aria-label="Ciduk mengejar Dewa">
      <div className="chase-ground" />
      <div className="chase-run">
        <div className="chase-ciduk-lunge">
          <div className="chase-hop">
            <Ciduk />
          </div>
          <span className="chase-dust" />
          <span className="chase-dust chase-dust-2" />
        </div>
        <div className="chase-dewa-jump">
          <div className="chase-bob">
            <Dewa />
          </div>
        </div>
        <span className="chase-pop">CIDUK!</span>
      </div>
      {label && <span className="chase-label">{label}</span>}
    </div>
  );
}

// Intro on every page load (first visit or refresh): rendered in the server HTML so it covers the
// first paint (no flash of the page underneath). First visit ever: 5 s with the brand title;
// afterwards ~2.5 s. Click to skip. CSS hides it without JS / with reduced motion.
const LINES: [string, string][] = [
  ["Lagi ngejar dewa...", "Chasing the gods..."],
  ["Dewa kabur ke mirror baru!", "The god fled to a new mirror!"],
  ["Ciduk siap beraksi", "Scoop ready for action"],
  ["Hampir kena... CIDUK!", "Almost... SCOOPED!"],
  ["Situs judol, jangan lari!", "Gambling site, don't run!"],
  ["Menyisir internet Indonesia", "Sweeping the Indonesian web"],
];
const SEEN_KEY = "ciduk_intro_seen";
const FIRST_MS = 5000;
const REPEAT_MS = 2500;
const FADE_MS = 350;

type IntroState = { key: string; first: boolean; leaving: boolean; line: number };

export function ChaseIntroGate() {
  const pathname = usePathname();
  const { lang } = useLang();
  const [state, setState] = useState<IntroState | null>({ key: pathname, first: false, leaving: false, line: 0 });
  // Decided once per page load (survives React's dev double-invoked effects).
  const boot = useRef<{ first: boolean; path: string; navigated: boolean } | null>(null);

  useEffect(() => {
    if (!boot.current) {
      let first = false;
      try {
        first = !window.localStorage.getItem(SEEN_KEY);
        window.localStorage.setItem(SEEN_KEY, "1");
      } catch {
        first = false;
      }
      boot.current = { first, path: pathname, navigated: false };
    }
    if (pathname !== boot.current.path) boot.current.navigated = true;
    const onBoot = !boot.current.navigated;
    // Only a real page load (first visit / refresh) gets the intro; moving between pages
    // inside the site uses the pages' own soft transition instead.
    if (!onBoot) {
      setState(null);
      return;
    }
    const first = onBoot && boot.current.first;
    // On load the overlay is already on screen since the first paint: count from there.
    const paint = performance.getEntriesByName("first-contentful-paint")[0]?.startTime;
    const elapsed = onBoot && paint !== undefined ? Math.max(0, performance.now() - paint) : 0;
    const total = Math.max(900, (first ? FIRST_MS : REPEAT_MS) - elapsed);
    setState({ key: pathname, first, leaving: false, line: Math.floor(Math.random() * LINES.length) });
    const fade = window.setTimeout(() => setState((s) => s && { ...s, leaving: true }), total - FADE_MS);
    const done = window.setTimeout(() => setState(null), total);
    return () => {
      window.clearTimeout(fade);
      window.clearTimeout(done);
    };
  }, [pathname]);

  if (!state) return null;
  const [id, en] = LINES[state.line];
  return (
    <div
      key={state.key}
      className={`chase-overlay ${state.leaving ? "chase-overlay-leaving" : ""}`}
      onClick={() => setState(null)}
      role="presentation"
    >
      <div className="w-[min(760px,92vw)]">
        <div className={`chase-brand ${state.first ? "chase-brand-on" : ""}`}>
          <BrandMark className="h-14 w-14" />
          <div>
            <p className="font-display text-3xl font-bold tracking-tight">CidukDewa</p>
            <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-muted-foreground">
              {lang === "id" ? "Pemburu web ilegal di Indonesia" : "Hunting illegal websites in Indonesia"}
            </p>
          </div>
        </div>
        <DewaChase className="chase-intro" />
        <p className="mt-3 text-center font-mono text-[11px] uppercase tracking-[0.22em] text-muted-foreground">
          {lang === "id" ? id : en}
        </p>
        <p className="mt-2 text-center text-[10px] text-muted-foreground opacity-70">
          {lang === "id" ? "klik untuk lewati" : "click to skip"}
        </p>
      </div>
    </div>
  );
}
