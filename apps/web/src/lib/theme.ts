export const THEME_STORAGE_KEY = "nei-color-theme";

export type ThemePreference = "light" | "dark" | "system";
export type ResolvedTheme = Exclude<ThemePreference, "system">;

export function normalizeThemePreference(value: unknown): ThemePreference {
  return value === "light" || value === "dark" || value === "system"
    ? value
    : "system";
}

export function resolveThemePreference(
  preference: ThemePreference,
  prefersDark: boolean
): ResolvedTheme {
  if (preference === "system") {
    return prefersDark ? "dark" : "light";
  }
  return preference;
}

export function readThemePreference(storage: Pick<Storage, "getItem">): ThemePreference {
  try {
    return normalizeThemePreference(storage.getItem(THEME_STORAGE_KEY));
  } catch {
    return "system";
  }
}

export function persistThemePreference(
  storage: Pick<Storage, "setItem">,
  preference: ThemePreference
): void {
  try {
    storage.setItem(THEME_STORAGE_KEY, preference);
  } catch {
    // Storage can be unavailable in hardened or private browser contexts.
  }
}

type BrowserStorageOwner = {
  readonly localStorage: Pick<Storage, "getItem" | "setItem">;
};

export function readBrowserThemePreference(
  storageOwner?: BrowserStorageOwner
): ThemePreference {
  const owner =
    storageOwner ?? (typeof window === "undefined" ? undefined : window);
  if (!owner) return "system";
  try {
    return readThemePreference(owner.localStorage);
  } catch {
    return "system";
  }
}

export function persistBrowserThemePreference(
  preference: ThemePreference,
  storageOwner?: BrowserStorageOwner
): void {
  const owner =
    storageOwner ?? (typeof window === "undefined" ? undefined : window);
  if (!owner) return;
  try {
    persistThemePreference(owner.localStorage, preference);
  } catch {
    // The storage property itself can be unavailable in hardened contexts.
  }
}

export function applyThemePreference(
  root: HTMLElement,
  preference: ThemePreference,
  prefersDark: boolean
): ResolvedTheme {
  const resolved = resolveThemePreference(preference, prefersDark);
  root.dataset.themePreference = preference;
  root.dataset.theme = resolved;
  return resolved;
}

/**
 * Runs before hydration so a persisted explicit theme never flashes the
 * system theme. Keep this dependency-free: it is injected into the document
 * head with the request CSP nonce.
 */
export const THEME_BOOTSTRAP_SCRIPT = `
(function () {
  var preference = "system";
  try {
    var stored = window.localStorage.getItem("${THEME_STORAGE_KEY}");
    if (stored === "light" || stored === "dark" || stored === "system") {
      preference = stored;
    }
  } catch (_) {}
  var prefersDark = false;
  try {
    prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
  } catch (_) {}
  var resolved = preference === "system" ? (prefersDark ? "dark" : "light") : preference;
  var root = document.documentElement;
  root.dataset.themePreference = preference;
  root.dataset.theme = resolved;
})();`;
