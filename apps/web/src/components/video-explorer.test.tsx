import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { renderToString } from "react-dom/server";
import { VideoTable } from "@/components/data-views";
import {
  VideoExplorerControls,
  VideoExplorerGuide
} from "@/components/video-explorer-controls";
import { VideoExplorerPagination } from "@/components/video-explorer-pagination";
import { VideoExplorerTable } from "@/components/video-explorer-table";
import type { ChannelSummary, Video } from "@/lib/types";

const channels: ChannelSummary[] = [
  { id: "gnn", name: "GNN", handle: "@gnnhd" },
  { id: "geo", name: "Geo News", handle: "@geonews" },
  { id: "ary", name: "ARY News", handle: "@arynews" },
  { id: "samaa", name: "SAMAA TV", handle: "@samaatv" }
];

const video: Video = {
  id: "video-1",
  title: "Latest bulletin",
  channel_name: "GNN",
  published_at: "2026-07-30T10:00:00Z",
  views: 1234,
  likes: 48,
  comments: 12,
  views_gained: -25,
  recent_pace_15m: 120,
  sustained_pace_1h: -12.5,
  views_gained_6h: 200,
  views_gained_24h: null,
  observation_metrics: {
    recent_pace_15m: { value: 120, status: "available", actual_seconds: 900 },
    sustained_pace_1h: {
      value: -12.5,
      status: "source_correction",
      source_correction: true,
      actual_seconds: 3600
    },
    views_gained_6h: { value: 200, status: "available", actual_seconds: 21600 },
    views_gained_24h: { value: null, status: "unavailable" }
  },
  observation_count: 2,
  observation_state: "available",
  public_observations: {
    source_corrections: { views: true, likes: false, comments: false }
  },
  recent_velocity: null,
  relative_performance: null,
  momentum: null,
  topic: null,
  duration_seconds: 120,
  format: "standard",
  freshness: { state: "fresh", observed_at: "2026-07-30T11:00:00Z" }
};

function renderControls(
  overrides: Partial<React.ComponentProps<typeof VideoExplorerControls>> = {}
) {
  return render(
    <VideoExplorerControls
      search=""
      window=""
      publishedFrom=""
      publishedTo=""
      channels={channels}
      selectedChannels={[]}
      format=""
      eventType=""
      eventState=""
      eventTypeSource=""
      compareFormats={false}
      sort="-published_at"
      limit={50}
      derivedEnabled={false}
      {...overrides}
    />
  );
}

describe("Video Explorer controls", () => {
  beforeEach(() => {
    window.localStorage.clear();
    document.cookie = "gnn_video_explorer_window=; Path=/; Max-Age=0";
    document.cookie = "gnn_video_explorer_sort=; Path=/; Max-Age=0";
  });

  it("exposes the precise 48-hour window and custom Karachi date range", () => {
    renderControls();
    const window = screen.getByRole("combobox", { name: "Published within" });
    fireEvent.change(window, { target: { value: "48h" } });
    expect(window).toHaveValue("48h");

    fireEvent.change(window, { target: { value: "custom" } });
    expect(screen.getByLabelText("From date")).toBeRequired();
    expect(screen.getByLabelText("Through date")).toBeRequired();
    expect(screen.getByText("Dates are interpreted in Asia/Karachi.")).toBeVisible();
  });

  it("remembers window and sort preferences only after an explicit change", () => {
    renderControls({ window: "24h", sort: "-published_at" });

    expect(document.cookie).not.toContain("gnn_video_explorer_window");
    expect(document.cookie).not.toContain("gnn_video_explorer_sort");
    fireEvent.change(screen.getByRole("combobox", { name: "Published within" }), {
      target: { value: "48h" }
    });
    fireEvent.change(screen.getByRole("combobox", { name: "Sort by" }), {
      target: { value: "-views" }
    });

    expect(document.cookie).toContain("gnn_video_explorer_window=48h");
    expect(document.cookie).toContain("gnn_video_explorer_sort=-views");
  });

  it("exposes event type, lifecycle state, and confidence filters", () => {
    renderControls({
      derivedEnabled: true,
      eventType: "live_event_unconfirmed",
      eventState: "upcoming",
      eventTypeSource: "unconfirmed"
    });

    expect(screen.getByRole("combobox", { name: "Event type" })).toHaveValue(
      "live_event_unconfirmed"
    );
    expect(screen.getByRole("combobox", { name: "Event state" })).toHaveValue(
      "upcoming"
    );
    expect(
      screen.getByRole("combobox", { name: "Type confidence/source" })
    ).toHaveValue("unconfirmed");
  });

  it("searches and selects several monitored channels into one API value", () => {
    const { container } = renderControls();
    fireEvent.click(
      screen.getByText("All active monitored channels", { selector: "strong" })
    );
    fireEvent.change(screen.getByRole("searchbox", { name: "Search channels" }), {
      target: { value: "news" }
    });
    expect(screen.queryByText("GNN", { selector: ".channel-picker__options *" })).toBeNull();
    fireEvent.click(screen.getByRole("checkbox", { name: /Geo News/ }));
    fireEvent.change(screen.getByRole("searchbox", { name: "Search channels" }), {
      target: { value: "ARY" }
    });
    fireEvent.click(screen.getByRole("checkbox", { name: /ARY News/ }));

    expect(
      container.querySelector('input[type="hidden"][name="channels"]')
    ).toHaveValue("geo,ary");
  });

  it("removes compliance-gated derived sorts before approval", () => {
    renderControls({ derivedEnabled: false });
    fireEvent.click(screen.getByRole("button", { name: "More filters" }));
    expect(
      screen.queryByRole("option", { name: /Recent velocity — highest first/ })
    ).toBeNull();
    expect(
      screen.queryByRole("option", { name: /Recent velocity — lowest first/ })
    ).toBeNull();
    expect(
      screen.queryByRole("option", {
        name: /Relative performance — highest first/
      })
    ).toBeNull();
    expect(
      screen.queryByRole("option", { name: /Momentum — strongest first/ })
    ).toBeNull();
    expect(
      screen.getByText(/Missing derived values are not treated as zero/)
    ).toBeVisible();
  });

  it("supports standard, live-state, and compare-formats modes", () => {
    renderControls({ derivedEnabled: true });
    fireEvent.click(screen.getByRole("button", { name: "More filters" }));
    fireEvent.click(screen.getByRole("radio", { name: "Standard" }));
    expect(screen.getByRole("radio", { name: "Standard" })).toBeChecked();
    fireEvent.click(screen.getByRole("radio", { name: "All livestreams" }));
    expect(screen.getByRole("radio", { name: "All livestreams" })).toBeChecked();
    fireEvent.click(screen.getByRole("radio", { name: "Live now" }));
    expect(screen.getByRole("radio", { name: "Live now" })).toBeChecked();
    fireEvent.click(screen.getByRole("checkbox", { name: "Compare formats" }));
    expect(screen.getByRole("checkbox", { name: "Compare formats" })).toBeChecked();
    expect(screen.getByRole("radio", { name: "All" })).toBeChecked();
  });

  it("keeps raw lifecycle filtering but removes derived classification filters", () => {
    renderControls({ derivedEnabled: false, eventState: "upcoming" });
    fireEvent.click(screen.getByRole("button", { name: "More filters" }));
    expect(screen.getByRole("combobox", { name: "Event state" })).toHaveValue("upcoming");
    expect(screen.queryByRole("combobox", { name: "Event type" })).toBeNull();
    expect(screen.queryByRole("combobox", { name: "Type confidence/source" })).toBeNull();
    expect(screen.queryByRole("radio", { name: "Shorts" })).toBeNull();
    expect(screen.queryByRole("checkbox", { name: "Compare formats" })).toBeNull();
  });

  it("shows an ascending header sort as the active dropdown choice", () => {
    renderControls({ sort: "freshness", derivedEnabled: true });
    expect(screen.getByRole("combobox", { name: "Sort by" })).toHaveValue(
      "freshness"
    );
    expect(
      screen.getByRole("option", { name: "Last refreshed — oldest first" })
    ).toHaveProperty("selected", true);
  });

  it("remounts controlled filter state when a same-route URL key changes", () => {
    const common = {
      search: "",
      window: "",
      publishedFrom: "",
      publishedTo: "",
      channels,
      selectedChannels: [],
      format: "",
      eventType: "",
      eventState: "",
      eventTypeSource: "",
      compareFormats: false,
      limit: 50,
      derivedEnabled: true
    };
    const { rerender } = render(
      <VideoExplorerControls key="-views" {...common} sort="-views" />
    );
    expect(screen.getByRole("combobox", { name: "Sort by" })).toHaveValue("-views");

    rerender(
      <VideoExplorerControls
        key="published_at"
        {...common}
        sort="published_at"
      />
    );
    expect(screen.getByRole("combobox", { name: "Sort by" })).toHaveValue(
      "published_at"
    );
  });

  it("does not carry a page cursor when filters are submitted", () => {
    const { container } = renderControls({ window: "48h", sort: "-views" });
    expect(container.querySelector('input[name="cursor"]')).toBeNull();
    expect(container.querySelector('input[name="standard_cursor"]')).toBeNull();
  });

  it("shows compact active-filter summaries with removable URL links", () => {
    renderControls({
      activeFilters: [
        { key: "window", label: "Published: Last 48 hours", href: "/videos?sort=-views" },
        { key: "channel", label: "Channels: GNN", href: "/videos?window=48h" }
      ]
    });
    expect(screen.getByRole("button", { name: /More filters.*2 active/ })).toBeVisible();
    expect(
      screen.getByRole("link", { name: /Remove Published: Last 48 hours/ })
    ).toHaveAttribute("href", "/videos?sort=-views");
    expect(screen.getByRole("link", { name: "Reset filters" })).toHaveAttribute(
      "href",
      "/videos"
    );
  });

  it("remembers the explicit More filters disclosure state", () => {
    const { unmount } = renderControls();
    const summary = screen.getByRole("button", { name: "More filters" });
    const details = summary.closest("details")!;
    details.open = true;
    fireEvent(details, new Event("toggle", { bubbles: true }));
    expect(window.localStorage.getItem("gnn.video-explorer.more-filters.v1")).toBe(
      "open"
    );
    unmount();

    renderControls();
    expect(screen.getByRole("button", { name: "More filters" }).closest("details")).toHaveAttribute(
      "open"
    );
  });

  it("remembers dismissal of the local how-to disclosure", () => {
    window.localStorage.clear();
    const { unmount } = render(<VideoExplorerGuide />);
    fireEvent.click(
      screen.getByRole("button", { name: /How to use Video Explorer/ })
    );
    expect(screen.getAllByRole("listitem")).toHaveLength(5);
    fireEvent.click(screen.getByRole("button", { name: "Got it" }));
    expect(
      screen.queryByRole("button", { name: /How to use Video Explorer/ })
    ).toBeNull();
    unmount();

    render(<VideoExplorerGuide />);
    expect(
      screen.queryByRole("button", { name: /How to use Video Explorer/ })
    ).toBeNull();
    window.localStorage.clear();
  });
});

describe("Video Explorer list table", () => {
  it("does not accept view-toggle clicks before hydration", () => {
    const props = { videos: [video], sort: "-published_at" as const, sortLinks: {}, derivedEnabled: false, returnTo: "/videos" };
    const server = new DOMParser().parseFromString(renderToString(<VideoExplorerTable {...props} />), "text/html");
    const serverToggles = server.querySelectorAll(".video-view-switch button");
    expect(serverToggles).toHaveLength(2);
    serverToggles.forEach((button) => expect(button.hasAttribute("disabled")).toBe(true));
    render(<VideoExplorerTable {...props} />);
    expect(screen.getByRole("button", { name: "Table" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Gallery" })).toBeEnabled();
  });
  it("defaults to a truthful gallery and switches to the table without losing the evidence URL", () => {
    render(<VideoExplorerTable videos={[video]} sort="-published_at" sortLinks={{}} derivedEnabled={false} returnTo="/videos?window=48h&q=bulletin" />);
    const gallery = screen.getByRole("region", { name: "Video Explorer gallery" });
    expect(screen.getByRole("button", { name: "Gallery" })).toHaveAttribute("aria-pressed", "true");
    expect(within(gallery).getByText("Lifetime views")).toBeInTheDocument();
    expect(within(gallery).getByText("1,234")).toBeInTheDocument();
    expect(within(gallery).getByText("Not available")).toBeInTheDocument();
    expect(within(gallery).getByRole("link")).toHaveAttribute("href", "/videos/video-1?return_to=%2Fvideos%3Fwindow%3D48h%26q%3Dbulletin");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Table" }));
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Video Explorer gallery" })).not.toBeInTheDocument();
  });

  it("labels source corrections in gallery cards and does not invent unavailable counts", () => {
    render(<VideoExplorerTable videos={[{ ...video, views: null, views_gained_6h: -25 }]} sort="-published_at" sortLinks={{}} derivedEnabled={false} returnTo="/videos" />);
    fireEvent.click(screen.getByRole("button", { name: "Gallery" }));
    const gallery = screen.getByRole("region", { name: "Video Explorer gallery" });
    expect(within(gallery).getByText("Source correction")).toBeInTheDocument();
    expect(within(gallery).getAllByText("Not available")).toHaveLength(2);
    expect(within(gallery).queryByText("Momentum")).not.toBeInTheDocument();
  });

  it("uses the essential default columns and preserves the return URL", () => {
    window.localStorage.clear();
    render(
      <VideoExplorerTable
        videos={[video]}
        sort="-published_at"
        sortLinks={{
          published_at: "/videos?sort=published_at",
          "-published_at": "/videos?sort=-published_at"
        }}
        derivedEnabled={false}
        returnTo="/videos?window=48h&cursor=opaque"
      />
    );

    fireEvent.click(screen.getByRole("button", { name: "Table" }));
    for (const heading of [
      "Video",
      "Channel",
      "Published",
      "Current views",
      "Views gained — 6h",
      "Views gained — 24h",
      "Last refreshed"
    ]) {
      expect(
        screen.getByRole("columnheader", { name: new RegExp(`^${heading}`) })
      ).toBeVisible();
    }
    expect(screen.queryByRole("columnheader", { name: /^Likes/ })).toBeNull();
    expect(screen.getByText("1,234")).toBeVisible();
    expect(screen.queryByRole("columnheader", { name: /^Recent 15m/ })).toBeNull();
    expect(screen.queryByRole("columnheader", { name: /^Sustained 1h/ })).toBeNull();
    expect(screen.queryByRole("columnheader", { name: /^Event provenance/ })).toBeNull();
    expect(screen.queryByText("Source correction")).toBeNull();
    expect(screen.getByText("1,234").closest("td")).toHaveAttribute(
      "data-label",
      "Current views"
    );
    expect(screen.getByRole("link", { name: /Latest bulletin/ })).toHaveAttribute(
      "href",
      "/videos/video-1?return_to=%2Fvideos%3Fwindow%3D48h%26cursor%3Dopaque"
    );
    const published = screen.getByRole("columnheader", { name: /^Published/ });
    expect(published).toHaveAttribute("aria-sort", "descending");
    expect(within(published).getByRole("link")).toHaveAttribute(
      "href",
      "/videos?sort=published_at"
    );
  });

  it("stores raw optional columns locally and removes derived choices", () => {
    window.localStorage.clear();
    const props = {
      videos: [video],
      sort: "-published_at" as const,
      sortLinks: {},
      derivedEnabled: false,
      returnTo: "/videos"
    };
    const { unmount } = render(<VideoExplorerTable {...props} />);
    fireEvent.click(screen.getByRole("button", { name: "Table" }));
    fireEvent.click(screen.getByRole("button", { name: "Columns" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Likes" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Sustained 1h movement" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Correction state" }));
    expect(screen.getByRole("columnheader", { name: /Likes/ })).toBeVisible();
    expect(screen.getByRole("columnheader", { name: /Sustained 1h/ })).toBeVisible();
    expect(screen.getByRole("columnheader", { name: /Correction state/ })).toBeVisible();
    expect(screen.getByText("Source correction recorded")).toBeVisible();
    expect(
      screen.queryByRole("checkbox", { name: /Recent velocity/ })
    ).toBeNull();
    expect(
      screen.queryByRole("checkbox", { name: /Topic/ })
    ).toBeNull();
    unmount();

    render(<VideoExplorerTable {...props} />);
    fireEvent.click(screen.getByRole("button", { name: "Table" }));
    expect(screen.getByRole("columnheader", { name: /Likes/ })).toBeVisible();
    window.localStorage.clear();
  });

  it("opens raw metric help from a keyboard-focusable control", async () => {
    window.localStorage.clear();
    render(
      <VideoExplorerTable
        videos={[video]}
        sort="-published_at"
        sortLinks={{}}
        derivedEnabled={false}
        returnTo="/videos"
      />
    );
    fireEvent.click(screen.getByRole("button", { name: "Table" }));
    const info = screen.getByRole("button", { name: "About Current views" });
    info.focus();
    expect(info).toHaveFocus();
    fireEvent.click(info);
    await waitFor(() => {
      expect(screen.getByText(/lifetime view count/)).toBeVisible();
    });
  });

  it("labels missing raw values and exposes relative plus exact refresh time", () => {
    window.localStorage.clear();
    const { container } = render(
      <VideoExplorerTable
        videos={[
          {
            ...video,
            views: null,
            recent_pace_15m: null,
            sustained_pace_1h: null,
            views_gained_6h: null,
            views_gained_24h: null
          }
        ]}
        sort="-published_at"
        sortLinks={{}}
        derivedEnabled={false}
        returnTo="/videos"
      />
    );
    fireEvent.click(screen.getByRole("button", { name: "Table" }));
    expect(screen.getAllByText("Not available")).toHaveLength(3);
    expect(screen.getByText(/Statistics last refreshed/)).toBeVisible();
    expect(screen.getByText(/Exact time:/).querySelector("time")).toHaveAttribute(
      "datetime",
      "2026-07-30T11:00:00Z"
    );
    const renderedTimes = Array.from(container.querySelectorAll("time")).map(
      (element) => element.getAttribute("datetime")
    );
    expect(renderedTimes).toContain("2026-07-30T10:00:00Z");
    expect(renderedTimes).toContain("2026-07-30T11:00:00Z");
  });
});

describe("Video Explorer table and pagination", () => {
  it("synchronizes the active header with the sort selector URL state", () => {
    render(
      <VideoTable
        videos={[video]}
        sort="-views"
        sortHref={(sort) => `/videos?window=48h&sort=${sort}`}
        derivedEnabled={false}
      />
    );
    const viewsHeader = screen.getByRole("columnheader", { name: /Views/ });
    expect(viewsHeader).toHaveAttribute("aria-sort", "descending");
    expect(within(viewsHeader).getByRole("link")).toHaveAttribute(
      "href",
      "/videos?window=48h&sort=views"
    );
    expect(
      screen.getByRole("columnheader", { name: /Published/ })
    ).toHaveAttribute("aria-sort", "none");
  });

  it("opens header explanations from a keyboard-focusable control", () => {
    render(<VideoTable videos={[video]} sort="-published_at" />);
    const info = screen.getByRole("button", { name: "About Views" });
    info.focus();
    expect(info).toHaveFocus();
    fireEvent.click(info);
    expect(
      screen.getByText(/Latest publicly available lifetime view count/)
    ).toBeVisible();
  });

  it("shows Previous, page status, Next, and the result range", () => {
    render(
      <VideoExplorerPagination
        collection={{
          items: new Array(50).fill(video),
          previous_cursor: "prev",
          next_cursor: "next",
          total: 821,
          page: 2,
          page_size: 50,
          total_pages: 17,
          result_start: 51,
          result_end: 100
        }}
        params={{ window: "48h", sort: "-views", cursor: "current" }}
      />
    );
    expect(screen.getByText("Results 51–100 of 821")).toBeVisible();
    expect(screen.getByText("Page 2 of 17")).toBeVisible();
    expect(screen.getByRole("link", { name: "Previous" })).toHaveAttribute(
      "href",
      expect.stringContaining("cursor=prev")
    );
    expect(screen.getByRole("link", { name: "Next" })).toHaveAttribute(
      "href",
      expect.stringContaining("cursor=next")
    );
  });

  it.each([
    ["first", null, "next", "Previous"],
    ["final", "prev", null, "Next"]
  ])("disables the unavailable control on the %s page", (_page, previous, next, label) => {
    render(
      <VideoExplorerPagination
        collection={{
          items: [video],
          previous_cursor: previous,
          next_cursor: next,
          total: 1,
          page: 1,
          page_size: 50,
          total_pages: 1,
          result_start: 1,
          result_end: 1
        }}
        params={{}}
      />
    );
    expect(screen.getByRole("button", { name: label })).toBeDisabled();
  });
});
