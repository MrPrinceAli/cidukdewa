import type { Metadata } from "next";
import { Fraunces, Inter, JetBrains_Mono } from "next/font/google";
import { LanguageProvider } from "@/lib/i18n";
import { ChaseIntroGate } from "@/components/dewa-chase";
import "./globals.css";

const sans = Inter({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

const display = Fraunces({
  subsets: ["latin"],
  variable: "--font-display",
  display: "swap",
  weight: ["400", "500", "600", "700", "900"],
});

const mono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  display: "swap",
  weight: ["400", "500", "700"],
});

export const metadata: Metadata = {
  title: "CidukDewa · Discovery engine for illegal websites in Indonesia",
  description:
    "CidukDewa sweeps public feeds, targeted search results, and seed links to find suspected illegal websites. Inspection stays safe, evidence stays sealed, decisions stay with the analyst.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${sans.variable} ${display.variable} ${mono.variable}`}>
      <body>
        <noscript>
          <style>{".chase-overlay{display:none!important}"}</style>
        </noscript>
        <LanguageProvider>
          <ChaseIntroGate />
          {children}
        </LanguageProvider>
      </body>
    </html>
  );
}
