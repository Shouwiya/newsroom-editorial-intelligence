"use client";

import {
  Activity,
  Archive,
  ArrowUpRight,
  BarChart3,
  Ellipsis,
  ExternalLink,
  FileChartColumn,
  LockKeyhole,
  LayoutGrid,
  List,
  Radio,
  ScanLine,
  ShieldCheck,
  Send,
  Settings2,
  SlidersHorizontal,
  TrendingUp,
  Video
} from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState, type ChangeEvent } from "react";
import { formatCompactNumber, formatNumber } from "@/lib/format";
import type {
  TodayChartBucketV2,
  TodayDashboardV2,
  TodayEvidenceRowV2
} from "@/lib/types";
import styles from "./today-studio.module.css";

type ChartMode = "movement" | "uploads";
type EvidenceDensity = "comfortable" | "compact";

type TimelineEvent = {
  id: string;
  at: string;
  title: string;
  meta: string;
  kind: "upload" | "observation" | "refresh";
};

type SeriesDefinition = {
  id: string;
  name: string;
  index: number;
  dashboard: TodayDashboardV2 | null;
};

type MovementPoint = {
  bucket: TodayChartBucketV2;
  bucketIndex: number;
  gapBucketsBefore: number;
  time: number;
  value: number;
};

type MovementGapRange = {
  startIndex: number;
  endIndex: number;
};

const SERIES_CLASSES = ["gnn", "geo", "ary", "samaa", "dunya"] as const;

function metricValue(value: number | null): string {
  return value === null ? "Unavailable" : formatCompactNumber(value);
}

function signedMetricValue(value: number | null): string {
  if (value === null) return "Unavailable";
  const compact = formatCompactNumber(Math.abs(value));
  return value > 0 ? `+${compact}` : value < 0 ? `-${compact}` : compact;
}

function coverageValue(value: number | null): string {
  return value === null
    ? "Unavailable"
    : `${new Intl.NumberFormat("en", { maximumFractionDigits: 1 }).format(value)}%`;
}

function formatBriefingDate(value: string, timezone: string): string {
  try {
    return new Intl.DateTimeFormat("en-GB", {
      day: "2-digit",
      month: "short",
      year: "numeric",
      timeZone: timezone
    }).format(new Date(value)).replace(/,/g, "");
  } catch {
    return "Today";
  }
}

function formatClock(value: string, timezone: string): string {
  try {
    return new Intl.DateTimeFormat("en", {
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
      timeZone: timezone
    }).format(new Date(value));
  } catch {
    return "--:--";
  }
}

function formatChartTime(value: string, timezone: string, longWindow: boolean): string {
  try {
    if (longWindow) {
      return new Intl.DateTimeFormat("en", {
        day: "2-digit",
        month: "short",
        timeZone: timezone
      }).format(new Date(value));
    }
    return new Intl.DateTimeFormat("en", {
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
      timeZone: timezone
    }).format(new Date(value));
  } catch {
    return value;
  }
}

function sourceLabel(dashboard: TodayDashboardV2): string {
  return dashboard.data_mode === "demo" ? "Synthetic demo data" : "YouTube public data";
}

function TodayYouTubeMark() {
  return (
    <svg
      className="today-youtube-mark"
      viewBox="0 0 24 18"
      width="16"
      height="12"
      focusable="false"
      aria-hidden="true"
    >
      <rect x="0" y="0" width="24" height="18" rx="4" fill="#ff0033" />
      <path d="M10 5.25 16 9l-6 3.75Z" fill="#ffffff" />
    </svg>
  );
}


type ChannelLogoRecord = {
  id: string;
  name: string;
  thumbnailUrl: string;
};

function channelRecords(payload: unknown): ChannelLogoRecord[] {
  const root = payload && typeof payload === "object" ? payload as Record<string, unknown> : null;
  const candidates = Array.isArray(payload)
    ? payload
    : root && Array.isArray(root.items)
      ? root.items
      : root && Array.isArray(root.data)
        ? root.data
        : [];

  return candidates.flatMap((item) => {
    if (!item || typeof item !== "object") return [];
    const channel = item as Record<string, unknown>;
    const rawId = channel.id ?? channel.channel_id;
    const id = typeof rawId === "string" || typeof rawId === "number" ? String(rawId) : "";
    const name = typeof channel.name === "string"
      ? channel.name
      : typeof channel.channel_name === "string"
        ? channel.channel_name
        : "";
    const thumbnailUrl = typeof channel.thumbnail_url === "string" ? channel.thumbnail_url : "";
    return id && name && thumbnailUrl ? [{ id, name, thumbnailUrl }] : [];
  });
}

function channelLogoKey(value: string): string {
  return value.trim().toLocaleLowerCase();
}

function useChannelLogos() {
  const [logos, setLogos] = useState<Record<string, string>>({});

  useEffect(() => {
    let disposed = false;
    const base = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "/api").replace(/\/+$/, "");

    async function loadLogos() {
      try {
        const response = await fetch(`${base}/channels?limit=200`, {
          credentials: "include"
        });
        if (!response.ok) {
          throw new Error(`Channel logo request failed: ${response.status}`);
        }
        const channels = channelRecords(await response.json() as unknown);
        if (disposed || !channels.length) return;
        const next: Record<string, string> = {};
        channels.forEach((channel) => {
          next[channel.id] = channel.thumbnailUrl;
          next[channelLogoKey(channel.name)] = channel.thumbnailUrl;
        });
        setLogos(next);
      } catch (error) {
        if (disposed || isAbortError(error)) return;
        // Channel art is optional, but an unexpected provider/API failure must remain visible.
        console.error("Unable to load channel logos", error);
      }
    }

    void loadLogos();

    return () => {
      disposed = true;
    };
  }, []);

  return logos;
}

function timezoneLabel(dashboard: TodayDashboardV2): string {
  return dashboard.scope.window.timezone === "Asia/Karachi" ? "PKT" : dashboard.scope.window.timezone;
}

function TodayScopeControls({ dashboard }: { dashboard: TodayDashboardV2 }) {
  const autoSubmit = (event: ChangeEvent<HTMLSelectElement>) => {
    event.currentTarget.form?.requestSubmit();
  };

  return (
    <form className={styles.controls} action="/" method="get" aria-label="Today scope controls" data-motion-reveal="controls">
      <div className={styles.control}>
        <label htmlFor="nei-time-range">Time range</label>
        <select className="d-select" id="nei-time-range" name="window" defaultValue={dashboard.scope.window.key} onChange={autoSubmit}>
          <option value="6h">Last 6 hours</option>
          <option value="12h">Last 12 hours</option>
          <option value="24h">Last 24 hours</option>
          <option value="48h">Last 48 hours</option>
          <option value="7d">Last 7 days</option>
        </select>
      </div>

      <div className={styles.control}>
        <label htmlFor="nei-entity-scope">Channels</label>
        <select className="d-select" id="nei-entity-scope" name="channel" defaultValue={dashboard.scope.channel_id ?? ""} onChange={autoSubmit}>
          <option value="">All monitored channels</option>
          {[...dashboard.scope.channel_options]
            .sort((left, right) => networkSortRank(left.name) - networkSortRank(right.name))
            .map((channel) => (
              <option key={channel.id} value={channel.id}>{channel.name}</option>
            ))}
        </select>
      </div>

      <div className={styles.control}>
        <label htmlFor="nei-freshness-filter">Evidence freshness</label>
        <select className="d-select" id="nei-freshness-filter" name="freshness" defaultValue={dashboard.scope.freshness} onChange={autoSubmit}>
          <option value="all">All evidence</option>
          <option value="fresh">Fresh only</option>
          <option value="attention">Needs attention</option>
        </select>
      </div>

      <span className={styles.scopeCaption}>One view for every number below.</span>
    </form>
  );
}

function TodayMetricStrip({ dashboard }: { dashboard: TodayDashboardV2 }) {
  const summary = dashboard.summary;
  const collectionValue = summary.channels_included ? `${summary.fresh_channels} / ${summary.channels_included}` : "Unavailable";
  return (
    <div className={`${styles.summaryGrid} d-stats`} aria-label="Decision information" data-testid="today-summary" data-motion-reveal="summary" data-motion-stagger="metrics">
      <div className={`${styles.metric} ${styles.heroMetric} d-stat`} data-metric="uploads">
        <div className={styles.heroTop}><span>{dashboard.scope.window.label}</span><Video aria-hidden="true" /></div>
        <span className={`${styles.metricLabel} d-stat-title`}>Uploads observed</span>
        <span className={`${styles.metricValue} d-stat-value`}>{formatNumber(summary.uploads_observed)}</span>
        <span className={`${styles.metricNote} d-stat-desc`}>Across {formatNumber(summary.channels_included)} monitored public channel{summary.channels_included === 1 ? "" : "s"}</span>
        <span className={styles.heroSource}><TodayYouTubeMark />{sourceLabel(dashboard)}</span>
      </div>
      <div className={`${styles.metric} ${styles.movementMetric} d-stat`} data-metric="movement">
        <TrendingUp className={styles.metricIcon} aria-hidden="true" />
        <span className={`${styles.metricLabel} d-stat-title`}>Views added</span>
        <span className={`${styles.metricValue} d-stat-value`} data-unavailable={summary.views_added === null ? "true" : undefined}>{signedMetricValue(summary.views_added)}</span>
        <span className={`${styles.metricNote} d-stat-desc`}>Between stored observations</span>
      </div>
      <div className={`${styles.metric} ${styles.coverageMetric} d-stat`} data-metric="coverage">
        <ScanLine className={styles.metricIcon} aria-hidden="true" />
        <span className={`${styles.metricLabel} d-stat-title`}>Observation coverage</span>
        <span className={`${styles.metricValue} d-stat-value`} data-unavailable={summary.observation_coverage_percent === null ? "true" : undefined}>{coverageValue(summary.observation_coverage_percent)}</span>
        <span className={`${styles.metricNote} d-stat-desc`}>{formatNumber(summary.videos_with_comparable_observations)} of {formatNumber(summary.uploads_observed)} comparable</span>
      </div>
      <div className={`${styles.metric} ${styles.collectionMetric} d-stat`} data-metric="collection">
        <Radio className={styles.metricIcon} aria-hidden="true" />
        <span className={`${styles.metricLabel} d-stat-title`}>Collection state</span>
        <span className={`${styles.metricValue} d-stat-value`} data-unavailable={!summary.channels_included ? "true" : undefined}>{collectionValue}</span>
        <span className={`${styles.metricNote} d-stat-desc`}>
          {summary.attention_channels
            ? `${summary.attention_channels} channel${summary.attention_channels === 1 ? "" : "s"} need attention`
            : summary.channels_included
              ? "All active channels fresh"
              : "No selected channel evidence"}
        </span>
      </div>
    </div>
  );
}

function networkKey(name: string): string {
  const normalized = name.trim().toLocaleLowerCase();
  if (normalized.includes("gnn")) return "gnn";
  if (normalized.includes("geo")) return "geo";
  if (normalized.includes("ary")) return "ary";
  if (normalized.includes("samaa")) return "samaa";
  if (normalized.includes("dunya")) return "dunya";
  return "other";
}

function networkCode(name: string): string {
  const key = networkKey(name);
  if (key === "gnn") return "GNN";
  if (key === "geo") return "GEO";
  if (key === "ary") return "ARY";
  if (key === "samaa") return "SAMAA";
  if (key === "dunya") return "DUNYA";

  const compact = name.replace(/[^A-Za-z0-9]/g, "").toUpperCase();
  if (compact.length >= 3) return compact.slice(0, 5);
  return (compact || "SRC").padEnd(3, "X");
}

function networkSortRank(name: string): number {
  const order: Record<string, number> = { gnn: 0, geo: 1, ary: 2, samaa: 3, dunya: 4, other: 99 };
  return order[networkKey(name)] ?? 99;
}

function comparisonIds(dashboard: TodayDashboardV2): string[] {
  if (dashboard.scope.channel_id) return [dashboard.scope.channel_id];
  return [...dashboard.scope.channel_options]
    .sort((left, right) => networkSortRank(left.name) - networkSortRank(right.name))
    .slice(0, 5)
    .map((channel) => channel.id);
}

function isAbortError(error: unknown): boolean {
  return typeof error === "object" && error !== null && "name" in error && error.name === "AbortError";
}

function dashboardScopeKey(dashboard: TodayDashboardV2): string {
  return `${dashboard.scope.window.key}:${dashboard.scope.channel_id ?? "all"}:${dashboard.scope.freshness}:${dashboard.generated_at}`;
}

export function groupObservationCycleTimes(times: number[], tolerance: number): number[] {
  const ordered = [...new Set(times.filter((time) => Number.isFinite(time)))].sort(
    (left, right) => left - right
  );
  const anchors: number[] = [];
  let cluster: number[] = [];

  function commitCluster() {
    if (!cluster.length) return;
    anchors.push(cluster.reduce((total, value) => total + value, 0) / cluster.length);
  }

  for (const time of ordered) {
    const first = cluster[0];
    if (first === undefined || time - first <= tolerance) {
      cluster.push(time);
      continue;
    }

    commitCluster();
    cluster = [time];
  }

  commitCluster();
  return anchors;
}

export function splitMovementRuns<T extends { bucketIndex: number }>(points: T[]): T[][] {
  const runs: T[][] = [];
  for (const point of points) {
    const current = runs[runs.length - 1];
    const previous = current?.[current.length - 1];
    if (!current || !previous || point.bucketIndex - previous.bucketIndex > 1) {
      runs.push([point]);
    } else {
      current.push(point);
    }
  }
  return runs;
}

function sharedMovementGapRanges(
  activeSeries: SeriesDefinition[],
  bucketCount: number
): MovementGapRange[] {
  const bucketSets = activeSeries.flatMap((item) => item.dashboard ? [item.dashboard.chart.buckets] : []);
  if (!bucketSets.length) return [];

  const ranges: MovementGapRange[] = [];
  let openStart: number | null = null;
  for (let index = 0; index < bucketCount; index += 1) {
    const unavailableAcrossScope = bucketSets.every((seriesBuckets) => {
      const bucket = seriesBuckets[index];
      return !bucket || bucket.observation_pairs === 0 || bucket.view_movement === null;
    });

    if (unavailableAcrossScope && openStart === null) openStart = index;
    if (!unavailableAcrossScope && openStart !== null) {
      ranges.push({ startIndex: openStart, endIndex: index - 1 });
      openStart = null;
    }
  }
  if (openStart !== null) ranges.push({ startIndex: openStart, endIndex: bucketCount - 1 });
  return ranges;
}

function useComparisonSeries(dashboard: TodayDashboardV2) {
  const signature = dashboardScopeKey(dashboard);
  const initialIds = useMemo(() => comparisonIds(dashboard), [dashboard]);
  const [activeIds, setActiveIds] = useState<string[]>(initialIds);
  const [seriesData, setSeriesData] = useState<Record<string, TodayDashboardV2>>(() =>
    dashboard.scope.channel_id ? { [dashboard.scope.channel_id]: dashboard } : {}
  );
  const [failedIds, setFailedIds] = useState<string[]>([]);

  useEffect(() => {
    if (dashboard.scope.channel_id || initialIds.length === 0) return;
    // Let response bodies drain, including devtools' cloned streams. Cleanup
    // invalidates this scope instead of aborting a stream another reader owns.
    let disposed = false;
    const base = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "/api").replace(/\/+$/, "");

    void Promise.all(
      initialIds.map(async (channelId) => {
        try {
          const params = new URLSearchParams({
            window: dashboard.scope.window.key,
            channel_id: channelId,
            freshness: dashboard.scope.freshness
          });
          const response = await fetch(`${base}/dashboard/today-v2?${params.toString()}`, {
            credentials: "include"
          });
          if (!response.ok) {
            throw new Error(`Today comparison series failed: ${response.status}`);
          }
          const data = (await response.json()) as TodayDashboardV2;
          return { status: "fulfilled" as const, channelId, data };
        } catch (error) {
          if (disposed || isAbortError(error)) {
            return { status: "aborted" as const, channelId };
          }
          return { status: "rejected" as const, channelId, error };
        }
      })
    ).then((results) => {
      if (disposed) return;
      const entries: Array<readonly [string, TodayDashboardV2]> = [];
      const failures: string[] = [];

      results.forEach((result) => {
        if (result.status === "fulfilled") {
          entries.push([result.channelId, result.data] as const);
        } else if (result.status === "rejected") {
          failures.push(result.channelId);
        }
      });

      if (entries.length) {
        setSeriesData((current) => ({ ...current, ...Object.fromEntries(entries) }));
      }
      setFailedIds(failures);
    }).catch((error: unknown) => {
      if (disposed || isAbortError(error)) return;
      console.error("Unable to update Today comparison series", error);
    });

    return () => {
      disposed = true;
    };
  }, [dashboard.scope.channel_id, dashboard.scope.freshness, dashboard.scope.window.key, initialIds, signature]);

  function toggle(id: string) {
    setActiveIds((current) => {
      if (current.includes(id)) {
        if (current.length === 1) return current;
        return current.filter((value) => value !== id);
      }
      return [...current, id].slice(-5);
    });
  }

  const orderedChannels = [...dashboard.scope.channel_options]
    .sort((left, right) => networkSortRank(left.name) - networkSortRank(right.name))
    .slice(0, 5);
  const visibleChannels = dashboard.scope.channel_id
    ? orderedChannels.filter((channel) => channel.id === dashboard.scope.channel_id)
    : orderedChannels;

  const definitions: SeriesDefinition[] = visibleChannels.map((channel, index) => ({
    id: channel.id,
    name: channel.name,
    index,
    dashboard: seriesData[channel.id] ?? (dashboard.scope.channel_id === channel.id ? dashboard : null)
  }));

  return { activeIds, definitions, failedIds, toggle };
}

function seriesClass(index: number): string {
  return SERIES_CLASSES[index % SERIES_CLASSES.length] ?? "gnn";
}

function TodaySeriesSelector({
  activeIds,
  definitions,
  onToggle
}: {
  activeIds: string[];
  definitions: SeriesDefinition[];
  onToggle: (id: string) => void;
}) {
  if (!definitions.length) return null;
  return (
    <div className="nei-series-selector" aria-label="Visible monitored networks">
      <span className="nei-series-label">Compare</span>
      {definitions.map((series) => {
        const active = activeIds.includes(series.id);
        const total = series.dashboard?.summary.views_added ?? null;
        return (
          <button
            key={series.id}
            className="nei-series-toggle"
            type="button"
            data-series={seriesClass(series.index)}
            aria-pressed={active}
            onClick={() => onToggle(series.id)}
          >
            <i className="nei-series-swatch" aria-hidden="true" />
            {series.name}
            {active && total !== null ? <span data-series-total>{signedMetricValue(total)}</span> : null}
          </button>
        );
      })}
      <span className="nei-series-policy"><LockKeyhole aria-hidden="true" />Raw stored comparison · no ranking or inferred score</span>
    </div>
  );
}

function chartFiniteValues(mode: ChartMode, series: SeriesDefinition[], activeIds: string[], dashboard: TodayDashboardV2): number[] {
  if (mode === "uploads") return dashboard.chart.buckets.map((bucket) => bucket.upload_count);
  const values = series.flatMap((item) => {
    if (!activeIds.includes(item.id) || !item.dashboard) return [];
    return item.dashboard.chart.buckets.flatMap((bucket) => bucket.view_movement === null ? [] : [bucket.view_movement]);
  });
  if (values.length) return values;
  return dashboard.chart.buckets.flatMap((bucket) => bucket.view_movement === null ? [] : [bucket.view_movement]);
}

function evidenceForSelection(rows: TodayEvidenceRowV2[], mode: ChartMode, selectedBucketId: string | null): TodayEvidenceRowV2[] {
  if (!selectedBucketId) return rows;
  return rows.filter((row) =>
    mode === "movement" ? row.movement_bucket_ids.includes(selectedBucketId) : row.published_bucket_id === selectedBucketId
  );
}

function TodayPrimaryChart({
  dashboard,
  mode,
  activeIds,
  series,
  selectedBucketId,
  onSelectBucket
}: {
  dashboard: TodayDashboardV2;
  mode: ChartMode;
  activeIds: string[];
  series: SeriesDefinition[];
  selectedBucketId: string | null;
  onSelectBucket: (bucket: TodayChartBucketV2) => void;
}) {
  const buckets = dashboard.chart.buckets;
  const values = chartFiniteValues(mode, series, activeIds, dashboard);
  const chartContainerRef = useRef<HTMLDivElement>(null);
  const [chartWidth, setChartWidth] = useState(1180);
  const [hoverIndex, setHoverIndex] = useState<number | null>(null);
  const [hoverMovementTime, setHoverMovementTime] = useState<number | null>(null);
  const hasChartData = values.length > 0 && (mode === "movement" || values.some((value) => value > 0));

  useEffect(() => {
    const node = chartContainerRef.current;
    if (!node || typeof ResizeObserver === "undefined") return;

    const observer = new ResizeObserver((entries) => {
      const nextWidth = Math.max(300, Math.round(entries[0]?.contentRect.width ?? node.getBoundingClientRect().width ?? 1180));
      setChartWidth(nextWidth);
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, [hasChartData]);

  const width = chartWidth;
  const height = width < 520 ? 285 : 360;
  const margin = { left: width < 420 ? 50 : 62, right: 18, top: 17, bottom: 46 };
  const innerWidth = width - margin.left - margin.right;
  const innerHeight = height - margin.top - margin.bottom;
  const minValue = mode === "movement" ? Math.min(0, ...values) : 0;
  const rawMax = Math.max(0, ...values);
  const maxValue = rawMax === minValue ? minValue + 1 : rawMax;
  const range = maxValue - minValue;
  const x = (index: number) => margin.left + (innerWidth * index) / Math.max(1, buckets.length - 1);
  const y = (value: number) => margin.top + ((maxValue - value) / range) * innerHeight;
  const zeroY = y(0);
  const tickValues = Array.from(new Set(Array.from({ length: 5 }, (_, index) => {
    const tick = maxValue - (range * index) / 4;
    return mode === "uploads" ? Math.round(tick) : tick;
  })));
  const longWindow = dashboard.scope.window.key === "7d";
  const selected = buckets.find((bucket) => bucket.id === selectedBucketId) ?? null;

  // Each comparison request can finish its stored observation buckets at a slightly
  // different timestamp. Draw and hit-test movement points by their real timestamps
  // instead of pretending bucket[3] in every channel is the same moment.
  const movementPointsBySeries = new Map<string, MovementPoint[]>();

  for (const item of series) {
    if (!item.dashboard) continue;
    let previousComparableIndex: number | null = null;
    const points = item.dashboard.chart.buckets.flatMap((bucket, bucketIndex) => {
      const time = Date.parse(bucket.start);
      const value = bucket.view_movement;
      if (!Number.isFinite(time) || value === null || !Number.isFinite(value)) return [];
      const gapBucketsBefore = previousComparableIndex === null
        ? bucketIndex
        : Math.max(0, bucketIndex - previousComparableIndex - 1);
      previousComparableIndex = bucketIndex;
      return [{ bucket, bucketIndex, gapBucketsBefore, time, value }];
    });
    movementPointsBySeries.set(item.id, points);
  }

  const activeLoadedSeries = series.filter((item) => activeIds.includes(item.id) && item.dashboard);
  const movementGapRanges = sharedMovementGapRanges(activeLoadedSeries, buckets.length);
  const gapBucketCount = movementGapRanges.reduce(
    (total, range) => total + range.endIndex - range.startIndex + 1,
    0
  );

  const activeMovementPoints = series.flatMap((item) =>
    activeIds.includes(item.id) ? movementPointsBySeries.get(item.id) ?? [] : []
  );
  const primaryTimes = buckets
    .map((bucket) => Date.parse(bucket.start))
    .filter((time) => Number.isFinite(time));
  const timeDomain = [...primaryTimes, ...activeMovementPoints.map((point) => point.time)];
  const timeStart = timeDomain.length ? Math.min(...timeDomain) : 0;
  const timeEnd = timeDomain.length ? Math.max(...timeDomain) : timeStart + 1;
  const timeRange = Math.max(1, timeEnd - timeStart);
  const xTime = (time: number) => margin.left + ((time - timeStart) / timeRange) * innerWidth;
  const movementBucketCenters = buckets.map((bucket, index) => {
    const time = Date.parse(bucket.start);
    return Number.isFinite(time) ? xTime(time) : x(index);
  });

  const sortedPrimaryTimes = [...new Set(primaryTimes)].sort((left, right) => left - right);
  const cadenceSamples = sortedPrimaryTimes
    .slice(1)
    .map((time, index) => time - (sortedPrimaryTimes[index] ?? time))
    .filter((distance) => distance > 0);
  const sortedCadenceSamples = [...cadenceSamples].sort((left, right) => left - right);
  const medianCadence = sortedCadenceSamples.length
    ? sortedCadenceSamples[Math.floor(sortedCadenceSamples.length / 2)] ?? 0
    : 0;
  const movementMatchTolerance = medianCadence > 0
    ? Math.max(5 * 60_000, Math.min(45 * 60_000, medianCadence / 2))
    : 15 * 60_000;

  const nearestMovementPoint = (seriesId: string, targetTime: number): MovementPoint | null => {
    const points = movementPointsBySeries.get(seriesId) ?? [];
    if (!points.length) return null;

    let nearest = points[0] ?? null;
    if (!nearest) return null;

    let nearestDistance = Math.abs(nearest.time - targetTime);
    for (const point of points.slice(1)) {
      const distance = Math.abs(point.time - targetTime);
      if (distance < nearestDistance) {
        nearest = point;
        nearestDistance = distance;
      }
    }

    return nearestDistance <= movementMatchTolerance ? nearest : null;
  };

  // Comparison requests for the same collection cycle can differ by seconds or a
  // few minutes. Collapse those near-identical timestamps into one hover anchor so
  // the pointer targets the visible observation cycle rather than a single channel's
  // exact request completion time.
  const hoverClusterTolerance = Math.min(
    movementMatchTolerance,
    Math.max(60_000, Math.min(10 * 60_000, dashboard.chart.bucket_minutes * 6_000))
  );
  const movementHoverAnchors = groupObservationCycleTimes(
    activeMovementPoints.map((point) => point.time),
    hoverClusterTolerance
  );

  const nearestMovementTimeForX = (pointerX: number): number | null => {
    if (!movementHoverAnchors.length) return null;
    return movementHoverAnchors.reduce((nearest, time) =>
      Math.abs(xTime(time) - pointerX) < Math.abs(xTime(nearest) - pointerX)
        ? time
        : nearest
    );
  };

  const nearestUploadIndexForX = (pointerX: number): number =>
    Math.min(
      buckets.length - 1,
      Math.max(0, Math.floor(((pointerX - margin.left) / innerWidth) * buckets.length))
    );

  // Use the rendered SVG rectangle as the single source of truth for pointer
  // coordinates. Handling this on the root SVG makes hover work over lines, points,
  // grid cells, and empty chart space alike and avoids competing invisible hitboxes.
  const chartXFromClientX = (svg: SVGSVGElement, clientX: number): number | null => {
    const bounds = svg.getBoundingClientRect();
    if (!Number.isFinite(bounds.left) || !Number.isFinite(bounds.width) || bounds.width <= 0) {
      return null;
    }
    return ((clientX - bounds.left) / bounds.width) * width;
  };

  const updateHoverFromPointer = (svg: SVGSVGElement, clientX: number) => {
    const localX = chartXFromClientX(svg, clientX);
    if (localX === null || !Number.isFinite(localX)) return;

    const clampedX = Math.min(width - margin.right, Math.max(margin.left, localX));
    if (mode === "movement") {
      setHoverMovementTime(nearestMovementTimeForX(clampedX));
      setHoverIndex(null);
    } else {
      setHoverIndex(nearestUploadIndexForX(clampedX));
      setHoverMovementTime(null);
    }

  };

  const hoveredBucket = mode === "uploads" && hoverIndex !== null
    ? buckets[hoverIndex] ?? null
    : null;
  const hoveredX = mode === "movement"
    ? hoverMovementTime === null ? null : xTime(hoverMovementTime)
    : hoverIndex === null
      ? null
      : margin.left + (innerWidth / Math.max(1, buckets.length)) * hoverIndex + (innerWidth / Math.max(1, buckets.length)) / 2;
  const hoverText = mode === "movement"
    ? hoverMovementTime === null
      ? ""
      : [
          `${formatChartTime(new Date(hoverMovementTime).toISOString(), dashboard.scope.window.timezone, longWindow)} · ${timezoneLabel(dashboard)}`,
          ...series
            .filter((item) => activeIds.includes(item.id) && item.dashboard)
            .map((item) => {
              const point = nearestMovementPoint(item.id, hoverMovementTime);
              const gapNotice = point?.gapBucketsBefore
                ? ` · follows ${point.gapBucketsBefore} interval${point.gapBucketsBefore === 1 ? "" : "s"} without comparable observations`
                : "";
              return `${item.name}: ${point === null ? "Unavailable" : `${formatNumber(point.value)} views added since the previous stored observation${gapNotice}`}`;
            })
        ].join("\n")
    : hoveredBucket
      ? `${hoveredBucket.label} · ${timezoneLabel(dashboard)}\n${formatNumber(hoveredBucket.upload_count)} public uploads`
      : "";

  if (!hasChartData) {
    return (
      <div className="nei-chart-empty" role="status">
        <BarChart3 aria-hidden="true" />
        <b>{mode === "movement" ? "No comparable view movement in this scope" : "No uploads in this scope"}</b>
        <span>{mode === "movement" ? "At least two valid stored observations are required." : "No stored uploads fall inside the selected reporting window."}</span>
      </div>
    );
  }

  return (
    <div ref={chartContainerRef} className="nei-chart-canvas" role="region" aria-label={mode === "movement" ? "View movement chart" : "Upload activity chart"}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={mode === "movement" ? `View movement across ${buckets.length} time buckets` : `Uploads published across ${buckets.length} time buckets`}
        onPointerMove={(event) => {
          updateHoverFromPointer(event.currentTarget, event.clientX);
        }}
        onPointerLeave={() => {
          setHoverIndex(null);
          setHoverMovementTime(null);
        }}
      >
        <rect x="0" y="0" width={width} height={height} fill="transparent" pointerEvents="all" />
        <g className="nei-chart-grid">
          {tickValues.map((value, index) => {
            const lineY = y(value);
            return (
              <g key={`${value}-${index}`}>
                <line x1={margin.left} x2={width - margin.right} y1={lineY} y2={lineY} />
                <text className="nei-chart-axis" x={margin.left - 9} y={lineY + 4} textAnchor="end">{formatCompactNumber(value)}</text>
              </g>
            );
          })}
        </g>

        {mode === "movement" ? movementGapRanges.map((gap, gapIndex) => {
          const firstCenter = movementBucketCenters[gap.startIndex] ?? margin.left;
          const lastCenter = movementBucketCenters[gap.endIndex] ?? firstCenter;
          const previousCenter = movementBucketCenters[gap.startIndex - 1];
          const nextCenter = movementBucketCenters[gap.endIndex + 1];
          const left = previousCenter === undefined ? margin.left : (previousCenter + firstCenter) / 2;
          const right = nextCenter === undefined ? width - margin.right : (lastCenter + nextCenter) / 2;
          const gapWidth = Math.max(1, right - left);
          const intervalCount = gap.endIndex - gap.startIndex + 1;
          return (
            <g
              key={`gap-${gap.startIndex}-${gap.endIndex}`}
              className="nei-chart-gap-band"
              data-motion-index={gapIndex % 5}
            >
              <title>{`${intervalCount} interval${intervalCount === 1 ? "" : "s"} without comparable stored observations`}</title>
              <rect className="nei-chart-evidence-gap" x={left} y={margin.top} width={gapWidth} height={innerHeight} />
              <line className="nei-chart-gap-edge" x1={left} x2={left} y1={margin.top} y2={margin.top + innerHeight} />
              <line className="nei-chart-gap-edge" x1={right} x2={right} y1={margin.top} y2={margin.top + innerHeight} />
              {gapWidth >= 132 ? (
                <text className="nei-chart-gap-label" x={left + gapWidth / 2} y={margin.top + 14} textAnchor="middle">
                  No stored comparison
                </text>
              ) : null}
            </g>
          );
        }) : null}

        <line className="nei-axis-line" x1={margin.left} x2={width - margin.right} y1={zeroY} y2={zeroY} />

        {mode === "movement" ? (
          <>
            {series.map((item) => {
              if (!activeIds.includes(item.id) || !item.dashboard) return null;
              const points = movementPointsBySeries.get(item.id) ?? [];
              if (!points.length) return null;
              const key = seriesClass(item.index);
              return splitMovementRuns(points).map((run, runIndex) => {
                if (run.length < 2) return null;
                const path = run
                  .map((point, pointIndex) => `${pointIndex === 0 ? "M" : "L"} ${xTime(point.time)} ${y(point.value)}`)
                  .join(" ");
                return (
                  <g key={`${item.id}-${runIndex}`} className="nei-chart-line-run">
                    <path className="nei-chart-line" data-series={key} d={path} pathLength={1} />
                    <path
                      className="nei-chart-line-bloom"
                      data-series={key}
                      d={path}
                      pathLength={1}
                      aria-hidden="true"
                    />
                  </g>
                );
              });
            })}

            {series.map((item) => {
              if (!activeIds.includes(item.id) || !item.dashboard) return null;
              const key = seriesClass(item.index);
              return (movementPointsBySeries.get(item.id) ?? []).map((point) => (
                <circle
                  key={`${item.id}-${point.bucket.id}`}
                  className={`nei-chart-point${point.gapBucketsBefore ? " is-after-gap" : ""}`}
                  data-series={key}
                  cx={xTime(point.time)}
                  cy={y(point.value)}
                  r="2.4"
                />
              ));
            })}

            {series.map((item) => {
              if (!activeIds.includes(item.id) || !item.dashboard) return null;
              const points = movementPointsBySeries.get(item.id) ?? [];
              const drawableRuns = splitMovementRuns(points).filter((run) => run.length >= 2);
              const finalRun = drawableRuns[drawableRuns.length - 1];
              const endpoint = finalRun?.[finalRun.length - 1];
              if (!endpoint) return null;
              return (
                <circle
                  key={`end-bloom-${item.id}`}
                  className="nei-chart-end-bloom"
                  data-series={seriesClass(item.index)}
                  cx={xTime(endpoint.time)}
                  cy={y(endpoint.value)}
                  r="2.8"
                  aria-hidden="true"
                />
              );
            })}
          </>
        ) : (
          buckets.map((bucket, index) => {
            const slot = innerWidth / Math.max(1, buckets.length);
            const barWidth = Math.max(8, Math.min(30, slot * 0.58));
            const center = margin.left + slot * index + slot / 2;
            const top = y(bucket.upload_count);
            return (
              <rect
                key={bucket.id}
                className="nei-upload-bar"
                data-motion-index={index % 8}
                data-motion-variant={index % 5}
                x={center - barWidth / 2}
                y={top}
                width={barWidth}
                height={Math.max(2, zeroY - top)}
                rx="2"
              />
            );
          })
        )}

        {hoveredX !== null ? (
          <line
            className="nei-chart-guide"
            x1={hoveredX}
            x2={hoveredX}
            y1={margin.top}
            y2={margin.top + innerHeight}
          />
        ) : null}

        {mode === "movement" && hoverMovementTime !== null
          ? series.map((item) => {
              if (!activeIds.includes(item.id) || !item.dashboard) return null;
              const point = nearestMovementPoint(item.id, hoverMovementTime);
              if (!point) return null;
              return (
                <circle
                  key={`hover-${item.id}`}
                  className={`nei-chart-point nei-chart-hover-point${point.gapBucketsBefore ? " is-after-gap" : ""}`}
                  data-series={seriesClass(item.index)}
                  cx={xTime(point.time)}
                  cy={y(point.value)}
                  r="4.5"
                />
              );
            })
          : null}

        {buckets.map((bucket, index) => {
          const bucketTime = Date.parse(bucket.start);
          const center = mode === "uploads"
            ? margin.left + (innerWidth / Math.max(1, buckets.length)) * index + (innerWidth / Math.max(1, buckets.length)) / 2
            : Number.isFinite(bucketTime)
              ? xTime(bucketTime)
              : x(index);
          const previousBucket = buckets[index - 1];
          const nextBucket = buckets[index + 1];
          const previousTime = previousBucket ? Date.parse(previousBucket.start) : Number.NaN;
          const nextTime = nextBucket ? Date.parse(nextBucket.start) : Number.NaN;
          const previousCenter = mode === "uploads"
            ? center - innerWidth / Math.max(1, buckets.length)
            : Number.isFinite(previousTime) ? xTime(previousTime) : x(index - 1);
          const nextCenter = mode === "uploads"
            ? center + innerWidth / Math.max(1, buckets.length)
            : Number.isFinite(nextTime) ? xTime(nextTime) : x(index + 1);
          const hitStart = index === 0 ? margin.left : (previousCenter + center) / 2;
          const hitEnd = index === buckets.length - 1 ? width - margin.right : (center + nextCenter) / 2;
          const baseValue = mode === "movement" ? bucket.view_movement : bucket.upload_count;
          const accessibleValue = baseValue === null ? "unavailable" : formatNumber(baseValue);
          return (
            <g
              key={`hit-${bucket.id}`}
              className="nei-chart-bucket"
              role="button"
              tabIndex={0}
              aria-label={`${mode === "movement" ? "View movement" : "Upload activity"}, ${bucket.label}: ${accessibleValue}`}
              aria-pressed={selectedBucketId === bucket.id}
              onFocus={() => {
                if (mode === "movement") {
                  const bucketTime = Date.parse(bucket.start);
                  setHoverMovementTime(Number.isFinite(bucketTime) ? nearestMovementTimeForX(xTime(bucketTime)) : null);
                } else {
                  setHoverIndex(index);
                }
              }}
              onBlur={() => {
                setHoverIndex(null);
                setHoverMovementTime(null);
              }}
              onClick={() => {
                onSelectBucket(bucket);
              }}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  onSelectBucket(bucket);
                }
              }}
            >
              <rect className="nei-chart-hit" x={hitStart} y={margin.top} width={Math.max(1, hitEnd - hitStart)} height={innerHeight} />
            </g>
          );
        })}

        {buckets.map((bucket, index) => {
          const labelSlots = Math.max(2, Math.min(8, Math.floor(innerWidth / 70)));
          const labelStep = Math.max(1, Math.ceil((buckets.length - 1) / (labelSlots - 1)));
          const last = buckets.length - 1;
          if (index !== last && (index % labelStep !== 0 || (index > 0 && last - index < labelStep))) return null;
          const bucketTime = Date.parse(bucket.start);
          const labelX = mode === "uploads"
            ? margin.left + (innerWidth / Math.max(1, buckets.length)) * index + (innerWidth / Math.max(1, buckets.length)) / 2
            : Number.isFinite(bucketTime)
              ? xTime(bucketTime)
              : x(index);
          return <text key={`x-${bucket.id}`} className="nei-chart-axis" x={labelX} y={height - 20} textAnchor="middle">{formatChartTime(bucket.start, dashboard.scope.window.timezone, longWindow)}</text>;
        })}

        <text className="nei-axis-title" x={margin.left + innerWidth / 2} y={height - 3} textAnchor="middle">
          {mode === "movement" ? "Observation time · organization timezone" : "Publication interval · organization timezone"}
        </text>
        <text className="nei-axis-title" x="12" y={margin.top + innerHeight / 2} textAnchor="middle" transform={`rotate(-90 12 ${margin.top + innerHeight / 2})`}>
          {mode === "movement" ? "Views added" : "Upload count"}
        </text>
      </svg>

      {hoveredX !== null && hoverText ? (
        <div
          className={`nei-hover-tooltip ${hoveredX > width * 0.5 ? "is-docked-left" : "is-docked-right"}`}
          role="tooltip"
        >
          {hoverText}
        </div>
      ) : null}

      {(mode === "movement" && gapBucketCount > 0) || selected ? (
        <div className="nei-chart-foot">
          {mode === "movement" && gapBucketCount > 0 ? (
            <div className="nei-chart-gap-callout" role="status">
              <Activity aria-hidden="true" />
              <span><b>Stored evidence gap</b>{gapBucketCount} interval{gapBucketCount === 1 ? "" : "s"} {gapBucketCount === 1 ? "has" : "have"} no comparable observation pairs. Lines stop rather than interpolate.</span>
            </div>
          ) : null}
          {selected ? (
            <div className="nei-chart-selection" aria-live="polite">
              <span className="sr-only">Selected bucket</span><span>{selected.label}</span><b>{signedMetricValue(mode === "movement" ? selected.view_movement : selected.upload_count)}</b>
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

function timelineEvents(dashboard: TodayDashboardV2): TimelineEvent[] {
  const events: TimelineEvent[] = dashboard.evidence.rows.slice(0, 4).map((row) => ({
    id: `upload-${row.id}`,
    at: row.published_at,
    title: `${row.title} published`,
    meta: `${row.channel_name} · ${row.views === null ? "raw public upload" : `${formatCompactNumber(row.views)} current views`}`,
    kind: "upload"
  }));

  const observed = dashboard.evidence.rows
    .filter((row) => row.statistics_observed_at)
    .sort((left, right) => new Date(right.statistics_observed_at ?? 0).getTime() - new Date(left.statistics_observed_at ?? 0).getTime())[0];

  if (observed?.statistics_observed_at) {
    events.push({
      id: `observation-${observed.id}`,
      at: observed.statistics_observed_at,
      title: "Statistics observations refreshed",
      meta: `${observed.channel_name} · ${observed.observation_count} stored observation${observed.observation_count === 1 ? "" : "s"}`,
      kind: "observation"
    });
  }

  if (dashboard.summary.last_successful_stored_refresh) {
    events.push({
      id: "refresh",
      at: dashboard.summary.last_successful_stored_refresh,
      title: "Collection cycle completed",
      meta: dashboard.summary.attention_channels ? `${dashboard.summary.attention_channels} selected channel${dashboard.summary.attention_channels === 1 ? "" : "s"} need attention` : "Selected collection current",
      kind: "refresh"
    });
  }

  return events.sort((left, right) => new Date(right.at).getTime() - new Date(left.at).getTime()).slice(0, 5);
}

function TodayActivityTimeline({ dashboard }: { dashboard: TodayDashboardV2 }) {
  const events = timelineEvents(dashboard);
  return (
    <aside className={`${styles.feedCard} d-card`} aria-label="Newsroom activity timeline" data-motion-reveal="activity">
      <div className={styles.panelHeading}><div><span className={styles.kicker}>The latest</span><h2>Newsroom updates</h2></div><Radio aria-hidden="true" /></div>
      {events.length ? (
      <ol className={styles.feedList} data-motion-stagger="activity">
          {events.map((event) => (
            <li key={event.id}>
              <span className={styles.feedMarker} aria-hidden="true">{event.kind === "upload" ? <Video /> : event.kind === "refresh" ? <Radio /> : <TrendingUp />}</span>
              <div><time dateTime={event.at}>{formatClock(event.at, dashboard.scope.window.timezone)}</time><b dir="auto">{event.title}</b><span>{event.meta}</span></div>
            </li>
          ))}
        </ol>
      ) : <p className={styles.empty}>No factual stored activity is available in this scope.</p>}
    </aside>
  );
}

function TodayThumbnail({ row, timezone }: { row: TodayEvidenceRowV2; timezone: string }) {
  const code = networkCode(row.channel_name);
  const time = formatClock(row.published_at, timezone);

  return (
    <span className={`nei-thumbnail${row.thumbnail_url ? "" : " nei-thumbnail--placeholder"}`}>
      {row.thumbnail_url ? (
        // A normal img preserves the real thumbnail source exposed by the evidence API.
        // The network code is an overlay, not a replacement for the image.
        <img
          className="nei-thumbnail-image"
          src={row.thumbnail_url}
          alt=""
          loading="lazy"
          referrerPolicy="no-referrer"
          onError={(event) => { event.currentTarget.style.display = "none"; }}
        />
      ) : null}
      <span className="nei-thumb-channel">{code}</span>
      <span className="nei-thumb-time">{time}</span>
    </span>
  );
}

function MovementGlyph({ value }: { value: number | null }) {
  if (value === null) return <span className="nei-movement-unavailable">—</span>;
  const endY = value > 0 ? 5 : value < 0 ? 19 : 12;
  return (
    <svg className="nei-sparkline" viewBox="0 0 70 24" role="img" aria-label={`Net stored movement ${signedMetricValue(value)}`}>
      <polyline points={`2,12 68,${endY}`} />
    </svg>
  );
}

function TodayChannelIdentity({
  row,
  channelLogos
}: {
  row: TodayEvidenceRowV2;
  channelLogos: Record<string, string>;
}) {
  const logoUrl = channelLogos[row.channel_id] ?? channelLogos[channelLogoKey(row.channel_name)] ?? null;
  const code = networkCode(row.channel_name);

  return (
    <div className="nei-channel-identity">
      {logoUrl ? (
        <img
          className="nei-channel-logo-image"
          src={logoUrl}
          alt=""
          width={26}
          height={26}
          loading="lazy"
          referrerPolicy="no-referrer"
        />
      ) : (
        <span
          className="nei-channel-code"
          aria-hidden="true"
        >
          {code}
        </span>
      )}
      <span>{row.channel_name}</span>
    </div>
  );
}

function TodayEvidenceTable({
  dashboard,
  rows,
  density,
  channelLogos
}: {
  dashboard: TodayDashboardV2;
  rows: TodayEvidenceRowV2[];
  density: EvidenceDensity;
  channelLogos: Record<string, string>;
}) {
  return (
    <div className="nei-table-responsive" role="region" aria-label="Upload table" tabIndex={0}>
      <table className={`nei-data-table${density === "compact" ? " is-compact" : ""}`} aria-label="Recent public upload evidence">
        <thead>
          <tr>
            <th scope="col">Video</th><th scope="col">Channel</th><th scope="col">Published</th><th scope="col" className="nei-number">Views</th><th scope="col">Movement</th><th scope="col" className="nei-number">Likes</th><th scope="col" className="nei-number">Comments</th><th scope="col">Freshness</th><th scope="col">Source</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id}>
              <td>
                <Link className="nei-video-cell" href={`/videos/${encodeURIComponent(row.id)}`} aria-label={`${row.title} · ${row.observation_count} stored observation${row.observation_count === 1 ? "" : "s"}`}>
                  <TodayThumbnail row={row} timezone={dashboard.scope.window.timezone} />
                  <span className="nei-video-copy"><b dir="auto">{row.title}</b><span>Published {formatClock(row.published_at, dashboard.scope.window.timezone)} · {row.observation_count} stored observation{row.observation_count === 1 ? "" : "s"}</span></span>
                </Link>
              </td>
              <td data-label="Channel"><TodayChannelIdentity row={row} channelLogos={channelLogos} /></td>
              <td data-label="Published">{formatClock(row.published_at, dashboard.scope.window.timezone)}</td>
              <td data-label="Views" className="nei-number">{metricValue(row.views)}</td>
              <td data-label="Movement"><MovementGlyph value={row.view_movement} /></td>
              <td data-label="Likes" className="nei-number">{metricValue(row.likes)}</td>
              <td data-label="Comments" className="nei-number">{metricValue(row.comments)}</td>
              <td data-label="Freshness"><span className={`nei-fresh${row.freshness_state === "fresh" ? "" : " is-attention"}`}>● {row.freshness_state === "fresh" ? "Fresh" : "Attention"}</span></td>
              <td data-label="Source"><a className="nei-icon-button" href={row.source_url} target="_blank" rel="noreferrer" aria-label={`Open ${row.title} on YouTube`}><ExternalLink aria-hidden="true" /></a></td>
            </tr>
          ))}
          {!rows.length ? <tr><td colSpan={9}><div className="nei-table-empty">No uploads match the current evidence filter.</div></td></tr> : null}
        </tbody>
      </table>
    </div>
  );
}

function TodayUploadCards({ dashboard, rows, channelLogos }: {
  dashboard: TodayDashboardV2;
  rows: TodayEvidenceRowV2[];
  channelLogos: Record<string, string>;
}) {
  return (
    <div className={styles.uploadList} data-testid="today-upload-cards">
      {rows.map((row) => (
        <article className={`${styles.uploadCard} d-card`} key={row.id}>
          <Link className={styles.uploadMain} href={`/videos/${encodeURIComponent(row.id)}`} aria-label={`${row.title} · ${row.observation_count} stored observation${row.observation_count === 1 ? "" : "s"}`}>
            <TodayThumbnail row={row} timezone={dashboard.scope.window.timezone} />
            <div className={styles.uploadCopy}>
              <TodayChannelIdentity row={row} channelLogos={channelLogos} />
              <h3 dir="auto">{row.title}</h3>
              <span>Published {formatClock(row.published_at, dashboard.scope.window.timezone)} · {row.observation_count} stored observation{row.observation_count === 1 ? "" : "s"}</span>
            </div>
            <ArrowUpRight className={styles.uploadArrow} aria-hidden="true" />
          </Link>
          <div className={styles.uploadBottom}>
            <dl className={styles.uploadStats}>
              <div><dt>Views</dt><dd>{row.views === null ? "Not available" : metricValue(row.views)}</dd></div>
              <div><dt>Movement</dt><dd>{row.view_movement === null ? "Not available" : signedMetricValue(row.view_movement)}</dd></div>
              <div><dt>Likes</dt><dd>{row.likes === null ? "Not available" : metricValue(row.likes)}</dd></div>
              <div><dt>Comments</dt><dd>{row.comments === null ? "Not available" : metricValue(row.comments)}</dd></div>
            </dl>
            <div className={styles.uploadSource}>
              <span className={row.freshness_state === "fresh" ? styles.fresh : styles.attention}>{row.freshness_state === "fresh" ? "Fresh" : "Attention"}</span>
              <a className={`${styles.sourceButton} d-btn d-btn-square`} href={row.source_url} target="_blank" rel="noreferrer" aria-label={`Open ${row.title} on YouTube`}><ExternalLink aria-hidden="true" /></a>
            </div>
          </div>
        </article>
      ))}
      {!rows.length ? <p className={styles.empty}>No uploads match the current evidence filter.</p> : null}
    </div>
  );
}

function TodayEvidenceCheck({ dashboard }: { dashboard: TodayDashboardV2 }) {
  return (
    <section className={`${styles.qualityCard} d-card`} aria-labelledby="today-evidence-check">
      <div className={styles.panelHeading}><div><span className={styles.kicker}>Behind the numbers</span><h2 id="today-evidence-check">Evidence check</h2></div><ShieldCheck aria-hidden="true" /></div>
      <p>Only stored evidence. No filled-in gaps.</p>
      <dl className={styles.qualityStats}>
        <div><dt>Comparable uploads</dt><dd>{formatNumber(dashboard.summary.videos_with_comparable_observations)} / {formatNumber(dashboard.summary.uploads_observed)}</dd></div>
        <div><dt>Channels needing attention</dt><dd>{formatNumber(dashboard.summary.attention_channels)}</dd></div>
      </dl>
      {dashboard.data_quality.exceptions.length ? (
        <ul className={styles.exceptionList}>{dashboard.data_quality.exceptions.map((item) => <li key={item.code}><span>{item.title}</span><b>{formatNumber(item.count)}</b></li>)}</ul>
      ) : <p className={styles.qualityNote}>No specific exceptions reported for this scope.</p>}
      <details className={styles.methodology}>
        <summary><Archive aria-hidden="true" />Calculation &amp; source notes</summary>
        <div><h3>Calculation</h3><p>{dashboard.chart.calculation_notice}</p><h3>Source</h3><p>{dashboard.source_notice}</p></div>
      </details>
    </section>
  );
}

export function TodayIntelligence({ dashboard }: { dashboard: TodayDashboardV2 }) {
  const channelLogos = useChannelLogos();
  return (
    <TodayIntelligenceScope
      key={dashboardScopeKey(dashboard)}
      dashboard={dashboard}
      channelLogos={channelLogos}
    />
  );
}

function TodayIntelligenceScope({
  dashboard,
  channelLogos
}: {
  dashboard: TodayDashboardV2;
  channelLogos: Record<string, string>;
}) {
  const [mode, setMode] = useState<ChartMode>("movement");
  const [selectedBucketId, setSelectedBucketId] = useState<string | null>(null);
  const [evidenceQuery, setEvidenceQuery] = useState("");
  const [density, setDensity] = useState<EvidenceDensity>("comfortable");
  const [evidenceView, setEvidenceView] = useState<"cards" | "table">("cards");
  const [moreOpen, setMoreOpen] = useState(false);
  const comparison = useComparisonSeries(dashboard);

  useEffect(() => {
    const root = document.getElementById("nei-newsroom-canvas");
    if (!root) return;
    root.dataset.chart = mode;
    return () => {
      root.dataset.chart = "movement";
    };
  }, [mode]);

  const selectedBucket = dashboard.chart.buckets.find((bucket) => bucket.id === selectedBucketId) ?? null;
  const scopedEvidenceRows = useMemo(
    () => evidenceForSelection(dashboard.evidence.rows, mode, selectedBucketId),
    [dashboard.evidence.rows, mode, selectedBucketId]
  );
  const evidenceRows = useMemo(() => {
    const query = evidenceQuery.trim().toLocaleLowerCase();
    const matching = query ? scopedEvidenceRows.filter((row) => `${row.title} ${row.channel_name}`.toLocaleLowerCase().includes(query)) : scopedEvidenceRows;
    return matching.slice(0, 5);
  }, [scopedEvidenceRows, evidenceQuery]);

  const freshnessState = dashboard.summary.attention_channels ? "attention" : dashboard.summary.channels_included ? "fresh" : "unknown";
  const dateLabel = formatBriefingDate(dashboard.generated_at, dashboard.scope.window.timezone);
  const lastRefresh = dashboard.summary.last_successful_stored_refresh;
  const loadedSeriesCount = comparison.activeIds.filter((id) => comparison.definitions.find((series) => series.id === id)?.dashboard).length;

  return (
    <section className={styles.studio} aria-labelledby="nei-today-heading" data-today-design="studio">
      <div className={styles.pageHeader} data-motion-reveal="header">
        <div>
          <span className={styles.kicker}>Your daily workspace</span>
          <h1 id="nei-today-heading">Today</h1>
          <p className={styles.headerMeta}>
            <span>{dateLabel}</span>
            <span>{lastRefresh ? `Updated ${formatClock(lastRefresh, dashboard.scope.window.timezone)} ${timezoneLabel(dashboard)}` : "No successful stored refresh yet"}</span>
            <span className={freshnessState === "fresh" ? styles.fresh : styles.attention}>{freshnessState === "fresh" ? "Fresh" : freshnessState === "attention" ? "Needs attention" : "Unavailable"}</span>
          </p>
        </div>

        <div className={styles.pageActions}>
          <Link className={`${styles.reportButton} d-btn`} href="/reports"><Send aria-hidden="true" /><span>Generate raw report</span></Link>
          <div className={styles.moreWrap}>
            <button className={`${styles.moreButton} d-btn`} type="button" aria-expanded={moreOpen} onClick={() => setMoreOpen((value) => !value)}><Ellipsis aria-hidden="true" /><span>More</span></button>
            {moreOpen ? (
              <div className={styles.moreMenu}>
                <Link href="/reports"><FileChartColumn aria-hidden="true" />Open reports</Link>
                <Link href="/system/health"><Activity aria-hidden="true" />Collection Health</Link>
              </div>
            ) : null}
          </div>
        </div>
      </div>

      <TodayScopeControls dashboard={dashboard} />
      <div className={styles.topGrid}>
        <TodayMetricStrip dashboard={dashboard} />
        <section className={`${styles.chartCard} d-card`} aria-labelledby="nei-workspace-title" data-motion-reveal="section">
        <div className={styles.chartHeader}>
          <div><span className={styles.kicker}>The bigger picture</span><h2 id="nei-workspace-title">Activity over time</h2></div>
          <div className={styles.switcher} role="group" aria-label="Primary chart mode">
            <button className="d-btn" type="button" aria-pressed={mode === "movement"} onClick={() => { setMode("movement"); setSelectedBucketId(null); }}>View movement</button>
            <button className="d-btn" type="button" aria-pressed={mode === "uploads"} onClick={() => { setMode("uploads"); setSelectedBucketId(null); }}>Upload activity</button>
          </div>
        </div>

          <div className={styles.chartBody} data-motion-update="chart">
            <div className={styles.chartDescription}>
              <div><h3>{mode === "movement" ? "Views added between stored observations" : "Raw public uploads by publication interval"}</h3><p>{mode === "movement" ? "Saved public counts, not a performance score." : "Stored uploads grouped by publication time."}</p></div>
              <span className={styles.seriesCount}>{mode === "movement" ? `${comparison.activeIds.length} series` : `${formatNumber(dashboard.summary.uploads_observed)} uploads`}{mode === "movement" && loadedSeriesCount !== comparison.activeIds.length ? <small>{comparison.failedIds.length ? "Some series unavailable" : "Loading…"}</small> : null}</span>
            </div>

            {mode === "movement" ? <TodaySeriesSelector activeIds={comparison.activeIds} definitions={comparison.definitions} onToggle={comparison.toggle} /> : null}

            <TodayPrimaryChart
              dashboard={dashboard}
              mode={mode}
              activeIds={comparison.activeIds}
              series={comparison.definitions}
              selectedBucketId={selectedBucketId}
              onSelectBucket={(bucket) => setSelectedBucketId(bucket.id)}
            />
          </div>

        </section>
      </div>

      <div className={styles.lowerGrid}>
        <section className={`${styles.uploadsPanel} d-card`} aria-labelledby="nei-evidence-heading" data-motion-reveal="results">
          <div className={styles.uploadsHeading}>
            <div><span className={styles.kicker}>Straight from the source</span><h2 id="nei-evidence-heading">Recent public uploads</h2><p>{dashboard.scope.window.label} · {dashboard.scope.channel_id ? "Selected channel" : "All monitored channels"} · {timezoneLabel(dashboard)}</p></div>
            <div className={styles.switcher} role="group" aria-label="Upload presentation">
              <button className="d-btn" type="button" aria-pressed={evidenceView === "cards"} onClick={() => setEvidenceView("cards")}><LayoutGrid aria-hidden="true" />Cards</button>
              <button className="d-btn" type="button" aria-pressed={evidenceView === "table"} onClick={() => setEvidenceView("table")}><List aria-hidden="true" />Table</button>
            </div>
          </div>
          <div className={styles.evidenceToolbar}>
            <label htmlFor="nei-video-search">Search videos<input id="nei-video-search" className="d-input" type="search" value={evidenceQuery} onChange={(event) => setEvidenceQuery(event.target.value)} placeholder="Search title or channel" /></label>
            {selectedBucket ? <button className={`${styles.quietButton} d-btn`} type="button" onClick={() => setSelectedBucketId(null)}>Clear bucket</button> : null}
            {evidenceView === "table" ? <details className="nei-table-options">
              <summary><Settings2 aria-hidden="true" />Table options</summary>
              <div className="nei-table-actions"><button className="nei-table-button" type="button" onClick={() => setDensity((value) => value === "compact" ? "comfortable" : "compact")}><SlidersHorizontal aria-hidden="true" />{density === "compact" ? "Comfortable rows" : "Compact rows"}</button><Link className="nei-table-button" href="/videos">Open Video Explorer</Link></div>
            </details> : null}
          </div>

          {evidenceView === "cards" ? <TodayUploadCards dashboard={dashboard} rows={evidenceRows} channelLogos={channelLogos} /> : <TodayEvidenceTable dashboard={dashboard} rows={evidenceRows} density={density} channelLogos={channelLogos} />}
          <div className={styles.uploadsFooter}><span>{evidenceQuery.trim() ? `Showing ${evidenceRows.length} search matches in loaded evidence` : `Showing ${evidenceRows.length ? `1–${evidenceRows.length}` : "0"} of ${formatNumber(dashboard.evidence.total_matching_count)} matching uploads`}</span><Link className={`${styles.quietButton} d-btn`} href="/videos">View all uploads<ArrowUpRight aria-hidden="true" /></Link></div>
        </section>
        <div className={styles.sideColumn}><TodayActivityTimeline dashboard={dashboard} /><TodayEvidenceCheck dashboard={dashboard} /></div>
      </div>
    </section>
  );
}
