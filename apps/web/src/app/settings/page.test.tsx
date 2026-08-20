import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import SettingsPage from "@/app/settings/page";
import { apiGet } from "@/lib/api";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, apiGet: vi.fn() };
});

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: vi.fn(),
    refresh: vi.fn()
  })
}));

const apiGetMock = vi.mocked(apiGet);

describe("Organization Settings role boundary", () => {
  beforeEach(() => {
    apiGetMock.mockReset();
  });

  it("shows saved tenant identity read-only to non-administrators", async () => {
    apiGetMock
      .mockResolvedValueOnce({
        ok: true,
        data: {
          organization_name: "Tenant B Workspace",
          branding_name: "Tenant B",
          timezone: "UTC",
          user_role: "viewer"
        },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: { items: [] },
        status: 200
      });

    render(await SettingsPage());

    expect(screen.getByText("Tenant B Workspace")).toBeVisible();
    expect(screen.getByText("Tenant B")).toBeVisible();
    expect(screen.getByText("Read-only settings")).toBeVisible();
    expect(screen.queryByRole("textbox", { name: "Organization name" })).not.toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "Display/brand name" })).not.toBeInTheDocument();
    expect(apiGetMock).toHaveBeenNthCalledWith(1, "/settings");
    expect(apiGetMock).toHaveBeenNthCalledWith(2, "/channels", { limit: 100 });
  });
});
