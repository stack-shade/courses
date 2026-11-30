"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { Theme } from "@astryxdesign/core/theme";
import { LinkProvider } from "@astryxdesign/core/Link";
import { themes, defaultThemeSlug } from "@/astryx-themes";
import { SmartLink } from "@/components/smart-link";

type ColorMode = "light" | "dark";

/** Same key as the main StackShade site, so the choice carries across. */
const STORAGE_KEY = "stackshade-theme";

const ColorModeContext = createContext<{ mode: ColorMode; toggle: () => void }>({
  mode: "light",
  toggle: () => {},
});

export function useColorMode() {
  return useContext(ColorModeContext);
}

/**
 * Saved choice, else the OS preference. Read from storage, not from
 * <html data-theme>: the Theme component rewrites that attribute with the
 * first-render mode before this runs.
 */
function initialMode(): ColorMode {
  if (typeof window === "undefined") return "light";
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === "dark" || saved === "light") return saved;
  } catch {}
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function Providers({ children }: { children: React.ReactNode }) {
  // Server and first client render agree on "light"; the saved/OS mode is
  // applied right after hydration (the pre-paint script in layout.tsx has
  // already set data-theme on <html>, so the page does not flash).
  const [mode, setMode] = useState<ColorMode>("light");

  useEffect(() => {
    setMode(initialMode());
    const onStorage = (e: StorageEvent) => {
      if (e.key === STORAGE_KEY && (e.newValue === "dark" || e.newValue === "light")) setMode(e.newValue);
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", mode === "dark");
  }, [mode]);

  const toggle = useCallback(() => {
    setMode((current) => {
      const next = current === "dark" ? "light" : "dark";
      try {
        localStorage.setItem(STORAGE_KEY, next);
      } catch {
        // Storage can be unavailable (private mode); the toggle still works.
      }
      return next;
    });
  }, []);

  return (
    <ColorModeContext.Provider value={{ mode, toggle }}>
      <Theme theme={themes[defaultThemeSlug]} mode={mode}>
        <LinkProvider component={SmartLink}>{children}</LinkProvider>
      </Theme>
    </ColorModeContext.Provider>
  );
}
