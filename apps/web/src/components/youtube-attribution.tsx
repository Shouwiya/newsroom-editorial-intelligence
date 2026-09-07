const OFFICIAL_DEVELOPED_WITH_YOUTUBE_LOGO =
  "https://developers.google.com/static/youtube/images/developed-with-youtube-sentence-case-dark.png";

const attributedPathPrefixes = [
  "/competitors",
  "/videos",
  "/reports",
  "/programs",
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
] as const;

export function pathnameHasYouTubeApiPresence(pathname: string): boolean {
  if (pathname === "/" || pathname === "/settings") return true;
  return attributedPathPrefixes.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`)
  );
}

export function YouTubeAttribution() {
  return (
    <aside className="youtube-attribution" aria-label="YouTube API source attribution">
      <a
        className="youtube-attribution__brand"
        href="https://www.youtube.com/"
        target="_blank"
        rel="noreferrer"
        aria-label="Open YouTube"
      >
        {/* This is the unmodified, officially hosted attribution asset. */}
        <img src={OFFICIAL_DEVELOPED_WITH_YOUTUBE_LOGO} alt="Developed with YouTube" />
      </a>
      <p>
        Public channel and video metadata and statistics are sourced from YouTube API
        Services. Clearly labeled observation differences and rates are calculated by
        Newsroom Editorial Intelligence and are not supplied by YouTube.
      </p>
    </aside>
  );
}
