import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { BetaProgramReport, type BetaProgramReportData } from "./beta-program-report";

afterEach(cleanup);
const row = { id: "fixture-1", title: "SYNTHETIC Clip 1", synthetic: true,
  published_at: "2024-06-20T14:00:00Z", observed_at: "2024-06-21T09:00:00Z",
  duration_seconds: 180, views: 100, classification: "clip", included: true,
  reason: "Explicit title date", method: "approved_title_rule", episode_date: "2024-06-20" };
const data: BetaProgramReportData = { synthetic: true, report_date: "2024-06-20",
  observation_cutoff: "2024-06-21T09:00:00Z", timezone: "Asia/Karachi",
  slots: ["7PM", "8PM", "10PM"].map(label => ({ label, columns: [{ channel: "SYNTHETIC GNN",
    program: "Khabar Hai", clips: [row], full: [], review: [{ ...row, id: "fixture-2", title: "Ambiguous fixture", included: false }],
    clip_views: 100, full_views: null, total_views: 100, state: "Clips only; full not observed" }] })) };
it("labels synthetic evidence, preserves ten chunk rows and discloses missing full episodes", () => {
  render(<BetaProgramReport data={data} />);
  expect(screen.getByText(/NOT YOUTUBE PERFORMANCE DATA/)).toBeInTheDocument();
  expect(screen.getAllByRole("rowheader", { name: "Chunk 10" })).toHaveLength(3);
  expect(screen.getByText(/SYNTHETIC GNN: Clips only; full not observed/)).toBeInTheDocument();
  fireEvent.click(screen.getAllByRole("button", { name: /Inspect SYNTHETIC Clip 1/ })[0]!);
  expect(screen.getByRole("region", { name: "Upload evidence" })).toHaveTextContent("3m 0s");
  fireEvent.click(screen.getByRole("button", { name: "8PM" }));
  expect(screen.getByRole("button", { name: "8PM" })).toHaveAttribute("aria-pressed", "true");
  expect(screen.queryByRole("region", { name: "Upload evidence" })).not.toBeInTheDocument();
});
it("uses source-measured cells, all three charts, and the original title merge", () => {
  const { container } = render(<BetaProgramReport data={data} />);
  expect(container.querySelector('[data-cell="B2"]')).toHaveStyle({ width: "72px" });
  expect(container.querySelector('[data-cell="I1"]')).toHaveTextContent("SYNTHETIC");
  expect(screen.getAllByRole("img")).toHaveLength(3);
  expect(screen.getByText(/Template|template aliases/)).toBeInTheDocument();
});
it("shows excluded evidence without turning it into included totals", () => {
  render(<BetaProgramReport data={data} />);
  fireEvent.click(screen.getByText("Review queue · 1 excluded uploads"));
  fireEvent.click(screen.getByRole("button", { name: /Ambiguous fixture/ }));
  expect(screen.getByRole("region", { name: "Upload evidence" })).toHaveTextContent("Excluded / review required");
});
it("refuses non-synthetic payloads", () => {
  render(<BetaProgramReport data={{ ...data, synthetic: false }} />);
  expect(screen.getByRole("alert")).toHaveTextContent("unavailable");
});
