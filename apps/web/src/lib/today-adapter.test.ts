import { describe, expect, it } from "vitest";
import { adaptApiPayload } from "@/lib/adapters";
import type { TodayDashboardV2 } from "@/lib/types";

describe("Today v2 API adapter", () => {
  it("preserves null movement and explicit bounded-sample metadata", () => {
    const adapted = adaptApiPayload("/dashboard/today-v2?window=24h", {
      contract_version: "today-raw-v2",
      data_mode: "live",
      derived_analytics_enabled: false,
      generated_at: "2026-08-13T12:00:00Z",
      scope: {
        window: { key: "24h", label: "Last 24 hours", start: "start", end: "end", timezone: "UTC" },
        channel_id: null,
        freshness: "all",
        channel_options: []
      },
      summary: { uploads_observed: 101, channels_included: 4, views_added: null },
      chart: {
        bucket_minutes: 120,
        calculation_notice: "Stored subtraction.",
        buckets: [{ id: "b0", start: "start", end: "end", label: "Now", upload_count: 0, view_movement: null, observation_pairs: 0 }]
      },
      evidence: { rows: [], sample_size: 0, sample_limit: 50, total_matching_count: 101, truncated: true, selection_notice: "Bounded." },
      data_quality: { total_videos: 101, exceptions: [], stale_channels: [] },
      source_notice: "Stored only."
    }) as TodayDashboardV2;

    expect(adapted.derived_analytics_enabled).toBe(false);
    expect(adapted.summary.uploads_observed).toBe(101);
    expect(adapted.summary.views_added).toBeNull();
    expect(adapted.chart.buckets[0]?.view_movement).toBeNull();
    expect(adapted.evidence).toMatchObject({
      sample_limit: 50,
      total_matching_count: 101,
      truncated: true
    });
  });
});
