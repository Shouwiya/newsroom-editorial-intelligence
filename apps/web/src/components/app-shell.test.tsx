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
  it("selects Compliance without leaving account settings selected", () => {
    pathnameState.value = "/settings/compliance";
    render(
      <AppShell role="administrator">
        <p>Compliance content</p>
      </AppShell>
    );

    expect(screen.getByRole("link", { name: "Compliance" })).toHaveAttribute(
      "aria-current",
      "page"
    );
    expect(screen.getByRole("link", { name: "Account settings" })).not.toHaveAttribute(
      "aria-current"
    );
  });

  it("selects account settings only on the exact settings route", () => {
    pathnameState.value = "/settings";
    render(
      <AppShell role="administrator">
        <p>Settings content</p>
      </AppShell>
    );

    expect(screen.getByRole("link", { name: "Account settings" })).toHaveAttribute(
      "aria-current",
      "page"
    );
    expect(screen.getByRole("link", { name: "Compliance" })).not.toHaveAttribute(
      "aria-current"
    );
  });
});

describe("AppShell role boundaries", () => {
  it("shows product branding separately from the configured workspace", () => {
    render(
      <AppShell role="viewer" organizationName="Example Newsroom" timezone="UTC">
        <p>Viewer content</p>
      </AppShell>
    );

    expect(screen.getByRole("link", { name: /Newsroom decision system/ })).toBeVisible();
    expect(screen.getByText("Example Newsroom")).toBeVisible();
    expect(screen.getByText("UTC")).toBeVisible();
    expect(screen.getByRole("complementary", { name: "YouTube API source attribution" })).toBeVisible();
    expect(screen.getByRole("navigation", { name: "Legal and privacy" })).toBeVisible();
  });

  it("uses configured tenant branding without replacing product identity", () => {
    render(
      <AppShell
        role="viewer"
        organizationName="Gourmet News Network Workspace"
        brandingName="GNN"
        timezone="Asia/Karachi"
      >
        <p>Tenant content</p>
      </AppShell>
    );

    expect(screen.getByRole("link", { name: /Newsroom decision system/ })).toBeVisible();
    expect(screen.getByText("GNN")).toBeVisible();
    expect(screen.getByText("Gourmet News Network Workspace")).toBeVisible();
    expect(
      screen.getByRole("link", {
        name: "Open GNN account and organization settings"
      })
    ).toHaveTextContent("GN");
  });

  it("keeps the normal newsroom navigation focused on six primary workflows", () => {
    render(
      <AppShell role="viewer" derivedAnalyticsEnabled>
        <p>Viewer content</p>
      </AppShell>
    );

    for (const name of ["Today", "Competitors", "Videos", "Topics", "Reports", "Actions"]) {
      expect(screen.getByRole("link", { name })).toBeVisible();
    }
    expect(screen.getByRole("link", { name: "Program registry" })).toBeVisible();
    expect(screen.queryByRole("link", { name: "Review queue" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "System health" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Cost control" })).not.toBeInTheDocument();
  });

  it("hides every derived-only navigation surface before external approval", () => {
    render(
      <AppShell role="administrator" derivedAnalyticsEnabled={false}>
        <p>Raw-only workspace</p>
      </AppShell>
    );

    for (const name of ["Topics", "Actions", "Recommendations", "Alerts", "Review queue"]) {
      expect(screen.queryByRole("link", { name })).not.toBeInTheDocument();
    }
    for (const name of ["Today", "Competitors", "Videos", "Reports", "Program registry"] ) {
      expect(screen.getByRole("link", { name })).toBeVisible();
    }
    expect(screen.queryByRole("link", { name: "Open alerts" })).not.toBeInTheDocument();
  });

  it("shows vendor cost control only to the platform administrator", () => {
    const { rerender } = render(
      <AppShell role="administrator">
        <p>Organization administrator content</p>
      </AppShell>
    );
    expect(screen.getByRole("link", { name: "System health" })).toBeVisible();
    expect(screen.queryByRole("link", { name: "Cost control" })).not.toBeInTheDocument();

    rerender(
      <AppShell role="platform_admin">
        <p>Platform administrator content</p>
      </AppShell>
    );
    expect(screen.getByRole("link", { name: "Cost control" })).toBeVisible();
  });
});
