import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { BetaResearchDaily, type ResearchDailyData } from "./beta-research-daily";
vi.mock("next/form", () => ({ default: ({ children, action }: React.ComponentProps<"form">) => <form action={typeof action === "string" ? action : undefined}>{children}</form> }));
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const row = { id: "abcdefghijk", title: "Actual Khabar Hai upload", synthetic: false,
  published_at: "2026-10-22T15:00:00Z", observed_at: "2026-10-29T05:00:00Z", duration_seconds: 300,
  views: 123, classification: "clip", included: true, reason: "Unverified explicit program/date", method: "research_frozen_ml", episode_date: "2026-10-22" };
const data: ResearchDailyData = { synthetic: false, research_only: true, report_date: "2026-10-22", timezone: "Asia/Karachi",
  observation_cutoff: "2026-10-29T05:00:00Z", available_dates: ["2026-10-22", "2026-10-23"],
  dataset_total: 5415, published_on_date: 700, unresolved_on_date: 690,
  slots: ["7PM", "8PM", "10PM"].map(label => ({ label, columns: ["GNN", "Geo", "ARY", "Samaa", "Dunya"].map((channel, i) => ({
    channel, program: i === 0 ? "Khabar Hai" : "Other configured show", clips: i === 0 ? [row] : [], full: [], review: [],
    clip_views: i === 0 ? 123 : null, full_views: null, total_views: i === 0 ? 123 : null, state: "Clip candidate" })) })) };
it("keeps the actual Reporters uploader and provisional ARY boundary links visible", () => {
  const report = structuredClone(data);
  report.reporters_research = { scope: "Two uploaders", api_requests: 43, supplemental_uploads: 26, sequence_proposals: 11 };
  report.slots[0]!.columns[2]!.program = "The Reporters";
  report.slots[0]!.columns[2]!.clips = [{ ...row, id: "clipxxxx001", source_channel_name: "The Reporters",
    episode_method: "reporters_crosschannel_window", reporters_evidence: { publisher_type: "clip", exclude_reason: null,
      canonical_video_id: "mainfull001", mirror_video_id: "mirrorxx001", date_conflict: false,
      status: "Unique closed publication window; late clips can still be wrong" } }];
  render(<BetaResearchDaily data={report} />);
  expect(screen.getByRole("region", { name: "Reporters source scope" })).toHaveTextContent("not ARY-main-only channel performance");
  fireEvent.click(screen.getByText(/Inspect upload evidence/));
  fireEvent.change(screen.getByRole("combobox", { name: "Video evidence" }), { target: { value: "clipxxxx001" } });
  expect(screen.getByLabelText("Reporters cross-channel evidence")).toHaveTextContent("Actual uploader: The Reporters");
  expect(screen.getByRole("link", { name: "ARY preferred full programme" })).toHaveAttribute("href", "https://www.youtube.com/watch?v=mainfull001");
  expect(screen.getByRole("link", { name: "The Reporters delayed full copy" })).toHaveAttribute("href", "https://www.youtube.com/watch?v=mirrorxx001");
});
it("renders actual candidate values in the original reference dimensions without synthetic labelling", () => {
  const { container } = render(<BetaResearchDaily data={data} />);
  expect(screen.getByText(/REAL METADATA, UNVERIFIED LINKS/)).toBeInTheDocument();
  expect(screen.getByText(/not counts measured seven days/)).toBeInTheDocument();
  expect(container.querySelector('[data-cell="B2"]')).toHaveStyle({ width: "72px" });
  expect(container.querySelector('[data-cell="I1"]')).toHaveTextContent("RESEARCH PREDICTIONS");
  expect(container.querySelector('[data-cell="I1"]')).not.toHaveTextContent("SYNTHETIC");
  expect(screen.getByRole("combobox", { name: "Episode date" })).toHaveValue("2026-10-22");
  const videoLink = container.querySelector('[data-cell="B2"] a');
  expect(videoLink).toHaveAttribute("href", "https://www.youtube.com/watch?v=abcdefghijk");
  expect(videoLink).toHaveAttribute("target", "_blank");
  expect(container.querySelector('[data-cell="B13"] a')).toBeNull();
  fireEvent.click(screen.getByText("Inspect upload evidence · 7PM"));
  fireEvent.change(screen.getByRole("combobox", { name: "Video evidence" }), { target: { value: "abcdefghijk" } });
  expect(screen.getByRole("link", { name: "View original YouTube upload" })).toHaveAttribute("href", "https://www.youtube.com/watch?v=abcdefghijk");
  fireEvent.click(screen.getByRole("button", { name: "8PM" }));
  expect(screen.getByRole("button", { name: "8PM" })).toHaveAttribute("aria-pressed", "true");
  expect(screen.queryByRole("region", { name: "Real upload evidence" })).not.toBeInTheDocument();
});
it("shows export errors instead of silently downloading a partial report", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, json: async () => ({ detail: "Ten chunk rows exceeded" }) }));
  render(<BetaResearchDaily data={data} />);
  fireEvent.click(screen.getByRole("button", { name: "Download daily Excel (.xlsx)" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Ten chunk rows exceeded");
});
it("labels sequence-based totals and exposes reference overflow instead of hiding candidates", () => {
  const expanded = structuredClone(data);
  expanded.sequence_proposals = 11;
  expanded.slots[0]!.columns[0]!.clips = Array.from({ length: 11 }, (_, i) => ({ ...row, id: `abcdefgh${i.toString().padStart(3, "0")}`, title: `Candidate ${i}` }));
  render(<BetaResearchDaily data={expanded} />);
  expect(screen.getByText(/11 included episode links are tentative/)).toBeInTheDocument();
  expect(screen.getByRole("region", { name: "Reference row capacity" })).toHaveTextContent("Extra chunk rows included");
  expect(screen.getByRole("link", { name: "Candidate 10" })).toHaveAttribute("href", "https://www.youtube.com/watch?v=abcdefgh010");
});

it("discloses the Nuqta interval sources and missing secondary check without claiming confirmation", () => {
  const ordered = structuredClone(data);
  ordered.slots[0]!.columns[0]!.clips = [{ ...row, episode_method: "nuqta_upload_sequence",
    episode_check: "unavailable", anchor_video_id: "previous001", next_anchor_video_id: "following01" }];
  render(<BetaResearchDaily data={ordered} />);
  fireEvent.click(screen.getByText("Inspect upload evidence · 7PM"));
  fireEvent.change(screen.getByRole("combobox", { name: "Video evidence" }), { target: { value: row.id } });
  expect(screen.getByRole("region", { name: "Real upload evidence" })).toHaveTextContent("Provisional publication interval · Synopsis cross-check: unavailable");
  expect(screen.getByRole("link", { name: "Previous full programme" })).toHaveAttribute("href", "https://www.youtube.com/watch?v=previous001");
  expect(screen.getByRole("link", { name: "Next full programme" })).toHaveAttribute("href", "https://www.youtube.com/watch?v=following01");
});

it("shows undated real uploads in explicitly labelled publication mode and preserves the source date", () => {
  const published = structuredClone(data);
  published.report_basis = "publication";
  const geo = published.slots[0]!.columns[1]!;
  geo.program = "Report Card";
  geo.full = [{ ...row, id: "T5UWvXoPT8w", title: "Right-Wing Wave Goes Global | Report Card", classification: "full_program", episode_date: null }];
  geo.full_views = geo.total_views = 123;
  geo.coverage = { saved_for_program: 41, published_on_date: 6, missing_episode_date: 6, episode_dates: ["2026-10-28"] };
  const { container } = render(<BetaResearchDaily data={published} />);
  expect(screen.getByRole("combobox", { name: "Upload date" })).toHaveValue("2026-10-22");
  expect(container.querySelector('input[name="basis"]')).toHaveValue("publication");
  expect(container.querySelector('input[name="view"]')).toHaveValue("published");
  expect(screen.getByRole("note")).toHaveTextContent("This is upload-day evidence, not the programme report.");
  expect(screen.getByRole("link", { name: "Open programme-date report for 2026-10-22" })).toHaveAttribute("href", "/reports?demo=classifier&view=daily&report_date=2026-10-22&basis=episode");
  expect(screen.getByRole("link", { name: "Uploads published on this date" })).toHaveAttribute("aria-current", "page");
  expect(screen.getByText(/This does not establish which dated episode a clip belongs to/)).toBeInTheDocument();
  expect(container.querySelector('[data-cell="C12"] a')).toHaveAttribute("href", "https://www.youtube.com/watch?v=T5UWvXoPT8w");
  expect(container.querySelector('[data-cell="I1"]')).toHaveTextContent("UPLOAD DATE (PKT)");
  expect(screen.getByRole("region", { name: "Report collection coverage" })).toHaveTextContent("6 have no episode date");
  expect(screen.getByRole("link", { name: "Inspect all 41 saved show uploads" })).toHaveAttribute("href", expect.stringContaining("channel=Geo&program=Report+Card"));
  fireEvent.click(screen.getByText("Inspect upload evidence · 7PM"));
  fireEvent.change(screen.getByRole("combobox", { name: "Video evidence" }), { target: { value: "T5UWvXoPT8w" } });
  expect(screen.getByRole("region", { name: "Real upload evidence" })).toHaveTextContent("Episode: Not established");
});

it("explains blank episode cells and offers a publication view instead of inventing values", () => {
  render(<BetaResearchDaily data={data} />);
  expect(screen.getByRole("note")).toHaveTextContent("Blank does not mean no videos were collected");
  expect(screen.getByRole("link", { name: "Show the uploads actually published on 2026-10-22" })).toHaveAttribute("href", "/reports?demo=classifier&view=published&report_date=2026-10-22&basis=publication");
  expect(screen.getByRole("link", { name: "Episode-date report" })).toHaveAttribute("aria-current", "page");
});

it("marks Kamran Khan ended without removing historical source values or inventing an end date", () => {
  const ended = structuredClone(data);
  const column = ended.slots[2]!.columns[4]!;
  column.program = "Kamran Khan";
  column.program_status = { state: "ended", source: "user_reported", reported_on: "2026-11-06", ended_on: null };
  column.clips = [{ ...row, title: "Historical Kamran Khan episode clip" }];
  column.clip_views = column.total_views = row.views;
  column.coverage = { saved_for_program: 1, published_on_date: 1, missing_episode_date: 0, episode_dates: ["2026-10-22"] };
  const { container } = render(<BetaResearchDaily data={ended} />);
  fireEvent.click(screen.getByRole("button", { name: "10PM" }));
  expect(screen.getByText(/Dunya \/ Kamran Khan — Ended/)).toBeInTheDocument();
  expect(screen.getByText(/Current status supplied by the workspace owner/)).toHaveTextContent("end date not provided");
  expect(container.querySelector('[data-cell="F40"] a')).toHaveAttribute("href", "https://www.youtube.com/watch?v=abcdefghijk");
  expect(screen.getByText("Ended", { exact: true })).toBeInTheDocument();
});

it("sends the selected publication basis to daily and weekly exports", async () => {
  const fetch = vi.fn().mockResolvedValue({ ok: false, json: async () => ({ detail: "test export not created" }) });
  vi.stubGlobal("fetch", fetch);
  render(<BetaResearchDaily data={{ ...data, report_basis: "publication" }} />);
  fireEvent.click(screen.getByRole("button", { name: "Download daily Excel (.xlsx)" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("test export not created");
  expect(fetch).toHaveBeenLastCalledWith("/api/ai-beta/classifier-review/daily-report.xlsx?report_date=2026-10-22&basis=publication");
  fireEvent.click(screen.getByRole("button", { name: "Download all 7 daily files (.zip)" }));
  await vi.waitFor(() => expect(fetch).toHaveBeenLastCalledWith("/api/ai-beta/classifier-review/week.zip?basis=publication"));
});

it("explains expanded rows instead of blocking exports above ten clips", () => {
  const report = structuredClone(data);
  report.slots[0]!.columns[0]!.clips = Array.from({ length: 11 }, (_, i) => ({ ...row, id: String(i).padStart(11, "0") }));
  render(<BetaResearchDaily data={report} />);
  expect(screen.getByRole("region", { name: "Reference row capacity" })).toHaveTextContent("Extra chunk rows included");
  expect(screen.queryByText(/export is blocked/)).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Download daily Excel (.xlsx)" })).toBeEnabled();
});

it("labels YouTube exclusives in Chunks without claiming TV membership", () => {
  const report = structuredClone(data);
  report.slots[0]!.columns[0]!.clips[0] = { ...row, content_format: "youtube_exclusive" };
  render(<BetaResearchDaily data={report} />);
  expect(screen.getByRole("region", { name: "YouTube format reporting scope" })).toHaveTextContent("Chunks include 1 YouTube-exclusive / long-form uploads");
  expect(screen.getByRole("region", { name: "YouTube format reporting scope" })).toHaveTextContent("not confirmed TV programme excerpts");
  fireEvent.click(screen.getByText("Inspect upload evidence · 7PM"));
  fireEvent.change(screen.getByRole("combobox", { name: "Video evidence" }), { target: { value: row.id } });
  expect(screen.getByRole("region", { name: "Real upload evidence" })).toHaveTextContent("YouTube-exclusive vlog");
});
