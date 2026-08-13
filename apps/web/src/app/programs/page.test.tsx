import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import ProgramsPage from "@/app/programs/page";
import { apiGet } from "@/lib/api";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, apiGet: vi.fn() };
});

const apiGetMock = vi.mocked(apiGet);

const program = {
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
};

function mockProgramsPage(role: string) {
  apiGetMock
    .mockResolvedValueOnce({
      ok: true,
      data: {
        user_role: role,
        compliance: {
          runtime_policy_authorized: false,
          advanced_derived_metrics_enabled: false
        }
      },
      status: 200
    })
    .mockResolvedValueOnce({
      ok: true,
      data: { items: [program], total: 1 },
      status: 200
    })
    .mockResolvedValueOnce({
      ok: true,
      data: { items: [{ id: "channel-1", name: "Example News" }] },
      status: 200
    });
}

describe("Program Registry role boundary", () => {
  beforeEach(() => {
    apiGetMock.mockReset();
  });

  it("keeps manual registry records readable without exposing mutations to viewers", async () => {
    mockProgramsPage("viewer");

    render(await ProgramsPage({ searchParams: Promise.resolve({}) }));

    expect(screen.getByText("Read-only Program Registry access")).toBeVisible();
    expect(screen.getByRole("heading", { name: "Evening Bulletin" })).toBeVisible();
    expect(screen.getByRole("link", { name: "View details" })).toHaveAttribute(
      "href",
      "/programs/program-1"
    );
    expect(screen.queryByRole("link", { name: "Add program" })).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Import known groups" })
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Deactivate" })).not.toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "Program name" })).not.toBeInTheDocument();
    expect(apiGetMock).toHaveBeenCalledTimes(3);
    expect(apiGetMock).not.toHaveBeenCalledWith("/programs/candidates");
  });

  it("shows backend-authorized registry mutations to platform administrators", async () => {
    mockProgramsPage("platform_admin");

    render(await ProgramsPage({ searchParams: Promise.resolve({}) }));

    expect(screen.getByRole("link", { name: "Add program" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Import known groups" })).toBeVisible();
    expect(screen.getByRole("link", { name: "Edit" })).toHaveAttribute(
      "href",
      "/programs/program-1"
    );
    expect(screen.getByRole("button", { name: "Deactivate" })).toBeVisible();
    expect(screen.getByRole("textbox", { name: "Program name" })).toBeVisible();
    expect(apiGetMock).toHaveBeenCalledTimes(3);
    expect(apiGetMock).not.toHaveBeenCalledWith("/programs/candidates");
  });
});
