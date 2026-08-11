import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ReportGenerationForm } from "@/components/forms";
import { ReportView } from "@/components/report-view";
import type { ReportDetail } from "@/lib/types";

const storedVideo = {
  video_id: "video-1",
  youtube_video_id: "youtube-1",
  youtube_url: "https://www.youtube.com/watch?v=youtube-1",
  title: "اصل LIVE bulletin",
  channel_id: "channel-1",
  channel_name: "GNN",
  program_id: "program-1",
  program_name: "Evening Report",
  published_at: "2026-08-04T15:00:00Z",
  current_views: 5000,
  selected_checkpoint: "current",
  selected_views: 5000,
  selected_checkpoint_status: "available",
  views_gained_6h: 1200,
  views_gained_6h_status: "available",
  views_gained_24h: null,
  views_gained_24h_status: "unavailable",
  freshness_status: "fresh",
  upload_classification: "clip_chunk",
  video_type: "standard",
  event_state: "not_applicable",
  availability_status: "available",
  mapping_review_status: "matched"
};

describe("stored-data report experience", () => {
  it("renders a pre-approval report without program, type, or ranking sections", () => {
    const report: ReportDetail = {
      id: "raw-report",
      report_type: "daily",
      coverage_start: "2026-08-03T19:00:00Z",
      coverage_end: "2026-08-04T19:00:00Z",
      generated_at: "2026-08-04T19:05:00Z",
      freshness: { state: "fresh" },
      raw_only_reporting: true,
      basic_reporting: true,
      data_cutoff: "2026-08-04T19:00:00Z",
      executive_briefing: [],
      video_table: [{
        ...storedVideo,
        program_id: undefined,
        program_name: undefined,
        upload_classification: undefined,
        video_type: undefined,
        mapping_review_status: undefined,
        current_likes: 50,
        current_comments: 8
      }],
      methodology: []
    };

    render(<ReportView report={report} />);
    expect(screen.getByText("Pre-approval raw-only report")).toBeVisible();
    expect(screen.getByText("Raw monitored uploads")).toBeVisible();
    expect(screen.queryByText("Programs and broadcast slots")).toBeNull();
    expect(screen.queryByText("Competitor scoreboard")).toBeNull();
    expect(screen.queryByText("Type", { selector: "th" })).toBeNull();
  });

  it("shows basic evidence without presenting policy-gated intelligence", () => {
    const report: ReportDetail = {
      id: "report-1",
      report_type: "slot",
      coverage_start: "2026-08-03T19:00:00Z",
      coverage_end: "2026-08-04T19:00:00Z",
      generated_at: "2026-08-04T19:05:00Z",
      freshness: { state: "fresh", message: "All channels are within schedule." },
      version: "report-v2",
      approval_status: "draft",
      basic_reporting: true,
      data_cutoff: "2026-08-04T19:00:00Z",
      executive_briefing: [
        {
          id: "brief-1",
          title: "Executive briefing",
          summary: "One stored upload is included.",
          status: "stable"
        }
      ],
      competitor_scoreboard: [],
      program_groups: [
        {
          channel_id: "channel-1",
          channel_name: "GNN",
          program_id: "program-1",
          program_name: "Evening Report",
          clips: [storedVideo],
          full_programs: [],
          other_uploads: [],
          clip_count: 1,
          clip_views: 5000,
          full_program_views: 0,
          combined_upload_views: 5000,
          missing_selected_views: 0,
          ranking: 1
        }
      ],
      video_table: [storedVideo],
      unassigned_uploads: [],
      advanced_intelligence: {
        available: false,
        message: "Advanced intelligence is disabled pending configuration or approval."
      },
      methodology: [
        {
          source: "GNN Editorial Intelligence report-v2",
          definition: "Stored public totals only.",
          limitation: "Combined upload views are not unique reach."
        }
      ]
    };

    render(<ReportView report={report} />);

    expect(screen.getByText("Basic report available from stored data")).toBeInTheDocument();
    expect(screen.getByText(/No YouTube request was made/)).toBeInTheDocument();
    expect(screen.getByText("Programs and broadcast slots")).toBeInTheDocument();
    expect(screen.getByText("اصل LIVE bulletin")).toHaveAttribute(
      "href",
      "https://www.youtube.com/watch?v=youtube-1"
    );
    expect(screen.getAllByText("Combined upload views").length).toBeGreaterThan(0);
    expect(screen.queryByText("Why the winners won")).not.toBeInTheDocument();
  });

  it("progressively reveals slot report controls", () => {
    const action = vi.fn(async () => ({ status: "success" as const, message: "Saved" }));
    render(
      <ReportGenerationForm
        action={action}
        channels={[{ id: "channel-1", name: "GNN", active: true }]}
      />
    );

    expect(screen.getByLabelText("Window start (UTC)")).toBeRequired();
    fireEvent.change(screen.getByLabelText("Report type"), { target: { value: "slot" } });
    expect(screen.getByLabelText("Report date")).toBeRequired();
    expect(screen.getByLabelText("Broadcast slot")).toBeRequired();
    expect(screen.queryByLabelText("Window start (UTC)")).not.toBeInTheDocument();
    expect(screen.getByRole("option", { name: "GNN" })).toBeInTheDocument();
  });
});
