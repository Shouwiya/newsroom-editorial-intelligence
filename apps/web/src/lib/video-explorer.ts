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

export type VideoWindow = (typeof VIDEO_WINDOWS)[number]["value"];

export const DEFAULT_VIDEO_WINDOW: VideoWindow = "24h";
export const DEFAULT_VIDEO_SORT = "-published_at" as const;
export const VIDEO_WINDOW_PREFERENCE_COOKIE = "gnn_video_explorer_window";
export const VIDEO_SORT_PREFERENCE_COOKIE = "gnn_video_explorer_sort";

export const VIDEO_SORTS = [
  { value: "-published_at", label: "Published — newest first", group: "primary" },
  { value: "-views", label: "Current views — highest first", group: "primary" },
  {
    value: "-recent_pace_15m",
    label: "Recent 15m movement — highest first",
    group: "primary"
  },
  {
    value: "-sustained_pace_1h",
    label: "Sustained 1h movement — highest first",
    group: "primary"
  },
  {
    value: "-views_gained_6h",
    label: "Views gained 6h — highest first",
    group: "primary"
  },
  {
    value: "-views_gained_24h",
    label: "Views gained 24h — highest first",
    group: "primary"
  },
  { value: "published_at", label: "Published — oldest first", group: "other" },
  { value: "views", label: "Current views — lowest first", group: "other" },
  {
    value: "recent_pace_15m",
    label: "Recent 15m movement — lowest first",
    group: "other"
  },
  {
    value: "sustained_pace_1h",
    label: "Sustained 1h movement — lowest first",
    group: "other"
  },
  {
    value: "views_gained_6h",
    label: "Views gained 6h — lowest first",
    group: "other"
  },
  {
    value: "views_gained_24h",
    label: "Views gained 24h — lowest first",
    group: "other"
  },
  { value: "-likes", label: "Current likes — highest first", group: "other" },
  { value: "likes", label: "Current likes — lowest first", group: "other" },
  {
    value: "-comments",
    label: "Current comments — highest first",
    group: "other"
  },
  { value: "comments", label: "Current comments — lowest first", group: "other" },
  { value: "-duration", label: "Duration — longest first", group: "other" },
  { value: "duration", label: "Duration — shortest first", group: "other" },
  { value: "-freshness", label: "Last refreshed — newest first", group: "other" },
  { value: "freshness", label: "Last refreshed — oldest first", group: "other" },
  {
    value: "-recent_velocity",
    label: "Recent velocity — highest first",
    derived: true,
    group: "advanced"
  },
  {
    value: "recent_velocity",
    label: "Recent velocity — lowest first",
    derived: true,
    group: "advanced"
  },
  {
    value: "-relative_performance",
    label: "Relative performance — highest first",
    derived: true,
    group: "advanced"
  },
  {
    value: "relative_performance",
    label: "Relative performance — lowest first",
    derived: true,
    group: "advanced"
  },
  {
    value: "-momentum",
    label: "Momentum — strongest first",
    derived: true,
    group: "advanced"
  },
  {
    value: "momentum",
    label: "Momentum — weakest first",
    derived: true,
    group: "advanced"
  }
] as const;

export type VideoSort = (typeof VIDEO_SORTS)[number]["value"];

const ALL_VIDEO_SORTS = new Set<string>(VIDEO_SORTS.map((option) => option.value));

export const DERIVED_SORT_FIELDS = new Set([
  "recent_velocity",
  "relative_performance",
  "momentum"
]);

export function normalizeVideoSort(
  value: string | undefined,
  derivedEnabled: boolean
): VideoSort {
  const candidate = ALL_VIDEO_SORTS.has(value ?? "")
    ? (value as VideoSort)
    : DEFAULT_VIDEO_SORT;
  const field = candidate.replace(/^-/, "");
  return !derivedEnabled && DERIVED_SORT_FIELDS.has(field)
    ? DEFAULT_VIDEO_SORT
    : candidate;
}

export function normalizeVideoWindow(
  value: string | undefined,
  fallback: VideoWindow = DEFAULT_VIDEO_WINDOW
): VideoWindow {
  const candidate = value === "any" ? "" : value;
  return VIDEO_WINDOWS.some((option) => option.value === candidate)
    ? (candidate as VideoWindow)
    : fallback;
}

export function rememberVideoExplorerPreference(
  name: typeof VIDEO_WINDOW_PREFERENCE_COOKIE | typeof VIDEO_SORT_PREFERENCE_COOKIE,
  value: string
): void {
  if (typeof document === "undefined") return;
  const storedValue =
    name === VIDEO_WINDOW_PREFERENCE_COOKIE && value === "" ? "any" : value;
  document.cookie = `${name}=${encodeURIComponent(storedValue)}; Path=/; Max-Age=31536000; SameSite=Lax`;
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
