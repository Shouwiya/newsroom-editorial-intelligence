import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { ProgrammeSourcesPanel, type ProgrammeSourceStatus } from "./programme-sources";

afterEach(cleanup);
const data: ProgrammeSourceStatus = {
  status: "checked", enabled: true, last_success_at: "2026-11-07T07:00:00Z", requests_used: 4, request_budget: 150,
  programs: ["Report Card", "Capital Talk", "Shahzaib Khanzada"],
  sources: [{ playlist_id: "PLtest", title: "Repor Card Full (Novermber 2026)", program: "Report Card", year: 2026, month: 11,
    state: "supporting", reason: "Show identity only; not proof of episode type or date", member_count: 1,
    observed_at: "2026-11-07T07:00:00Z", samples: [{ video_id: "abcdefghij0", title: "Discussion | Report Card", show_matches: true, duration_seconds: 300 }] }],
};

it("keeps programme checks collapsed, accessible and separate from clip classification", () => {
  const { container } = render(<ProgrammeSourcesPanel data={data} />);
  const details = container.querySelector("details")!;
  expect(details).not.toHaveAttribute("open");
  fireEvent.click(screen.getByText("Monthly playlist sources · Geo"));
  expect(screen.getByRole("status")).toHaveTextContent("Daily checks enabled");
  expect(screen.getByRole("status")).toHaveTextContent("4/150 API requests");
  expect(screen.getByText(/Video classification and clip-to-episode grouping are unchanged/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Repor Card Full (Novermber 2026)" })).toHaveAttribute("href", "https://www.youtube.com/playlist?list=PLtest");
  const missing = screen.getByRole("region", { name: "Capital Talk playlist sources" });
  expect(within(missing).getByText(/Videos are not excluded/)).toBeInTheDocument();
  expect(screen.getByText(/not proof of episode type or date/)).toBeInTheDocument();
});

it.each(["empty", "needs_review", "not_seen"])("does not present %s sources as verified programmes", state => {
  render(<ProgrammeSourcesPanel data={{ ...data, sources: [{ ...data.sources[0]!, state }] }} />);
  expect(screen.queryByText(/Show identity supported by sampled/)).not.toBeInTheDocument();
});

it("shows unavailable status without hiding the report or inventing sources", () => {
  render(<ProgrammeSourcesPanel data={null} />);
  expect(screen.getByRole("status")).toHaveTextContent("Source status unavailable");
  expect(screen.queryByRole("link")).not.toBeInTheDocument();
});

it("distinguishes discovered monthly formats from report ingestion and TV classification", () => {
  render(<ProgrammeSourcesPanel data={{ ...data, sources: [
    { ...data.sources[0]!, kind: "full" },
    { ...data.sources[0]!, playlist_id: "PLClips", kind: "clips", title: "Report Card Clips Dec 2026" },
    { ...data.sources[0]!, playlist_id: "PLFutureLongForm", program: "Shahzaib Khanzada", kind: "long_form", title: "Shahzeb Khanzada All HD Long Form Videos Dec 2026" },
  ] }} />);
  expect(screen.getByText("Full programmes")).toBeInTheDocument();
  expect(screen.getByText("Clips", { exact: true })).toBeInTheDocument();
  expect(screen.getByText("YouTube long-form / vlogs")).toBeInTheDocument();
  expect(screen.getByText(/Source discovery does not collect new report videos/)).toBeInTheDocument();
  expect(screen.getByText(/Playlist month is not an episode date/)).toBeInTheDocument();
});

it("does not imply a previous full-only scan checked the new formats", () => {
  render(<ProgrammeSourcesPanel data={{ ...data, last_completed_scope: "full_programme_playlists_only" }} />);
  expect(screen.getByText(/last completed scan covered full programmes only/)).toHaveTextContent("API allowance is not reset");
});
