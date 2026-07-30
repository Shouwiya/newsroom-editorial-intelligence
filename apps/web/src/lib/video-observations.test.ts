import { describe, expect, it } from "vitest";
import {
  arithmeticObservationAverage,
  rawMetricTimeline,
  safeVideoExplorerReturnPath
} from "@/lib/video-observations";
import type { TrendPoint } from "@/lib/types";

const observations = [
  {
    timestamp: "2026-07-30T07:00:00Z",
    value: 100,
    views: 100,
    likes: 10,
    comments: 2
  },
  {
    timestamp: "2026-07-30T08:00:00Z",
    value: 160,
    views: 160,
    likes: 14,
    comments: null
  }
] as Array<
  TrendPoint & {
    views: number;
    likes: number;
    comments: number | null;
  }
>;

describe("public video observation helpers", () => {
  it("builds raw timelines without filling missing observations", () => {
    expect(rawMetricTimeline(observations, "comments").map((point) => point.value))
      .toEqual([2, null]);
  });

  it("uses an arithmetic average of valid stored values only", () => {
    expect(arithmeticObservationAverage(observations, "views")).toBe(130);
    expect(arithmeticObservationAverage(observations, "likes")).toBe(12);
    expect(arithmeticObservationAverage(observations, "comments")).toBe(2);
  });

  it("accepts only Video Explorer list return paths", () => {
    expect(safeVideoExplorerReturnPath("/videos?window=48h&cursor=abc")).toBe(
      "/videos?window=48h&cursor=abc"
    );
    expect(safeVideoExplorerReturnPath("/videos/another-video")).toBe("/videos");
    expect(safeVideoExplorerReturnPath("//example.com/videos")).toBe("/videos");
    expect(safeVideoExplorerReturnPath("https://example.com/videos")).toBe("/videos");
  });
});
