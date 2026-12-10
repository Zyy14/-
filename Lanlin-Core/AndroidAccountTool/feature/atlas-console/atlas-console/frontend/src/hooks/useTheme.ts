import { useCallback, useEffect, useState } from "react";

export type Theme = "dark" | "light";

export const THEME_STORAGE_KEY = "logogen-theme";
export const THEME_EVENT_NAME = "logogen-theme-change";

function readInitialTheme(): Theme {
  if (typeof window === "undefined") return "dark";
  try {
    return window.localStorage.getItem(THEME_STORAGE_KEY) === "light"
      ? "light"
      : "dark";
  } catch {
    return "dark";
  }
}

function isTheme(value: unknown): value is Theme {
  return value === "dark" || value === "light";
}

export function useTheme() {
  const [theme, setThemeState] = useState<Theme>(readInitialTheme);

  // Keep the DOM and storage in sync with React state.
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document
      .querySelector('meta[name="theme-color"]')
      ?.setAttribute("content", theme === "dark" ? "#0c1410" : "#f3f2ec");
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // localStorage can be unavailable in private or restricted contexts.
    }
  }, [theme]);

  // The custom event synchronizes every useTheme hook in the same window.
  // The storage event covers other tabs.
  useEffect(() => {
    const handleThemeEvent = (event: Event) => {
      const nextTheme = (event as CustomEvent<unknown>).detail;
      if (!isTheme(nextTheme)) return;
      setThemeState((previous) => (previous === nextTheme ? previous : nextTheme));
    };
    const handleStorage = (event: StorageEvent) => {
      if (event.key !== THEME_STORAGE_KEY) return;
      const nextTheme = event.newValue === "light" ? "light" : "dark";
      setThemeState(nextTheme);
    };
    window.addEventListener(THEME_EVENT_NAME, handleThemeEvent);
    window.addEventListener("storage", handleStorage);
    return () => {
      window.removeEventListener(THEME_EVENT_NAME, handleThemeEvent);
      window.removeEventListener("storage", handleStorage);
    };
  }, []);

  const setTheme = useCallback((nextTheme: Theme) => {
    setThemeState(nextTheme);
    window.dispatchEvent(
      new CustomEvent<Theme>(THEME_EVENT_NAME, { detail: nextTheme }),
    );
  }, []);

  const toggleTheme = useCallback(() => {
    const nextTheme: Theme = theme === "dark" ? "light" : "dark";
    setThemeState(nextTheme);
    window.dispatchEvent(
      new CustomEvent<Theme>(THEME_EVENT_NAME, { detail: nextTheme }),
    );
  }, [theme]);

  return { theme, setTheme, toggleTheme };
}
