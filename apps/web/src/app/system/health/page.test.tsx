import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiGet } from "@/lib/api";
import SystemHealthPage from "@/app/system/health/page";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, apiGet: vi.fn() };
});

const apiGetMock = vi.mocked(apiGet);
const collectionStatus = {
  observed_at: "2026-07-30T09:00:00Z",
  data_last_refreshed_at: "2026-07-30T08:45:00Z",
  latest_system_activity_at: "2026-07-30T08:50:00Z",
  latest_successful_discovery_at: "2026-07-30T08:45:00Z",
  latest_video_statistics_at: "2026-07-30T08:48:00Z",
  active_channel_count: 1,
  fresh_channel_count: 1,
  overdue_channel_count: 0,
  operation_state: "waiting",
  operation_message: "No collection work is currently due.",
  automatic_refresh_enabled: true,
  automatic_refresh_interval_minutes: 15,
  automatic_refresh_timezone: "Asia/Karachi",
  channels: [
    {
      channel_id: "channel-1",
      channel_name: "GNN",
      is_active: true,
      state: "fresh",
      reason: "Updated within the configured collection schedule.",
      expected_cadence_minutes: 15,
      last_success_at: "2026-07-30T08:45:00Z",
      last_video_statistics_at: "2026-07-30T08:48:00Z"
    }
  ],
  next_planned_refresh_at: "2026-07-30T10:00:00Z",
  state: "scheduled",
  label: "Refresh scheduled",
  message: "The next automatic collection is planned.",
  manual_refresh: {
    permitted: false,
    state: "role_restricted",
    message: "Manual refresh requires administrator access.",
    available_at: null,
    active_job_id: null
  }
};

describe("System Health role boundaries", () => {
  beforeEach(() => {
    apiGetMock.mockReset();
  });

  it.each(["viewer", "analyst", "editor", "executive"])(
    "shows only the safe collection summary to the %s role",
    async (role) => {
      apiGetMock
        .mockResolvedValueOnce({
          ok: true,
          data: {
            id: `${role}-1`,
            organization_id: "org-1",
            name: "Newsroom user",
            email: `${role}@example.test`,
            role,
            is_active: true
          },
          status: 200
        })
        .mockResolvedValueOnce({
          ok: true,
          data: collectionStatus,
          status: 200
        });

      render(await SystemHealthPage());

      expect(screen.getByText("Latest system activity")).toBeVisible();
      expect(screen.getByText("Latest successful discovery")).toBeVisible();
      expect(screen.getByText("Active channels fresh")).toBeVisible();
      expect(screen.getByText("Channels overdue")).toBeVisible();
      expect(screen.getByText("Next planned refresh")).toBeVisible();
      expect(screen.getByText("Freshness status")).toBeVisible();
      expect(screen.getByText("Refresh scheduled")).toBeVisible();
      expect(screen.getByText("Collector operation")).toBeVisible();
      expect(
        screen.getByRole("button", { name: "View channel details" })
      ).toBeVisible();
      expect(
        screen.queryByRole("heading", { name: "Administrator system evidence" })
      ).not.toBeInTheDocument();
      expect(
        screen.queryByRole("heading", { name: "YouTube API quota" })
      ).not.toBeInTheDocument();
      expect(
        screen.queryByRole("link", { name: "Choose a channel to refresh" })
      ).not.toBeInTheDocument();
      expect(apiGetMock).toHaveBeenCalledTimes(2);
      expect(apiGetMock).not.toHaveBeenCalledWith("/system/status");
      expect(apiGetMock).not.toHaveBeenCalledWith("/system/quota");
    }
  );

  it("shows organization administrators service evidence without provider quota", async () => {
    apiGetMock
      .mockResolvedValueOnce({
        ok: true,
        data: {
          id: "admin-1",
          organization_id: "org-1",
          name: "Administrator",
          email: "admin@example.test",
          role: "administrator",
          is_active: true
        },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: {
          generated_at: "2026-07-30T09:00:00Z",
          overall_status: "healthy",
          services: [],
          collector_last_success: "2026-07-30T08:45:00Z",
          report_last_success: "2026-07-30T08:00:00Z",
          queue_depth: 0,
          error_rate: 0,
          failed_jobs: 0,
          stale_channels: 0,
          collection: collectionStatus
        },
        status: 200
      });

    render(await SystemHealthPage());

    expect(
      screen.getByRole("heading", { name: "Administrator system evidence" })
    ).toBeVisible();
    expect(
      screen.queryByRole("heading", { name: "YouTube API quota" })
    ).not.toBeInTheDocument();
    expect(apiGetMock).toHaveBeenCalledTimes(2);
    expect(apiGetMock).toHaveBeenNthCalledWith(2, "/system/status");
    expect(apiGetMock).not.toHaveBeenCalledWith("/system/collection-status");
    expect(apiGetMock).not.toHaveBeenCalledWith("/system/quota");
  });

  it("falls back to the collection endpoint when status lacks embedded collection evidence", async () => {
    apiGetMock
      .mockResolvedValueOnce({
        ok: true,
        data: {
          id: "admin-1",
          organization_id: "org-1",
          name: "Administrator",
          email: "admin@example.test",
          role: "administrator",
          is_active: true
        },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: {
          generated_at: "2026-07-30T09:00:00Z",
          overall_status: "healthy",
          services: [],
          collection: null
        },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: collectionStatus,
        status: 200
      });

    render(await SystemHealthPage());

    expect(screen.getByText("Latest system activity")).toBeVisible();
    expect(apiGetMock).toHaveBeenCalledTimes(3);
    expect(apiGetMock).toHaveBeenNthCalledWith(2, "/system/status");
    expect(apiGetMock).toHaveBeenNthCalledWith(3, "/system/collection-status");
  });

  it("does not chain a second long request after system status fails", async () => {
    apiGetMock
      .mockResolvedValueOnce({
        ok: true,
        data: {
          id: "admin-1",
          organization_id: "org-1",
          name: "Administrator",
          email: "admin@example.test",
          role: "administrator",
          is_active: true
        },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: false,
        error: { code: "timeout", message: "System status timed out", status: 504 },
        status: 504
      });

    render(await SystemHealthPage());

    expect(screen.getAllByText("System status timed out").length).toBeGreaterThan(0);
    expect(apiGetMock).toHaveBeenCalledTimes(2);
    expect(apiGetMock).not.toHaveBeenCalledWith("/system/collection-status");
  });

  it("shows platform-owner quota evidence and treats percent_used as a 0 to 100 value", async () => {
    apiGetMock
      .mockResolvedValueOnce({
        ok: true,
        data: {
          id: "admin-1",
          organization_id: "org-1",
          name: "Administrator",
          email: "admin@example.test",
          role: "platform_admin",
          is_active: true
        },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: {
          generated_at: "2026-07-30T09:00:00Z",
          overall_status: "healthy",
          services: [],
          collector_last_success: "2026-07-30T08:45:00Z",
          report_last_success: "2026-07-30T08:00:00Z",
          queue_depth: 2,
          error_rate: 0.01,
          failed_jobs: 0,
          stale_channels: 0,
          collection: {
            ...collectionStatus,
            manual_refresh: {
              ...collectionStatus.manual_refresh,
              permitted: true,
              state: "available",
              message: "Manual refresh is available."
            },
            state: "scheduled",
            scheduler_state: "healthy",
            scheduler_heartbeat_at: "2026-07-30T08:59:00Z",
            current_job: { id: "job-1", state: "running" },
            queue_length: 2,
            due_channels: 3,
            due_videos: 14,
            quota_protection_active: false
          }
        },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: {
          date: "2026-07-30",
          used: 100,
          limit: 10_000,
          remaining: 9_900,
          usable_remaining: 8_900,
          reserve_percent: 10,
          percent_used: 1,
          status: "normal",
          projected_exhaustion_at: null,
          reset_at: "2026-07-31T07:00:00Z",
          warning_thresholds: { warning: 70, critical: 90 },
          emergency_stop_percent: 95,
          protection_active: false,
          circuit_breaker: {
            active: false,
            state: "closed",
            reason: null,
            retry_at: null
          },
          hourly_usage: [
            {
              hour_start: "2026-07-30T08:00:00Z",
              endpoint: "videos.list",
              requests: 7,
              units: 7
            }
          ],
          endpoint_usage: [
            { endpoint: "videos.list", requests: 7, units: 7 }
          ]
        },
        status: 200
      });

    const { container } = render(await SystemHealthPage());

    expect(
      screen.getByRole("heading", { name: "Administrator system evidence" })
    ).toBeVisible();
    expect(screen.getByRole("heading", { name: "Collection operations" })).toBeVisible();
    expect(screen.getByText("Running")).toBeVisible();
    expect(screen.getByRole("heading", { name: "YouTube API quota" })).toBeVisible();
    expect(
      screen.getByRole("link", { name: "Choose a channel to refresh" })
    ).toBeVisible();
    expect(screen.getByText("8,900 units")).toBeVisible();
    expect(screen.getByText("Warning 70%, Critical 90%")).toBeVisible();
    expect(screen.getByText("Closed")).toBeVisible();
    expect(screen.getByText("Hourly quota usage by endpoint")).toBeVisible();
    expect(
      screen.getByRole("region", { name: "Raw hourly YouTube API usage" })
    ).toBeVisible();
    expect(
      screen.getByRole("region", { name: "YouTube API endpoint usage" })
    ).toBeVisible();
    expect(screen.getByRole("progressbar", { name: "YouTube API quota used" }))
      .toHaveAttribute("value", "1");
    expect(container).toHaveTextContent("1%");
    expect(apiGetMock).toHaveBeenNthCalledWith(2, "/system/status");
    expect(apiGetMock).toHaveBeenNthCalledWith(3, "/system/quota");
    expect(apiGetMock).not.toHaveBeenCalledWith("/system/collection-status");
  });
});
