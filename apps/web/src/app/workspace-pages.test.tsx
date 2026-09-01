import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import CompetitorsPage from "@/app/competitors/page";
import DataQualityPage from "@/app/data-quality/page";
import ReportsPage from "@/app/reports/page";
import TeamPage from "@/app/team/page";
import { CompetitiveBoard } from "@/components/competitive-board";
import { apiGet } from "@/lib/api";
import type { CompetitiveBoardEntry } from "@/lib/competitor-dashboard";
import type { TodayDashboardV2, Video } from "@/lib/types";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, apiGet: vi.fn() };
});

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  useSearchParams: () => new URLSearchParams()
}));

const apiGetMock = vi.mocked(apiGet);

function competitorDashboard(id: string, name: string, movement: number, uploads = 1): TodayDashboardV2 {
  return {
    contract_version: "today-raw-v2",
    data_mode: "live",
    derived_analytics_enabled: false,
    generated_at: "2026-08-20T12:00:00Z",
    scope: {
      window: { key: "24h", label: "Last 24 hours", start: "2026-08-19T12:00:00Z", end: "2026-08-20T12:00:00Z", timezone: "Asia/Karachi" },
      channel_id: id,
      freshness: "all",
      channel_options: [{ id, name, freshness_state: "fresh", selected: true }]
    },
    summary: {
      channels_included: 1,
      uploads_observed: uploads,
      current_views_total: 100,
      current_views_available_videos: 1,
      views_added: movement,
      source_correction_change: 0,
      observation_coverage_percent: 100,
      videos_with_comparable_observations: 1,
      fresh_channels: 1,
      attention_channels: 0,
      exception_count: 0,
      last_successful_stored_refresh: "2026-08-20T12:00:00Z"
    },
    chart: {
      bucket_minutes: 60,
      primary_metric: "view_movement",
      calculation_notice: "Simple stored-observation differences.",
      buckets: [{ id: "bucket", start: "2026-08-20T11:00:00Z", end: "2026-08-20T12:00:00Z", label: "12:00", upload_count: uploads, view_movement: movement, views_added: movement, source_correction_change: 0, observation_pairs: 1 }]
    },
    evidence: { rows: [], sample_size: 0, sample_limit: 50, total_matching_count: 1, truncated: false, selection_notice: "Bounded evidence." },
    data_quality: { total_videos: 1, videos_with_observations: 1, videos_with_comparable_observations: 1, missing_observations: 0, insufficient_observations: 0, valid_observation_count: 2, source_correction_pairs: 0, stale_channels: [], exceptions: [], coverage_percent: 100, last_refresh: "2026-08-20T12:00:00Z" },
    source_notice: "Stored YouTube observations only."
  };
}

describe("product workspace summaries", () => {
  beforeEach(() => apiGetMock.mockReset());

  it("turns competitor inventory into a distinct policy-safe competitive board", async () => {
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
      })
      .mockResolvedValueOnce({
        ok: true,
        data: { items: [{ id: "gnn", name: "GNN", active: true, is_owned: true, freshness: { state: "fresh" } }] },
        status: 200
      })
      .mockResolvedValueOnce({ ok: true, data: competitorDashboard("gnn", "GNN", 55), status: 200 })
      .mockResolvedValueOnce({ ok: true, data: competitorDashboard("a", "Alpha", 40), status: 200 })
      .mockResolvedValueOnce({ ok: true, data: { total: 3, items: [], next_cursor: null }, status: 200 });

    render(await CompetitorsPage({ searchParams: Promise.resolve({ rival: "a" }) }));

    expect(screen.getByRole("heading", { name: "Competitive board" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "GNN baseline" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "Upload activity map" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "Share of observed uploads" })).toBeVisible();
    expect(screen.getByRole("heading", { name: /GNN beside Alpha/ })).toBeVisible();
    expect(screen.getByRole("heading", { name: "Top channels by raw evidence" })).toBeVisible();
    expect(screen.getByLabelText("First place")).toHaveTextContent("1First");
    expect(screen.getByLabelText("Second place")).toHaveTextContent("2Second");
    const uploadLeaderboardTab = screen.getByRole("button", { name: "Upload quantity" });
    const movementLeaderboardTab = screen.getByRole("button", { name: "View movement" });
    expect(uploadLeaderboardTab).toHaveAttribute("aria-pressed", "true");
    expect(movementLeaderboardTab).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(movementLeaderboardTab);
    expect(movementLeaderboardTab).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText(/Position reflects this selected raw metric only/)).toBeVisible();
    expect(screen.getByRole("heading", { name: "Competitor lanes" })).toBeVisible();
    expect(screen.queryByText("Competitor observation workspace")).not.toBeInTheDocument();
    expect(screen.getByText("Monitored channel ledger")).toBeVisible();
    expect(screen.queryByText("Momentum")).not.toBeInTheDocument();
  });

  it("defaults the raw leaderboard to upload quantity and keeps an owned channel below the Top 5 visible", () => {
    const makeEntry = (id: string, name: string, movement: number, uploads: number, owned = false): CompetitiveBoardEntry => ({
      channel: {
        id,
        name,
        handle: `@${id}`,
        thumbnail_url: null
      } as CompetitiveBoardEntry["channel"],
      dashboard: competitorDashboard(id, name, movement, uploads),
      owned
    });
    const ownedEntry = makeEntry("gnn", "GNN", 5, 5, true);
    const competitorEntries = [
      makeEntry("alpha", "Alpha News", 20, 70),
      makeEntry("beta", "Beta News", 30, 60),
      makeEntry("gamma", "Gamma News", 40, 50),
      makeEntry("delta", "Delta News", 50, 40),
      makeEntry("epsilon", "Epsilon News", 60, 30),
      makeEntry("zeta", "Zeta News", 70, 20)
    ];
    const ownedUpload = {
      id: "gnn-upload",
      channel_id: "gnn",
      channel_name: "GNN",
      title: "Stored GNN upload",
      published_at: "2026-08-20T11:30:00Z",
      views: 10,
      likes: 1,
      comments: 0,
      thumbnail_url: null,
      youtube_url: null
    } as Video;

    render(
      <CompetitiveBoard
        ownedEntry={ownedEntry}
        competitorEntries={competitorEntries}
        selectedRivalId={null}
        activityVideos={[ownedUpload]}
        activityTotal={1}
        activityComplete
        expectedScopeChannelIds={["gnn", ...competitorEntries.map((entry) => String(entry.channel.id))]}
      />
    );

    const leaderboard = screen.getByRole("heading", { name: "Top channels by raw evidence" }).closest("section");
    expect(leaderboard).not.toBeNull();
    const leaderboardView = within(leaderboard!);
    const bloomLoop = screen.getByRole("button", { name: "GNN bloom loop" });
    expect(bloomLoop).toHaveAttribute("aria-pressed", "true");
    expect(document.querySelectorAll(".cb-map-owned-pulse circle")).toHaveLength(1);
    expect(document.querySelector(".cb-map-owned-bloom-blur")).toHaveAttribute("stdDeviation", "2.2");
    expect(document.querySelector(".cb-map-owned-mask-window")).toBeInTheDocument();
    expect(document.querySelector(".cb-map-owned-pulse")?.getAttribute("mask")).toMatch(/^url\(#.+\)$/);
    fireEvent.click(bloomLoop);
    expect(document.querySelector(".cb-map-owned-pulse")).not.toBeInTheDocument();
    expect(leaderboardView.getByRole("button", { name: "Upload quantity" })).toHaveAttribute("aria-pressed", "true");
    expect(leaderboardView.getAllByRole("listitem")).toHaveLength(6);
    expect(leaderboardView.getByLabelText("Rank 7 place")).toBeVisible();
    expect(leaderboardView.getByText(/GNN is included separately at its actual rank/)).toBeVisible();
    fireEvent.click(leaderboardView.getByRole("button", { name: "Show all 7 loaded channels" }));
    expect(leaderboardView.getAllByRole("listitem")).toHaveLength(7);
    expect(leaderboardView.getByRole("button", { name: "Show Top 5" })).toHaveAttribute("aria-expanded", "true");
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

  it("gives non-administrators a useful read-only access summary", async () => {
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

    render(await TeamPage({}));

    expect(screen.getByText("News Editor")).toBeVisible();
    expect(screen.getAllByText("Editor")).toHaveLength(2);
    expect(screen.getByText("This organization")).toBeVisible();
    expect(screen.getByText(/revalidated by the API/i)).toBeVisible();
    expect(screen.queryByRole("button", { name: /invite/i })).not.toBeInTheDocument();
  });

  it("renders the organization-scoped administrator roster and pending invitations", async () => {
    apiGetMock
      .mockResolvedValueOnce({ ok: true, data: { id: "admin-a", organization_id: "org-a", email: "admin@example.test", name: "Admin A", role: "administrator", is_active: true }, status: 200 })
      .mockResolvedValueOnce({ ok: true, data: { items: [{ id: "member-a", name: "Desk Editor", email: "editor@example.test", role: "editor", is_active: true, last_login_at: null, created_at: "2026-08-20T00:00:00Z" }], total: 1, limit: 200, next_cursor: null }, status: 200 })
      .mockResolvedValueOnce({ ok: true, data: { items: [{ id: "invite-a", name: "Field Editor", email: "field@example.test", role: "editor", status: "pending", expires_at: "2026-08-25T00:00:00Z", created_at: "2026-08-22T00:00:00Z" }], total: 1 }, status: 200 });

    render(await TeamPage({}));

    expect(screen.getByRole("heading", { name: "Team & access" })).toBeVisible();
    expect(screen.getByText("Desk Editor")).toBeVisible();
    expect(screen.getByText("Field Editor")).toBeVisible();
    expect(screen.getByRole("button", { name: "Create invitation" })).toBeVisible();
    expect(screen.getByLabelText("Search team")).toBeVisible();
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
