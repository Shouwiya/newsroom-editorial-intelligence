"use client";

import {
  AlertTriangle,
  BarChart3,
  CalendarRange,
  CheckCircle2,
  ExternalLink,
  Filter,
  LineChart,
  RotateCcw
} from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";
import {
  DataScope,
  EmptyState,
  PageHeader,
  StateTag,
  TableFrame,
  Thumbnail,
  Timestamp
} from "@/components/ui";
import { formatCompactNumber, formatNumber } from "@/lib/format";
import type {
  TodayChartBucketV2,
  TodayDashboardV2,
  TodayEvidenceRowV2
} from "@/lib/types";

type ChartMode = "movement" | "uploads";

function metricValue(value: number | null, suffix = ""): string {
  return value === null ? "Unavailable" : `${formatCompactNumber(value)}${suffix}`;
}

function coverageValue(value: number | null): string {
  return value === null
    ? "Unavailable"
    : `${new Intl.NumberFormat("en", { maximumFractionDigits: 1 }).format(value)}%`;
}

function TodayScopeControls({ dashboard }: { dashboard: TodayDashboardV2 }) {
  return (
    <form className="today-scope" action="/" method="get" aria-label="Today scope controls">
      <label className="select-field">
        <span>Reporting window</span>
        <select name="window" defaultValue={dashboard.scope.window.key}>
          <option value="6h">Last 6 hours</option>
          <option value="24h">Last 24 hours</option>
          <option value="48h">Last 48 hours</option>
          <option value="7d">Last 7 days</option>
        </select>
      </label>
      <label className="select-field">
        <span>Channel scope</span>
        <select name="channel" defaultValue={dashboard.scope.channel_id ?? ""}>
          <option value="">All active monitored channels</option>
          {dashboard.scope.channel_options.map((channel) => (
            <option key={channel.id} value={channel.id}>
              {channel.name}
            </option>
          ))}
        </select>
      </label>
      <label className="select-field">
        <span>Collection freshness</span>
        <select name="freshness" defaultValue={dashboard.scope.freshness}>
          <option value="all">All freshness states</option>
          <option value="fresh">Current only</option>
          <option value="attention">Needs attention</option>
        </select>
      </label>
      <div className="today-scope__actions">
        <button className="button" type="submit">
          <Filter aria-hidden="true" /> Apply scope
        </button>
        <Link className="button button--quiet" href="/">
          <RotateCcw aria-hidden="true" /> Reset
        </Link>
      </div>
    </form>
  );
}

function TodayMetricStrip({ dashboard }: { dashboard: TodayDashboardV2 }) {
  const summary = dashboard.summary;
  const collectionValue = summary.channels_included
    ? `${summary.fresh_channels}/${summary.channels_included}`
    : "Unavailable";
  return (
    <section className="today-metrics" aria-label="Reporting window summary">
      <article>
        <span>Uploads observed</span>
        <strong>{formatNumber(summary.uploads_observed)}</strong>
        <small>Complete stored count in scope</small>
      </article>
      <article>
        <span>Views added</span>
        <strong>{metricValue(summary.views_added)}</strong>
        <small>
          {summary.views_added === null
            ? "Requires two valid observations"
            : `${formatNumber(summary.videos_with_comparable_observations)} uploads measured`}
        </small>
      </article>
      <article>
        <span>Observation coverage</span>
        <strong>{coverageValue(summary.observation_coverage_percent)}</strong>
        <small>Uploads with comparable view evidence</small>
      </article>
      <article>
        <span>Channels current</span>
        <strong>{collectionValue}</strong>
        <small>
          {summary.attention_channels
            ? `${summary.attention_channels} need attention`
            : "Selected collection is current"}
        </small>
      </article>
    </section>
  );
}

function chartValue(bucket: TodayChartBucketV2, mode: ChartMode): number | null {
  return mode === "movement" ? bucket.view_movement : bucket.upload_count;
}

function TodayObservationChart({
  dashboard,
  mode,
  selectedBucketId,
  onModeChange,
  onSelectBucket
}: {
  dashboard: TodayDashboardV2;
  mode: ChartMode;
  selectedBucketId: string | null;
  onModeChange: (mode: ChartMode) => void;
  onSelectBucket: (bucket: TodayChartBucketV2) => void;
}) {
  const buckets = dashboard.chart.buckets;
  const finite = buckets.flatMap((bucket) => {
    const value = chartValue(bucket, mode);
    return value === null || !Number.isFinite(value) ? [] : [value];
  });
  const width = 960;
  const height = 300;
  const padding = { left: 66, right: 22, top: 28, bottom: 52 };
  const minimum = Math.min(0, ...finite);
  const initialMaximum = Math.max(0, ...finite);
  const maximum = initialMaximum === minimum ? minimum + 1 : initialMaximum;
  const range = maximum - minimum;
  const plotWidth = width - padding.left - padding.right;
  const plotHeight = height - padding.top - padding.bottom;
  const band = plotWidth / Math.max(1, buckets.length);
  const barWidth = Math.max(8, band * 0.58);
  const y = (value: number) => padding.top + ((maximum - value) / range) * plotHeight;
  const zeroY = y(0);
  const selected = buckets.find((bucket) => bucket.id === selectedBucketId) ?? null;
  const title = mode === "movement" ? "View movement" : "Upload activity";

  return (
    <div className="today-chart-card">
      <header className="today-chart-card__header">
        <div>
          <p className="eyebrow">Observation workspace</p>
          <h2>{title}</h2>
          <p>
            {mode === "movement"
              ? "Net differences between consecutive valid stored public view observations."
              : "Complete stored upload count by publication bucket."}
          </p>
        </div>
        <div className="segmented-control" aria-label="Chart measure">
          <button
            type="button"
            aria-pressed={mode === "movement"}
            onClick={() => onModeChange("movement")}
          >
            <LineChart aria-hidden="true" /> View movement
          </button>
          <button
            type="button"
            aria-pressed={mode === "uploads"}
            onClick={() => onModeChange("uploads")}
          >
            <BarChart3 aria-hidden="true" /> Upload activity
          </button>
        </div>
      </header>

      {finite.length === 0 ? (
        <div className="today-chart-empty" role="status">
          <BarChart3 aria-hidden="true" />
          <strong>No comparable view movement in this scope</strong>
          <span>At least two valid stored view observations are required. No points were invented.</span>
        </div>
      ) : (
        <div className="today-chart-scroll" tabIndex={0} role="region" aria-label={`${title} chart`}>
          <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`${title} across ${buckets.length} time buckets`}>
            {[maximum, maximum - range / 2, minimum].map((value, index) => {
              const lineY = y(value);
              return (
                <g key={`${value}-${index}`}>
                  <line className="today-chart-gridline" x1={padding.left} x2={width - padding.right} y1={lineY} y2={lineY} />
                  <text className="today-chart-axis" x={padding.left - 10} y={lineY + 4}>
                    {formatCompactNumber(value)}
                  </text>
                </g>
              );
            })}
            <line className="today-chart-zero" x1={padding.left} x2={width - padding.right} y1={zeroY} y2={zeroY} />
            {buckets.map((bucket, index) => {
              const value = chartValue(bucket, mode);
              const x = padding.left + index * band + (band - barWidth) / 2;
              const bucketY = value === null ? zeroY : y(value);
              const rectY = Math.min(bucketY, zeroY);
              const rectHeight = value === null ? 0 : Math.max(2, Math.abs(zeroY - bucketY));
              const selectedClass = selectedBucketId === bucket.id ? " today-chart-bar--selected" : "";
              const correctionClass = (value ?? 0) < 0 ? " today-chart-bar--correction" : "";
              const accessibleValue = value === null ? "unavailable" : formatNumber(value);
              return (
                <g
                  className="today-chart-bucket"
                  key={bucket.id}
                  role="button"
                  tabIndex={0}
                  aria-label={`${title}, ${bucket.label}: ${accessibleValue}`}
                  aria-pressed={selectedBucketId === bucket.id}
                  onClick={() => onSelectBucket(bucket)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" || event.key === " ") {
                      event.preventDefault();
                      onSelectBucket(bucket);
                    }
                  }}
                >
                  <title>{`${bucket.label}: ${accessibleValue}`}</title>
                  <rect className="today-chart-hitarea" x={padding.left + index * band} y={padding.top} width={band} height={plotHeight} />
                  {value === null ? (
                    <path className="today-chart-missing" d={`M ${x + barWidth / 2 - 4} ${zeroY - 4} l 8 8 m 0 -8 l -8 8`} />
                  ) : (
                    <rect className={`today-chart-bar${selectedClass}${correctionClass}`} x={x} y={rectY} width={barWidth} height={rectHeight} rx="3" />
                  )}
                  {(index % 2 === 0 || buckets.length <= 8) ? (
                    <text className="today-chart-axis today-chart-axis--x" x={x + barWidth / 2} y={height - 20}>
                      {bucket.label}
                    </text>
                  ) : null}
                </g>
              );
            })}
          </svg>
        </div>
      )}

      <div className="today-chart-legend">
        <span>
          <i className="today-chart-key today-chart-key--value" />
          {mode === "movement" ? "Stored observation difference" : "Stored publication count"}
        </span>
        {mode === "movement" ? (
          <>
            <span><i className="today-chart-key today-chart-key--correction" />Source correction</span>
            <span><i className="today-chart-key today-chart-key--missing" />Unavailable</span>
          </>
        ) : null}
      </div>
      <div className="today-chart-inspector" aria-live="polite">
        {selected ? (
          <>
            <div>
              <span>Selected bucket</span>
              <strong>{selected.label}</strong>
            </div>
            <div>
              <span>{title}</span>
              <strong>{metricValue(chartValue(selected, mode))}</strong>
            </div>
            <div>
              <span>Uploads published</span>
              <strong>{formatNumber(selected.upload_count)}</strong>
            </div>
            <div>
              <span>Observation pairs</span>
              <strong>{formatNumber(selected.observation_pairs)}</strong>
            </div>
          </>
        ) : (
          <p>Select a time bucket to inspect its stored evidence sample.</p>
        )}
      </div>
      <details className="today-methodology">
        <summary>Calculation and chart data</summary>
        <p>{dashboard.chart.calculation_notice}</p>
        <TableFrame label="Raw Today chart buckets">
          <table>
            <thead>
              <tr><th>Bucket</th><th>Net movement</th><th>Views added</th><th>Source correction</th><th>Uploads</th><th>Pairs</th></tr>
            </thead>
            <tbody>
              {buckets.map((bucket) => (
                <tr key={bucket.id}>
                  <th scope="row">{bucket.label}</th>
                  <td>{metricValue(bucket.view_movement)}</td>
                  <td>{metricValue(bucket.views_added)}</td>
                  <td>{metricValue(bucket.source_correction_change)}</td>
                  <td>{formatNumber(bucket.upload_count)}</td>
                  <td>{formatNumber(bucket.observation_pairs)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableFrame>
      </details>
    </div>
  );
}

function evidenceForSelection(
  rows: TodayEvidenceRowV2[],
  mode: ChartMode,
  selectedBucketId: string | null
): TodayEvidenceRowV2[] {
  if (!selectedBucketId) return rows;
  return rows.filter((row) =>
    mode === "movement"
      ? row.movement_bucket_ids.includes(selectedBucketId)
      : row.published_bucket_id === selectedBucketId
  );
}

function TodayEvidenceTable({
  dashboard,
  rows,
  selectedBucket
}: {
  dashboard: TodayDashboardV2;
  rows: TodayEvidenceRowV2[];
  selectedBucket: TodayChartBucketV2 | null;
}) {
  if (rows.length === 0) {
    return (
      <EmptyState
        title={selectedBucket ? "No sampled evidence in this bucket" : "No uploads in this scope"}
        description={selectedBucket ? dashboard.evidence.selection_notice : "Change the scope or wait for a successful stored collection."}
      />
    );
  }
  return (
    <TableFrame
      label="Direct stored video evidence"
      footer={
        <span>
          Showing {formatNumber(rows.length)} of {formatNumber(dashboard.evidence.total_matching_count)} matching uploads.
          {dashboard.evidence.truncated ? ` Newest ${dashboard.evidence.sample_limit} retained in this evidence sample.` : ""}
        </span>
      }
    >
      <table className="data-table today-evidence-table">
        <thead>
          <tr>
            <th scope="col">Video</th>
            <th scope="col">Published</th>
            <th scope="col" className="numeric">Current views</th>
            <th scope="col" className="numeric">Window movement</th>
            <th scope="col">Observations</th>
            <th scope="col">Source</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id}>
              <th scope="row">
                <Link className="video-cell" href={`/videos/${encodeURIComponent(row.id)}`}>
                  <Thumbnail src={dashboard.data_mode === "demo" ? null : row.thumbnail_url} title={row.title} />
                  <span><strong dir="auto">{row.title}</strong><small dir="auto">{row.channel_name}</small></span>
                </Link>
              </th>
              <td><Timestamp value={row.published_at} timezone={dashboard.scope.window.timezone} /></td>
              <td className="numeric">{metricValue(row.views)}</td>
              <td className="numeric">{metricValue(row.view_movement)}</td>
              <td>
                <span className="stacked-cell">
                  <strong>{formatNumber(row.observation_count)} stored</strong>
                  <StateTag state={row.freshness_state} />
                </span>
              </td>
              <td>
                <a className="text-link" href={row.source_url} target="_blank" rel="noreferrer">
                  YouTube <ExternalLink aria-hidden="true" />
                </a>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableFrame>
  );
}

function TodayExceptions({ dashboard }: { dashboard: TodayDashboardV2 }) {
  const quality = dashboard.data_quality;
  if (quality.exceptions.length === 0) {
    return (
      <div className="today-quality-clear">
        <CheckCircle2 aria-hidden="true" />
        <div><strong>No data-quality exceptions in this scope</strong><span>Every selected upload has comparable stored observations and collection is current.</span></div>
      </div>
    );
  }
  return (
    <div className="today-exceptions">
      {quality.exceptions.map((item) => (
        <article key={item.code} className={`today-exception today-exception--${item.severity}`}>
          <AlertTriangle aria-hidden="true" />
          <div><strong>{item.title}</strong><p>{item.detail}</p></div>
          <span>{formatNumber(item.count)}</span>
        </article>
      ))}
      {quality.stale_channels.length ? (
        <details className="today-stale-channels">
          <summary>Inspect channels needing attention</summary>
          <ul>
            {quality.stale_channels.map((channel) => (
              <li key={channel.channel_id}>
                <div><strong>{channel.channel_name}</strong><span>{channel.reason}</span></div>
                <StateTag state={channel.state} />
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </div>
  );
}

export function TodayIntelligence({ dashboard }: { dashboard: TodayDashboardV2 }) {
  const [mode, setMode] = useState<ChartMode>("movement");
  const [selectedBucketId, setSelectedBucketId] = useState<string | null>(null);
  const selectedBucket = dashboard.chart.buckets.find((bucket) => bucket.id === selectedBucketId) ?? null;
  const evidenceRows = useMemo(
    () => evidenceForSelection(dashboard.evidence.rows, mode, selectedBucketId),
    [dashboard.evidence.rows, mode, selectedBucketId]
  );
  const freshnessState = dashboard.summary.attention_channels ? "stale" : dashboard.summary.channels_included ? "fresh" : "unknown";

  return (
    <>
      <PageHeader
        eyebrow="Raw newsroom intelligence"
        title="Today"
        description="Complete reporting-window aggregates, stored observation movement, and direct evidence for the monitored newsroom scope."
        meta={
          <>
            <DataScope scope={dashboard.data_mode === "demo" ? "synthetic" : "public"} />
            <span className="meta-item"><CalendarRange aria-hidden="true" />{dashboard.scope.window.label}</span>
            <span className={`freshness freshness--${freshnessState}`}><span className="freshness__dot" aria-hidden="true" />{dashboard.summary.attention_channels ? "Collection needs attention" : dashboard.summary.channels_included ? "Collection current" : "No channel evidence"}</span>
            {dashboard.summary.last_successful_stored_refresh ? <span className="meta-item">Last stored refresh <Timestamp value={dashboard.summary.last_successful_stored_refresh} timezone={dashboard.scope.window.timezone} /></span> : null}
          </>
        }
        actions={<Link className="button button--secondary" href="/reports">Open reports</Link>}
      />

      <section className="today-scope-section" aria-labelledby="today-scope-heading">
        <div><p className="eyebrow">Shared analytical scope</p><h2 id="today-scope-heading">What this workspace includes</h2><p>Metrics, chart buckets, evidence, and exceptions use the same stored-data filters.</p></div>
        <TodayScopeControls dashboard={dashboard} />
      </section>

      <TodayMetricStrip dashboard={dashboard} />

      <TodayObservationChart
        dashboard={dashboard}
        mode={mode}
        selectedBucketId={selectedBucketId}
        onModeChange={(nextMode) => { setMode(nextMode); setSelectedBucketId(null); }}
        onSelectBucket={(bucket) => setSelectedBucketId((current) => current === bucket.id ? null : bucket.id)}
      />

      <section className="section today-evidence" aria-labelledby="today-evidence-heading">
        <header className="section-header">
          <div>
            <p className="eyebrow">Direct evidence</p>
            <h2 id="today-evidence-heading">Stored upload observations</h2>
            <p>{selectedBucket ? `Evidence sample related to ${selectedBucket.label}.` : "Newest evidence rows in the complete selected reporting scope."}</p>
          </div>
          {selectedBucket ? <button className="button button--quiet" type="button" onClick={() => setSelectedBucketId(null)}>Clear bucket</button> : null}
        </header>
        <TodayEvidenceTable dashboard={dashboard} rows={evidenceRows} selectedBucket={selectedBucket} />
      </section>

      <section className="section today-quality" aria-labelledby="today-quality-heading">
        <header className="section-header">
          <div><p className="eyebrow">Operational context</p><h2 id="today-quality-heading">Exceptions and data quality</h2><p>Factual conditions that limit interpretation of the selected stored evidence.</p></div>
          <span className="today-quality__count">{formatNumber(dashboard.summary.exception_count)} conditions</span>
        </header>
        <TodayExceptions dashboard={dashboard} />
      </section>

      <aside className="today-source-notice"><DataScope scope={dashboard.data_mode === "demo" ? "synthetic" : "public"} /><p>{dashboard.source_notice}</p></aside>
    </>
  );
}
