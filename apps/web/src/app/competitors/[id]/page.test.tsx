import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiGet } from "@/lib/api";
import CompetitorDetailPage from "@/app/competitors/[id]/page";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, apiGet: vi.fn() };
});

const apiGetMock = vi.mocked(apiGet);
const channel = {
  id: "channel-1",
  name: "Example News",
  description: "A monitored public channel.",
  youtube_url: "https://www.youtube.com/channel/UC-example",
  performance_timeline: [],
  title_patterns: [],
  thumbnail_patterns: [],
  strong_publication_windows: [],
  recurring_topics: [],
  limitations: []
};

describe("competitor manual refresh capability", () => {
  beforeEach(() => {
    apiGetMock.mockReset();
  });

  it("hides refresh when the capability is denied and explains why", async () => {
    apiGetMock
      .mockResolvedValueOnce({ ok: true, data: channel, status: 200 })
      .mockResolvedValueOnce({ ok: true, data: { items: [] }, status: 200 })
      .mockResolvedValueOnce({
        ok: true,
        data: {
          observed_at: "2026-07-30T09:00:00Z",
          data_last_refreshed_at: "2026-07-30T08:00:00Z",
          next_planned_refresh_at: "2026-07-30T10:00:00Z",
          state: "scheduled",
          label: "Refresh scheduled",
          message: "Automatic collection is planned.",
          manual_refresh: {
            permitted: false,
            state: "cooldown",
            message: "A refresh was recently accepted.",
            available_at: "2026-07-30T09:15:00Z",
            active_job_id: null
          }
        },
        status: 200
      });

    render(
      await CompetitorDetailPage({
        params: Promise.resolve({ id: "channel-1" }),
        searchParams: Promise.resolve({})
      })
    );

    expect(screen.queryByRole("button", { name: "Refresh" })).not.toBeInTheDocument();
    expect(screen.getByText("Manual refresh is unavailable")).toBeVisible();
    expect(screen.getByText(/A refresh was recently accepted/)).toBeVisible();
  });

  it("renders refresh only when the backend capability permits it", async () => {
    apiGetMock
      .mockResolvedValueOnce({ ok: true, data: channel, status: 200 })
      .mockResolvedValueOnce({ ok: true, data: { items: [] }, status: 200 })
      .mockResolvedValueOnce({
        ok: true,
        data: {
          observed_at: "2026-07-30T09:00:00Z",
          data_last_refreshed_at: "2026-07-30T08:00:00Z",
          next_planned_refresh_at: "2026-07-30T10:00:00Z",
          state: "scheduled",
          label: "Refresh scheduled",
          message: "Automatic collection is planned.",
          manual_refresh: {
            permitted: true,
            state: "available",
            message: "Manual refresh is available.",
            available_at: null,
            active_job_id: null
          }
        },
        status: 200
      });

    render(
      await CompetitorDetailPage({
        params: Promise.resolve({ id: "channel-1" }),
        searchParams: Promise.resolve({ mutation: "collection-queued" })
      })
    );

    expect(screen.getByRole("button", { name: "Refresh" })).toBeVisible();
    expect(screen.getByText("Refresh request accepted")).toBeVisible();
    expect(screen.getByText(/does not claim that collection has completed/)).toBeVisible();
  });
});
