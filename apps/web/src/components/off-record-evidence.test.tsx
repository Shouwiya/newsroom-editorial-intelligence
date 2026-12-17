import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { OffRecordStudy, type OffRecordStudyData } from "./off-record-evidence";

afterEach(cleanup);
const study: OffRecordStudyData = {
  sample_date: "2026-11-05", sample_only: true, accuracy: null, api_requests: 2,
  included_ids: ["mainclip001"], clip_candidates: 1, full_candidates: 0,
  saved_view_total: 23,
  scope: "Example uploads only; not complete day/week coverage. Separate from the October worksheet.",
  items: [{ video_id: "mainclip001", channel: "ARY", title: "Example show clip", source: "youtube_api",
    source_channel_name: "ARY News", duration_seconds: 407, view_count: 23,
    published_at: "2026-11-05T16:15:13Z", observed_at: "2026-11-08T08:00:00Z",
    program: "Off the Record", program_basis: "Own show marker", episode_date: "2026-11-05",
    date_basis: "Provisional", classification: { prediction: "clip", confidence: .8,
      probabilities: { clip: .8, full_program: .1, unknown: .1 }, decision_type: "predicted", model_version: "test" },
    report_policy: { classification: "clip", method: "off_record_publisher_rule", report_date: "2026-11-05", date_method: "off_record_crosschannel_window", reason: "Provisional" },
    off_record_evidence: { publisher_type: "clip", exclude_reason: null, canonical_video_id: "mainfull001",
      mirror_video_id: "mirrorxx001", paired_clip_id: "mirrorcl001", preferred_video_id: "mainclip001",
      status: "Provisional episode link", typo_hashtag: true } }],
};

it("separates the November sample from October totals and model scores from evidence", () => {
  render(<OffRecordStudy data={study} />);
  const region = screen.getByRole("region", { name: "Off the Record validation sample" });
  expect(region).toHaveStyle({ scrollMarginTop: "calc(var(--signal-header, 80px) + 24px)" });
  expect(region).toHaveTextContent("2026-11-05");
  expect(region).toHaveTextContent("not complete day/week coverage");
  expect(region).toHaveTextContent("not its finish time");
  expect(region).toHaveTextContent("not measured real-data accuracy");
  expect(region).toHaveTextContent("Observed spelling: #offthereport");
  expect(region.querySelector("details")).not.toHaveAttribute("open");
  expect(within(region).getByRole("link", { name: "Example show clip", hidden: true })).toHaveAttribute("href", "https://www.youtube.com/watch?v=mainclip001");
  expect(within(region).getByRole("link", { name: "ARY source full programme", hidden: true })).toHaveAttribute("target", "_blank");
});

it("labels a secondary upload excluded instead of adding its views or implying verified duplicates", () => {
  const data = structuredClone(study);
  data.included_ids = []; data.clip_candidates = 0;
  const row = data.items[0]!;
  row.source_channel_name = "OFF THE RECORD - Kashif Abbasi";
  row.off_record_evidence!.exclude_reason = "Secondary metadata-matched clip omitted; views not combined";
  render(<OffRecordStudy data={data} />);
  expect(screen.getByRole("region", { name: "Off the Record validation sample" })).toHaveTextContent("Sample decision: Exclude");
  expect(screen.getByText(/Secondary metadata-matched clip omitted/)).toBeInTheDocument();
  expect(screen.queryByText(/Include clip candidate/)).not.toBeInTheDocument();
});
