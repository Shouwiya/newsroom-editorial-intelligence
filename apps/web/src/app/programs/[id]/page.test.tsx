import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import EditProgramPage from "@/app/programs/[id]/page";
import { apiGet } from "@/lib/api";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, apiGet: vi.fn() };
});

const apiGetMock = vi.mocked(apiGet);

describe("Program Registry approval boundary", () => {
  beforeEach(() => {
    apiGetMock.mockReset();
  });

  it("keeps manual registry editing available and hides automatic inference rules", async () => {
    apiGetMock
      .mockResolvedValueOnce({
        ok: true,
        data: {
          user_role: "administrator",
          compliance: {
            runtime_policy_authorized: false,
            advanced_derived_metrics_enabled: false
          }
        },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: {
          id: "program-1",
          organization_id: "organization-1",
          channel_id: "channel-1",
          channel_name: "Example News",
          canonical_name: "Evening Bulletin",
          aliases: [],
          hosts: [],
          schedules: [],
          official_youtube_playlist_id: null,
          official_youtube_playlist_url: null,
          is_active: true,
          notes: null,
          created_at: "2026-08-13T08:00:00Z",
          updated_at: "2026-08-13T08:00:00Z"
        },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: { items: [{ id: "channel-1", name: "Example News" }] },
        status: 200
      });

    render(await EditProgramPage({ params: Promise.resolve({ id: "program-1" }) }));

    expect(screen.getByRole("heading", { name: "Registry entry" })).toBeVisible();
    expect(screen.getByRole("textbox", { name: "Program name" })).toHaveValue(
      "Evening Bulletin"
    );
    expect(screen.getByRole("button", { name: "Save program" })).toBeVisible();
    expect(screen.getByText("Automated program intelligence is locked")).toBeVisible();
    expect(
      screen.queryByRole("heading", { name: "Approved deterministic match rules" })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Approved clip and full-program rules" })
    ).not.toBeInTheDocument();
    expect(apiGetMock).toHaveBeenCalledTimes(3);
  });

  it("keeps manual records readable but mutation controls administrator-only", async () => {
    apiGetMock
      .mockResolvedValueOnce({
        ok: true,
        data: {
          user_role: "editor",
          compliance: {
            runtime_policy_authorized: false,
            advanced_derived_metrics_enabled: false
          }
        },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: {
          id: "program-1",
          organization_id: "organization-1",
          channel_id: "channel-1",
          channel_name: "Example News",
          canonical_name: "Evening Bulletin",
          aliases: [{ id: "alias-1", alias: "Evening Bulletin" }],
          hosts: [],
          schedules: [],
          official_youtube_playlist_id: null,
          official_youtube_playlist_url: null,
          is_active: true,
          notes: null,
          created_at: "2026-08-13T08:00:00Z",
          updated_at: "2026-08-13T08:00:00Z"
        },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: { items: [{ id: "channel-1", name: "Example News" }] },
        status: 200
      });

    render(await EditProgramPage({ params: Promise.resolve({ id: "program-1" }) }));

    expect(screen.getByRole("heading", { name: "Program details" })).toBeVisible();
    expect(screen.getAllByText("Evening Bulletin").length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: "Save program" })).not.toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "Program name" })).not.toBeInTheDocument();
    expect(apiGetMock).toHaveBeenCalledTimes(3);
  });
});
