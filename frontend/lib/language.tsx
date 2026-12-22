"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { localizeTimestamp, normalizeLanguage, translate, type Language, type MessageValue } from "./messages";

const storageKey = "englishhub.language";

type LanguageContextValue = {
  language: Language;
  setLanguage: (language: Language) => void;
  locale: string;
  timestamp: (value: string) => string;
  t: (message: string, ...values: MessageValue[]) => string;
};

const LanguageContext = createContext<LanguageContextValue | null>(null);

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [language, setSelectedLanguage] = useState<Language>("vi");

  useEffect(() => {
    try {
      setSelectedLanguage(normalizeLanguage(window.localStorage.getItem(storageKey)));
    } catch {
      // An embedded or private browser may deny access to storage.
    }

    function syncLanguage(event: StorageEvent) {
      if (event.key === storageKey || event.key === null) {
        setSelectedLanguage(normalizeLanguage(event.newValue));
      }
    }

    window.addEventListener("storage", syncLanguage);
    return () => window.removeEventListener("storage", syncLanguage);
  }, []);

  useEffect(() => {
    document.documentElement.lang = language;
    const title = translate(language, "Học tiếng Anh trực tuyến — Nhóm 05");
    const description = translate(language, "Hệ thống học tiếng Anh cho học sinh THCS và THPT");
    function syncMetadata() {
      if (document.title !== title) document.title = title;
      const meta = document.head.querySelector('meta[name="description"]');
      if (meta && meta.getAttribute("content") !== description) {
        meta.setAttribute("content", description);
      }
    }
    syncMetadata();

    // Next.js can update the head after hydration and client-side navigation.
    const observer = new MutationObserver(syncMetadata);
    observer.observe(document.head, { attributes: true, characterData: true, childList: true, subtree: true });
    return () => observer.disconnect();
  }, [language]);

  function setLanguage(nextLanguage: Language) {
    setSelectedLanguage(nextLanguage);
    try {
      window.localStorage.setItem(storageKey, nextLanguage);
    } catch {
      // The switch still works for the current page when storage is unavailable.
    }
  }

  const value: LanguageContextValue = {
    language,
    setLanguage,
    locale: language === "vi" ? "vi-VN" : "en-GB",
    timestamp: (value) => localizeTimestamp(language, value),
    t: (message, ...values) => translate(language, message, ...values),
  };

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
}

export function useLanguage() {
  const context = useContext(LanguageContext);
  if (!context) throw new Error("useLanguage requires LanguageProvider");
  return context;
}

export function LocalizedText({ message }: { message: string }) {
  return useLanguage().t(message);
}
