import { describe, expect, it } from "vitest";
import { safeReturnPath } from "@/lib/navigation";

describe("safeReturnPath", () => {
  it("preserves same-origin paths and query strings", () => {
    expect(safeReturnPath("/videos?momentum=breakout#top")).toBe(
      "/videos?momentum=breakout#top"
    );
  });

  it.each([
    "https://evil.example",
    "//evil.example",
    "/\\\\evil.example",
    "/%0Aevil",
    "javascript:alert(1)"
  ])("rejects unsafe return path %s", (value) => {
    expect(safeReturnPath(decodeURIComponent(value))).toBe("/");
  });
});
