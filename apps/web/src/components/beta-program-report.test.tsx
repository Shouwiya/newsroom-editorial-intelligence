import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { BetaProgramReport, type BetaProgramReportData } from "./beta-program-report";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
it("displays persisted ML provenance and abstention without exposing evaluation labels", () => {
  const prediction = { ...row, confidence: 0.52, classification: "unknown", included: false,
    method: "ml_metadata_v1", prediction_details: { decision_type: "abstained", model_version: "frozen-model-v1",
      feature_version: "upload-metadata-v1", feature_hash: "snapshot-sha256", predicted_at: row.observed_at,
      probabilities: { clip: 0.52, full_program: 0.3, unknown: 0.18 } } };
  render(<BetaProgramReport data={{ ...data, classification_source: "calibrated_ml",
    slots: [{ ...data.slots[0]!, columns: [{ ...data.slots[0]!.columns[0]!, clips: [], review: [prediction] }] }] }} />);
  expect(screen.getByText(/ML-classified synthetic evidence/)).toBeInTheDocument();
  fireEvent.click(screen.getByText(/Review queue/));
  fireEvent.click(screen.getByRole("button", { name: /SYNTHETIC Clip 1/ }));
  const evidence = screen.getByRole("region", { name: "Classifier evidence" });
  expect(evidence).toHaveTextContent("Abstained: insufficient confidence");
  expect(evidence).toHaveTextContent("52.0%");
  expect(evidence).toHaveTextContent("frozen-model-v1");
  expect(evidence).toHaveTextContent("snapshot-sha256");
});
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
it("adds a persisted custom time with normalized channel titles and selects its empty grid", async () => {
  document.cookie = "gnn_csrf_token=test-token; path=/";
  const columns = Array.from({ length: 5 }, (_, i) => ({ ...data.slots[0]!.columns[0]!, channel_id: `channel-${i}`, channel: `SYNTHETIC ${i}` }));
  const initial = { ...data, can_manage_slots: true, slots: data.slots.map(slot => ({ ...slot, columns })) };
  const added = { label: "9:30AM", custom: true, columns: columns.map(c => ({ ...c, program: "Morning Show", clips: [], full: [], review: [], clip_views: null, full_views: null, total_views: null })) };
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ ...initial, slots: [...initial.slots, added] }) });
  vi.stubGlobal("fetch", fetchMock);
  render(<BetaProgramReport data={initial} />);
  fireEvent.click(screen.getByRole("button", { name: "Add time slot" }));
  fireEvent.change(screen.getByLabelText("Broadcast time (PKT)"), { target: { value: "09:30" } });
  for (let i = 0; i < 5; i++) fireEvent.change(screen.getByLabelText(`SYNTHETIC ${i} — show title`), { target: { value: "  Morning   Show " } });
  fireEvent.submit(screen.getByRole("form", { name: "New report time slot" }));
  expect(await screen.findByRole("button", { name: "9:30AM" })).toHaveAttribute("aria-pressed", "true");
  expect(JSON.parse(fetchMock.mock.calls[0]![1].body)).toEqual({ broadcast_time: "09:30", columns: columns.map(c => ({ channel_id: c.channel_id, program: "Morning Show" })) });
  expect(fetchMock.mock.calls[0]![1].headers["X-CSRF-Token"]).toBe("test-token");
  expect(screen.getAllByRole("rowheader", { name: "Chunk 10" })).toHaveLength(1);
  expect(screen.queryByRole("button", { name: /Inspect/ })).not.toBeInTheDocument();
});
it("keeps read-only users from seeing the add control", () => {
  render(<BetaProgramReport data={data} />);
  expect(screen.queryByRole("button", { name: "Add time slot" })).not.toBeInTheDocument();
});
it("preserves the form and explains a failed save", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, json: async () => ({ detail: "This time slot already exists" }) }));
  render(<BetaProgramReport data={{ ...data, can_manage_slots: true }} />);
  fireEvent.click(screen.getByRole("button", { name: "Add time slot" }));
  fireEvent.submit(screen.getByRole("form", { name: "New report time slot" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("already exists");
  expect(screen.getByRole("form", { name: "New report time slot" })).toBeInTheDocument();
});
