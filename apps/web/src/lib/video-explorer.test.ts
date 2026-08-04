import { describe, expect, it } from "vitest";
import {
  nextVideoSort,
  normalizeVideoSort,
  normalizeVideoWindow,
  publishedWindowSentence,
  videoExplorerHref,
  videoSortLabel
} from "@/lib/video-explorer";

describe("video explorer URL and sort state", () => {
  it("describes the last-48-hours publication filter without implying view gains", () => {
    expect(publishedWindowSentence("48h")).toBe(
      "Showing videos published in the last 48 hours"
    );
  });

  it("toggles publication and current-view sorts in both directions", () => {
    expect(nextVideoSort("-published_at", "published_at")).toBe("published_at");
    expect(nextVideoSort("published_at", "published_at")).toBe("-published_at");
    expect(nextVideoSort("-views", "views")).toBe("views");
    expect(nextVideoSort("views", "views")).toBe("-views");
    expect(videoSortLabel("published_at")).toBe("Published — oldest first");
    expect(videoSortLabel("views")).toBe("Current views — lowest first");
  });

  it("keeps derived sorts locked while preserving raw sort choices", () => {
    expect(normalizeVideoSort("-recent_velocity", false)).toBe("-published_at");
    expect(normalizeVideoSort("-relative_performance", false)).toBe(
      "-published_at"
    );
    expect(normalizeVideoSort("-momentum", false)).toBe("-published_at");
    expect(normalizeVideoSort("-views", false)).toBe("-views");
    expect(normalizeVideoSort(undefined, false)).toBe("-published_at");
    expect(normalizeVideoWindow(undefined)).toBe("24h");
    expect(normalizeVideoWindow("any")).toBe("");
  });

  it("retains filters and sort in pagination URLs", () => {
    const href = videoExplorerHref(
      {
        q: "budget",
        window: "48h",
        channels: "gnn,geo",
        format: "standard",
        sort: "-views",
        limit: "50"
      },
      { cursor: "opaque-next" }
    );
    const url = new URL(href, "http://localhost");

    expect(url.pathname).toBe("/videos");
    expect(url.searchParams.get("q")).toBe("budget");
    expect(url.searchParams.get("window")).toBe("48h");
    expect(url.searchParams.get("channels")).toBe("gnn,geo");
    expect(url.searchParams.get("format")).toBe("standard");
    expect(url.searchParams.get("sort")).toBe("-views");
    expect(url.searchParams.get("cursor")).toBe("opaque-next");
  });

  it("clears every cursor when sorting changes", () => {
    const href = videoExplorerHref(
      {
        window: "48h",
        cursor: "combined",
        standard_cursor: "standard",
        livestream_cursor: "live"
      },
      { sort: "published_at" },
      ["cursor", "standard_cursor", "livestream_cursor"]
    );
    const url = new URL(href, "http://localhost");

    expect(url.searchParams.get("window")).toBe("48h");
    expect(url.searchParams.get("sort")).toBe("published_at");
    expect(url.searchParams.has("cursor")).toBe(false);
    expect(url.searchParams.has("standard_cursor")).toBe(false);
    expect(url.searchParams.has("livestream_cursor")).toBe(false);
  });
});
