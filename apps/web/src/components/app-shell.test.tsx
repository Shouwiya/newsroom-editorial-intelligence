import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "@/components/app-shell";
import { TENANT_IDENTITY_UPDATED_EVENT } from "@/lib/tenant-branding";

const { pathnameState, routerState } = vi.hoisted(() => ({
  pathnameState: { value: "/" },
  routerState: { replace: vi.fn() }
}));

vi.mock("next/navigation", () => ({
  usePathname: () => pathnameState.value,
  useRouter: () => routerState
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
  window.localStorage.clear();
  delete document.documentElement.dataset.theme;
  delete document.documentElement.dataset.themePreference;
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
  it("does not describe every beta tab as synthetic when the real-data review is available", () => {
    vi.stubEnv("NEXT_PUBLIC_AI_BETA", "true");
    try {
      render(<AppShell role="administrator"><p>Beta reports</p></AppShell>);
      expect(screen.getByText("Local AI beta")).toBeVisible();
      expect(screen.getByText("Isolated beta · see tab data source")).toBeVisible();
      expect(screen.queryByText("Synthetic beta data")).not.toBeInTheDocument();
    } finally { vi.unstubAllEnvs(); }
  });
  it("uses labelled navigation lists and keeps saved tenant identity in the redesigned shell", () => {
    const { container } = render(<AppShell role="administrator" organizationName="Example News Network" brandingName="Example News"><p>Workspace</p></AppShell>);
    expect(container.querySelector("#nei-newsroom-canvas")).toHaveAttribute("data-design", "signal");
    expect(screen.getByRole("navigation", { name: "Content" }).querySelector("ul")).toHaveClass("d-menu");
    expect(screen.getByRole("link", { name: "Today" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByText("Example News Network")).toHaveAttribute("title", "Example News Network");
  });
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
    expect(screen.getByRole("link", { name: "Privacy" })).toHaveAttribute("href", "/privacy");
    expect(screen.getByRole("link", { name: "Terms" })).toHaveAttribute("href", "/terms");
    expect(screen.getByRole("link", { name: "Data deletion" })).toHaveAttribute("href", "/data-deletion");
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
    const accountButton = screen.getByRole("button", { name: "Open GNN account and organization settings" });
    expect(accountButton).toBeVisible();
    expect(accountButton).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(accountButton);
    expect(accountButton).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("link", { name: "Settings" })).toHaveAttribute("href", "/settings");
    expect(screen.getByRole("button", { name: "Log out" })).toBeVisible();
  });

  it("uses the tenant appearance default and renders a safe custom mark and accent", async () => {
    const logo = "data:image/png;base64,iVBORw0KGgo=";
    const { container } = render(
      <AppShell
        role="administrator"
        organizationName="Dunya Workspace"
        brandingName="Dunya News"
        brandingAccent="#1267A5"
        brandingLogoDataUrl={logo}
        defaultAppearance="light"
      >
        <p>Branded workspace</p>
      </AppShell>
    );

    const canvas = container.querySelector<HTMLElement>("#nei-newsroom-canvas");
    await waitFor(() => expect(canvas).toHaveAttribute("data-theme", "light"));
    expect(canvas).toHaveAttribute("data-tenant-accent", "custom");
    expect(canvas?.style.getPropertyValue("--tenant-accent-light")).toMatch(/^#[0-9A-F]{6}$/u);
    expect(canvas?.style.getPropertyValue("--tenant-accent-shell")).toMatch(/^#[0-9A-F]{6}$/u);
    expect(screen.getByRole("img", { name: "Dunya Workspace organization mark" })).toContainElement(
      container.querySelector(".nei-org-logo-image")
    );
    expect(container.querySelector(".nei-org-logo-image")).toHaveAttribute("src", logo);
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
      screen.getByRole("button", {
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
      screen.getByRole("button", {
        name: "Open Tenant B account and organization settings"
      })
    ).toBeVisible();
    expect(screen.queryByText("Updated Workspace")).not.toBeInTheDocument();
  });

  it("keys transient identity and owned-channel artwork by immutable tenant id", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(new Response(JSON.stringify({
        items: [{ name: "Shared News", thumbnail_url: "https://images.test/tenant-a.png" }]
      }), { status: 200, headers: { "content-type": "application/json" } }))
      .mockResolvedValueOnce(new Response(JSON.stringify({
        items: [{ name: "Shared News", thumbnail_url: "https://images.test/tenant-b.png" }]
      }), { status: 200, headers: { "content-type": "application/json" } }))
      .mockResolvedValueOnce(new Response(JSON.stringify({
        items: [{ name: "Shared News", thumbnail_url: "https://images.test/tenant-b.png" }]
      }), { status: 200, headers: { "content-type": "application/json" } }));

    const { rerender } = render(
      <AppShell
        role="administrator"
        tenantId="tenant-a"
        organizationName="Shared Workspace"
        brandingName="Shared News"
      >
        <p>Tenant A</p>
      </AppShell>
    );
    await waitFor(() => expect(document.querySelector(".nei-avatar-image")).toHaveAttribute(
      "src",
      "https://images.test/tenant-a.png"
    ));

    fireEvent(
      window,
      new CustomEvent(TENANT_IDENTITY_UPDATED_EVENT, {
        detail: {
          organizationName: "Tenant A Updated Workspace",
          brandingName: "Tenant A Updated"
        }
      })
    );
    expect(screen.getByText("Tenant A Updated Workspace")).toBeVisible();

    rerender(
      <AppShell
        role="administrator"
        tenantId="tenant-b"
        organizationName="Shared Workspace"
        brandingName="Shared News"
      >
        <p>Tenant B</p>
      </AppShell>
    );

    expect(screen.getByText("Shared Workspace")).toBeVisible();
    expect(screen.queryByText("Tenant A Updated Workspace")).not.toBeInTheDocument();
    await waitFor(() => expect(document.querySelector(".nei-avatar-image")).toHaveAttribute(
      "src",
      "https://images.test/tenant-b.png"
    ));
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("keeps derived-only legacy navigation out of the Version C rail", () => {
    render(<AppShell role="administrator" derivedAnalyticsEnabled={false}><p>Raw-only</p></AppShell>);
    for (const name of ["Topics", "Actions", "Recommendations", "Alerts", "Review queue", "Cost control"]) {
      expect(screen.queryByRole("link", { name })).not.toBeInTheDocument();
    }
  });
});
