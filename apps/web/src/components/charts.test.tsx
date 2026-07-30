import { act, render } from "@testing-library/react";
import { hydrateRoot } from "react-dom/client";
import { renderToString } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { TimelineChart } from "@/components/charts";
import type { TrendPoint } from "@/lib/types";

function renderTimeline(points: TrendPoint[]) {
  return render(<TimelineChart points={points} title="Observed views" />);
}

describe("TimelineChart", () => {
  it("spaces observations by their real timestamp distance", () => {
    const { container } = renderTimeline([
      { timestamp: "2026-07-30T00:00:00Z", value: 10 },
      { timestamp: "2026-07-30T01:00:00Z", value: 15 },
      { timestamp: "2026-07-30T04:00:00Z", value: 20 }
    ]);

    const xCoordinates = Array.from(
      container.querySelectorAll<SVGCircleElement>("circle.chart-point")
    ).map((point) => Number(point.getAttribute("cx")));
    expect(xCoordinates).toHaveLength(3);

    const [first = 0, middle = 0, last = 0] = xCoordinates;
    expect((middle - first) / (last - first)).toBeCloseTo(0.25, 2);
  });

  it("splits the actual line at missing observations", () => {
    const { container } = renderTimeline([
      { timestamp: "2026-07-30T00:00:00Z", value: 10 },
      { timestamp: "2026-07-30T01:00:00Z", value: 20 },
      { timestamp: "2026-07-30T02:00:00Z", value: null },
      { timestamp: "2026-07-30T03:00:00Z", value: 30 },
      { timestamp: "2026-07-30T04:00:00Z", value: 40 }
    ]);

    expect(container.querySelectorAll("polyline.chart-line")).toHaveLength(2);
  });

  it("includes comparable baselines in the vertical domain", () => {
    const { container } = renderTimeline([
      {
        timestamp: "2026-07-30T00:00:00Z",
        value: 10,
        baseline: 100
      },
      {
        timestamp: "2026-07-30T01:00:00Z",
        value: 20,
        baseline: 100
      }
    ]);

    const baseline = container.querySelector("polyline.chart-baseline");
    expect(baseline).not.toBeNull();
    const yCoordinates = (baseline?.getAttribute("points") ?? "")
      .split(/\s+/)
      .filter(Boolean)
      .map((coordinate) => Number(coordinate.split(",")[1]));

    expect(yCoordinates).toHaveLength(2);
    for (const coordinate of yCoordinates) {
      expect(coordinate).toBeGreaterThanOrEqual(20);
      expect(coordinate).toBeLessThanOrEqual(204);
    }
  });

  it("keeps SVG point titles intact across server rendering and hydration", async () => {
    const chart = (
      <TimelineChart
        points={[
          { timestamp: "2026-07-30T00:00:00Z", value: 10 },
          { timestamp: "2026-07-30T01:00:00Z", value: 20 }
        ]}
        title="Observed views"
      />
    );
    const markup = renderToString(chart);

    expect(markup).toContain(
      "<title>30 Jul 2026, 5:00 am PKT: 10</title>"
    );

    const container = document.createElement("div");
    container.innerHTML = markup;
    const recoverableErrors: unknown[] = [];
    let root: ReturnType<typeof hydrateRoot> | undefined;

    await act(async () => {
      root = hydrateRoot(container, chart, {
        onRecoverableError(error) {
          recoverableErrors.push(error);
        }
      });
    });

    expect(container.querySelector("circle title")).toHaveTextContent(
      "30 Jul 2026, 5:00 am PKT: 10"
    );
    expect(recoverableErrors).toEqual([]);

    await act(async () => {
      root?.unmount();
    });
  });
});
