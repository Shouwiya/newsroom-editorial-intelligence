import { describe, expect, it } from "vitest";
import {
  formatAge,
  formatCompactNumber,
  formatDateTime,
  formatDuration,
  formatPercent,
  queryFromSearchParams
} from "@/lib/format";

describe("formatting", () => {
  it("preserves unavailable values instead of fabricating zero", () => {
    expect(formatCompactNumber(null)).toBe("—");
    expect(formatPercent(undefined)).toBe("—");
  });

  it("formats operational time values", () => {
    expect(formatAge(90 * 60)).toBe("1h");
    expect(formatDuration(3_661)).toBe("1:01:01");
    expect(formatDateTime("2026-07-30T00:00:00Z")).toBe(
      "30 Jul 2026, 5:00 am PKT"
    );
  });

  it("allows only declared URL filters", () => {
    expect(
      queryFromSearchParams(
        { q: "budget", status: "active", unsafe: "ignored", blank: " " },
        ["q", "status", "blank"]
      )
    ).toEqual({ q: "budget", status: "active" });
  });
});
