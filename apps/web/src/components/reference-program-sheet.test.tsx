import { cleanup, fireEvent, render, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ReferenceProgramSheet } from "./reference-program-sheet";
import type { BetaProgramReportData, ProgramEvidence } from "./beta-program-report";

afterEach(cleanup);
const clip: ProgramEvidence = { id: "abcdefghij0", title: "Stored public clip", synthetic: false,
  views: 0, classification: "clip", included: true, reason: "Provisional match", method: "research_frozen_ml",
  episode_date: "2026-10-27", published_at: "2026-10-27T15:00:00Z", observed_at: "2026-10-29T05:00:00Z", duration_seconds: 300 };
const full: ProgramEvidence = { ...clip, id: "abcdefghij1", title: "Stored full candidate", views: 500, classification: "full_program" };
function data(): BetaProgramReportData {
  return { synthetic: false, report_date: "2026-10-27", timezone: "Asia/Karachi", observation_cutoff: "2026-10-29T05:00:00Z",
    slots: ["7PM", "8PM", "10PM"].map((label, s) => ({ label, columns: ["GNN", "Geo", "ARY", "Samaa", "Dunya"].map((channel, c) => ({
      channel, program: "Configured show", clips: s === 0 && c < 2 ? [{ ...clip, id: c === 0 ? clip.id : "abcdefghij2" }] : [],
      full: s === 0 && c === 0 ? [full] : [], review: [], clip_views: s === 0 && c < 2 ? 0 : null,
      full_views: s === 0 && c === 0 ? 500 : null, total_views: s === 0 && c === 0 ? 500 : null, state: "Proposals" })) })) };
}
it("makes actual clip/full cells external source links, including zero counts and different channels", () => {
  const inspect = vi.fn();
  const { container } = render(<ReferenceProgramSheet data={data()} slotIndex={0} onInspect={inspect} />);
  for (const [cell, id] of [["B2", "abcdefghij0"], ["B12", "abcdefghij1"], ["C2", "abcdefghij2"]]) {
    const element = container.querySelector(`[data-cell="${cell}"]`)!;
    const link = within(element as HTMLElement).getByRole("link");
    expect(link).toHaveAttribute("href", `https://www.youtube.com/watch?v=${id}`);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(link).toHaveClass("d-link");
    expect(link).toHaveAccessibleName(/on YouTube \(opens in a new tab\)/);
    expect(element).toHaveStyle({ width: "72px" });
  }
  expect(container.querySelector('[data-cell="B2"] a')).toHaveTextContent("0");
  for (const cell of ["B3", "B13", "C12", "C13"]) expect(container.querySelector(`[data-cell="${cell}"] a`)).toBeNull();
  expect(inspect).not.toHaveBeenCalled();
});
it.each(["synthetic", "mixed", "invalid", "excluded"])("does not invent source links for %s records", mode => {
  const report = data();
  const row = report.slots[0]!.columns[0]!.clips[0]!;
  if (mode === "synthetic") report.synthetic = true;
  if (mode === "mixed") row.synthetic = true;
  if (mode === "invalid") row.id = "javascript:bad";
  if (mode === "excluded") row.included = false;
  const inspect = vi.fn();
  const { container } = render(<ReferenceProgramSheet data={report} slotIndex={0} onInspect={inspect} />);
  const cell = container.querySelector('[data-cell="B2"]')!;
  expect(within(cell as HTMLElement).queryByRole("link")).toBeNull();
  fireEvent.click(within(cell as HTMLElement).getByRole("button", { name: /Inspect Stored public clip/ }));
  expect(inspect).toHaveBeenCalledWith(row);
});
it("keeps source links in a custom slot's original chunk and full-program cells", () => {
  const report = data();
  report.slots.push({ ...report.slots[0]!, label: "9:30AM", custom: true });
  const { container } = render(<ReferenceProgramSheet data={report} slotIndex={3} onInspect={vi.fn()} />);
  expect(container.querySelector('[data-cell="B2"] a')).toHaveAttribute("href", "https://www.youtube.com/watch?v=abcdefghij0");
  expect(container.querySelector('[data-cell="B12"] a')).toHaveAttribute("href", "https://www.youtube.com/watch?v=abcdefghij1");
  expect(container.querySelector('[data-cell="B13"] a')).toBeNull();
});

it.each([10, 11, 25, 100])("shows every one of %i clips with aligned rows and shifted totals", count => {
  const report = data(), column = report.slots[0]!.columns[0]!;
  column.clips = Array.from({ length: count }, (_, i) => ({ ...clip, id: String(i).padStart(11, "0"), views: i }));
  column.clip_views = count * (count - 1) / 2;
  column.total_views = column.clip_views + 500;
  const extra = Math.max(0, count - 10);
  const { container, queryByRole } = render(<ReferenceProgramSheet data={report} slotIndex={1} onInspect={vi.fn()} />);
  expect(queryByRole("alert")).toBeNull();
  expect(container.querySelector(`[data-cell="B${count + 1}"] a`)).toHaveAttribute("href", `https://www.youtube.com/watch?v=${String(count - 1).padStart(11, "0")}`);
  expect(container.querySelector(`[data-cell="B${12 + extra}"] a`)).toHaveTextContent("500");
  expect(container.querySelector(`[data-cell="B${13 + extra}"]`)).toHaveTextContent(column.total_views.toLocaleString("en-US"));
  expect(container.querySelector(`[data-cell="C${12 + extra}"] a`)).toBeNull();
  expect(container.querySelector(`[data-cell="A${count + 1}"]`)).toHaveTextContent(`Chunk ${count}`);
  expect(container.querySelector(`[data-cell="B${12 + extra}"]`)).toHaveStyle({ width: "72px", height: "21px" });
});
