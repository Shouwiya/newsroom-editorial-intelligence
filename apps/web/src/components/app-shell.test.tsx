import {
  fireEvent,
  render,
  screen,
  waitFor
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "@/components/app-shell";

const { pathnameState } = vi.hoisted(() => ({
  pathnameState: { value: "/" }
}));

vi.mock("next/navigation", () => ({
  usePathname: () => pathnameState.value
}));

const originalMatchMedia = window.matchMedia;

function useMobileViewport() {
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    writable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: true,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn()
    }))
  });
}

afterEach(() => {
  pathnameState.value = "/";
  vi.restoreAllMocks();
  if (originalMatchMedia) {
    Object.defineProperty(window, "matchMedia", {
      configurable: true,
      writable: true,
      value: originalMatchMedia
    });
  } else {
    Reflect.deleteProperty(window, "matchMedia");
  }
});

describe("AppShell mobile navigation", () => {
  it("keeps the closed rail inert and restores trigger focus after Escape", async () => {
    useMobileViewport();
    const { container, rerender } = render(
      <AppShell>
        <p>Workspace content</p>
      </AppShell>
    );

    const rail = container.querySelector<HTMLElement>("#primary-navigation");
    expect(rail).not.toBeNull();
    await waitFor(() => {
      expect(rail).toHaveAttribute("aria-hidden", "true");
      expect(rail).toHaveAttribute("inert");
    });

    const trigger = screen.getByRole("button", { name: "Open navigation" });
    fireEvent.click(trigger);
    await waitFor(() => {
      expect(rail).not.toHaveAttribute("aria-hidden");
      expect(rail).not.toHaveAttribute("inert");
      expect(rail).toHaveAttribute("role", "dialog");
      expect(rail).toHaveAttribute("aria-modal", "true");
      expect(rail?.contains(document.activeElement)).toBe(true);
    });

    pathnameState.value = "/videos";
    rerender(
      <AppShell>
        <p>Video workspace content</p>
      </AppShell>
    );
    await waitFor(() => {
      expect(rail).toHaveAttribute("aria-hidden", "true");
      expect(rail).toHaveAttribute("inert");
      expect(rail).not.toHaveAttribute("role");
      expect(rail).not.toHaveAttribute("aria-modal");
    });

    fireEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    fireEvent.keyDown(document, { key: "Escape" });
    await waitFor(() => {
      expect(rail).toHaveAttribute("aria-hidden", "true");
      expect(rail).toHaveAttribute("inert");
      expect(trigger).toHaveFocus();
    });
  });
});

describe("AppShell footer navigation", () => {
  it("selects Compliance without leaving Settings selected", () => {
    pathnameState.value = "/settings/compliance";
    render(
      <AppShell>
        <p>Compliance content</p>
      </AppShell>
    );

    expect(screen.getByRole("link", { name: "Compliance" })).toHaveAttribute(
      "aria-current",
      "page"
    );
    expect(screen.getByRole("link", { name: "Settings" })).not.toHaveAttribute(
      "aria-current"
    );
  });

  it("selects Settings only on the exact settings route", () => {
    pathnameState.value = "/settings";
    render(
      <AppShell>
        <p>Settings content</p>
      </AppShell>
    );

    expect(screen.getByRole("link", { name: "Settings" })).toHaveAttribute(
      "aria-current",
      "page"
    );
    expect(screen.getByRole("link", { name: "Compliance" })).not.toHaveAttribute(
      "aria-current"
    );
  });
});
