"use client";

import { useEffect, useSyncExternalStore } from "react";
import {
  applyThemePreference,
  persistBrowserThemePreference,
  readBrowserThemePreference,
  THEME_STORAGE_KEY,
  type ThemePreference
} from "@/lib/theme";

const SYSTEM_THEME_QUERY = "(prefers-color-scheme: dark)";
const THEME_CHANGE_EVENT = "nei:theme-preference-change";

function prefersDarkTheme(): boolean {
  return window.matchMedia?.(SYSTEM_THEME_QUERY).matches ?? false;
}

function currentPreference(): ThemePreference {
  return readBrowserThemePreference();
}

function serverPreference(): ThemePreference {
  return "system";
}

function subscribeToTheme(onStoreChange: () => void): () => void {
  const media = window.matchMedia?.(SYSTEM_THEME_QUERY);
  const syncTheme = () => {
    const preference = currentPreference();
    applyThemePreference(
      document.documentElement,
      preference,
      media?.matches ?? false
    );
    onStoreChange();
  };
  const handleStorage = (event: StorageEvent) => {
    if (event.key === null || event.key === THEME_STORAGE_KEY) syncTheme();
  };

  window.addEventListener(THEME_CHANGE_EVENT, syncTheme);
  window.addEventListener("storage", handleStorage);
  media?.addEventListener("change", syncTheme);
  return () => {
    window.removeEventListener(THEME_CHANGE_EVENT, syncTheme);
    window.removeEventListener("storage", handleStorage);
    media?.removeEventListener("change", syncTheme);
  };
}

export function ThemeControl() {
  const preference = useSyncExternalStore(
    subscribeToTheme,
    currentPreference,
    serverPreference
  );

  useEffect(() => {
    applyThemePreference(
      document.documentElement,
      preference,
      prefersDarkTheme()
    );
  }, [preference]);

  function changePreference(value: string) {
    const nextPreference: ThemePreference =
      value === "light" || value === "dark" ? value : "system";
    persistBrowserThemePreference(nextPreference);
    applyThemePreference(
      document.documentElement,
      nextPreference,
      prefersDarkTheme()
    );
    window.dispatchEvent(new Event(THEME_CHANGE_EVENT));
  }

  return (
    <label className="theme-control">
      <span className="sr-only">Color theme</span>
      <select
        aria-label="Color theme"
        value={preference}
        onChange={(event) => changePreference(event.target.value)}
      >
        <option value="system">System</option>
        <option value="light">Light</option>
        <option value="dark">Dark</option>
      </select>
    </label>
  );
}
