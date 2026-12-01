"use client";

import { createContext, useContext, useEffect, useState } from "react";

export type Lang = "en" | "id";

type LanguageContextValue = {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: (id: string, en: string) => string;
};

const LanguageContext = createContext<LanguageContextValue | null>(null);

export function LanguageProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangState] = useState<Lang>("en");

  useEffect(() => {
    const saved = window.localStorage.getItem("ciduk_lang");
    if (saved === "id" || saved === "en") setLangState(saved);
  }, []);

  useEffect(() => {
    window.localStorage.setItem("ciduk_lang", lang);
    document.documentElement.lang = lang;
  }, [lang]);

  const t = (id: string, en: string) => (lang === "id" ? id : en);

  return (
    <LanguageContext.Provider value={{ lang, setLang: setLangState, t }}>
      {children}
    </LanguageContext.Provider>
  );
}

export function useLang(): LanguageContextValue {
  const ctx = useContext(LanguageContext);
  if (!ctx) throw new Error("useLang must be used inside LanguageProvider");
  return ctx;
}

export function pick(lang: Lang, id: string, en: string): string {
  return lang === "id" ? id : en;
}
