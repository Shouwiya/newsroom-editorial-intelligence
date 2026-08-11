import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiGet } from "@/lib/api";
import AlertsPage from "@/app/alerts/page";
import CompetitorsPage from "@/app/competitors/page";
import RecommendationsPage from "@/app/recommendations/page";
import ReportsPage from "@/app/reports/page";
import TopicsPage from "@/app/topics/page";
import VideosPage from "@/app/videos/page";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, apiGet: vi.fn() };
});

const apiGetMock = vi.mocked(apiGet);
const successfulCollection = {
  ok: true as const,
  data: { items: [], next_cursor: null },
  status: 200
};
const approvedSettings = {
  ok: true as const,
  data: {
    compliance: {
      runtime_policy_authorized: true,
      advanced_derived_metrics_enabled: true
    }
  },
  status: 200
};
const availableDerivedSorts = Object.fromEntries(
  [
    "-recent_velocity",
    "recent_velocity",
    "-relative_performance",
    "relative_performance",
    "-momentum",
    "momentum"
  ].map((sort) => [sort, { available: true, reason: null }])
);
const lockedDerivedSorts = Object.fromEntries(
  Object.keys(availableDerivedSorts).map((sort) => [
    sort,
    {
      available: false,
      reason: "Unavailable until advanced derived intelligence is authorized."
    }
  ])
);

describe("list page filter contracts", () => {
  beforeEach(() => {
    apiGetMock.mockReset();
    apiGetMock.mockResolvedValue(successfulCollection);
    document.cookie = "gnn_video_explorer_window=; Path=/; Max-Age=0";
    document.cookie = "gnn_video_explorer_sort=; Path=/; Max-Age=0";
  });

  it("uses the newsroom-safe Video Explorer defaults and active channels", async () => {
    apiGetMock
      .mockResolvedValueOnce({
        ok: true,
        data: { compliance: { runtime_policy_authorized: false } },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: {
          items: [
            { id: "active-1", name: "Active channel", active: true },
            { id: "paused-1", name: "Paused channel", active: false }
          ]
        },
        status: 200
      })
      .mockResolvedValueOnce(successfulCollection);

    render(await VideosPage({ searchParams: Promise.resolve({}) }));

    expect(apiGetMock).toHaveBeenCalledWith("/videos", {
      channels: "active-1",
      window: "24h",
      sort: "-published_at",
      limit: "50",
      cursor: ""
    });
    expect(screen.getByRole("combobox", { name: "Published within" })).toHaveValue(
      "24h"
    );
    expect(screen.getByRole("combobox", { name: "Sort by" })).toHaveValue(
      "-published_at"
    );
    expect(
      screen.getByText("All active monitored channels", { selector: "strong" })
    ).toBeVisible();
    expect(
      screen.getByText(
        "Views are public lifetime totals. Movement columns use stored observations."
      )
    ).toBeVisible();
  });

  it("uses channel API names and enum-backed priority values", async () => {
    render(
      await CompetitorsPage({
        searchParams: Promise.resolve({ q: "alpha", priority: "standard" })
      })
    );

    expect(apiGetMock).toHaveBeenCalledWith("/channels", {
      q: "alpha",
      priority: "standard",
      kind: "competitor"
    });
    expect(screen.getByRole("combobox", { name: "Priority" })).toHaveValue(
      "standard"
    );
    expect(screen.getByRole("option", { name: "Standard" })).toHaveValue(
      "standard"
    );
  });

  it("forwards the server-side video explorer contract without renaming it", async () => {
    apiGetMock.mockResolvedValueOnce(approvedSettings);
    const filters = {
      q: "budget",
      channels: "channel-1,channel-2",
      topic: "topic-1",
      format: "short",
      window: "48h",
      sort: "-views",
      limit: "100"
    };
    render(await VideosPage({ searchParams: Promise.resolve(filters) }));

    expect(apiGetMock).toHaveBeenCalledWith("/videos", {
      ...filters,
      cursor: ""
    });
    expect(screen.getByRole("radio", { name: "Shorts" })).toBeChecked();
    expect(screen.getByRole("combobox", { name: "Sort by" })).toHaveValue("-views");
    const exportHref = screen
      .getByRole("link", { name: "Export filtered rows" })
      .getAttribute("href");
    const exportUrl = new URL(exportHref!, "http://localhost");
    expect(exportUrl.searchParams.get("sort")).toBe("-views");
    expect(exportUrl.searchParams.get("format")).toBe("short");
    expect(exportUrl.searchParams.has("limit")).toBe(false);
    expect(exportUrl.searchParams.has("cursor")).toBe(false);
  });

  it("removes one URL-backed summary without losing other state and resets pagination", async () => {
    apiGetMock.mockResolvedValueOnce(approvedSettings);
    render(
      await VideosPage({
        searchParams: Promise.resolve({
          q: "budget",
          window: "48h",
          channels: "gnn,geo",
          format: "standard",
          limit: "25",
          sort: "-views",
          cursor: "opaque-page"
        })
      })
    );

    const searchRemovalHref = screen
      .getByRole("link", { name: /Remove Search:/ })
      .getAttribute("href");
    const searchRemovalUrl = new URL(searchRemovalHref!, "http://localhost");
    expect(searchRemovalUrl.searchParams.has("q")).toBe(false);
    expect(searchRemovalUrl.searchParams.has("cursor")).toBe(false);
    expect(searchRemovalUrl.searchParams.get("window")).toBe("48h");
    expect(searchRemovalUrl.searchParams.get("channels")).toBe("gnn,geo");
    expect(searchRemovalUrl.searchParams.get("format")).toBe("standard");
    expect(searchRemovalUrl.searchParams.get("limit")).toBe("25");
    expect(searchRemovalUrl.searchParams.get("sort")).toBe("-views");

    expect(screen.queryByRole("link", { name: /Remove Sort:/ })).toBeNull();
    expect(
      screen.getByRole("button", { name: /More filters.*2 active/ })
    ).toBeVisible();
  });

  it("shows collection timing, accessible semantics, and System Health for a fresh result", async () => {
    apiGetMock
      .mockResolvedValueOnce({
        ok: true,
        data: { compliance: { runtime_policy_authorized: false } },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: { items: [] },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: {
          items: [],
          data_last_collected: "2026-07-30T08:00:00Z",
          collection_status: {
            state: "fresh",
            label: "Collection current",
            database_collected_at: "2026-07-30T08:00:00Z",
            latest_system_activity_at: "2026-07-30T08:05:00Z",
            latest_successful_discovery_at: "2026-07-30T08:00:00Z",
            latest_video_statistics_at: "2026-07-30T08:04:00Z",
            message: "1 of 1 active channels updated within schedule.",
            channels: [
              {
                channel_id: "gnn",
                channel_name: "GNN",
                is_active: true,
                state: "fresh",
                reason: "Updated within the configured collection schedule.",
                expected_cadence_minutes: 15
              }
            ],
            status_tooltip:
              "Fresh means the database collection is within the configured channel schedule.",
            health_path: "/system/health"
          }
        },
        status: 200
      });

    const { container } = render(
      await VideosPage({ searchParams: Promise.resolve({}) })
    );

    expect(screen.getByText(/Latest successful collection/)).toBeVisible();
    expect(
      screen.getByText("1 of 1 active channels updated within schedule.")
    ).toBeVisible();
    const statusLine = container.querySelector(".video-collection-status");
    expect(statusLine).toHaveTextContent("30 Jul 2026");
    expect(statusLine).toHaveTextContent("PKT");
    expect(statusLine).toHaveTextContent("·");
    expect(statusLine).not.toHaveTextContent("time unavailable");
    expect(screen.getByRole("link", { name: "System Health" })).toHaveAttribute(
      "href",
      "/system/health"
    );
    fireEvent.click(screen.getByRole("button", { name: "View details" }));
    expect(screen.getByText("Latest system activity")).toBeVisible();
    expect(screen.getByText("Latest successful discovery")).toBeVisible();
    expect(screen.getByText("Latest video statistics")).toBeVisible();
    expect(screen.getByText("GNN")).toBeVisible();
    expect(
      screen.getByText(
        "Fresh means the database collection is within the configured channel schedule."
      )
    ).toBeVisible();
  });

  it("requests and labels independent format sections in compare mode", async () => {
    apiGetMock
      .mockResolvedValueOnce(approvedSettings)
      .mockResolvedValueOnce({
        ok: true,
        data: {
          items: [
            { id: "gnn", name: "GNN" },
            { id: "geo", name: "Geo News" }
          ]
        },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: { items: [], total: 4, page: 1, total_pages: 1 },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: { items: [], total: 3, page: 1, total_pages: 1 },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: { items: [], total: 0, page: 1, total_pages: 1 },
        status: 200
      });

    render(
      await VideosPage({
        searchParams: Promise.resolve({
          compare: "1",
          window: "48h",
          channels: "gnn,geo",
          sort: "-views"
        })
      })
    );

    expect(apiGetMock).toHaveBeenCalledWith(
      "/videos",
      expect.objectContaining({ format: "standard", window: "48h" })
    );
    expect(apiGetMock).toHaveBeenCalledWith(
      "/videos",
      expect.objectContaining({ format: "livestream", window: "48h" })
    );
    expect(screen.getByRole("heading", { name: "Standard" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "Livestream" })).toBeVisible();
    expect(screen.getByText(/7 videos · Last 48 hours · GNN and Geo News/)).toBeVisible();
    expect(screen.queryByRole("heading", { name: "Shorts" })).toBeNull();
  });

  it("uses API capabilities to enable and safely retry a stored derived sort", async () => {
    apiGetMock
      .mockResolvedValueOnce(approvedSettings)
      .mockResolvedValueOnce({
        ok: true,
        data: { items: [] },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: { items: [], sort_capabilities: availableDerivedSorts },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: { items: [], sort_capabilities: availableDerivedSorts },
        status: 200
      });

    render(
      await VideosPage({
        searchParams: Promise.resolve({
          sort: "-recent_velocity",
          cursor: "derived-sort-cursor"
        })
      })
    );

    const videoCalls = apiGetMock.mock.calls.filter(([path]) => path === "/videos");
    expect(videoCalls[0]?.[1]).toEqual(
      expect.objectContaining({ sort: "-published_at" })
    );
    expect(videoCalls[0]?.[1]).not.toHaveProperty("cursor");
    expect(videoCalls[1]?.[1]).toEqual(
      expect.objectContaining({
        sort: "-recent_velocity",
        cursor: "derived-sort-cursor"
      })
    );
    expect(screen.getByRole("combobox", { name: "Sort by" })).toHaveValue(
      "-recent_velocity"
    );
    expect(
      screen.getByRole("option", { name: "Recent velocity — highest first" })
    ).not.toBeDisabled();
  });

  it("keeps a live derived sort locked when API capabilities override settings", async () => {
    apiGetMock
      .mockResolvedValueOnce({
        ok: true,
        data: {
          compliance: {
            runtime_policy_authorized: true,
            advanced_derived_metrics_enabled: true
          }
        },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: { items: [] },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: { items: [], sort_capabilities: lockedDerivedSorts },
        status: 200
      });

    render(
      await VideosPage({
        searchParams: Promise.resolve({ sort: "-recent_velocity" })
      })
    );

    const videoCalls = apiGetMock.mock.calls.filter(([path]) => path === "/videos");
    expect(videoCalls).toHaveLength(1);
    expect(videoCalls[0]?.[1]).toEqual(
      expect.objectContaining({ sort: "-published_at" })
    );
    expect(screen.getByRole("combobox", { name: "Sort by" })).toHaveValue(
      "-published_at"
    );
    expect(
      screen.queryByRole("option", {
        name: /Recent velocity — highest first/
      })
    ).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "More filters" }));
    expect(
      screen.getByText(/Unavailable until advanced derived intelligence is authorized/)
    ).toBeVisible();
  });

  it("retains topic lifecycle, coverage, and observation window filters", async () => {
    apiGetMock.mockResolvedValueOnce(approvedSettings);
    const filters = {
      q: "fiscal",
      state: "accelerating",
      coverage: "covered",
      window: "24h"
    };
    render(await TopicsPage({ searchParams: Promise.resolve(filters) }));

    expect(apiGetMock).toHaveBeenCalledWith("/topics", filters);
    expect(screen.getByRole("combobox", { name: "Lifecycle" })).toHaveValue(
      "accelerating"
    );
    expect(screen.getByRole("combobox", { name: "Owned-newsroom coverage" })).toHaveValue(
      "covered"
    );
  });

  it("does not render derived topic filters before external approval", async () => {
    apiGetMock.mockResolvedValueOnce({
      ok: true,
      data: {
        compliance: {
          runtime_policy_authorized: false,
          advanced_derived_metrics_enabled: false
        }
      },
      status: 200
    });

    render(await TopicsPage({ searchParams: Promise.resolve({ state: "accelerating" }) }));

    expect(apiGetMock).not.toHaveBeenCalledWith("/topics", expect.anything());
    expect(screen.getByText("Unavailable before external YouTube approval")).toBeVisible();
    expect(screen.queryByRole("combobox", { name: "Lifecycle" })).not.toBeInTheDocument();
  });

  it("uses recommendation priority and workflow values supported by the API", async () => {
    apiGetMock.mockResolvedValueOnce(approvedSettings);
    const filters = {
      q: "household",
      status: "recommended",
      priority: "high",
      workflow: "active"
    };
    render(
      await RecommendationsPage({
        searchParams: Promise.resolve(filters)
      })
    );

    expect(apiGetMock).toHaveBeenCalledWith("/recommendations", filters);
    expect(screen.getByRole("combobox", { name: "Priority" })).toHaveValue("high");
    expect(screen.getByRole("combobox", { name: "Workflow" })).toHaveValue(
      "active"
    );
  });

  it("exposes both report generation and delivery states", async () => {
    const filters = {
      report_type: "daily",
      status: "ready",
      delivery_status: "delivered"
    };
    render(await ReportsPage({ searchParams: Promise.resolve(filters) }));

    expect(apiGetMock).toHaveBeenCalledWith("/reports", filters);
    expect(screen.getByRole("combobox", { name: "Generation" })).toHaveValue(
      "ready"
    );
    expect(screen.getByRole("combobox", { name: "Delivery" })).toHaveValue(
      "delivered"
    );
  });

  it("forwards alert severity, state, and type", async () => {
    apiGetMock.mockResolvedValueOnce(approvedSettings);
    const filters = {
      q: "quota",
      severity: "warning",
      status: "active",
      type: "quota_threshold"
    };
    render(await AlertsPage({ searchParams: Promise.resolve(filters) }));

    expect(apiGetMock).toHaveBeenCalledWith("/alerts", filters);
    expect(screen.getByRole("combobox", { name: "State" })).toHaveValue("active");
    expect(screen.getByRole("combobox", { name: "Type" })).toHaveValue(
      "quota_threshold"
    );
  });
});
