import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import CompetitorsPage from "@/app/competitors/page";
import DataQualityPage from "@/app/data-quality/page";
import ReportsPage from "@/app/reports/page";
import TeamPage from "@/app/team/page";
import { apiGet } from "@/lib/api";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, apiGet: vi.fn() };
});

const apiGetMock = vi.mocked(apiGet);

describe("product workspace summaries", () => {
  beforeEach(() => apiGetMock.mockReset());

  it("turns competitor inventory into a policy-safe monitoring posture", async () => {
    apiGetMock
      .mockResolvedValueOnce({
        ok: true,
        data: { compliance: { runtime_policy_authorized: false } },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: {
          total: 2,
          items: [
            { id: "a", name: "Alpha", active: true, priority_tier: "high", freshness: { state: "fresh" } },
            { id: "b", name: "Beta", active: true, priority_tier: "standard", freshness: { state: "delayed" } }
          ]
        },
        status: 200
      });

    render(await CompetitorsPage({ searchParams: Promise.resolve({}) }));

    expect(screen.getByText("Raw-only")).toBeVisible();
    expect(screen.getByText("1 / 2")).toBeVisible();
    expect(screen.getByText("Editorially configured, not ranked")).toBeVisible();
    expect(screen.queryByText("Momentum")).not.toBeInTheDocument();
  });

  it("shows real collection evidence and investigation routes", async () => {
    apiGetMock.mockResolvedValueOnce({
      ok: true,
      data: {
        state: "delayed",
        label: "Collection nearing its grace limit",
        message: "One channel needs attention.",
        active_channel_count: 4,
        fresh_channel_count: 3,
        overdue_channel_count: 1,
        observed_at: "2026-08-20T12:00:00Z"
      },
      status: 200
    });

    render(await DataQualityPage());

    expect(screen.getByText("3 / 4")).toBeVisible();
    expect(screen.getByText("One channel needs attention.")).toBeVisible();
    expect(screen.getByRole("link", { name: /Observation evidence/ })).toHaveAttribute("href", "/videos");
  });

  it("states the authenticated role and tenant boundary without implying 5B features", async () => {
    apiGetMock.mockResolvedValueOnce({
      ok: true,
      data: {
        id: "user-a",
        organization_id: "organization-a",
        email: "editor@example.test",
        name: "News Editor",
        role: "editor",
        is_active: true
      },
      status: 200
    });

    render(await TeamPage());

    expect(screen.getByText("News Editor")).toBeVisible();
    expect(screen.getByText("Editor")).toBeVisible();
    expect(screen.getByText("This organization")).toBeVisible();
    expect(screen.getByText(/invitations, and role changes are intentionally outside this release/i)).toBeVisible();
    expect(screen.queryByRole("button", { name: /invite/i })).not.toBeInTheDocument();
  });

  it("summarizes only stored report archive facts", async () => {
    apiGetMock
      .mockResolvedValueOnce({
        ok: true,
        data: {
          total: 2,
          items: [
            { id: "one", report_type: "daily", status: "ready", delivery_status: "delivered", freshness: { state: "fresh" } },
            { id: "two", report_type: "48_hour", status: "generating", delivery_status: "not_requested", freshness: { state: "delayed" } }
          ]
        },
        status: 200
      })
      .mockResolvedValueOnce({ ok: true, data: { items: [] }, status: 200 });

    render(await ReportsPage({ searchParams: Promise.resolve({}) }));

    expect(screen.getByText("Archived reports")).toBeVisible();
    expect(screen.getByText("Stored, auditable outputs")).toBeVisible();
    expect(screen.getByText("External delivery confirmed")).toBeVisible();
  });
});
