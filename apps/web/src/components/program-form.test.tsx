import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ProgramForm } from "@/components/program-form";
import type { Program } from "@/lib/types";

const mutationAction = vi.fn(async () => ({
  status: "success" as const,
  message: "Saved."
}));

const program: Program = {
  id: "program-1",
  organization_id: "organization-1",
  channel_id: "channel-1",
  channel_name: "Geo News",
  canonical_name: "Report Card",
  aliases: [
    { id: "alias-1", alias: "Report Card", language: null },
    { id: "alias-2", alias: "رپورٹ کارڈ", language: "ur" }
  ],
  hosts: [{ id: "host-1", name: "News Host" }],
  schedules: [
    {
      id: "schedule-1",
      broadcast_time: "19:00:00",
      broadcast_days: ["monday", "tuesday"],
      effective_start: "2026-01-01",
      effective_end: null,
      expected_upload_start: "19:00:00",
      expected_upload_end: "22:00:00",
      timezone: "Asia/Karachi",
      notes: null
    }
  ],
  official_youtube_playlist_id: null,
  official_youtube_playlist_url: null,
  is_active: true,
  notes: null,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z"
};

describe("ProgramForm", () => {
  it("shows existing identification evidence without hiding it behind advanced settings", () => {
    const { container } = render(
      <ProgramForm
        action={mutationAction}
        channels={[{ id: "channel-1", name: "Geo News" }]}
        program={program}
      />
    );

    expect(screen.getByRole("combobox", { name: "Channel" })).toBeDisabled();
    expect(screen.getByRole("textbox", { name: "Program name" })).toHaveValue(
      "Report Card"
    );
    expect(screen.getByLabelText("Broadcast slot")).toHaveValue("19:00");
    expect(screen.getByRole("region", { name: "Identification setup" })).toBeVisible();
    expect(screen.getByRole("textbox", { name: /^Alternative program names/ })).toHaveValue(
      "[ur] رپورٹ کارڈ"
    );
    expect(container.querySelector('input[name="program_id"]')).toHaveValue(
      "program-1"
    );
    expect(screen.getByRole("checkbox", { name: "MON" })).toBeChecked();
    expect(screen.getByRole("button", { name: "Save program" })).toBeVisible();

    fireEvent.click(screen.getByRole("button", { name: "Add schedule period" }));
    expect(screen.getByRole("heading", { name: "Schedule 2" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Remove schedule 2" })).toBeEnabled();
  });

  it("requires only channel and program name in simple creation mode", () => {
    render(
      <ProgramForm
        action={mutationAction}
        channels={[{ id: "channel-1", name: "GNN" }]}
      />
    );
    expect(screen.getByRole("combobox", { name: "Channel" })).toBeRequired();
    expect(screen.getByRole("textbox", { name: "Program name" })).toBeRequired();
    expect(screen.getByLabelText("Minimum minutes")).not.toBeRequired();
    expect(screen.getByLabelText("Minimum minutes")).toHaveAttribute("min", "1");
    expect(screen.getByLabelText("Maximum minutes")).toHaveAttribute("max", "1440");
    fireEvent.click(screen.getByRole("button", { name: "Add schedule period" }));
    expect(screen.getByLabelText("Broadcast slot")).toBeRequired();
    expect(screen.getByRole("checkbox", { name: "MON" })).not.toBeChecked();
    expect(screen.getByRole("button", { name: "Create program" })).toBeVisible();
  });

  it("prefills a recurring candidate without creating it", () => {
    const { container } = render(
      <ProgramForm
        action={mutationAction}
        channels={[{ id: "channel-1", name: "Geo News" }]}
        candidate={{
          id: "candidate-1",
          channel_id: "channel-1",
          channel_name: "Geo News",
          likely_name: "Capital Talk",
          likely_slot: "20:00:00",
          occurrence_count: 3,
          distinct_days: 2,
          first_seen_at: "2026-08-01T00:00:00Z",
          last_seen_at: "2026-08-02T00:00:00Z",
          method: "repeated_exact_title_segment_v1",
          sample_videos: []
        }}
      />
    );

    expect(screen.getByRole("combobox", { name: "Channel" })).toBeDisabled();
    expect(screen.getByRole("textbox", { name: "Program name" })).toHaveValue(
      "Capital Talk"
    );
    fireEvent.click(screen.getByRole("button", { name: "Add schedule period" }));
    expect(screen.getByLabelText("Broadcast slot")).toHaveValue("20:00");
    expect(container.querySelector('input[name="candidate_id"]')).toHaveValue(
      "candidate-1"
    );
  });

  it("prefills duration bounds and preserves an existing timezone outside the common options", () => {
    render(<ProgramForm action={mutationAction} channels={[]} program={{ ...program,
      typical_duration_min_minutes: 25, typical_duration_max_minutes: 55,
      schedules: [{ ...program.schedules[0]!, timezone: "Asia/Tokyo" }]
    }} />);
    expect(screen.getByLabelText("Minimum minutes")).toHaveValue(25);
    expect(screen.getByLabelText("Maximum minutes")).toHaveValue(55);
    expect(screen.getByLabelText("Timezone")).toHaveValue("Asia/Tokyo");
  });
});
