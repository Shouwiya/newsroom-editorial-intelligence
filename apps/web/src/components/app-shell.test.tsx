import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "@/components/app-shell";
import { TENANT_IDENTITY_UPDATED_EVENT } from "@/lib/tenant-branding";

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
      "Team & access",
      "Organization Settings"
    ]) {
      expect(screen.getByRole("link", { name })).toBeVisible();
    }
  });

  it("restores the bootstrapped theme preference when the shell remounts", async () => {
    window.localStorage.setItem("nei-color-theme", "dark");
    document.documentElement.dataset.theme = "dark";
    const first = render(<AppShell role="viewer"><p>Dark workspace</p></AppShell>);
    expect(first.container.querySelector("#nei-newsroom-canvas")).toHaveAttribute("data-theme", "dark");

    first.unmount();
    window.localStorage.setItem("nei-color-theme", "light");
    document.documentElement.dataset.theme = "light";
    const second = render(<AppShell role="viewer"><p>Light workspace</p></AppShell>);
    await waitFor(() => expect(second.container.querySelector("#nei-newsroom-canvas")).toHaveAttribute("data-theme", "light"));
    window.localStorage.removeItem("nei-color-theme");
    delete document.documentElement.dataset.theme;
  });

  it("keeps the canvas synchronized with document theme changes", async () => {
    render(<AppShell role="viewer"><p>Workspace</p></AppShell>);
    document.documentElement.dataset.theme = "dark";

    await waitFor(() => {
      expect(document.querySelector("#nei-newsroom-canvas")).toHaveAttribute("data-theme", "dark");
    });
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

  it("updates the persistent shell after a successful tenant settings mutation", () => {
    const { rerender } = render(
      <AppShell
        role="administrator"
        organizationName="Original Workspace"
        brandingName="Original"
      >
        <p>Settings</p>
      </AppShell>
    );

    fireEvent(
      window,
      new CustomEvent(TENANT_IDENTITY_UPDATED_EVENT, {
        detail: {
          organizationName: "Updated Workspace",
          brandingName: "Updated Brand"
        }
      })
    );

    expect(screen.getByText("Updated Workspace")).toBeVisible();
    expect(
      screen.getByRole("link", {
        name: "Open Updated Brand account and organization settings"
      })
    ).toBeVisible();
    expect(screen.queryByText("Original Workspace")).not.toBeInTheDocument();

    rerender(
      <AppShell
        role="administrator"
        organizationName="Tenant B Workspace"
        brandingName="Tenant B"
      >
        <p>Settings</p>
      </AppShell>
    );
    expect(screen.getByText("Tenant B Workspace")).toBeVisible();
    expect(
      screen.getByRole("link", {
        name: "Open Tenant B account and organization settings"
      })
    ).toBeVisible();
    expect(screen.queryByText("Updated Workspace")).not.toBeInTheDocument();
  });

  it("keeps derived-only legacy navigation out of the Version C rail", () => {
    render(<AppShell role="administrator" derivedAnalyticsEnabled={false}><p>Raw-only</p></AppShell>);
    for (const name of ["Topics", "Actions", "Recommendations", "Alerts", "Review queue", "Cost control"]) {
      expect(screen.queryByRole("link", { name })).not.toBeInTheDocument();
    }
  });
});
