"use client";

import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  Columns3,
  Info,
  LockKeyhole
} from "lucide-react";
import { useMemo, useSyncExternalStore } from "react";
import {
  EmptyState,
  FreshnessIndicator,
  TableFrame,
  Thumbnail,
  Timestamp
} from "@/components/ui";
import {
  formatAge,
  formatCompactNumber,
  formatNumber,
  idPath,
  sentenceCase
} from "@/lib/format";
import type { ObservationWindowMetric, Video } from "@/lib/types";
import type { VideoSort } from "@/lib/video-explorer";

const COLUMN_PREFERENCE_KEY = "gnn.video-explorer.columns.v1";
const COLUMN_CHANGED_EVENT = "gnn-video-explorer-columns-changed";
const OPTIONAL_COLUMNS = [
  "likes",
  "comments",
  "recent_velocity",
  "relative_performance",
  "momentum",
  "topic"
] as const;
type OptionalColumn = (typeof OPTIONAL_COLUMNS)[number];

const COLUMN_LABELS: Record<OptionalColumn, string> = {
  likes: "Likes",
  comments: "Comments",
  recent_velocity: "Recent velocity",
  relative_performance: "Relative performance",
  momentum: "Momentum",
  topic: "Topic"
};

const DERIVED_COLUMNS = new Set<OptionalColumn>([
  "recent_velocity",
  "relative_performance",
  "momentum",
  "topic"
]);
const DERIVED_LOCK_REASON =
  "Unavailable until advanced derived intelligence is authorized.";
const LOCKED_COLUMN_EXPLANATIONS: Record<
  Extract<
    OptionalColumn,
    "recent_velocity" | "relative_performance" | "momentum" | "topic"
  >,
  string
> = {
  recent_velocity: "Recent velocity describes recent view-count growth over time.",
  relative_performance:
    "Relative performance compares this video with same-channel videos at a similar age.",
  momentum: "Momentum is a policy-derived growth state.",
  topic: "Topic is an internally assigned classification."
};

function isOptionalColumn(value: unknown): value is OptionalColumn {
  return typeof value === "string" &&
    (OPTIONAL_COLUMNS as readonly string[]).includes(value);
}

function subscribeColumns(callback: () => void) {
  window.addEventListener(COLUMN_CHANGED_EVENT, callback);
  return () => window.removeEventListener(COLUMN_CHANGED_EVENT, callback);
}

function columnSnapshot(): string {
  try {
    return window.localStorage.getItem(COLUMN_PREFERENCE_KEY) ?? "[]";
  } catch {
    return "[]";
  }
}

function signedCompact(value: number | null | undefined): string {
  if (value === null || value === undefined) return "Not available";
  const formatted = formatNumber(value);
  return value > 0 ? `+${formatted}` : formatted;
}

function metricValue(value: number | null | undefined): string {
  return value === null || value === undefined
    ? "Not available"
    : new Intl.NumberFormat("en", { maximumFractionDigits: 0 }).format(value);
}

function relativeTimestamp(value: string | null | undefined): string {
  if (!value) return "time unavailable";
  const timestamp = new Date(value).getTime();
  if (!Number.isFinite(timestamp)) return "time unavailable";
  const elapsedSeconds = Math.round((timestamp - Date.now()) / 1000);
  const absoluteSeconds = Math.abs(elapsedSeconds);
  if (absoluteSeconds < 60) return "less than a minute ago";
  const units: Array<[Intl.RelativeTimeFormatUnit, number]> = [
    ["year", 31_536_000],
    ["month", 2_592_000],
    ["day", 86_400],
    ["hour", 3_600],
    ["minute", 60]
  ];
  const [unit, seconds] =
    units.find(([, candidate]) => absoluteSeconds >= candidate) ??
    units[units.length - 1]!;
  return new Intl.RelativeTimeFormat("en", { numeric: "auto" }).format(
    Math.round(elapsedSeconds / seconds),
    unit
  );
}

export function VideoExplorerTable({
  videos,
  sort,
  sortLinks,
  derivedEnabled,
  returnTo,
  hasActiveFilters = false,
  emptyTitle = "No videos match this view"
}: {
  videos: Video[];
  sort: VideoSort;
  sortLinks: Partial<Record<VideoSort, string>>;
  derivedEnabled: boolean;
  returnTo: string;
  hasActiveFilters?: boolean;
  emptyTitle?: string;
}) {
  const savedColumns = useSyncExternalStore(
    subscribeColumns,
    columnSnapshot,
    () => "[]"
  );
  const visibleColumns = useMemo(() => {
    try {
      const saved = JSON.parse(savedColumns) as unknown;
      return new Set(Array.isArray(saved) ? saved.filter(isOptionalColumn) : []);
    } catch {
      return new Set<OptionalColumn>();
    }
  }, [savedColumns]);

  const updateColumn = (column: OptionalColumn, checked: boolean) => {
    const next = new Set(visibleColumns);
    if (checked) {
      next.add(column);
    } else {
      next.delete(column);
    }
    try {
      window.localStorage.setItem(
        COLUMN_PREFERENCE_KEY,
        JSON.stringify([...next])
      );
      window.dispatchEvent(new Event(COLUMN_CHANGED_EVENT));
    } catch {
      // Storage can be unavailable in hardened browsers; the table remains usable.
    }
  };

  const shown = (column: OptionalColumn) =>
    visibleColumns.has(column) &&
    (derivedEnabled || !DERIVED_COLUMNS.has(column));

  if (videos.length === 0) {
    return (
      <EmptyState
        title={emptyTitle}
        description={
          hasActiveFilters
            ? "Remove a filter or widen the publication window. The service returned no matching stored videos."
            : "Run a channel collection or wait for the next successful refresh. Missing records are not replaced with estimates."
        }
        action={
          <a className="button button--secondary" href={hasActiveFilters ? "/videos" : "/settings"}>
            {hasActiveFilters ? "Reset Video Explorer" : "Review monitored channels"}
          </a>
        }
      />
    );
  }

  return (
    <div className="video-explorer-table">
      <div className="video-table-toolbar">
        <details className="column-picker">
          <summary className="button button--secondary" role="button">
            <Columns3 aria-hidden="true" />
            Columns
          </summary>
          <div className="column-picker__panel">
            <strong>Optional columns</strong>
            {OPTIONAL_COLUMNS.map((column) => {
              const locked = DERIVED_COLUMNS.has(column) && !derivedEnabled;
              const lockReasonId = `column-${column}-lock-reason`;
              return (
                <label key={column} className={locked ? "column-option--locked" : ""}>
                  <input
                    type="checkbox"
                    checked={shown(column)}
                    disabled={locked}
                    aria-describedby={locked ? lockReasonId : undefined}
                    onChange={(event) => updateColumn(column, event.target.checked)}
                  />
                  <span>{COLUMN_LABELS[column]}</span>
                  {locked ? (
                    <>
                      <LockKeyhole aria-hidden="true" />
                      <small id={lockReasonId}>
                        Policy locked.{" "}
                        {
                          LOCKED_COLUMN_EXPLANATIONS[
                            column as keyof typeof LOCKED_COLUMN_EXPLANATIONS
                          ]
                        }{" "}
                        {DERIVED_LOCK_REASON}
                      </small>
                    </>
                  ) : null}
                </label>
              );
            })}
            <p>
              Choices are stored only in this browser. Locked intelligence is not
              calculated to populate hidden columns.
            </p>
          </div>
        </details>
      </div>

      <TableFrame label="Video Explorer results">
        <table className="data-table data-table--video-explorer">
          <thead>
            <tr>
              <th scope="col">Video</th>
              <ExplorerHeader
                label="Published"
                field="published_at"
                sort={sort}
                sortLinks={sortLinks}
                information="The original YouTube publication time, displayed in Asia/Karachi."
              />
              <ExplorerHeader
                label="Current views"
                field="views"
                sort={sort}
                sortLinks={sortLinks}
                numeric
                information="Latest publicly available lifetime view count reported by the YouTube Data API."
              />
              <ExplorerHeader
                label="Recent pace — 15m"
                field="recent_pace_15m"
                sort={sort}
                sortLinks={sortLinks}
                numeric
                information="Short-term launch signal calculated from stored observations nearest a 15-minute window. It is not provided by YouTube and may be provisional."
              />
              <ExplorerHeader
                label="Sustained pace — 1h"
                field="sustained_pace_1h"
                sort={sort}
                sortLinks={sortLinks}
                numeric
                information="View-count change per hour using stored observations nearest a rolling one-hour window. Intervals shorter than 30 minutes are not extrapolated."
              />
              <ExplorerHeader
                label="Views gained — 6h"
                field="views_gained_6h"
                sort={sort}
                sortLinks={sortLinks}
                numeric
                information="Raw view-count change between stored observations nearest a rolling six-hour window. Missing windows remain unavailable."
              />
              <ExplorerHeader
                label="Views gained — 24h"
                field="views_gained_24h"
                sort={sort}
                sortLinks={sortLinks}
                numeric
                information="Raw view-count change between stored observations nearest a rolling 24-hour window. Missing windows remain unavailable."
              />
              <th scope="col">
                <span className="video-header-label">
                  Event type
                  <HeaderInformation
                    label="Event type"
                    text="The stored public format classification, including upcoming, live-now, and completed livestream states."
                  />
                </span>
              </th>
              <ExplorerHeader
                label="Last refreshed"
                field="freshness"
                sort={sort}
                sortLinks={sortLinks}
                information="How recently the system successfully refreshed this video's public statistics."
              />
              {shown("likes") ? (
                <ExplorerHeader
                  label="Likes"
                  field="likes"
                  sort={sort}
                  sortLinks={sortLinks}
                  numeric
                  information="Latest publicly available lifetime like count. YouTube may hide or revise this value."
                />
              ) : null}
              {shown("comments") ? (
                <ExplorerHeader
                  label="Comments"
                  field="comments"
                  sort={sort}
                  sortLinks={sortLinks}
                  numeric
                  information="Latest publicly available lifetime comment count. YouTube may disable or revise this value."
                />
              ) : null}
              {shown("recent_velocity") ? (
                <ExplorerHeader
                  label="Recent velocity"
                  field="recent_velocity"
                  sort={sort}
                  sortLinks={sortLinks}
                  numeric
                  information="A policy-authorized derived estimate from stored observations; missing values remain unknown."
                />
              ) : null}
              {shown("relative_performance") ? (
                <ExplorerHeader
                  label="Relative performance"
                  field="relative_performance"
                  sort={sort}
                  sortLinks={sortLinks}
                  information="A policy-authorized comparison with historical channel videos at a similar age."
                />
              ) : null}
              {shown("momentum") ? (
                <ExplorerHeader
                  label="Momentum"
                  field="momentum"
                  sort={sort}
                  sortLinks={sortLinks}
                  information="A policy-authorized derived state based on recent growth and channel-relative performance."
                />
              ) : null}
              {shown("topic") ? (
                <th scope="col">
                  <span className="video-header-label">
                    Topic
                    <HeaderInformation
                      label="Topic"
                      text="An internally assigned topic, not a YouTube category."
                    />
                  </span>
                </th>
              ) : null}
            </tr>
          </thead>
          <tbody>
            {videos.map((video) => {
              const detailHref = `/videos/${idPath(video.id)}?return_to=${encodeURIComponent(returnTo)}`;
              return (
                <tr key={video.id}>
                  <th scope="row">
                    <a className="video-cell" href={detailHref}>
                      <Thumbnail src={video.thumbnail_url} title={video.title} />
                      <span>
                        <strong dir="auto">{video.title}</strong>
                        <small dir="auto">{video.channel_name}</small>
                      </span>
                    </a>
                  </th>
                  <td data-label="Published">
                    <span className="stacked-cell">
                      <Timestamp value={video.published_at} fallback="Unknown" />
                      <small>{formatAge(video.age_seconds)} old</small>
                    </span>
                  </td>
                  <td className="numeric" data-label="Current views">
                    {metricValue(video.views)}
                  </td>
                  <td className="numeric" data-label="Recent pace - 15m">
                    <ObservationMetricCell
                      metric={video.observation_metrics?.recent_pace_15m}
                      value={video.recent_pace_15m}
                      rate
                    />
                  </td>
                  <td className="numeric" data-label="Sustained pace - 1h">
                    <ObservationMetricCell
                      metric={video.observation_metrics?.sustained_pace_1h}
                      value={video.sustained_pace_1h}
                      rate
                    />
                  </td>
                  <td className="numeric" data-label="Views gained - 6h">
                    <ObservationMetricCell
                      metric={video.observation_metrics?.views_gained_6h}
                      value={video.views_gained_6h}
                    />
                  </td>
                  <td className="numeric" data-label="Views gained - 24h">
                    <ObservationMetricCell
                      metric={video.observation_metrics?.views_gained_24h}
                      value={video.views_gained_24h}
                    />
                  </td>
                  <td data-label="Event type">
                    {video.event_type_label ?? sentenceCase(video.format)}
                    {video.event_type_review_required ? (
                      <span className="table-cell-note">Review required</span>
                    ) : null}
                  </td>
                  <td data-label="Last refreshed">
                    <span className="stacked-cell">
                      <span>
                        Statistics last refreshed{" "}
                        {relativeTimestamp(
                          video.last_successfully_refreshed_at ??
                            video.freshness?.observed_at
                        )}
                      </span>
                      {video.last_successfully_refreshed_at ??
                      video.freshness?.observed_at ? (
                        <small>
                          Exact time:{" "}
                          <Timestamp
                            value={
                              video.last_successfully_refreshed_at ??
                              video.freshness?.observed_at
                            }
                          />
                        </small>
                      ) : (
                        <small>Exact refresh time unavailable</small>
                      )}
                      <small>
                        <FreshnessIndicator freshness={video.freshness} compact />
                      </small>
                    </span>
                  </td>
                  {shown("likes") ? (
                    <td className="numeric" data-label="Likes">{metricValue(video.likes)}</td>
                  ) : null}
                  {shown("comments") ? (
                    <td className="numeric" data-label="Comments">{metricValue(video.comments)}</td>
                  ) : null}
                  {shown("recent_velocity") ? (
                    <td className="numeric" data-label="Recent velocity">
                      {video.recent_velocity === null ||
                      video.recent_velocity === undefined
                        ? "Not available"
                        : `${formatCompactNumber(video.recent_velocity)}/h`}
                    </td>
                  ) : null}
                  {shown("relative_performance") ? (
                    <td data-label="Relative performance">
                      {video.relative_performance === null ||
                      video.relative_performance === undefined
                        ? "Not available"
                        : `${video.relative_performance.toFixed(1)}×`}
                    </td>
                  ) : null}
                  {shown("momentum") ? (
                    <td data-label="Momentum">{sentenceCase(video.momentum ?? "insufficient_data")}</td>
                  ) : null}
                  {shown("topic") ? (
                    <td data-label="Topic">{video.topic ?? "Unclassified"}</td>
                  ) : null}
                </tr>
              );
            })}
          </tbody>
        </table>
      </TableFrame>
    </div>
  );
}

function ObservationMetricCell({
  metric,
  value,
  rate = false
}: {
  metric: ObservationWindowMetric | undefined;
  value: number | null | undefined;
  rate?: boolean;
}) {
  const sourceCorrection = metric?.source_correction === true || (value ?? 0) < 0;
  const provisional = metric?.provisional === true;
  const duration = metric?.actual_seconds;
  return (
    <span className="stacked-cell">
      <span>
        {value === null || value === undefined
          ? "Not available"
          : `${signedCompact(value)}${rate ? "/h" : ""}`}
      </span>
      {sourceCorrection ? <small>Source correction</small> : null}
      {provisional ? <small>Provisional</small> : null}
      {duration !== null && duration !== undefined ? (
        <small>{formatObservationDuration(duration)} observed</small>
      ) : null}
    </span>
  );
}

function formatObservationDuration(seconds: number): string {
  const minutes = seconds / 60;
  if (minutes < 60) return `${Math.round(minutes)}m`;
  return `${new Intl.NumberFormat("en", { maximumFractionDigits: 1 }).format(
    minutes / 60
  )}h`;
}

function HeaderInformation({ label, text }: { label: string; text: string }) {
  return (
    <details className="header-information">
      <summary role="button" aria-label={`About ${label}`}>
        <Info aria-hidden="true" />
      </summary>
      <span className="header-information__tooltip" role="tooltip">
        {text}
      </span>
    </details>
  );
}

function ExplorerHeader({
  label,
  field,
  sort,
  sortLinks,
  information,
  numeric = false
}: {
  label: string;
  field: string;
  sort: VideoSort;
  sortLinks: Partial<Record<VideoSort, string>>;
  information?: string;
  numeric?: boolean;
}) {
  const active = sort.replace(/^-/, "") === field;
  const descending = active && sort.startsWith("-");
  const nextSort = (descending ? field : `-${field}`) as VideoSort;
  const direction = descending ? "descending" : "ascending";
  const nextDirection = descending ? "ascending" : "descending";
  const href = sortLinks[nextSort];
  return (
    <th
      scope="col"
      className={`${numeric ? "numeric " : ""}${active ? "video-sort-active" : ""}`.trim()}
      aria-sort={active ? direction : "none"}
    >
      <span className="video-header-label">
        {href ? (
          <a
            className="video-sort-control"
            href={href}
            title={`Sort ${label.toLocaleLowerCase()} ${nextDirection}`}
          >
            <span>{label}</span>
            {active ? (
              descending ? (
                <ArrowDown aria-hidden="true" />
              ) : (
                <ArrowUp aria-hidden="true" />
              )
            ) : (
              <ArrowUpDown
                className="video-sort-control__idle"
                aria-hidden="true"
              />
            )}
            <span className="sr-only">
              {active ? `Sorted ${direction}. ` : ""}
              Activate to sort {nextDirection}.
            </span>
          </a>
        ) : (
          <span>{label}</span>
        )}
        {information ? (
          <HeaderInformation label={label} text={information} />
        ) : null}
      </span>
    </th>
  );
}
