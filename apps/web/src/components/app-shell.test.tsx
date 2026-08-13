import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "@/components/app-shell";

const { pathnameState } = vi.hoisted(() => ({ pathnameState: { value: "/" } }));

vi.mock("next/navigation", () => ({ usePathname: () => pathnameState.value }));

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

describe("AppShell Version C shell", () => {
  it("keeps the mobile rail inert while closed and restores trigger focus after Escape", async () => {
    useMobileViewport();
    const { container, rerender } = render(<AppShell><p>Workspace content</p></AppShell>);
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
    });

    pathnameState.value = "/videos";
    rerender(<AppShell><p>Video content</p></AppShell>);
    await waitFor(() => expect(rail).toHaveAttribute("aria-hidden", "true"));

    fireEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    fireEvent.keyDown(document, { key: "Escape" });
    await waitFor(() => expect(trigger).toHaveFocus());
  });

  it("renders the Version C navigation hierarchy", () => {
    render(<AppShell role="administrator"><p>Admin</p></AppShell>);
    for (const name of [
      "Today",
      "Competitors",
      "Video Explorer",
      "Programs",
      "Reports",
      "Collection Health",
      "Data Quality",
      "Team",
      "Organization Settings"
    ]) {
      expect(screen.getByRole("link", { name })).toBeVisible();
    }
  });

  it("keeps operations restricted to administrator roles", () => {
    const { rerender } = render(<AppShell role="viewer"><p>Viewer</p></AppShell>);
    expect(screen.queryByRole("link", { name: "Collection Health" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Data Quality" })).not.toBeInTheDocument();

    rerender(<AppShell role="administrator"><p>Administrator</p></AppShell>);
    expect(screen.getByRole("link", { name: "Collection Health" })).toBeVisible();
    expect(screen.getByRole("link", { name: "Data Quality" })).toBeVisible();
  });

  it("selects Organization Settings for nested settings routes", () => {
    pathnameState.value = "/settings/compliance";
    render(<AppShell role="administrator"><p>Settings</p></AppShell>);
    expect(screen.getByRole("link", { name: "Organization Settings" })).toHaveAttribute("aria-current", "page");
  });

  it("shows product identity separately from organization context", () => {
    render(<AppShell role="viewer" organizationName="Example Newsroom" brandingName="GNN" timezone="UTC"><p>Viewer</p></AppShell>);
    expect(screen.getByRole("link", { name: "Editorial Intelligence Newsroom decision system" })).toBeVisible();
    expect(screen.getByText("Example Newsroom")).toBeVisible();
    expect(screen.getByText("GNN")).toBeVisible();
    expect(screen.getByRole("link", { name: "Open GNN account and organization settings" })).toBeVisible();
  });

  it("keeps derived-only legacy navigation out of the Version C rail", () => {
    render(<AppShell role="administrator" derivedAnalyticsEnabled={false}><p>Raw-only</p></AppShell>);
    for (const name of ["Topics", "Actions", "Recommendations", "Alerts", "Review queue", "Cost control"]) {
      expect(screen.queryByRole("link", { name })).not.toBeInTheDocument();
    }
  });
});
