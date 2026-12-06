"use client";

import type { CSSProperties } from "react";
import { useLang } from "@/lib/i18n";
import { Dewa, Ciduk } from "@/components/dewa-chase";

type Tone = "accent" | "success" | "warning" | "muted";
type Chip = { label: string; tone: Tone };

// Outer ring: sample candidate domains + judol markers being swept in.
const RING_OUT: Chip[] = [
  { label: "slot-gacor-01.id", tone: "warning" },
  { label: "togel-online.id", tone: "muted" },
  { label: "bandar-bola.id", tone: "success" },
  { label: "maxwin", tone: "accent" },
  { label: "rtp live", tone: "muted" },
  { label: "scatter", tone: "warning" },
];

// Inner ring: the keywords/instruments the engine fingerprints on the page.
const RING_IN: Chip[] = [
  { label: "slot gacor", tone: "accent" },
  { label: "togel", tone: "muted" },
  { label: "QRIS", tone: "success" },
  { label: "Zeus", tone: "warning" },
  { label: "pg soft", tone: "muted" },
];

function orbitItems(chips: Chip[], radius: string) {
  const n = chips.length;
  return chips.map((c, i) => (
    <span
      key={c.label}
      className="orbit-item"
      style={{ "--a": `${(i * 360) / n}deg`, "--r": radius } as CSSProperties}
    >
      <span className={`orbit-chip orbit-chip--${c.tone}`}>{c.label}</span>
    </span>
  ));
}

export function OrbitGallery() {
  const { t } = useLang();
  const L = (id: string, en: string) => t(id, en);

  return (
    <div className="border border-foreground/15 bg-card">
      <div className="flex items-center justify-between border-b border-foreground/10 px-5 py-3.5">
        <span className="font-display text-sm font-semibold">{L("Perburuan", "The hunt")}</span>
        <span className="flex items-center gap-1.5 font-mono text-[9px] uppercase tracking-[0.16em] text-muted-foreground">
          <span className="h-1.5 w-1.5 rounded-full bg-success orbit-live" />
          {L("Langsung", "Live")}
        </span>
      </div>

      <div className="orbit-field" role="img" aria-label={L("Dewa judol sedang diciduk", "The gambling 'god' getting scooped")}>
        <span className="orbit-grid" aria-hidden="true" />

        {/* orbiting evidence */}
        <div className="orbit orbit-out" aria-hidden="true">{orbitItems(RING_OUT, "41cqmin")}</div>
        <div className="orbit orbit-in" aria-hidden="true">{orbitItems(RING_IN, "26cqmin")}</div>

        {/* center: the dewa, caught */}
        <div className="orbit-core" aria-hidden="true">
          <span className="orbit-spot" />
          <span className="orbit-reticle" />
          <span className="orbit-pulse" />
          <div className="orbit-dewa">
            <Dewa />
          </div>
          <div className="orbit-scoop">
            <Ciduk />
          </div>
          <span className="orbit-tag">CIDUK!</span>
        </div>
      </div>

      <div className="flex items-center justify-between border-t border-foreground/10 px-5 py-3 font-mono text-[9px] uppercase tracking-[0.14em] text-muted-foreground">
        <span>{L("Menyisir jaringan judol", "Sweeping judol networks")}</span>
        <span className="text-success">{L("1 tertangkap", "1 scooped")}</span>
      </div>
    </div>
  );
}
