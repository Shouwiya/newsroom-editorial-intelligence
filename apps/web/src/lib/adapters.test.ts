import { describe, expect, it } from "vitest";
import { adaptApiPayload } from "@/lib/adapters";
import type {
  ApiCollection,
  ChannelSummary,
  CollectionStatus,
  EditorialNote,
  ReportDetail,
  SystemStatus,
  TodayDashboard,
  TodayDashboardV2,
  Video
} from "@/lib/types";

describe("FastAPI response adapters", () => {
  it("preserves the safe collection status and fails closed on manual refresh", () => {
    const adapted = adaptApiPayload("/system/collection-status", {
      observed_at: "2026-07-30T09:00:00Z",
      data_last_refreshed_at: "2026-07-30T08:45:00Z",
      latest_system_activity_at: "2026-07-30T08:50:00Z",
      latest_successful_discovery_at: "2026-07-30T08:45:00Z",
      latest_video_statistics_at: "2026-07-30T08:48:00Z",
      active_channel_count: 1,
      fresh_channel_count: 0,
      overdue_channel_count: 0,
      paused_channel_count: 1,
      channels: [
        {
          channel_id: "channel-1",
          channel_name: "GNN",
          is_active: true,
          state: "paused",
          reason: "Automatic collection is paused for this organization.",
          expected_cadence_minutes: 15
        }
      ],
      next_planned_refresh_at: "2026-07-30T10:00:00Z",
      state: "scheduled",
      label: "Refresh scheduled",
      message: "The next automatic collection is planned.",
      automatic_refresh_enabled: false,
      automatic_refresh_interval_minutes: 15,
      automatic_refresh_timezone: "Asia/Karachi",
      manual_refresh: {
        state: "role_restricted",
        message: "Administrator access is required."
      }
    }) as CollectionStatus;

    expect(adapted).toMatchObject({
      observed_at: "2026-07-30T09:00:00Z",
      data_last_refreshed_at: "2026-07-30T08:45:00Z",
      next_planned_refresh_at: "2026-07-30T10:00:00Z",
      state: "scheduled",
      label: "Refresh scheduled",
      message: "The next automatic collection is planned.",
      automatic_refresh_enabled: false,
      automatic_refresh_interval_minutes: 15,
      automatic_refresh_timezone: "Asia/Karachi",
      latest_system_activity_at: "2026-07-30T08:50:00Z",
      latest_successful_discovery_at: "2026-07-30T08:45:00Z",
      latest_video_statistics_at: "2026-07-30T08:48:00Z",
      active_channel_count: 1,
      fresh_channel_count: 0,
      overdue_channel_count: 0,
      paused_channel_count: 1,
      manual_refresh: {
        permitted: false,
        state: "role_restricted",
        message: "Administrator access is required.",
        available_at: null,
        active_job_id: null
      }
    });
    expect(adapted.channels).toEqual([
      expect.objectContaining({
        channel_id: "channel-1",
        channel_name: "GNN",
        state: "paused"
      })
    ]);
  });

  it("retains nested collection operations and the backend error-rate ratio", () => {
    const adapted = adaptApiPayload("/system/status", {
      overall_status: "healthy",
      error_rate: {
        window: "24h",
        failed_jobs: 1,
        total_jobs: 20,
        ratio: 0.05
      },
      collection: {
        observed_at: "2026-07-30T09:00:00Z",
        automatic_refresh_enabled: false,
        automatic_refresh_interval_minutes: 30,
        automatic_refresh_timezone: "Asia/Karachi",
        label: "Collection paused",
        message: "Automatic collection is paused.",
        state: "collecting",
        manual_refresh: {
          permitted: true,
          state: "available",
          message: "Manual refresh is available."
        },
        scheduler_state: "healthy",
        current_job: { id: "job-1", state: "running" },
        queue_length: 3,
        due_channels: 2,
        due_videos: 11,
        quota_protection_active: true
      }
    }) as SystemStatus;

    expect(adapted.error_rate).toBe(0.05);
    expect(adapted.collection).toMatchObject({
      observed_at: "2026-07-30T09:00:00Z",
      automatic_refresh_enabled: false,
      automatic_refresh_interval_minutes: 30,
      automatic_refresh_timezone: "Asia/Karachi",
      state: "collecting",
      manual_refresh: {
        permitted: true,
        state: "available"
      },
      scheduler_state: "healthy",
      current_job: { id: "job-1", state: "running" },
      queue_length: 3,
      due_channels: 2,
      due_videos: 11,
      quota_protection_active: true
    });
  });

  it("maps backend channel fields without inventing performance", () => {
    const adapted = adaptApiPayload("/channels", {
      items: [
        {
          id: "channel-1",
          youtube_channel_id: "UC-test",
          name: "Example Channel",
          kind: "competitor",
          priority: "high",
          is_active: true,
          latest_sampled_views: 1234,
          freshness_status: "never_collected",
          synthetic: true,
          provenance: "Synthetic Demo Data",
          best_video: {
            id: "video-1",
            title: "Synthetic best performer",
            thumbnail_url: "https://placehold.co/640x360"
          }
        }
      ],
      next_cursor: null,
      limit: 50
    }) as ApiCollection<ChannelSummary>;

    expect(adapted.items[0]).toMatchObject({
      id: "channel-1",
      name: "Example Channel",
      priority_tier: "high",
      active: true,
      freshness: { state: "unknown" },
      best_video: {
        id: "video-1",
        title: "Synthetic best performer",
        thumbnail_url: "/demo-thumbnail.svg"
      }
    });
    expect(adapted.items[0]?.latest_sampled_views).toBe(1234);
    expect(adapted.items[0]?.report_period_views).toBeNull();
  });

  it("keeps synthetic Today evidence on the local CSP-safe thumbnail", () => {
    const adapted = adaptApiPayload("/dashboard/today-v2", {
      data_mode: "demo",
      generated_at: "2026-08-27T10:00:00Z",
      scope: { window: { key: "24h" } },
      evidence: {
        rows: [
          {
            id: "demo-video",
            title: "Synthetic evidence",
            source: "Synthetic Demo Data",
            thumbnail_url: "https://placehold.co/320x180"
          }
        ]
      }
    }) as TodayDashboardV2;

    expect(adapted.evidence.rows[0]?.thumbnail_url).toBe("/demo-thumbnail.svg");
  });

  it("retains report-scoped synthetic-data warnings for print decisions", () => {
    const adapted = adaptApiPayload("/reports/report-1", {
      id: "report-1",
      report_type: "daily",
      freshness: {
        state: "fresh",
        observed_at: "2026-07-29T05:00:00Z",
        message: "All channels refreshed."
      },
      raw_content: {
        synthetic_data: {
          present: true,
          label: "Synthetic Demo Data",
          mixed_with_live: false,
          warning: "This report is synthetic and must not be used editorially."
        }
      }
    }) as ReportDetail;

    expect(adapted.synthetic_data).toEqual({
      present: true,
      label: "Synthetic Demo Data",
      mixed_with_live: false,
      warning: "This report is synthetic and must not be used editorially."
    });
    expect(adapted.freshness).toEqual({
      state: "fresh",
      observed_at: "2026-07-29T05:00:00Z",
      message: "All channels refreshed."
    });
  });

  it("maps public snapshots to raw timeline values and retains estimates", () => {
    const adapted = adaptApiPayload("/videos/video-1/timeline", [
      {
        observed_at: "2026-07-29T04:00:00Z",
        view_count: 1200,
        like_count: 40,
        comment_count: 6,
        estimated: false
      },
      {
        observed_at: "2026-07-29T05:00:00Z",
        view_count: null,
        estimated: false
      }
    ]) as Array<{ timestamp: string; value: number | null; estimated?: boolean }>;

    expect(adapted).toEqual([
      {
        timestamp: "2026-07-29T04:00:00Z",
        value: 1200,
        views: 1200,
        likes: 40,
        comments: 6,
        baseline: null,
        lower_bound: null,
        upper_bound: null,
        estimated: false
      },
      {
        timestamp: "2026-07-29T05:00:00Z",
        value: null,
        views: null,
        baseline: null,
        lower_bound: null,
        upper_bound: null,
        estimated: false
      }
    ]);
  });

  it("turns the backend Today payload into auditable UI records", () => {
    const adapted = adaptApiPayload("/dashboard/today", {
      derived_analytics_enabled: false,
      window: {
        start: "2026-07-28T09:00:00Z",
        end: "2026-07-29T09:00:00Z"
      },
      data_freshness: { stale_channel_count: 2 },
      recent_uploads: [
        {
          id: "raw-video-1",
          title: "Raw monitored upload",
          channel_id: "channel-1",
          channel_name: "Example Channel",
          published_at: "2026-07-29T08:00:00Z",
          views: 10
        }
      ],
      top_developments: [
        {
          video_id: "video-1",
          title: "A monitored title",
          channel_name: "Example Channel",
          momentum: "accelerating",
          recent_view_velocity: 420
        }
      ],
      recommended_actions: [],
      active_alerts: []
    }) as TodayDashboard;

    expect(adapted.freshness?.state).toBe("stale");
    expect(adapted.derived_analytics_enabled).toBe(false);
    expect(adapted.recent_uploads?.[0]).toMatchObject({
      id: "raw-video-1",
      title: "Raw monitored upload",
      views: 10
    });
    expect(adapted.top_developments?.[0]).toMatchObject({
      id: "video-1",
      title: "A monitored title",
      status: "accelerating"
    });
    expect(adapted.top_developments?.[0]?.summary).toContain("420/h");
  });

  it("unwraps comparable video and metric records", () => {
    const adapted = adaptApiPayload("/videos/video-1/comparables", {
      items: [
        {
          video: {
            id: "video-2",
            title: "Comparable",
            channel_id: "channel-1",
            published_at: "2026-07-20T09:00:00Z",
            video_type: "standard",
            thumbnails: {}
          },
          metric: {
            recent_view_velocity: 55,
            actual_vs_expected_ratio: 1.4,
            momentum_status: "stable"
          }
        }
      ]
    }) as ApiCollection<Video>;
    expect(adapted.items[0]).toMatchObject({
      id: "video-2",
      recent_velocity: 55,
      relative_performance: 1.4,
      momentum: "stable"
    });
  });

  it("preserves typed author identity and completion state on editorial notes", () => {
    const adapted = adaptApiPayload("/videos/video-1", {
      id: "video-1",
      title: "Annotated video",
      editorial_notes: [
        {
          id: "note-1",
          video_id: "video-1",
          author: { id: "user-1", name: "News Analyst" },
          action_owner: { id: "user-2", name: "Desk Editor" },
          note: "Confirm the final framing.",
          completed_at: "2026-07-30T08:00:00Z",
          deadline: "2026-07-31T23:59:59Z"
        }
      ]
    }) as Video & { editorial_notes?: EditorialNote[] };

    expect(adapted.editorial_notes?.[0]).toEqual(
      expect.objectContaining({
        author: { id: "user-1", name: "News Analyst" },
        action_owner: { id: "user-2", name: "Desk Editor" },
        completion_state: "completed"
      })
    );
  });

  it("preserves the backend provenance object instead of replacing it with a label", () => {
    const adapted = adaptApiPayload("/videos/video-provenance", {
      id: "video-provenance",
      title: "Synthetic evidence",
      raw_provenance: "Synthetic Demo Data",
      provenance: {
        source: "Synthetic Demo Data",
        definition: "Observed synthetic fixture counts.",
        sample_size: 1,
        estimated: false
      }
    }) as Video;

    expect(adapted.provenance).toEqual(
      expect.objectContaining({
        source: "Synthetic Demo Data",
        definition: "Observed synthetic fixture counts.",
        sample_size: 1,
        estimated: false
      })
    );
  });
});
