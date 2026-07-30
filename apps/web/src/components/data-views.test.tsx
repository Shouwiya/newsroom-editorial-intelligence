import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ChannelTable, RecommendationList, VideoTable } from "@/components/data-views";

describe("ChannelTable", () => {
  it("labels bounded latest-view samples without calling them period views", () => {
    render(
      <ChannelTable
        channels={[
          {
            id: "channel-1",
            name: "Bounded channel",
            upload_count: 42,
            latest_sampled_views: 1234,
            report_period_views: null,
            freshness: { state: "unknown" }
          }
        ]}
      />
    );

    expect(
      screen.getByRole("columnheader", { name: "Latest sampled views" })
    ).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Period views" })).not.toBeInTheDocument();
    expect(screen.getByText("1.2K")).toBeInTheDocument();
  });
});

describe("VideoTable", () => {
  it("uses semantic headers and explicit missing values", () => {
    render(
      <VideoTable
        videos={[
          {
            id: "video-1",
            title: "Verified monitored title",
            channel_name: "Example Channel",
            views: null,
            recent_velocity: null,
            relative_performance: null,
            momentum: "insufficient_data",
            topic: null,
            freshness: { state: "unknown" }
          }
        ]}
      />
    );
    expect(screen.getByRole("columnheader", { name: "Video" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Verified monitored title/ })).toHaveAttribute(
      "href",
      "/videos/video-1"
    );
    expect(screen.getByText("Insufficient Data")).toBeInTheDocument();
    expect(screen.getAllByText("—").length).toBeGreaterThan(0);
  });
});

describe("RecommendationList", () => {
  it("shows a repeated risk only once when it is also supplied as a limitation", () => {
    const repeated =
      "Competitor data excludes private analytics and must be interpreted cautiously.";
    const { container } = render(
      <RecommendationList
        recommendations={[
          {
            id: "recommendation-1",
            title: "Evidence-backed direction",
            risks: [repeated],
            limitations: [repeated]
          }
        ]}
      />
    );

    const riskLine = container.querySelector(".risk-line");
    expect(riskLine).not.toBeNull();
    expect(riskLine?.textContent?.split(repeated)).toHaveLength(2);
  });
});
