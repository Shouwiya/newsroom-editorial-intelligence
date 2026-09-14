import type { TrendPoint } from "@/lib/types";

export const PUBLIC_OBSERVATION_NOTICE =
  "Independently calculated from public YouTube API observations. Not a YouTube-provided metric.";

export const INSUFFICIENT_OBSERVATIONS_MESSAGE =
  "Insufficient observations — collect this video again to measure change.";

export const ADVANCED_METRIC_LOCK_MESSAGE =
  "Unavailable until advanced derived intelligence is authorized.";

export type RawObservationMetric = "views" | "likes" | "comments";

type RawObservationPoint = TrendPoint & {
  views?: number | null;
  likes?: number | null;
  comments?: number | null;
};

export function safeVideoExplorerReturnPath(value?: string | null): string {
  if (value === "/videos" || value?.startsWith("/videos?")) return value;
  return "/videos";
}

export function rawMetricTimeline(
  points: TrendPoint[],
  metric: RawObservationMetric
): TrendPoint[] {
  return points.map((point) => {
    const rawPoint = point as RawObservationPoint;
    const value =
      metric === "views"
        ? (rawPoint.views ?? point.value)
        : rawPoint[metric] ?? null;
    return {
      timestamp: point.timestamp,
      value,
      estimated: point.estimated
    };
  });
}

export function arithmeticObservationAverage(
  points: TrendPoint[],
  metric: RawObservationMetric
): number | null {
  const values = rawMetricTimeline(points, metric)
    .map((point) => point.value)
    .filter((value): value is number =>
      typeof value === "number" && Number.isFinite(value)
    );
  if (!values.length) return null;
  return values.reduce((total, value) => total + value, 0) / values.length;
}

export interface VideoObservations {
  items: Array<{ id: string; title: string; channel: string; published_at: string;
    last_observed_at: string | null; previous_observed_at: string | null;
    views: number | null; view_change: number | null; status: string; next_due_at: string | null }>;
  channels: Array<{ id: string; name: string }>;
  total: number; page: number; page_size: number; observed_at: string; can_refresh: boolean;
  policy: { active_hours: number; refresh_minutes: number[]; retention_days: number; manual_cooldown_minutes: number };
}
