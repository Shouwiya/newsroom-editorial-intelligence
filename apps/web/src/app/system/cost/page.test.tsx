import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import CostControlPage from "@/app/system/cost/page";
import { apiGet } from "@/lib/api";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, apiGet: vi.fn() };
});

const apiGetMock = vi.mocked(apiGet);

describe("Cost control role boundary", () => {
  beforeEach(() => apiGetMock.mockReset());

  it("does not request vendor evidence for an organization administrator", async () => {
    apiGetMock.mockResolvedValueOnce({
      ok: true,
      data: {
        id: "admin-1",
        organization_id: "org-1",
        name: "Administrator",
        email: "admin@example.test",
        role: "administrator",
        is_active: true
      },
      status: 200
    });

    render(await CostControlPage());

    expect(screen.getByText("Platform-owner access required")).toBeVisible();
    expect(apiGetMock).toHaveBeenCalledTimes(1);
    expect(apiGetMock).not.toHaveBeenCalledWith("/system/costs");
    expect(apiGetMock).not.toHaveBeenCalledWith("/system/quota");
  });

  it("loads measured platform evidence without placeholder dollar values", async () => {
    apiGetMock
      .mockResolvedValueOnce({
        ok: true,
        data: {
          id: "platform-1",
          organization_id: "org-1",
          name: "Platform owner",
          email: "platform@example.test",
          role: "platform_admin",
          is_active: true
        },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: {
          currency: "USD",
          period: "2026-08",
          estimated_monthly_total: null,
          monthly_budget: null,
          generated_at: "2026-08-04T09:00:00Z",
          items: []
        },
        status: 200
      })
      .mockResolvedValueOnce({
        ok: true,
        data: {
          date: "2026-08-04",
          used: 41,
          limit: 10_000,
          remaining: 9_959,
          usable_remaining: 7_959,
          reserve_percent: 20,
          percent_used: 0.41,
          status: "normal",
          projected_exhaustion_at: null,
          reset_at: "2026-08-05T07:00:00Z",
          warning_thresholds: [70, 90],
          emergency_stop_percent: 95,
          protection_active: false,
          circuit_breaker: [],
          hourly_usage: [],
          endpoint_usage: []
        },
        status: 200
      });

    render(await CostControlPage());

    expect(screen.getByText("Monthly estimate")).toBeVisible();
    expect(screen.getByText("No itemized usage is available")).toBeVisible();
    expect(apiGetMock).toHaveBeenNthCalledWith(2, "/system/costs");
    expect(apiGetMock).toHaveBeenNthCalledWith(3, "/system/quota");
  });
});
