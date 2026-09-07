export const THEME_STORAGE_KEY = "nei-color-theme";

export type ThemePreference = "light" | "dark" | "system";
export type ResolvedTheme = Exclude<ThemePreference, "system">;

export function normalizeThemePreference(value: unknown): ThemePreference {
  return value === "light" || value === "dark" || value === "system"
    ? value
    : "system";
}

export function normalizeStoredThemePreference(value: unknown): ThemePreference | null {
  return value === "light" || value === "dark" || value === "system"
    ? value
    : null;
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
    return normalizeStoredThemePreference(storage.getItem(THEME_STORAGE_KEY)) ?? "system";
  } catch {
    return "system";
  }
}

export function readStoredThemePreference(
  storage: Pick<Storage, "getItem">
): ThemePreference | null {
  try {
    return normalizeStoredThemePreference(storage.getItem(THEME_STORAGE_KEY));
  } catch {
    return null;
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

export function readStoredBrowserThemePreference(
  storageOwner?: BrowserStorageOwner
): ThemePreference | null {
  const owner =
    storageOwner ?? (typeof window === "undefined" ? undefined : window);
  if (!owner) return null;
  try {
    return readStoredThemePreference(owner.localStorage);
  } catch {
    return null;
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

/** Runs before hydration so neither a personal override nor the tenant default flashes. */
export function createThemeBootstrapScript(
  organizationDefault: ResolvedTheme = "dark"
): string {
  const safeDefault = organizationDefault === "light" ? "light" : "dark";
  return `
(function () {
  var organizationDefault = "${safeDefault}";
  var preference = null;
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
  var resolved = preference === null
    ? organizationDefault
    : preference === "system"
      ? (prefersDark ? "dark" : "light")
      : preference;
  var root = document.documentElement;
  root.dataset.themePreference = preference === null ? "organization" : preference;
  root.dataset.theme = resolved;
})();`;
}

export const THEME_BOOTSTRAP_SCRIPT = createThemeBootstrapScript("dark");
