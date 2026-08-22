import { describe, expect, it } from "vitest";
import { buildUploadShare, type CompetitiveBoardEntry } from "@/lib/competitor-dashboard";

function boardEntry(id: string, name: string, uploads: number): CompetitiveBoardEntry {
  return {
    channel: { id, name, thumbnail_url: null },
    owned: id === "gnn",
    dashboard: {
      contract_version: "today-raw-v2",
      data_mode: "live",
      derived_analytics_enabled: false,
      generated_at: "2026-08-20T12:00:00Z",
      scope: {
        window: { key: "24h", label: "Last 24 hours", start: "2026-08-19T12:00:00Z", end: "2026-08-20T12:00:00Z", timezone: "Asia/Karachi" },
        channel_id: id,
        freshness: "all",
        channel_options: []
      },
      summary: { channels_included: 1, uploads_observed: uploads, current_views_total: 0, current_views_available_videos: uploads, views_added: 0, source_correction_change: 0, observation_coverage_percent: 100, videos_with_comparable_observations: uploads, fresh_channels: 1, attention_channels: 0, exception_count: 0, last_successful_stored_refresh: "2026-08-20T12:00:00Z" },
      chart: { bucket_minutes: 60, primary_metric: "view_movement", calculation_notice: "Simple differences.", buckets: [] },
      evidence: { rows: [], sample_size: 0, sample_limit: 50, total_matching_count: uploads, truncated: false, selection_notice: "" },
      data_quality: { total_videos: uploads, videos_with_observations: uploads, videos_with_comparable_observations: uploads, missing_observations: 0, insufficient_observations: 0, valid_observation_count: uploads * 2, source_correction_pairs: 0, stale_channels: [], exceptions: [], coverage_percent: 100, last_refresh: "2026-08-20T12:00:00Z" },
      source_notice: "Stored YouTube observations only."
    }
  };
}

describe("buildUploadShare", () => {
  it("uses complete raw upload counts for a truthful part-to-whole", () => {
    const result = buildUploadShare(
      [boardEntry("gnn", "GNN", 2), boardEntry("geo", "Geo", 3)],
      ["gnn", "geo"]
    );

    expect(result.complete).toBe(true);
    expect(result.totalObservedUploads).toBe(5);
    expect(result.entries.map((entry) => entry.percentage)).toEqual([40, 60]);
    expect(result.entries.reduce((total, entry) => total + entry.observedUploads, 0)).toBe(5);
  });

  it("fails closed when a selected channel dashboard is unavailable", () => {
    const result = buildUploadShare([boardEntry("gnn", "GNN", 2)], ["gnn", "geo"]);

    expect(result.complete).toBe(false);
  });
});
