import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  pathnameHasYouTubeApiPresence,
  YouTubeAttribution
} from "@/components/youtube-attribution";

describe("YouTube source attribution", () => {
  it("uses the official unmodified attribution asset and links it to YouTube", () => {
    render(<YouTubeAttribution />);

    expect(screen.getByRole("link", { name: "Open YouTube" })).toHaveAttribute(
      "href",
      "https://www.youtube.com/"
    );
    expect(screen.getByRole("img", { name: "Developed with YouTube" })).toHaveAttribute(
      "src",
      "https://developers.google.com/static/youtube/images/developed-with-youtube-sentence-case-dark.png"
    );
    expect(screen.getByText(/not supplied by YouTube/)).toBeVisible();
  });

  it("limits branding to current pages with YouTube API content or operations", () => {
    for (const path of [
      "/",
      "/competitors",
      "/competitors/channel-1",
      "/videos",
      "/videos/video-1",
      "/reports/report-1/print",
      "/programs",
      "/settings",
      "/onboarding",
      "/system/health",
      "/system/cost",
      "/data-quality",
      "/settings/compliance",
      "/reviews",
      "/topics",
      "/alerts",
      "/recommendations",
      "/actions"
    ]) {
      expect(pathnameHasYouTubeApiPresence(path), path).toBe(true);
    }
    for (const path of ["/login", "/privacy", "/terms", "/data-deletion", "/team"]) {
      expect(pathnameHasYouTubeApiPresence(path), path).toBe(false);
    }
  });
});
