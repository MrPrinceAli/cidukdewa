"use client";

import type { CSSProperties } from "react";
import { useLang } from "@/lib/i18n";
import { Dewa, Ciduk } from "@/components/dewa-chase";

// Floating 3D "sticker" cards — judol markers the engine sweeps up around the dewa.
type Card = {
  label: string;
  emoji: string;
  color: string;
  x: number; y: number; z: number; // position (%) + depth (cqmin)
  ry: number; rx: number;          // 3D tilt
  d: number;                        // float delay (s)
};

const CARDS: Card[] = [
  { label: "SLOT GACOR",       emoji: "🎰", color: "#a3e635", x: 17, y: 17, z: 70,  ry: 26,  rx: -8, d: 0 },
  { label: "TOGEL",            emoji: "🔢", color: "#ec4899", x: 82, y: 13, z: 40,  ry: -28, rx: -6, d: 0.6 },
  { label: "QRIS",             emoji: "💳", color: "#22d3ee", x: 9,  y: 45, z: 90,  ry: 30,  rx: 2,  d: 1.2 },
  { label: "RTP LIVE",         emoji: "📈", color: "#fb923c", x: 90, y: 47, z: 55,  ry: -30, rx: 2,  d: 0.3 },
  { label: "ZEUS",             emoji: "⚡", color: "#a78bfa", x: 15, y: 79, z: 60,  ry: 24,  rx: 8,  d: 0.9 },
  { label: "MAXWIN",           emoji: "💰", color: "#facc15", x: 85, y: 81, z: 75,  ry: -24, rx: 9,  d: 1.5 },
  { label: "SCATTER",          emoji: "🎲", color: "#34d399", x: 40, y: 7,  z: 20,  ry: 10,  rx: -12, d: 1.8 },
  { label: "slot-gacor-01.id", emoji: "🔗", color: "#f43f5e", x: 61, y: 93, z: 30,  ry: -8,  rx: 10, d: 2.1 },
];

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

      <div className="orbit-field" role="img" aria-label={L("Dewa judol sedang diciduk, dikelilingi bukti", "The gambling 'god' getting scooped, surrounded by evidence")}>
        <span className="orbit-grid" aria-hidden="true" />

        <div className="orbit-scene" aria-hidden="true">
          {/* 3D swirl rings */}
          <span className="oswirl" />
          <span className="oswirl oswirl-2" />

          {/* floating sticker cards */}
          {CARDS.map((c) => (
            <div
              key={c.label}
              className="ocard"
              style={{
                "--x": `${c.x}%`, "--y": `${c.y}%`, "--z": `${c.z}px`,
                "--ry": `${c.ry}deg`, "--rx": `${c.rx}deg`, "--d": `${c.d}s`, "--c": c.color,
              } as CSSProperties}
            >
              <div className="ocard-float">
                <div className="ocard-art"><span>{c.emoji}</span></div>
                <div className="ocard-cap">{c.label}</div>
              </div>
            </div>
          ))}

          {/* center: the dewa, caught */}
          <div className="orbit-core">
            <span className="orbit-spot" />
            <span className="orbit-pulse" />
            <div className="orbit-dewa"><Dewa /></div>
            <div className="orbit-scoop"><Ciduk /></div>
            <span className="orbit-tag">CIDUK!</span>
          </div>
        </div>
      </div>

      <div className="flex items-center justify-between border-t border-foreground/10 px-5 py-3 font-mono text-[9px] uppercase tracking-[0.14em] text-muted-foreground">
        <span>{L("Menyisir jaringan judol", "Sweeping judol networks")}</span>
        <span className="text-success">{L("1 tertangkap", "1 scooped")}</span>
      </div>
    </div>
  );
}
