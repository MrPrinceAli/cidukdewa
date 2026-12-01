import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "CidukDewa · OSINT & CTI Platform",
  description:
    "Find broadly. Inspect safely. Verify skeptically. Report responsibly.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="id" className="dark">
      <body>{children}</body>
    </html>
  );
}
