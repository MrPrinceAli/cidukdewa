"use client";

import { useEffect, useRef, type CSSProperties } from "react";
import { useLang } from "@/lib/i18n";
import { Dewa, Ciduk } from "@/components/dewa-chase";

// Brutalist floating type — raw judol words scattered in 3D, blending around the dewa.
type Kind = "fill" | "out" | "ghost";
type Tok = {
  t: string;
  kind: Kind;
  c?: string;        // color
  x: number; y: number; z: number;
  rot: number; s: number; d: number; // rotation(deg), size(cqmin), float delay(s)
};

const TOKENS: Tok[] = [
  // huge ghosts behind, blended into the scene
  { t: "JUDOL",   kind: "ghost", x: 50, y: 40, z: -140, rot: -6,  s: 30, d: 0 },
  { t: "GACOR",   kind: "ghost", x: 42, y: 72, z: -110, rot: 8,   s: 22, d: 1 },
  { t: "TOTO",    kind: "ghost", x: 66, y: 22, z: -120, rot: -12, s: 20, d: 2 },
  // mid / front raw tokens
  { t: "SLOT",    kind: "fill",  c: "#a3e635", x: 16, y: 20, z: 70,  rot: -14, s: 12, d: 0.2 },
  { t: "GACOR",   kind: "out",   c: "#a3e635", x: 27, y: 28, z: 55,  rot: -14, s: 9,  d: 0.4 },
  { t: "TOGEL",   kind: "fill",  c: "#ec4899", x: 83, y: 16, z: 50,  rot: 10,  s: 11, d: 0.7 },
  { t: "QRIS",    kind: "out",   c: "#22d3ee", x: 11, y: 50, z: 95,  rot: 6,   s: 10, d: 1.1 },
  { t: "RTP",     kind: "fill",  c: "#fb923c", x: 90, y: 50, z: 60,  rot: -8,  s: 12, d: 0.3 },
  { t: "⚡ZEUS",  kind: "fill",  c: "#a78bfa", x: 18, y: 80, z: 65,  rot: 7,   s: 11, d: 0.9 },
  { t: "MAXWIN",  kind: "out",   c: "#facc15", x: 84, y: 82, z: 80,  rot: -6,  s: 10, d: 1.5 },
  { t: "SCATTER", kind: "ghost", x: 36, y: 10, z: 10,  rot: 9,   s: 8,  d: 1.8 },
  { t: "slot-gacor-01.id", kind: "fill", c: "#f43f5e", x: 62, y: 92, z: 30, rot: -4, s: 6, d: 2.1 },
];

export function OrbitGallery() {
  const { t } = useLang();
  const ref = useRef<HTMLDivElement>(null);

  // Layered parallax: cursor tilts the 3D scene (depth layers shift at different
  // rates) and scrolling drifts it against the page. Skipped for reduced motion.
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;

    let raf = 0, mx = 0, my = 0, sy = 0;
    const apply = () => {
      el.style.setProperty("--mx", mx.toFixed(3));
      el.style.setProperty("--my", my.toFixed(3));
      el.style.setProperty("--sy", sy.toFixed(3));
      raf = 0;
    };
    const schedule = () => { if (!raf) raf = requestAnimationFrame(apply); };
    const onMove = (e: PointerEvent) => {
      mx = (e.clientX / window.innerWidth - 0.5) * 2;
      my = (e.clientY / window.innerHeight - 0.5) * 2;
      schedule();
    };
    const onScroll = () => {
      const r = el.getBoundingClientRect();
      sy = ((r.top + r.height / 2) - window.innerHeight / 2) / window.innerHeight;
      schedule();
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    return () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("scroll", onScroll);
      if (raf) cancelAnimationFrame(raf);
    };
  }, []);

  return (
    <div
      ref={ref}
      className="orbit-field"
      role="img"
      aria-label={t("Dewa judol diciduk di tengah jejak bukti", "The gambling 'god' scooped amid a trail of evidence")}
    >
      <div className="orbit-scene" aria-hidden="true">
        {/* 3D swirl rings */}
        <span className="oswirl" />
        <span className="oswirl oswirl-2" />

        {/* brutalist floating words */}
        {TOKENS.map((k, i) => (
          <span
            key={`${k.t}-${i}`}
            className={`otoken otoken--${k.kind}`}
            style={{
              "--x": `${k.x}%`, "--y": `${k.y}%`, "--z": `${k.z}px`,
              "--rot": `${k.rot}deg`, "--s": `${k.s}cqmin`, "--d": `${k.d}s`,
              "--c": k.c ?? "hsl(var(--foreground))",
            } as CSSProperties}
          >
            <span className="otoken-f">{k.t}</span>
          </span>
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
  );
}
