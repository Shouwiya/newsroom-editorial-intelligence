"use client";

import { Activity, ArrowRight, Database, ExternalLink, Settings2 } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useId, useMemo, useState, type ChangeEvent, type CSSProperties } from "react";
import { formatCompactNumber, formatNumber } from "@/lib/format";
import {
  buildUploadShare,
  type CompetitiveBoardEntry,
  type UploadShareDatum
} from "@/lib/competitor-dashboard";
import type { TodayDashboardV2, Video } from "@/lib/types";

const SERIES_COLORS = [
  "var(--color-tenant-accent)",
  "var(--color-chart-primary)",
  "var(--color-chart-secondary)",
  "var(--color-chart-tertiary)",
  "var(--color-chart-quaternary)",
  "var(--color-chart-baseline)"
];

const DONUT_SLICE_GAP = 0.6;

function signed(value: number | null): string {
  if (value === null) return "Unavailable";
  const formatted = formatCompactNumber(Math.abs(value));
  return value > 0 ? `+${formatted}` : value < 0 ? `−${formatted}` : formatted;
}

function percentage(value: number): string {
  return `${new Intl.NumberFormat("en", { maximumFractionDigits: 1 }).format(value)}%`;
}

function clock(value: string | null | undefined, timezone: string): string {
  if (!value) return "Unavailable";
  try {
    return new Intl.DateTimeFormat("en", {
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
      timeZone: timezone
    }).format(new Date(value));
  } catch {
    return "Unavailable";
  }
}

function compactClock(value: number, timezone: string, longWindow: boolean): string {
  const options: Intl.DateTimeFormatOptions = longWindow
    ? { day: "2-digit", month: "short", timeZone: timezone }
    : { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: timezone };
  try {
    return new Intl.DateTimeFormat("en", options).format(new Date(value));
  } catch {
    return "—";
  }
}

function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase();
}

function ChannelIdentity({ entry, compact = false }: { entry: CompetitiveBoardEntry; compact?: boolean }) {
  return (
    <div className={`cb-channel-identity${compact ? " is-compact" : ""}`}>
      {entry.channel.thumbnail_url ? (
        <img src={entry.channel.thumbnail_url} alt="" />
      ) : (
        <span className="cb-channel-fallback" aria-hidden="true">{initials(entry.channel.name)}</span>
      )}
      <span>
        <strong dir="auto">{entry.channel.name}</strong>
        <small>{entry.owned ? "Owned newsroom baseline" : entry.channel.handle || "Monitored competitor"}</small>
      </span>
    </div>
  );
}

function freshness(entry: CompetitiveBoardEntry): { label: string; tone: string } {
  if (entry.dashboard.summary.attention_channels > 0) return { label: "Needs attention", tone: "attention" };
  if (entry.dashboard.summary.fresh_channels > 0) return { label: "Fresh", tone: "fresh" };
  return { label: "Unknown", tone: "unknown" };
}

function Sparkline({ dashboard, label }: { dashboard: TodayDashboardV2; label: string }) {
  const values = dashboard.chart.buckets.flatMap((bucket, index) =>
    bucket.view_movement === null ? [] : [{ index, value: bucket.view_movement }]
  );
  if (values.length < 2) return <span className="cb-spark-empty">Not enough stored points</span>;
  const min = Math.min(...values.map((point) => point.value));
  const max = Math.max(...values.map((point) => point.value));
  const span = Math.max(1, max - min);
  const lastIndex = Math.max(1, dashboard.chart.buckets.length - 1);
  const points = values
    .map((point) => `${(point.index / lastIndex) * 180},${42 - ((point.value - min) / span) * 32}`)
    .join(" ");
  return (
    <svg className="cb-sparkline" viewBox="0 0 180 48" role="img" aria-label={label} preserveAspectRatio="none">
      <line x1="0" y1="42" x2="180" y2="42" />
      <polyline points={points} />
    </svg>
  );
}

function UploadShareDonut({
  entries,
  expectedChannelIds,
  windowKey,
  windowLabel,
  onFocusChannel
}: {
  entries: CompetitiveBoardEntry[];
  expectedChannelIds: string[];
  windowKey: string;
  windowLabel: string;
  onFocusChannel?: (channelId: string | null) => void;
}) {
  const share = buildUploadShare(entries, expectedChannelIds);
  const [active, setActive] = useState<UploadShareDatum | null>(null);
  const inspected = active ?? share.entries[0] ?? null;
  const arcs = share.entries.map((entry, index, all) => ({
    entry,
    index,
    start: all.slice(0, index).reduce((sum, item) => sum + item.percentage, 0)
  }));

  return (
    <section className="cb-share-panel" aria-labelledby="cb-upload-share-title" data-motion-reveal="visualization">
      <header>
        <span>Selected-scope composition</span>
        <h2 id="cb-upload-share-title">Share of observed uploads</h2>
        <p>{windowLabel} · raw stored upload counts</p>
      </header>
      {!share.complete ? (
        <div className="cb-chart-unavailable">
          <Database aria-hidden="true" />
          <strong>Complete share unavailable</strong>
          <span>One or more selected channel totals could not be loaded, so no part-to-whole chart is shown.</span>
        </div>
      ) : share.totalObservedUploads === 0 ? (
        <div className="cb-chart-unavailable">
          <Database aria-hidden="true" />
          <strong>No observed uploads</strong>
          <span>The selected scope has no stored uploads, so there is no truthful whole to divide.</span>
        </div>
      ) : (
        <>
          <div className="cb-donut-wrap">
            <svg
              key={`${windowLabel}-${expectedChannelIds.join("-")}-${share.totalObservedUploads}`}
              data-window={windowKey}
              viewBox="0 0 128 128"
              role="img"
              aria-label={`Share of ${formatNumber(share.totalObservedUploads)} observed uploads`}
            >
              <circle className="cb-donut-track" cx="64" cy="64" r="46" pathLength="100" />
              {arcs.map(({ entry, index, start }) => {
                if (entry.percentage <= 0) return null;
                const gap = Math.min(DONUT_SLICE_GAP, entry.percentage * 0.2);
                const visiblePercentage = Math.max(0, entry.percentage - gap);
                return (
                  <circle
                    key={entry.channelId}
                    className="cb-donut-slice"
                    cx="64"
                    cy="64"
                    r="46"
                    pathLength="100"
                    stroke={SERIES_COLORS[index % SERIES_COLORS.length]}
                    strokeDasharray={`${visiblePercentage} ${100 - visiblePercentage}`}
                    strokeDashoffset={-(start + gap / 2)}
                    strokeLinecap="butt"
                    data-motion-index={index}
                    style={{ color: SERIES_COLORS[index % SERIES_COLORS.length] }}
                    role="button"
                    tabIndex={0}
                    aria-disabled={!onFocusChannel}
                    aria-label={`${entry.channelName}: ${entry.observedUploads} observed uploads, ${percentage(entry.percentage)} of selected-scope uploads`}
                    onMouseEnter={() => setActive(entry)}
                    onFocus={() => setActive(entry)}
                    onClick={() => onFocusChannel?.(entry.owned ? null : entry.channelId)}
                    onKeyDown={(event) => {
                      if (onFocusChannel && (event.key === "Enter" || event.key === " ")) {
                        event.preventDefault();
                        onFocusChannel(entry.owned ? null : entry.channelId);
                      }
                    }}
                  >
                    <title>{`${entry.channelName} · ${entry.observedUploads} uploads · ${percentage(entry.percentage)}`}</title>
                  </circle>
                );
              })}
              <text x="64" y="59" textAnchor="middle">{formatCompactNumber(share.totalObservedUploads)}</text>
              <text className="cb-donut-caption" x="64" y="76" textAnchor="middle">uploads</text>
            </svg>
            {inspected ? (
              <div className="cb-donut-inspector" aria-live="polite">
                <strong>{inspected.channelName}</strong>
                <span>{formatNumber(inspected.observedUploads)} observed uploads</span>
                <b>{percentage(inspected.percentage)} of selected scope</b>
              </div>
            ) : null}
          </div>
          <ul className="cb-share-legend">
            {share.entries.map((entry, index) => (
              <li key={entry.channelId}>
                <button type="button" aria-disabled={!onFocusChannel} onMouseEnter={() => setActive(entry)} onFocus={() => setActive(entry)} onClick={() => onFocusChannel?.(entry.owned ? null : entry.channelId)}>
                  <i className={`is-series-${index % SERIES_COLORS.length}`} aria-hidden="true" />
                  <span>{entry.channelName}</span>
                  <b>{entry.observedUploads}</b>
                  <em>{percentage(entry.percentage)}</em>
                </button>
              </li>
            ))}
          </ul>
          <p className="cb-share-note">A larger slice means more uploads were observed in this window. It does not indicate quality or performance.</p>
        </>
      )}
    </section>
  );
}

function ActivityMap({
  entries,
  videos,
  total,
  complete
}: {
  entries: CompetitiveBoardEntry[];
  videos: Video[];
  total: number;
  complete: boolean;
}) {
  const first = entries[0]?.dashboard;
  const start = first ? Date.parse(first.scope.window.start) : 0;
  const end = first ? Date.parse(first.scope.window.end) : 1;
  const timezone = first?.scope.window.timezone ?? "Asia/Karachi";
  const span = Math.max(1, end - start);
  const channelIds = useMemo(() => new Set(entries.map((entry) => String(entry.channel.id))), [entries]);
  const scoped = useMemo(
    () => videos.filter((video) => video.published_at && channelIds.has(String(video.channel_id))),
    [channelIds, videos]
  );
  const [inspectedId, setInspectedId] = useState<string | null>(() => String(scoped[0]?.id ?? ""));
  const [ownedPulseEnabled, setOwnedPulseEnabled] = useState(true);
  const bloomFilterId = useId().replaceAll(":", "");
  const ownedBloomFilterId = useId().replaceAll(":", "");
  const ownedBloomGradientId = useId().replaceAll(":", "");
  const ownedBloomMaskId = useId().replaceAll(":", "");
  const initialBloomMaskId = useId().replaceAll(":", "");
  const inspected = useMemo(
    () => scoped.find((video) => String(video.id) === inspectedId) ?? scoped[0] ?? null,
    [inspectedId, scoped]
  );
  const width = 1040;
  const left = 132;
  const right = 24;
  const top = 40;
  const rowHeight = 58;
  const height = top + Math.max(1, entries.length) * rowHeight + 30;
  const longWindow = first?.scope.window.key === "7d";
  const positions = useMemo(() => entries.flatMap((entry, rowIndex) => {
    const y = top + rowIndex * rowHeight + rowHeight / 2;
    return scoped
      .filter((video) => String(video.channel_id) === String(entry.channel.id))
      .map((video, eventIndex) => {
        const published = Date.parse(video.published_at ?? "");
        const ratio = Math.max(0, Math.min(1, (published - start) / span));
        return {
          color: SERIES_COLORS[rowIndex % SERIES_COLORS.length],
          id: String(video.id),
          video,
          x: left + ratio * (width - left - right),
          y: y + ((eventIndex % 5) - 2) * 4
        };
      });
  }), [entries, scoped, span, start]);
  const selectedPosition = useMemo(
    () => positions.find((position) => position.id === String(inspected?.id ?? "")) ?? null,
    [inspected?.id, positions]
  );
  const ownedEntry = entries.find((entry) => entry.owned) ?? null;
  const ownedPulseNodes = useMemo(() => {
    if (!ownedEntry) return [];
    const ownedId = String(ownedEntry.channel.id);
    return positions
      .filter((position) => String(position.video.channel_id) === ownedId)
      .map((position) => (
        <circle key={position.id} cx={position.x} cy={position.y} r="3.7" fill={position.color} />
      ));
  }, [ownedEntry, positions]);
  const eventNodes = useMemo(() => positions.map((position) => (
    <g
      key={position.id}
      className="cb-map-event"
      data-activity-video-id={position.id}
      role="button"
      tabIndex={0}
      aria-label={`${position.video.channel_name}, ${position.video.title}, published ${clock(position.video.published_at, timezone)}, ${position.video.views ?? "unavailable"} views`}
    >
      <circle className="cb-map-event-dot" cx={position.x} cy={position.y} r="3.5" fill={position.color} />
    </g>
  )), [positions, timezone]);
  const bloomNodes = useMemo(() => positions.map((position) => (
    <circle key={position.id} cx={position.x} cy={position.y} r="3.7" fill={position.color} />
  )), [positions]);
  const bloomStdDeviation = first?.scope.window.key === "6h"
    ? 3.6
    : first?.scope.window.key === "12h"
      ? 2.8
      : first?.scope.window.key === "24h"
        ? 2.2
        : first?.scope.window.key === "48h"
          ? 1.6
          : 1;
  const ownedBloomStdDeviation = first?.scope.window.key === "6h"
    ? 3.1
    : first?.scope.window.key === "12h"
      ? 2.7
      : first?.scope.window.key === "24h"
        ? 2.2
        : first?.scope.window.key === "48h"
          ? 1.85
          : 1.5;

  function selectEvent(target: EventTarget | null) {
    if (!(target instanceof Element)) return;
    const event = target.closest<SVGGElement>("[data-activity-video-id]");
    const id = event?.dataset.activityVideoId;
    if (id) setInspectedId(id);
  }

  return (
    <section className="cb-activity-map" aria-labelledby="cb-activity-map-title" data-motion-reveal="visualization">
      <header>
        <div>
          <span>Publication evidence</span>
          <h2 id="cb-activity-map-title">Upload activity map</h2>
          <p>Every dot is a stored public upload in the loaded selected scope.</p>
        </div>
        <div className="cb-map-actions">
          {ownedEntry && ownedPulseNodes.length ? (
            <button
              type="button"
              className="cb-owned-motion-toggle"
              aria-pressed={ownedPulseEnabled}
              onClick={() => setOwnedPulseEnabled((enabled) => !enabled)}
            >
              <i aria-hidden="true" />
              {ownedEntry.channel.name} bloom loop
            </button>
          ) : null}
          <div className="cb-map-count"><strong>{formatNumber(scoped.length)}</strong><span>events displayed</span></div>
        </div>
      </header>
      <div className="cb-map-stage">
        <div className="cb-map-scroll">
          <svg
            viewBox={`0 0 ${width} ${height}`}
            role="img"
            aria-label="Observed uploads by channel and publication time"
            onPointerOver={(event) => selectEvent(event.target)}
            onFocus={(event) => selectEvent(event.target)}
            onClick={(event) => selectEvent(event.target)}
            onKeyDown={(event) => {
              if (event.key !== "Enter" && event.key !== " ") return;
              event.preventDefault();
              selectEvent(event.target);
            }}
          >
            <defs>
              <filter id={bloomFilterId} x="-10%" y="-30%" width="120%" height="160%" colorInterpolationFilters="sRGB">
                <feGaussianBlur className="cb-map-bloom-blur" in="SourceGraphic" stdDeviation={bloomStdDeviation} result="blur" />
                <feComponentTransfer in="blur" result="glow">
                  <feFuncA type="linear" slope="1.45" />
                </feComponentTransfer>
                <feMerge>
                  <feMergeNode in="glow" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
              <filter id={ownedBloomFilterId} x="-8%" y="-45%" width="116%" height="190%" colorInterpolationFilters="sRGB">
                <feGaussianBlur className="cb-map-owned-bloom-blur" in="SourceGraphic" stdDeviation={ownedBloomStdDeviation} result="ownedBlur" />
                <feComponentTransfer in="ownedBlur" result="ownedGlow">
                  <feFuncA type="linear" slope="1.7" />
                </feComponentTransfer>
                <feMerge>
                  <feMergeNode in="ownedGlow" />
                </feMerge>
              </filter>
              <linearGradient id={ownedBloomGradientId} x1="0" y1="0.22" x2="1" y2="0.78">
                <stop offset="0" stopColor="white" stopOpacity="0" />
                <stop offset="0.18" stopColor="white" stopOpacity="0.12" />
                <stop offset="0.38" stopColor="white" stopOpacity="0.76" />
                <stop offset="0.5" stopColor="white" stopOpacity="1" />
                <stop offset="0.62" stopColor="white" stopOpacity="0.76" />
                <stop offset="0.82" stopColor="white" stopOpacity="0.12" />
                <stop offset="1" stopColor="white" stopOpacity="0" />
              </linearGradient>
              <mask id={ownedBloomMaskId} x="0" y="0" width={width} height={height} maskUnits="userSpaceOnUse">
                <rect
                  className="cb-map-owned-mask-window"
                  x="-320"
                  y="0"
                  width="320"
                  height={height}
                  fill={`url(#${ownedBloomGradientId})`}
                />
              </mask>
              <mask id={initialBloomMaskId} x="0" y="0" width={width} height={height} maskUnits="userSpaceOnUse">
                <rect
                  className="cb-map-initial-mask-window"
                  x="-320"
                  y="0"
                  width="320"
                  height={height}
                  fill={`url(#${ownedBloomGradientId})`}
                />
              </mask>
            </defs>
            {[0, 0.25, 0.5, 0.75, 1].map((ratio) => {
              const x = left + ratio * (width - left - right);
              return (
                <g key={ratio} className="cb-map-axis">
                  <line x1={x} y1={top - 12} x2={x} y2={height - 20} />
                  <text x={x} y="18" textAnchor={ratio === 0 ? "start" : ratio === 1 ? "end" : "middle"}>{compactClock(start + ratio * span, timezone, longWindow)}</text>
                </g>
              );
            })}
            {entries.map((entry, rowIndex) => {
              const y = top + rowIndex * rowHeight + rowHeight / 2;
              return (
                <g key={String(entry.channel.id)} className="cb-map-lane">
                  <rect x="0" y={top + rowIndex * rowHeight} width={width} height={rowHeight} />
                  <text x="8" y={y + 4}>{entry.channel.name}</text>
                </g>
              );
            })}
            <g
              key={`events-${start}-${end}-${scoped.length}`}
              className="cb-map-events-layer"
              data-window={first?.scope.window.key ?? "24h"}
            >
              {eventNodes}
            </g>
            <g
              key={`bloom-${start}-${end}-${scoped.length}`}
              className="cb-map-event-bloom-layer"
              data-window={first?.scope.window.key ?? "24h"}
              filter={`url(#${bloomFilterId})`}
              mask={`url(#${initialBloomMaskId})`}
              aria-hidden="true"
            >
              {bloomNodes}
            </g>
            {ownedPulseEnabled && ownedPulseNodes.length ? (
              <g
                className="cb-map-owned-pulse"
                data-window={first?.scope.window.key ?? "24h"}
                filter={`url(#${ownedBloomFilterId})`}
                mask={`url(#${ownedBloomMaskId})`}
                aria-hidden="true"
              >
                {ownedPulseNodes}
              </g>
            ) : null}
            {selectedPosition ? (
              <circle
                className="cb-map-selection"
                cx={selectedPosition.x}
                cy={selectedPosition.y}
                r="5.5"
                fill={selectedPosition.color}
                aria-hidden="true"
              />
            ) : null}
          </svg>
        </div>
        <aside className="cb-event-inspector" aria-live="polite">
          {inspected ? (
            <>
              {inspected.thumbnail_url ? (
                <img src={inspected.thumbnail_url} alt="" />
              ) : <div className="cb-event-placeholder" />}
              <div>
                <span>{inspected.channel_name} · {clock(inspected.published_at, timezone)}</span>
                <strong dir="auto">{inspected.title}</strong>
                <p>{formatCompactNumber(inspected.views ?? 0)} views · {inspected.likes === null || inspected.likes === undefined ? "Likes unavailable" : `${formatCompactNumber(inspected.likes)} likes`} · {inspected.comments === null || inspected.comments === undefined ? "Comments unavailable" : `${formatCompactNumber(inspected.comments)} comments`}</p>
              </div>
              {inspected.youtube_url ? <a href={inspected.youtube_url} target="_blank" rel="noreferrer" aria-label={`Open ${inspected.title} on YouTube`}><ExternalLink aria-hidden="true" /></a> : null}
            </>
          ) : <span>No upload evidence is available for this selected scope.</span>}
        </aside>
      </div>
      <footer>
        <span>{complete ? `${formatNumber(total)} of ${formatNumber(total)} selected-scope uploads loaded.` : `${formatNumber(videos.length)} of ${formatNumber(total)} selected-scope uploads loaded; the map is explicitly partial.`}</span>
        <span>Publication times use {timezone === "Asia/Karachi" ? "PKT" : timezone}.</span>
      </footer>
    </section>
  );
}

function HeadToHead({ owned, rival }: { owned: CompetitiveBoardEntry; rival: CompetitiveBoardEntry }) {
  const labels = [owned, rival];
  const values = labels.flatMap((entry) => entry.dashboard.chart.buckets.map((bucket) => bucket.view_movement).filter((value): value is number => value !== null));
  const min = Math.min(0, ...values);
  const max = Math.max(1, ...values);
  const span = Math.max(1, max - min);
  const points = (entry: CompetitiveBoardEntry) => entry.dashboard.chart.buckets
    .map((bucket, index, rows) => bucket.view_movement === null ? null : `${(index / Math.max(1, rows.length - 1)) * 360},${90 - ((bucket.view_movement - min) / span) * 72}`)
    .filter(Boolean)
    .join(" ");
  return (
    <section className="cb-head-to-head" aria-labelledby="cb-head-to-head-title" data-motion-reveal="state">
      <header><span>Focused comparison</span><h2 id="cb-head-to-head-title">{owned.channel.name} <i>beside</i> {rival.channel.name}</h2><p>Two raw stored series on the same scale. No winner, rank, or score is assigned.</p></header>
      <div className="cb-h2h-body">
        <div className="cb-h2h-facts">
          {labels.map((entry) => {
            const state = freshness(entry);
            return <article key={String(entry.channel.id)}><ChannelIdentity entry={entry} compact /><dl><div><dt>Views added</dt><dd>{signed(entry.dashboard.summary.views_added)}</dd></div><div><dt>Uploads</dt><dd>{formatNumber(entry.dashboard.summary.uploads_observed)}</dd></div><div><dt>Comparable</dt><dd>{formatNumber(entry.dashboard.summary.videos_with_comparable_observations)}</dd></div><div><dt>Freshness</dt><dd className={`is-${state.tone}`}>{state.label}</dd></div></dl></article>;
          })}
        </div>
        <div className="cb-h2h-chart">
          <svg viewBox="0 0 360 104" role="img" aria-label={`Stored view movement for ${owned.channel.name} and ${rival.channel.name}`} preserveAspectRatio="none">
            <line x1="0" y1="90" x2="360" y2="90" />
            {labels.map((entry, index) => <polyline key={String(entry.channel.id)} points={points(entry)} stroke={SERIES_COLORS[index]} />)}
          </svg>
          <div>{labels.map((entry, index) => <span key={String(entry.channel.id)}><i className={`is-series-${index}`} />{entry.channel.name}</span>)}</div>
        </div>
      </div>
    </section>
  );
}

type LeaderboardMode = "movement" | "uploads";

const LEADERBOARD_RANKS = ["First", "Second", "Third", "Fourth", "Fifth"] as const;

function rankLabel(rank: number): string {
  return LEADERBOARD_RANKS[rank - 1] ?? `Rank ${rank}`;
}

function RawLeaderboard({ entries }: { entries: CompetitiveBoardEntry[] }) {
  const [mode, setMode] = useState<LeaderboardMode>("uploads");
  const [showAll, setShowAll] = useState(false);
  const ranked = useMemo(() => entries
    .flatMap((entry) => {
      const value = mode === "movement"
        ? entry.dashboard.summary.views_added
        : entry.dashboard.summary.uploads_observed;
      return value === null ? [] : [{ entry, value }];
    })
    .sort((left, right) => right.value - left.value
      || left.entry.channel.name.localeCompare(right.entry.channel.name))
    .map((item, index) => ({ ...item, rank: index + 1 })), [entries, mode]);
  const first = entries[0]?.dashboard;
  const metricLabel = mode === "movement" ? "stored view movement" : "observed uploads";
  const ownedRank = ranked.findIndex(({ entry }) => entry.owned);
  const ownedOutsideTopFive = ownedRank >= 5 ? ranked[ownedRank] : null;
  const displayed = showAll
    ? ranked
    : [...ranked.slice(0, 5), ...(ownedOutsideTopFive ? [ownedOutsideTopFive] : [])];

  function selectMode(nextMode: LeaderboardMode) {
    setMode(nextMode);
    setShowAll(false);
  }

  return (
    <section className="cb-leaderboard" aria-labelledby="cb-leaderboard-title" data-motion-reveal="section">
      <header>
        <div>
          <span>Selected-window ordering</span>
          <h2 id="cb-leaderboard-title">Top channels by raw evidence</h2>
          <p>{first?.scope.window.label ?? "Selected window"} · ordered only by {metricLabel}; no composite score.</p>
        </div>
        <div className="cb-leaderboard-tabs" role="group" aria-label="Leaderboard metric">
          <button type="button" aria-pressed={mode === "uploads"} onClick={() => selectMode("uploads")}>Upload quantity</button>
          <button type="button" aria-pressed={mode === "movement"} onClick={() => selectMode("movement")}>View movement</button>
        </div>
      </header>
      {displayed.length ? (
        <ol key={`${mode}-${showAll ? "all" : "top"}`} className="cb-leaderboard-list" aria-live="polite">
          {displayed.map(({ entry, value, rank }, index) => (
            <li
              key={String(entry.channel.id)}
              className={`is-rank-${rank <= 3 ? rank : "other"}${entry.owned && rank > 5 ? " is-owned-anchor" : ""}`}
              style={{ "--cb-rank-index": index } as CSSProperties}
            >
              <div className="cb-rank-marker" aria-label={`${rankLabel(rank)} place`}>
                <b>{rank}</b>
                <span>{rankLabel(rank)}</span>
              </div>
              <ChannelIdentity entry={entry} compact />
              <div className="cb-rank-value">
                <strong>{mode === "movement" ? signed(value) : formatNumber(value)}</strong>
                <span>{mode === "movement" ? "views added between stored observations" : "uploads observed in this window"}</span>
              </div>
            </li>
          ))}
        </ol>
      ) : (
        <div className="cb-leaderboard-empty">No comparable stored values are available for this selected scope.</div>
      )}
      <footer>
        <div>
          {ownedOutsideTopFive && !showAll ? <span>{ownedOutsideTopFive.entry.channel.name} is included separately at its actual rank.</span> : null}
          {ranked.length > 5 ? (
            <button type="button" className="cb-leaderboard-expand" aria-expanded={showAll} onClick={() => setShowAll((expanded) => !expanded)}>
              {showAll ? "Show Top 5" : `Show all ${ranked.length} loaded channels`}
            </button>
          ) : <span>{ranked.length} channel{ranked.length === 1 ? "" : "s"} in the loaded scope.</span>}
        </div>
        <p>Position reflects this selected raw metric only. It is not a performance, quality, or editorial recommendation.</p>
      </footer>
    </section>
  );
}

function CompetitorLane({
  entry,
  videos,
  selected,
  baselineAvailable,
  onSelect
}: {
  entry: CompetitiveBoardEntry;
  videos: Video[];
  selected: boolean;
  baselineAvailable: boolean;
  onSelect?: () => void;
}) {
  const state = freshness(entry);
  const recent = videos.filter((video) => String(video.channel_id) === String(entry.channel.id)).slice(0, 2);
  return (
    <article className={`cb-competitor-lane${selected ? " is-selected" : ""}`}>
      <div className="cb-lane-channel">
        <ChannelIdentity entry={entry} />
        {onSelect ? <button type="button" onClick={onSelect}>{selected ? (baselineAvailable ? "Focused with baseline" : "Focused rival") : (baselineAvailable ? "Focus beside GNN" : "Focus rival")}<ArrowRight aria-hidden="true" /></button> : null}
      </div>
      <dl className="cb-lane-metrics">
        <div><dt>Views added</dt><dd>{signed(entry.dashboard.summary.views_added)}</dd><span>stored differences</span></div>
        <div><dt>Uploads observed</dt><dd>{formatNumber(entry.dashboard.summary.uploads_observed)}</dd><span>{entry.dashboard.scope.window.label.toLowerCase()}</span></div>
        <div><dt>Comparable videos</dt><dd>{formatNumber(entry.dashboard.summary.videos_with_comparable_observations)}</dd><span>two or more observations</span></div>
        <div><dt>Freshness</dt><dd className={`is-${state.tone}`}>{state.label}</dd><span>{clock(entry.dashboard.summary.last_successful_stored_refresh, entry.dashboard.scope.window.timezone)}</span></div>
      </dl>
      <div className="cb-lane-movement"><span>Stored movement</span><Sparkline dashboard={entry.dashboard} label={`${entry.channel.name} stored view movement`} /></div>
      <div className="cb-lane-activity">
        <span>Latest activity</span>
        {recent.map((video) => <Link href={`/videos/${encodeURIComponent(String(video.id))}`} key={String(video.id)}>{video.thumbnail_url ? <img src={video.thumbnail_url} alt="" /> : <i /> }<b dir="auto">{video.title}</b><small>{clock(video.published_at, entry.dashboard.scope.window.timezone)}</small></Link>)}
        {!recent.length ? <em>No stored uploads in this window.</em> : null}
      </div>
    </article>
  );
}

export function CompetitiveBoard({
  ownedEntry,
  competitorEntries,
  selectedRivalId,
  advancedComparisonsEnabled,
  activityVideos,
  activityTotal,
  activityComplete,
  expectedScopeChannelIds
}: {
  ownedEntry: CompetitiveBoardEntry | null;
  competitorEntries: CompetitiveBoardEntry[];
  selectedRivalId: string | null;
  advancedComparisonsEnabled: boolean;
  activityVideos: Video[];
  activityTotal: number;
  activityComplete: boolean;
  expectedScopeChannelIds: string[];
}) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const selectedRival = competitorEntries.find((entry) => String(entry.channel.id) === selectedRivalId) ?? null;
  const visibleCompetitors = selectedRival ? [selectedRival] : competitorEntries;
  const scopedEntries = [...(ownedEntry ? [ownedEntry] : []), ...visibleCompetitors];
  const first = scopedEntries[0]?.dashboard;

  function focusRival(channelId: string | null) {
    const query = new URLSearchParams(searchParams.toString());
    if (channelId) query.set("rival", channelId); else query.delete("rival");
    query.delete("cursor");
    router.push(`/competitors?${query.toString()}`);
  }

  function autoSubmit(event: ChangeEvent<HTMLSelectElement>) {
    event.currentTarget.form?.requestSubmit();
  }

  if (!first) return null;

  return (
    <div className="competitive-board-page">
      <header className="cb-hero" data-motion-reveal="header">
        <div><span>Public competitor intelligence</span><h1>Competitive board</h1><p>See the owned newsroom beside each monitored rival through stored uploads, public counts, and observation movement.</p></div>
        <Link href="/settings" className="button button--secondary"><Settings2 aria-hidden="true" />Manage channels<ArrowRight aria-hidden="true" /></Link>
      </header>

      <form className="cb-controls" action="/competitors" method="get" aria-label="Competitive board controls" data-motion-reveal="controls">
        <label><span>Time window</span><select name="window" defaultValue={first.scope.window.key} onChange={autoSubmit}><option value="6h">Last 6 hours</option><option value="12h">Last 12 hours</option><option value="24h">Last 24 hours</option><option value="48h">Last 48 hours</option><option value="7d">Last 7 days</option></select></label>
        {advancedComparisonsEnabled ? (
          <label className="is-wide"><span>Head-to-head focus</span><select name="rival" defaultValue={selectedRivalId ?? ""} onChange={autoSubmit}><option value="">All monitored rivals</option>{competitorEntries.map((entry) => <option key={String(entry.channel.id)} value={String(entry.channel.id)}>GNN beside {entry.channel.name}</option>)}</select></label>
        ) : (
          <div className="is-wide cb-controls-scope"><Database aria-hidden="true" /><span><b>All monitored rivals</b><small>Ranked and head-to-head comparisons require external approval</small></span></div>
        )}
        <label><span>Collection state</span><select name="scope_freshness" defaultValue={first.scope.freshness} onChange={autoSubmit}><option value="all">All evidence</option><option value="fresh">Fresh only</option><option value="attention">Needs attention</option></select></label>
        <div><Activity aria-hidden="true" /><span><b>{first.scope.window.label}</b><small>{first.data_mode === "demo" ? "Synthetic demo data" : "YouTube public data"} · {first.scope.window.timezone}</small></span></div>
      </form>

      {ownedEntry ? (
        <section className="cb-baseline" aria-labelledby="cb-baseline-title" data-motion-reveal="summary">
          <div><span>Owned newsroom baseline</span><h2 id="cb-baseline-title">GNN baseline</h2></div>
          <ChannelIdentity entry={ownedEntry} />
          <dl data-motion-stagger="metrics"><div><dt>Views added</dt><dd>{signed(ownedEntry.dashboard.summary.views_added)}</dd></div><div><dt>Uploads observed</dt><dd>{formatNumber(ownedEntry.dashboard.summary.uploads_observed)}</dd></div><div><dt>Comparable videos</dt><dd>{formatNumber(ownedEntry.dashboard.summary.videos_with_comparable_observations)}</dd></div><div><dt>Freshness</dt><dd className={`is-${freshness(ownedEntry).tone}`}>{freshness(ownedEntry).label}</dd></div></dl>
          <div><span>Stored movement</span><Sparkline dashboard={ownedEntry.dashboard} label="GNN stored view movement" /></div>
        </section>
      ) : null}

      <div className="cb-signature-grid">
        <ActivityMap entries={scopedEntries} videos={activityVideos} total={activityTotal} complete={activityComplete} />
        <UploadShareDonut entries={scopedEntries} expectedChannelIds={expectedScopeChannelIds} windowKey={first.scope.window.key} windowLabel={first.scope.window.label} onFocusChannel={advancedComparisonsEnabled ? focusRival : undefined} />
      </div>

      {advancedComparisonsEnabled ? (
        <>
          {ownedEntry && selectedRival ? <HeadToHead key={String(selectedRival.channel.id)} owned={ownedEntry} rival={selectedRival} /> : (
            <section className="cb-focus-invitation" aria-label="Head-to-head mode" data-motion-reveal="state">
              <div><span>Head-to-head mode</span><h2>Put GNN beside one rival</h2><p>Focus the activity map, upload share, and raw movement evidence on two channels without declaring a winner.</p></div>
              <div>{competitorEntries.map((entry) => <button type="button" key={String(entry.channel.id)} onClick={() => focusRival(String(entry.channel.id))}>{entry.channel.name}<ArrowRight aria-hidden="true" /></button>)}</div>
            </section>
          )}
          <RawLeaderboard entries={scopedEntries} />
        </>
      ) : (
        <section className="cb-focus-invitation" aria-label="Advanced competitive comparisons" data-motion-reveal="state">
          <div><span>Advanced comparisons</span><h2>Raw evidence remains available</h2><p>Head-to-head view comparisons and ranked leaderboards stay locked until the required external YouTube approval is recorded.</p></div>
          <Link href="/settings/compliance" className="button button--secondary">Review policy status<ArrowRight aria-hidden="true" /></Link>
        </section>
      )}

      <section className="cb-lanes" aria-labelledby="cb-lanes-title" data-motion-reveal="section">
        <header><div><span>Channel-led investigation</span><h2 id="cb-lanes-title">Competitor lanes</h2><p>Each lane keeps scale, movement, freshness, and latest activity together for one monitored rival.</p></div><strong>{visibleCompetitors.length} rival{visibleCompetitors.length === 1 ? "" : "s"} in view</strong></header>
        <div data-motion-stagger="lanes">{visibleCompetitors.map((entry) => <CompetitorLane key={String(entry.channel.id)} entry={entry} videos={activityVideos} selected={String(entry.channel.id) === selectedRivalId} baselineAvailable={Boolean(ownedEntry)} onSelect={advancedComparisonsEnabled ? () => focusRival(String(entry.channel.id)) : undefined} />)}</div>
      </section>

      <aside className="cb-provenance"><Database aria-hidden="true" /><div><strong>Raw-only competitive evidence</strong><p>{first.source_notice} Upload share is observed channel uploads divided by the complete selected-scope upload total.{advancedComparisonsEnabled ? " The Top 3 is a reversible sort of one displayed raw metric; no composite score, inferred category, or recommendation is produced." : " Ranked and head-to-head comparison modes remain disabled pending external approval."}</p></div></aside>
    </div>
  );
}
