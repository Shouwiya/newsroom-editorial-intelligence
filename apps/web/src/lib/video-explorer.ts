export const VIDEO_WINDOWS = [
  { value: "", label: "Any time", summary: "Any time" },
  { value: "1h", label: "Last 1 hour", summary: "Last 1 hour" },
  { value: "6h", label: "Last 6 hours", summary: "Last 6 hours" },
  { value: "12h", label: "Last 12 hours", summary: "Last 12 hours" },
  { value: "24h", label: "Last 24 hours", summary: "Last 24 hours" },
  { value: "48h", label: "Last 48 hours", summary: "Last 48 hours" },
  { value: "7d", label: "Last 7 days", summary: "Last 7 days" },
  { value: "30d", label: "Last 30 days", summary: "Last 30 days" },
  { value: "custom", label: "Custom date range", summary: "Custom date range" }
] as const;

export const VIDEO_SORTS = [
  { value: "-published_at", label: "Published: newest first" },
  { value: "published_at", label: "Published: oldest first" },
  { value: "-views", label: "Current views: highest first" },
  { value: "views", label: "Current views: lowest first" },
  { value: "-views_gained", label: "Views gained: highest first" },
  { value: "views_gained", label: "Views gained: lowest first" },
  {
    value: "-average_views_per_hour",
    label: "Average views/hour: highest first"
  },
  {
    value: "average_views_per_hour",
    label: "Average views/hour: lowest first"
  },
  { value: "-likes", label: "Current likes: highest first" },
  { value: "likes", label: "Current likes: lowest first" },
  { value: "-comments", label: "Current comments: highest first" },
  { value: "comments", label: "Current comments: lowest first" },
  { value: "-duration", label: "Duration: longest first" },
  { value: "duration", label: "Duration: shortest first" },
  { value: "-freshness", label: "Freshness: newest snapshot first" },
  { value: "freshness", label: "Freshness: oldest snapshot first" },
  {
    value: "-recent_velocity",
    label: "Recent velocity: highest first",
    derived: true
  },
  {
    value: "recent_velocity",
    label: "Recent velocity: lowest first",
    derived: true
  },
  {
    value: "-relative_performance",
    label: "Relative performance: highest first",
    derived: true
  },
  {
    value: "relative_performance",
    label: "Relative performance: lowest first",
    derived: true
  },
  { value: "-momentum", label: "Momentum: strongest first", derived: true },
  { value: "momentum", label: "Momentum: weakest first", derived: true }
] as const;

export type VideoSort = (typeof VIDEO_SORTS)[number]["value"];

const ALL_VIDEO_SORTS = new Set<string>([
  ...VIDEO_SORTS.map((option) => option.value)
]);

export const DERIVED_SORT_FIELDS = new Set([
  "recent_velocity",
  "relative_performance",
  "momentum"
]);

export function normalizeVideoSort(
  value: string | undefined,
  derivedEnabled: boolean
): VideoSort {
  const candidate = ALL_VIDEO_SORTS.has(value ?? "") ? (value as VideoSort) : "-published_at";
  const field = candidate.replace(/^-/, "");
  return !derivedEnabled && DERIVED_SORT_FIELDS.has(field)
    ? "-published_at"
    : candidate;
}

export function nextVideoSort(current: VideoSort, field: string): VideoSort {
  if (current === `-${field}`) return field as VideoSort;
  return `-${field}` as VideoSort;
}

export function videoWindowLabel(value: string, from?: string, to?: string): string {
  if (value === "custom") {
    if (from && to) return `${from} to ${to}`;
    if (from) return `From ${from}`;
    if (to) return `Through ${to}`;
  }
  return VIDEO_WINDOWS.find((option) => option.value === value)?.summary ?? "Any time";
}

export function publishedWindowSentence(
  value: string,
  from?: string,
  to?: string
): string {
  if (!value) return "Showing videos published at any time";
  if (value === "custom") {
    return `Showing videos published ${videoWindowLabel(value, from, to)}`;
  }
  return `Showing videos published in the ${videoWindowLabel(value).toLocaleLowerCase()}`;
}

export function videoSortLabel(value: VideoSort): string {
  const match = VIDEO_SORTS.find((option) => option.value === value);
  if (match) return match.label;
  const field = value.replace(/^-/, "");
  const direction = value.startsWith("-") ? "highest first" : "lowest first";
  return `${field.replaceAll("_", " ")}: ${direction}`;
}

export function appendSearchValues(
  search: URLSearchParams,
  key: string,
  value: string | string[] | undefined
): void {
  if (Array.isArray(value)) {
    for (const item of value) {
      if (item) search.append(key, item);
    }
  } else if (value) {
    search.set(key, value);
  }
}

export function videoExplorerHref(
  params: Record<string, string | string[] | undefined>,
  updates: Record<string, string | null | undefined>,
  clearKeys: string[] = []
): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (!clearKeys.includes(key) && !(key in updates)) appendSearchValues(search, key, value);
  }
  for (const [key, value] of Object.entries(updates)) {
    if (value) search.set(key, value);
  }
  const query = search.toString();
  return query ? `/videos?${query}` : "/videos";
}
