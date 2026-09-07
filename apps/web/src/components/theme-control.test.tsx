import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ThemeControl } from "@/components/theme-control";
import {
  applyThemePreference,
  createThemeBootstrapScript,
  normalizeThemePreference,
  persistBrowserThemePreference,
  readBrowserThemePreference,
  readStoredThemePreference,
  resolveThemePreference,
  THEME_STORAGE_KEY
} from "@/lib/theme";

const originalMatchMedia = window.matchMedia;
let mediaMatches = false;
let mediaListeners = new Set<() => void>();

function installThemeMedia() {
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    writable: true,
    value: vi.fn().mockImplementation(() => ({
      get matches() {
        return mediaMatches;
      },
      media: "(prefers-color-scheme: dark)",
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn((_type: string, listener: () => void) => {
        mediaListeners.add(listener);
      }),
      removeEventListener: vi.fn((_type: string, listener: () => void) => {
        mediaListeners.delete(listener);
      }),
      dispatchEvent: vi.fn()
    }))
  });
}

function changeSystemTheme(dark: boolean) {
  mediaMatches = dark;
  mediaListeners.forEach((listener) => listener());
}

beforeEach(() => {
  mediaMatches = false;
  mediaListeners = new Set();
  window.localStorage.clear();
  delete document.documentElement.dataset.theme;
  delete document.documentElement.dataset.themePreference;
  installThemeMedia();
});

afterEach(() => {
  vi.restoreAllMocks();
  if (originalMatchMedia) {
    Object.defineProperty(window, "matchMedia", {
      configurable: true,
      writable: true,
      value: originalMatchMedia
    });
  }
});

describe("theme preference utilities", () => {
  it("fails invalid preferences closed to system and resolves them deterministically", () => {
    expect(normalizeThemePreference("sepia")).toBe("system");
    expect(resolveThemePreference("system", true)).toBe("dark");
    expect(resolveThemePreference("system", false)).toBe("light");
    expect(resolveThemePreference("light", true)).toBe("light");
  });

  it("applies both preference and resolved theme to the document root", () => {
    expect(applyThemePreference(document.documentElement, "system", true)).toBe("dark");
    expect(document.documentElement).toHaveAttribute("data-theme-preference", "system");
    expect(document.documentElement).toHaveAttribute("data-theme", "dark");
  });

  it("fails safely when a hardened context blocks the storage property", () => {
    const blockedStorage = Object.defineProperty({}, "localStorage", {
      configurable: true,
      get() {
        throw new DOMException("Storage is unavailable", "SecurityError");
      }
    }) as Window;

    expect(readBrowserThemePreference(blockedStorage)).toBe("system");
    expect(() => persistBrowserThemePreference("dark", blockedStorage)).not.toThrow();
  });

  it("uses the organization default only when the browser has no personal choice", () => {
    expect(readStoredThemePreference(window.localStorage)).toBeNull();
    new Function(createThemeBootstrapScript("light"))();
    expect(document.documentElement).toHaveAttribute("data-theme", "light");
    expect(document.documentElement).toHaveAttribute("data-theme-preference", "organization");

    window.localStorage.setItem(THEME_STORAGE_KEY, "dark");
    new Function(createThemeBootstrapScript("light"))();
    expect(document.documentElement).toHaveAttribute("data-theme", "dark");
    expect(document.documentElement).toHaveAttribute("data-theme-preference", "dark");
  });
});

describe("ThemeControl", () => {
  it("hydrates from a persisted preference and saves explicit changes", async () => {
    window.localStorage.setItem(THEME_STORAGE_KEY, "dark");
    render(<ThemeControl />);

    const control = screen.getByRole("combobox", { name: "Color theme" });
    await waitFor(() => expect(control).toHaveValue("dark"));
    expect(document.documentElement).toHaveAttribute("data-theme", "dark");

    fireEvent.change(control, { target: { value: "light" } });
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("light");
    expect(document.documentElement).toHaveAttribute("data-theme", "light");
  });

  it("tracks operating-system changes only while System is selected", async () => {
    window.localStorage.setItem(THEME_STORAGE_KEY, "system");
    render(<ThemeControl />);

    const control = screen.getByRole("combobox", { name: "Color theme" });
    await waitFor(() => expect(control).toHaveValue("system"));
    expect(document.documentElement).toHaveAttribute("data-theme", "light");

    changeSystemTheme(true);
    expect(document.documentElement).toHaveAttribute("data-theme", "dark");

    fireEvent.change(control, { target: { value: "light" } });
    changeSystemTheme(true);
    expect(document.documentElement).toHaveAttribute("data-theme", "light");
  });
});
