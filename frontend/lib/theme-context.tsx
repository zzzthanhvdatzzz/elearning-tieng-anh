"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { normalizeTheme, resolveTheme, themeStorageKey, type Theme } from "./theme";

type ThemeContextValue = {
  theme: Theme;
  setTheme: (theme: Theme) => void;
  toggleTheme: () => void;
};

const ThemeContext = createContext<ThemeContextValue | null>(null);

function applyTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme;
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setSelectedTheme] = useState<Theme>("light");

  useEffect(() => {
    const media = window.matchMedia?.("(prefers-color-scheme: dark)");
    function applyStoredOrSystem() {
      let stored: Theme | null = null;
      try {
        stored = normalizeTheme(window.localStorage.getItem(themeStorageKey));
      } catch {
        // An embedded or private browser may deny access to storage.
      }
      const next = resolveTheme(stored, media?.matches ?? false);
      applyTheme(next);
      setSelectedTheme(next);
    }
    applyStoredOrSystem();

    media?.addEventListener("change", applyStoredOrSystem);
    function syncTheme(event: StorageEvent) {
      if (event.key === themeStorageKey || event.key === null) applyStoredOrSystem();
    }
    window.addEventListener("storage", syncTheme);
    return () => {
      media?.removeEventListener("change", applyStoredOrSystem);
      window.removeEventListener("storage", syncTheme);
    };
  }, []);

  function setTheme(nextTheme: Theme) {
    setSelectedTheme(nextTheme);
    applyTheme(nextTheme);
    try {
      window.localStorage.setItem(themeStorageKey, nextTheme);
    } catch {
      // The switch still works for the current page when storage is unavailable.
    }
  }

  const value: ThemeContextValue = {
    theme,
    setTheme,
    toggleTheme: () => setTheme(theme === "dark" ? "light" : "dark"),
  };

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  const context = useContext(ThemeContext);
  if (!context) throw new Error("useTheme requires ThemeProvider");
  return context;
}
