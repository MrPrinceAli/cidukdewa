"use client";

import { useEffect, useRef, type CSSProperties } from "react";
import { useLang } from "@/lib/i18n";
import { Dewa, Ciduk } from "@/components/dewa-chase";

// Stylised judol-site previews (invented brands — not real sites) floating in 3D.
type Shot = {
  brand: string; tag: string; hue: number;
  x: number; y: number; z: number; rot: number; rx: number; w: number; d: number;
};

const SHOTS: Shot[] = [
  { brand: "SLOT88",  tag: "slot gacor",  hue: 275, x: 15, y: 19, z: 80, rot: -13, rx: -6, w: 27, d: 0 },
  { brand: "TOTO4D",  tag: "togel online", hue: 328, x: 85, y: 15, z: 45, rot: 13, rx: -6, w: 25, d: 0.5 },
  { brand: "GACOR77", tag: "maxwin x500", hue: 95,  x: 11, y: 53, z: 98, rot: 9,  rx: 3,  w: 26, d: 1.0 },
  { brand: "ZEUSWIN", tag: "pragmatic",   hue: 45,  x: 89, y: 52, z: 58, rot: -10, rx: 3, w: 25, d: 0.3 },
  { brand: "MACAU99", tag: "live casino", hue: 190, x: 19, y: 83, z: 70, rot: 8,  rx: 8,  w: 24, d: 0.9 },
  { brand: "RTP168",  tag: "rtp 98%",     hue: 0,   x: 83, y: 83, z: 88, rot: -7, rx: 8,  w: 24, d: 1.5 },
  { brand: "TOGELUP", tag: "4D · 10jt",   hue: 232, x: 51, y: 6,  z: 18, rot: 4,  rx: -10, w: 22, d: 1.8 },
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
      aria-label={t("Situs judol melayang ditangkap sang dewa di tengah", "Gambling sites floating as the dewa scoops them up")}
    >
      <div className="orbit-scene" aria-hidden="true">
        <span className="oswirl" />
        <span className="oswirl oswirl-2" />

        {/* floating judol-site previews */}
        {SHOTS.map((s, i) => (
          <div
            key={`${s.brand}-${i}`}
            className="shot"
            style={{
              "--x": `${s.x}%`, "--y": `${s.y}%`, "--z": `${s.z}px`,
              "--rot": `${s.rot}deg`, "--rx": `${s.rx}deg`, "--w": `${s.w}cqmin`,
              "--d": `${s.d}s`, "--h": `${s.hue}`,
            } as CSSProperties}
          >
            <div className="shot-f">
              <div className="shot-bar"><i /><i /><i /><span>{s.brand.toLowerCase()}.id</span></div>
              <div className="shot-body">
                <div className="shot-logo">{s.brand}</div>
                <div className="shot-reels"><span>7</span><span>★</span><span>7</span></div>
                <div className="shot-row">
                  <span className="shot-tag">{s.tag}</span>
                  <span className="shot-cta">DAFTAR</span>
                </div>
              </div>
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
  );
}
