"use client";

import { ArrowDown, ArrowUp, ArrowUpDown, ArrowUpRight, Columns3, LayoutGrid, List } from "lucide-react";
import { useMemo, useState, useSyncExternalStore } from "react";
import { FloatingHeaderInformation } from "@/components/floating-header-information";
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
import {
  VIDEO_SORT_PREFERENCE_COOKIE,
  rememberVideoExplorerPreference,
  type VideoSort
} from "@/lib/video-explorer";

const COLUMN_PREFERENCE_KEY = "gnn.video-explorer.columns.v1";
const COLUMN_CHANGED_EVENT = "gnn-video-explorer-columns-changed";
const subscribeHydration = () => () => {};
const hydratedSnapshot = () => true;
const serverHydrationSnapshot = () => false;
const OPTIONAL_COLUMNS = [
  "recent_pace_15m",
  "sustained_pace_1h",
  "event_provenance",
  "classification_confidence",
  "observation_duration",
  "correction_state",
  "likes",
  "comments",
  "recent_velocity",
  "relative_performance",
  "momentum",
  "topic"
] as const;
type OptionalColumn = (typeof OPTIONAL_COLUMNS)[number];

const COLUMN_LABELS: Record<OptionalColumn, string> = {
  recent_pace_15m: "Recent 15m movement",
  sustained_pace_1h: "Sustained 1h movement",
  event_provenance: "Event provenance",
  classification_confidence: "Classification confidence",
  observation_duration: "Observation duration",
  correction_state: "Correction state",
  likes: "Likes",
  comments: "Comments",
  recent_velocity: "Recent velocity",
  relative_performance: "Relative performance",
  momentum: "Momentum",
  topic: "Topic"
};

const DERIVED_COLUMNS = new Set<OptionalColumn>([
  "event_provenance",
  "classification_confidence",
  "recent_velocity",
  "relative_performance",
  "momentum",
  "topic"
]);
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

function observationAvailable(
  metric: ObservationWindowMetric | null | undefined,
  value: number | null | undefined
): boolean {
  return (metric?.value !== null && metric?.value !== undefined) ||
    (value !== null && value !== undefined);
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
  const [view, setView] = useState<"table" | "gallery">("gallery");
  const interactive = useSyncExternalStore(subscribeHydration, hydratedSnapshot, serverHydrationSnapshot);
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
    <div className="video-explorer-table" data-motion-reveal="results">
      <div className="video-table-toolbar">
        <div className="video-view-switch" role="group" aria-label="Results presentation">
          <button type="button" disabled={!interactive} aria-pressed={view === "table"} onClick={() => setView("table")}>
            <List aria-hidden="true" /> Table
          </button>
          <button type="button" disabled={!interactive} aria-pressed={view === "gallery"} onClick={() => setView("gallery")}>
            <LayoutGrid aria-hidden="true" /> Gallery
          </button>
        </div>
        <span className="video-table-toolbar__help">
          Metric definitions
          <FloatingHeaderInformation
            label="Video Explorer metrics"
            text="Views are public lifetime totals. The 6h and 24h columns show raw changes between stored observations; unavailable windows are never estimated."
          />
        </span>
        {view === "table" ? <details className="column-picker">
          <summary className="button button--secondary" role="button">
            <Columns3 aria-hidden="true" />
            Columns
          </summary>
          <div className="column-picker__panel">
            <strong>Optional columns</strong>
            {OPTIONAL_COLUMNS.filter(
              (column) => derivedEnabled || !DERIVED_COLUMNS.has(column)
            ).map((column) => {
              return (
                <label key={column}>
                  <input
                    type="checkbox"
                    checked={shown(column)}
                    onChange={(event) => updateColumn(column, event.target.checked)}
                  />
                  <span>{COLUMN_LABELS[column]}</span>
                </label>
              );
            })}
            <p>
              Choices are stored only in this browser. Locked intelligence is not
              calculated to populate hidden columns.
            </p>
          </div>
        </details> : null}
      </div>

      {view === "gallery" ? (
        <div className="video-gallery" role="region" aria-label="Video Explorer gallery">
          {videos.map((video) => (
            <article className="video-gallery-card" key={video.id}>
              <a className="video-gallery-card__link" href={`/videos/${idPath(video.id)}?return_to=${encodeURIComponent(returnTo)}`}>
                <div className="video-gallery-card__image">
                  <Thumbnail src={video.thumbnail_url} title={video.title} />
                  <span className="video-gallery-card__open"><ArrowUpRight aria-hidden="true" /> Inspect evidence</span>
                </div>
                <h3 dir="auto">{video.title}</h3>
              </a>
              <div className="video-gallery-card__context">
                <strong dir="auto">{video.channel_name}</strong>
                <Timestamp value={video.published_at} fallback="Publication time unknown" />
              </div>
              <dl className="video-gallery-card__metrics">
                <div><dt>Lifetime views</dt><dd>{metricValue(video.views)}</dd></div>
                <div><dt>Stored change · 6h</dt><dd><ObservationMetricCell metric={video.observation_metrics?.views_gained_6h} value={video.views_gained_6h} /></dd></div>
                <div><dt>Stored change · 24h</dt><dd><ObservationMetricCell metric={video.observation_metrics?.views_gained_24h} value={video.views_gained_24h} /></dd></div>
              </dl>
              <footer><FreshnessIndicator freshness={video.freshness} compact /><span>Stored public evidence</span></footer>
            </article>
          ))}
        </div>
      ) : <TableFrame label="Video Explorer results">
        <table className="data-table data-table--video-explorer">
          <thead>
            <tr>
              <th scope="col">Video</th>
              <th scope="col">Channel</th>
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
              <ExplorerHeader
                label="Last refreshed"
                field="freshness"
                sort={sort}
                sortLinks={sortLinks}
                information="How recently the system successfully refreshed this video's public statistics."
              />
              {shown("recent_pace_15m") ? (
                <ExplorerHeader
                  label="Recent 15m movement"
                  field="recent_pace_15m"
                  sort={sort}
                  sortLinks={sortLinks}
                  numeric
                  information="Short-term view movement calculated from stored observations nearest a 15-minute window. It may be unavailable or provisional."
                />
              ) : null}
              {shown("sustained_pace_1h") ? (
                <ExplorerHeader
                  label="Sustained 1h movement"
                  field="sustained_pace_1h"
                  sort={sort}
                  sortLinks={sortLinks}
                  numeric
                  information="View-count change per hour using stored observations nearest a rolling one-hour window."
                />
              ) : null}
              {shown("event_provenance") ? (
                <th scope="col">
                  <span className="video-header-label">
                    Event provenance
                    <FloatingHeaderInformation
                      label="Event provenance"
                      text="The stored public event type and the evidence source used to establish it."
                    />
                  </span>
                </th>
              ) : null}
              {shown("classification_confidence") ? (
                <th scope="col">
                  <span className="video-header-label">
                    Classification confidence
                    <FloatingHeaderInformation
                      label="Classification confidence"
                      text="A transparent review state derived from the event classification source. It is not a fabricated probability."
                    />
                  </span>
                </th>
              ) : null}
              {shown("observation_duration") ? (
                <th scope="col">
                  <span className="video-header-label">
                    Observation duration
                    <FloatingHeaderInformation
                      label="Observation duration"
                      text="The actual elapsed time between stored observations used for each movement value."
                    />
                  </span>
                </th>
              ) : null}
              {shown("correction_state") ? (
                <th scope="col">
                  <span className="video-header-label">
                    Correction state
                    <FloatingHeaderInformation
                      label="Correction state"
                      text="Flags negative public-counter changes as source corrections rather than treating them as performance losses."
                    />
                  </span>
                </th>
              ) : null}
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
                    <FloatingHeaderInformation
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
                      </span>
                    </a>
                  </th>
                  <td data-label="Channel" dir="auto">{video.channel_name}</td>
                  <td data-label="Published">
                    <span className="stacked-cell">
                      <Timestamp value={video.published_at} fallback="Unknown" />
                      <small>{formatAge(video.age_seconds)} old</small>
                    </span>
                  </td>
                  <td className="numeric" data-label="Current views">
                    {metricValue(video.views)}
                  </td>
                  <td
                    className={`numeric${observationAvailable(video.observation_metrics?.views_gained_6h, video.views_gained_6h) ? "" : " observation-unavailable"}`}
                    data-label="Views gained - 6h"
                  >
                    <ObservationMetricCell
                      metric={video.observation_metrics?.views_gained_6h}
                      value={video.views_gained_6h}
                      compact
                    />
                  </td>
                  <td
                    className={`numeric${observationAvailable(video.observation_metrics?.views_gained_24h, video.views_gained_24h) ? "" : " observation-unavailable"}`}
                    data-label="Views gained - 24h"
                  >
                    <ObservationMetricCell
                      metric={video.observation_metrics?.views_gained_24h}
                      value={video.views_gained_24h}
                      compact
                    />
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
                        <small className="video-refresh-exact">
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
                  {shown("recent_pace_15m") ? (
                    <td className="numeric" data-label="Recent 15m movement">
                      <ObservationMetricCell
                        metric={video.observation_metrics?.recent_pace_15m}
                        value={video.recent_pace_15m}
                        rate
                        compact
                      />
                    </td>
                  ) : null}
                  {shown("sustained_pace_1h") ? (
                    <td className="numeric" data-label="Sustained 1h movement">
                      <ObservationMetricCell
                        metric={video.observation_metrics?.sustained_pace_1h}
                        value={video.sustained_pace_1h}
                        rate
                        compact
                      />
                    </td>
                  ) : null}
                  {shown("event_provenance") ? (
                    <td data-label="Event provenance">
                      <span className="stacked-cell">
                        <span>{video.event_type_label ?? sentenceCase(video.format)}</span>
                        <small>{sentenceCase(video.event_type_source ?? "unconfirmed")}</small>
                      </span>
                    </td>
                  ) : null}
                  {shown("classification_confidence") ? (
                    <td data-label="Classification confidence">
                      {video.event_type_review_required
                        ? "Review required"
                        : classificationEvidenceLabel(video.event_type_source)}
                    </td>
                  ) : null}
                  {shown("observation_duration") ? (
                    <td data-label="Observation duration">
                      {observationDurationSummary(video)}
                    </td>
                  ) : null}
                  {shown("correction_state") ? (
                    <td data-label="Correction state">{correctionState(video)}</td>
                  ) : null}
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
      </TableFrame>}
    </div>
  );
}

function ObservationMetricCell({
  metric,
  value,
  rate = false,
  compact = false
}: {
  metric: ObservationWindowMetric | undefined;
  value: number | null | undefined;
  rate?: boolean;
  compact?: boolean;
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
      {!compact && sourceCorrection ? <small>Source correction</small> : null}
      {!compact && provisional ? <small>Provisional</small> : null}
      {!compact && duration !== null && duration !== undefined ? (
        <small>{formatObservationDuration(duration)} observed</small>
      ) : null}
    </span>
  );
}

function classificationEvidenceLabel(source: Video["event_type_source"]): string {
  const labels: Record<string, string> = {
    api_confirmed: "API confirmed",
    admin_confirmed: "Administrator confirmed",
    inferred: "Inferred — review if material",
    unconfirmed: "Unconfirmed"
  };
  return labels[source ?? "unconfirmed"] ?? sentenceCase(source ?? "unconfirmed");
}

function observationDurationSummary(video: Video): string {
  const labels = [
    ["15m", video.observation_metrics?.recent_pace_15m?.actual_seconds],
    ["1h", video.observation_metrics?.sustained_pace_1h?.actual_seconds],
    ["6h", video.observation_metrics?.views_gained_6h?.actual_seconds],
    ["24h", video.observation_metrics?.views_gained_24h?.actual_seconds]
  ] as const;
  const available = labels.flatMap(([label, seconds]) =>
    seconds === null || seconds === undefined
      ? []
      : [`${label}: ${formatObservationDuration(seconds)}`]
  );
  return available.length ? available.join(" · ") : "Not available";
}

function correctionState(video: Video): string {
  const publicCorrections = video.public_observations?.source_corrections;
  const metricCorrection = Object.values(video.observation_metrics ?? {}).some(
    (metric) => metric.source_correction === true
  );
  if (
    metricCorrection ||
    publicCorrections?.views ||
    publicCorrections?.likes ||
    publicCorrections?.comments
  ) {
    return "Source correction recorded";
  }
  return "No correction recorded";
}

function formatObservationDuration(seconds: number): string {
  const minutes = seconds / 60;
  if (minutes < 60) return `${Math.round(minutes)}m`;
  return `${new Intl.NumberFormat("en", { maximumFractionDigits: 1 }).format(
    minutes / 60
  )}h`;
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
            onClick={() =>
              rememberVideoExplorerPreference(VIDEO_SORT_PREFERENCE_COOKIE, nextSort)
            }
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
          <FloatingHeaderInformation label={label} text={information} />
        ) : null}
      </span>
    </th>
  );
}
