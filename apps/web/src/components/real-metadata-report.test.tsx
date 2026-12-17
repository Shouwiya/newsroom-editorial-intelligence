import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { RealMetadataReport, type RealMetadataReportData } from "./real-metadata-report";
afterEach(cleanup);
const data: RealMetadataReportData = {
  synthetic: false, mode: "real_api_metadata", total: 51, dataset_total: 2500, offset: 0,
  report_date: "", channel_id: "", available_dates: ["2026-10-29"],
  channels: [{ id: "gnn", name: "GNN", videos: 500 }],
  items: [{ id: "a", youtube_id: "abcdefghijk", title: "Full statement about the budget",
    channel: "GNN", published_at: "2026-10-29T00:00:00Z", duration_seconds: 3600,
    views: 0, likes: null, comments: 2, observed_at: "2026-10-29T01:00:00Z", classification: "unassigned" }]
};
it("shows real source counts without assigning a class from the title", () => {
  render(<RealMetadataReport data={data} />);
  expect(screen.getByText(/No synthetic videos in this workspace/)).toBeInTheDocument();
  expect(screen.getByText("Full statement about the budget")).toBeInTheDocument();
  expect(screen.getByText("Unassigned · not classified")).toBeInTheDocument();
  expect(screen.getByText("Not available")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /View source/ })).toHaveAttribute("href", "https://www.youtube.com/watch?v=abcdefghijk");
  expect(screen.getByRole("link", { name: /Download evidence CSV/ })).toHaveAttribute("href", "/api/metadata-demo/report.csv?");
  expect(screen.getByRole("combobox", { name: "Publication date (PKT)" })).toHaveValue("");
  expect(screen.getByRole("link", { name: "Next 50" })).toHaveAttribute("href", "/reports?offset=50");
});
it("explains an empty filter and keeps export scope", () => {
  render(<RealMetadataReport data={{ ...data, total: 0, items: [], channel_id: "gnn", report_date: "2026-10-29" }} />);
  expect(screen.getByText(/No unexpired uploads match/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Download evidence CSV/ })).toHaveAttribute("href", "/api/metadata-demo/report.csv?channel_id=gnn&report_date=2026-10-29");
  expect(screen.queryByRole("link", { name: "Next 50" })).not.toBeInTheDocument();
});
