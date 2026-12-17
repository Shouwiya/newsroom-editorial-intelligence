import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import TodayPage from "@/app/page";
import {
  groupObservationCycleTimes,
  splitMovementRuns,
  TodayIntelligence
} from "@/components/today-intelligence";
import { apiGet } from "@/lib/api";
import type { TodayDashboardV2 } from "@/lib/types";

vi.mock("@/lib/api", () => ({
  apiGet: vi.fn()
}));

const apiGetMock = vi.mocked(apiGet);

function dashboardFixture(): TodayDashboardV2 {
  return {
    contract_version: "today-raw-v2",
    data_mode: "live",
    derived_analytics_enabled: false,
    generated_at: "2026-08-13T12:00:00Z",
    scope: {
      window: {
        key: "24h",
        label: "Last 24 hours",
        start: "2026-08-12T12:00:00Z",
        end: "2026-08-13T12:00:00Z",
        timezone: "Asia/Karachi"
      },
      channel_id: null,
      freshness: "all",
      channel_options: [
        { id: "channel-1", name: "GNN", freshness_state: "fresh", selected: true },
        { id: "channel-2", name: "Geo News", freshness_state: "stale", selected: true }
      ]
    },
    summary: {
      channels_included: 2,
      uploads_observed: 135,
      current_views_total: 90500,
      current_views_available_videos: 134,
      views_added: 1240,
      source_correction_change: -20,
      observation_coverage_percent: 78.5,
      videos_with_comparable_observations: 106,
      fresh_channels: 1,
      attention_channels: 1,
      exception_count: 31,
      last_successful_stored_refresh: "2026-08-13T11:45:00Z"
    },
    chart: {
      bucket_minutes: 120,
      primary_metric: "view_movement",
      calculation_notice: "Subtraction of consecutive valid stored observations.",
      buckets: [
        {
          id: "bucket-00",
          start: "2026-08-12T12:00:00Z",
          end: "2026-08-12T14:00:00Z",
          label: "5:00 PM",
          upload_count: 4,
          view_movement: 40,
          views_added: 40,
          source_correction_change: 0,
          observation_pairs: 3
        },
        {
          id: "bucket-01",
          start: "2026-08-12T14:00:00Z",
          end: "2026-08-12T16:00:00Z",
          label: "7:00 PM",
          upload_count: 2,
          view_movement: null,
          views_added: null,
          source_correction_change: null,
          observation_pairs: 0
        }
      ]
    },
    evidence: {
      rows: [
        {
          id: "video-1",
          youtube_video_id: "youtube-1",
          title: "Budget briefing",
          channel_id: "channel-1",
          channel_name: "GNN",
          thumbnail_url: null,
          published_at: "2026-08-12T12:30:00Z",
          source_url: "https://www.youtube.com/watch?v=youtube-1",
          source: "YouTube Public Data API",
          views: 110,
          likes: 10,
          comments: 2,
          statistics_observed_at: "2026-08-12T13:30:00Z",
          view_movement: 40,
          observation_count: 2,
          freshness_state: "fresh",
          published_bucket_id: "bucket-00",
          movement_bucket_ids: ["bucket-00"]
        },
        {
          id: "video-2",
          youtube_video_id: "youtube-2",
          title: "Evening bulletin",
          channel_id: "channel-2",
          channel_name: "Geo News",
          thumbnail_url: null,
          published_at: "2026-08-12T14:30:00Z",
          source_url: "https://www.youtube.com/watch?v=youtube-2",
          source: "YouTube Public Data API",
          views: 75,
          likes: 7,
          comments: 1,
          statistics_observed_at: "2026-08-12T14:45:00Z",
          view_movement: null,
          observation_count: 1,
          freshness_state: "stale",
          published_bucket_id: "bucket-01",
          movement_bucket_ids: []
        }
      ],
      sample_size: 2,
      sample_limit: 50,
      total_matching_count: 135,
      truncated: true,
      selection_notice: "Selection filters the bounded sample only."
    },
    data_quality: {
      total_videos: 135,
      videos_with_observations: 134,
      videos_with_comparable_observations: 106,
      missing_observations: 1,
      insufficient_observations: 28,
      valid_observation_count: 240,
      source_correction_pairs: 1,
      stale_channels: [
        {
          channel_id: "channel-2",
          channel_name: "Geo News",
          state: "overdue",
          reason: "Past the cadence-based grace window.",
          last_success_at: "2026-08-13T08:00:00Z"
        }
      ],
      exceptions: [
        {
          code: "missing_observations",
          title: "Statistics are missing",
          detail: "No valid stored observation exists.",
          count: 1,
          severity: "warning"
        },
        {
          code: "insufficient_observations",
          title: "Movement is unavailable",
          detail: "At least two observations are required.",
          count: 28,
          severity: "info"
        }
      ],
      coverage_percent: 78.5,
      last_refresh: "2026-08-13T11:45:00Z"
    },
    source_notice: "Stored YouTube observations only. Zero provider requests."
  };
}

describe("Today Intelligence workspace", () => {
  beforeEach(() => {
    apiGetMock.mockReset();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("separates readable chart and upload regions without dropping raw evidence", () => {
    const { container } = render(<TodayIntelligence dashboard={dashboardFixture()} />);
    expect(container.querySelector('[data-today-design="studio"]')).not.toBeNull();
    expect(screen.getByRole("region", { name: "Activity over time" })).toBeVisible();
    expect(screen.getByRole("region", { name: "Recent public uploads" })).toBeVisible();
    expect(screen.getByLabelText("Channels")).toHaveAttribute("name", "channel");
    expect(screen.getByLabelText("Evidence freshness")).toHaveAttribute("name", "freshness");
    expect(container.querySelectorAll("[data-metric]")).toHaveLength(4);
    expect(screen.getByTestId("today-upload-cards")).toBeVisible();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    const firstCard = screen.getAllByRole("article")[0]!;
    expect(firstCard).toHaveTextContent("Budget briefing");
    expect(firstCard).toHaveTextContent("110");
    fireEvent.click(screen.getByRole("button", { name: "Table" }));
    const table = screen.getByRole("table", { name: "Recent public upload evidence" });
    expect(table.querySelector('td[data-label="Views"]')).toHaveTextContent("110");
    expect(table.querySelector('td[data-label="Comments"]')).toHaveTextContent("2");
    expect(table.querySelector('td[data-label="Source"] a')).toHaveAttribute("href", "https://www.youtube.com/watch?v=youtube-1");
    expect(table.closest(".nei-workspace")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Cards" }));
    expect(screen.getByTestId("today-upload-cards")).toBeVisible();
  });

  it("renders real metrics, chart data, evidence, and factual exceptions", async () => {
    const dashboard = dashboardFixture();
    apiGetMock.mockResolvedValue({ ok: true, data: dashboard, status: 200 });

    render(await TodayPage({ searchParams: Promise.resolve({}) }));

    expect(screen.getByRole("heading", { name: "Today" })).toBeVisible();
    expect(screen.getByText("135")).toBeVisible();
    expect(screen.getAllByText(/\+?1\.2K/).length).toBeGreaterThan(0);
    expect(screen.getByText("78.5%")).toBeVisible();
    expect(screen.getByText("Views added between stored observations")).toBeVisible();
    expect(screen.getByText("Recent public uploads")).toBeVisible();
    expect(screen.queryByRole("heading", { name: "Stored upload observations" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "GNN" })).toBeVisible();
    expect(screen.getByRole("button", { name: "View movement, 5:00 PM: 40" })).toBeVisible();
    expect(screen.getByRole("link", { name: /Budget briefing.*stored observations/ })).toBeVisible();
    expect(screen.getByText(/Statistics are missing/)).toBeInTheDocument();
    expect(screen.getByText("Stored YouTube observations only. Zero provider requests.")).toBeInTheDocument();
  });

  it("uses one server scope for metrics, chart, and evidence", async () => {
    const dashboard = dashboardFixture();
    apiGetMock.mockResolvedValue({ ok: true, data: dashboard, status: 200 });

    render(
      await TodayPage({
        searchParams: Promise.resolve({
          window: "48h",
          channel: "channel-1",
          freshness: "fresh"
        })
      })
    );

    expect(apiGetMock).toHaveBeenCalledWith("/dashboard/today-v2", {
      window: "48h",
      channel_id: "channel-1",
      freshness: "fresh"
    });
    expect(screen.getByRole("form", { name: "Today scope controls" })).toBeVisible();
  });

  it("keeps search and raw evidence consistent when switching cards and table", () => {
    render(<TodayIntelligence dashboard={dashboardFixture()} />);
    fireEvent.change(screen.getByRole("searchbox", { name: "Search videos" }), { target: { value: "Budget" } });
    expect(screen.getAllByRole("article")).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Table" }));
    const table = screen.getByRole("table", { name: "Recent public upload evidence" });
    expect(table.querySelectorAll("tbody tr")).toHaveLength(1);
    expect(table).toHaveTextContent("Budget briefing");
    fireEvent.click(screen.getByRole("button", { name: "Cards" }));
    expect(screen.getByRole("searchbox", { name: "Search videos" })).toHaveValue("Budget");
    expect(screen.getAllByRole("article")).toHaveLength(1);
  });

  it("connects a selected chart bucket to its bounded direct evidence", () => {
    render(<TodayIntelligence dashboard={dashboardFixture()} />);

    expect(screen.getByRole("link", { name: /Budget briefing.*stored observations/ })).toBeVisible();
    expect(screen.getByRole("link", { name: /Evening bulletin.*stored observation/ })).toBeVisible();
    const bucket = screen.getByRole("button", { name: "View movement, 5:00 PM: 40" });
    fireEvent.click(bucket);

    expect(screen.getByText("Selected bucket")).toBeVisible();
    expect(bucket).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("link", { name: /Budget briefing.*stored observations/ })).toBeVisible();
    expect(screen.queryByRole("link", { name: /Evening bulletin/ })).not.toBeInTheDocument();

    fireEvent.click(bucket);
    fireEvent.keyDown(bucket, { key: "Enter" });
    fireEvent.keyDown(bucket, { key: " " });
    expect(bucket).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("link", { name: /Budget briefing.*stored observations/ })).toBeVisible();
  });

  it("groups slightly shifted channel timestamps into real observation cycles", () => {
    const first = Date.parse("2026-08-13T06:00:00.000Z");
    const second = Date.parse("2026-08-13T08:00:00.000Z");
    const third = Date.parse("2026-08-13T10:00:00.000Z");
    const anchors = groupObservationCycleTimes(
      [
        first,
        first + 14,
        first + 2_400,
        second - 8,
        second + 12,
        second + 4_100,
        third,
        third + 26
      ],
      60_000
    );

    expect(anchors).toHaveLength(3);
    expect(anchors[0]).toBeGreaterThanOrEqual(first);
    expect(anchors[0]).toBeLessThan(first + 2_400);
    expect(anchors[1]).toBeGreaterThan(second - 8);
    expect(anchors[1]).toBeLessThan(second + 4_100);
    expect(anchors[2]).toBeGreaterThanOrEqual(third);
    expect(anchors[2]).toBeLessThanOrEqual(third + 26);
  });

  it("breaks movement lines instead of interpolating across missing observation buckets", () => {
    const runs = splitMovementRuns([
      { bucketIndex: 0, value: 10 },
      { bucketIndex: 1, value: 12 },
      { bucketIndex: 4, value: 20 },
      { bucketIndex: 5, value: 22 },
      { bucketIndex: 9, value: 30 }
    ]);

    expect(runs.map((run) => run.map((point) => point.bucketIndex))).toEqual([
      [0, 1],
      [4, 5],
      [9]
    ]);
  });

  it("labels stored-evidence gaps without claiming the provider was unavailable", () => {
    const dashboard = dashboardFixture();
    dashboard.scope.channel_id = "channel-1";
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ items: [] }), {
        status: 200,
        headers: { "content-type": "application/json" }
      })
    ));

    const { container } = render(<TodayIntelligence dashboard={dashboard} />);

    expect(screen.getByText("Stored evidence gap")).toBeVisible();
    expect(screen.getByRole("status")).toHaveTextContent("1 interval has no comparable observation pairs");
    const gap = container.querySelector(".nei-chart-evidence-gap");
    const gapNotice = screen.getByRole("status");
    expect(gap).not.toBeNull();
    expect(gap?.closest(".nei-chart-gap-band")).toHaveAttribute("data-motion-index", "0");
    expect(gapNotice.closest(".nei-chart-foot")).not.toBeNull();
    expect(gapNotice.closest("svg")).toBeNull();
    expect(screen.queryByText(/API (?:was|is) (?:down|offline|unavailable)/i)).not.toBeInTheDocument();
  });

  it("loads channel identity once across scope remounts", async () => {
    const dashboard = dashboardFixture();
    dashboard.scope.channel_id = "channel-1";
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ items: [] }), {
        status: 200,
        headers: { "content-type": "application/json" }
      })
    );
    vi.stubGlobal("fetch", fetchMock);

    const view = render(<TodayIntelligence dashboard={dashboard} />);
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/channels?limit=200");

    view.rerender(
      <TodayIntelligence
        dashboard={{ ...dashboard, generated_at: "2026-08-13T12:05:00Z" }}
      />
    );
    await Promise.resolve();

    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("does not abort completed logo and comparison responses on unmount", async () => {
    const dashboard = dashboardFixture();
    const requests: RequestInit[] = [];
    vi.stubGlobal("fetch", vi.fn((input: string | URL | Request, init?: RequestInit) => {
      if (init) requests.push(init);
      return Promise.resolve(new Response(JSON.stringify(
        String(input).includes("/channels?") ? { items: [] } : dashboard
      ), { status: 200, headers: { "content-type": "application/json" } }));
    }));
    const view = render(<TodayIntelligence dashboard={dashboard} />);
    await waitFor(() => expect(requests).toHaveLength(3));
    await act(async () => { await new Promise((resolve) => setTimeout(resolve, 0)); });
    view.unmount();
    expect(requests.every((request) => !request.signal)).toBe(true);
  });

  it("drains pending responses after disposal without errors or stale updates", async () => {
    const dashboard = dashboardFixture();
    const complete: Array<() => void> = [];
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const fetchMock = vi.fn((input: string | URL | Request) => {
      if (String(input).includes("/channels?")) {
        return Promise.resolve(
          new Response(JSON.stringify({ items: [] }), {
            status: 200,
            headers: { "content-type": "application/json" }
          })
        );
      }
      return new Promise<Response>((resolve) => {
        complete.push(() => resolve(new Response(JSON.stringify(dashboard))));
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    const view = render(<TodayIntelligence dashboard={dashboard} />);
    await waitFor(() => expect(complete).toHaveLength(2));
    view.unmount();
    await act(async () => complete.forEach((finish) => finish()));
    expect(consoleError).not.toHaveBeenCalled();
  });

  it("shows unavailable and empty chart states without inventing movement", () => {
    const dashboard = dashboardFixture();
    dashboard.summary.views_added = null;
    dashboard.summary.observation_coverage_percent = null;
    dashboard.chart.buckets = dashboard.chart.buckets.map((bucket) => ({
      ...bucket,
      view_movement: null,
      views_added: null,
      source_correction_change: null,
      observation_pairs: 0
    }));

    render(<TodayIntelligence dashboard={dashboard} />);

    expect(screen.getAllByText("Unavailable").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("No comparable view movement in this scope")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Upload activity" }));
    expect(screen.getByRole("img", { name: "Uploads published across 2 time buckets" })).toBeVisible();
  });

  it("shows an honest empty state instead of zero-height bars for no stored uploads", () => {
    const dashboard = dashboardFixture();
    dashboard.chart.buckets = dashboard.chart.buckets.map((bucket) => ({ ...bucket, upload_count: 0 }));
    render(<TodayIntelligence dashboard={dashboard} />);
    fireEvent.click(screen.getByRole("button", { name: "Upload activity" }));
    expect(screen.getByText("No uploads in this scope")).toBeVisible();
    expect(screen.queryByRole("img", { name: /Uploads published across/ })).not.toBeInTheDocument();
  });

  it("starts observing chart width when switching from empty movement to uploads", () => {
    const observe = vi.fn();
    vi.stubGlobal("ResizeObserver", class {
      observe = observe;
      disconnect = vi.fn();
    });
    const dashboard = dashboardFixture();
    dashboard.scope.channel_id = "channel-1";
    dashboard.chart.buckets = dashboard.chart.buckets.map((bucket) => ({ ...bucket, view_movement: null, views_added: null }));
    render(<TodayIntelligence dashboard={dashboard} />);
    expect(screen.getByText("No comparable view movement in this scope")).toBeVisible();
    expect(observe).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Upload activity" }));
    expect(observe).toHaveBeenCalledWith(screen.getByRole("region", { name: "Upload activity chart" }));
  });
});
