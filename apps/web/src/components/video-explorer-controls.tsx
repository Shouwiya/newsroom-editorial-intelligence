"use client";

import { Check, ChevronDown, Filter, Info, Search, X } from "lucide-react";
import { useMemo, useState, useSyncExternalStore } from "react";
import type { ChannelSummary } from "@/lib/types";
import {
  VIDEO_SORTS,
  VIDEO_SORT_PREFERENCE_COOKIE,
  VIDEO_WINDOWS,
  VIDEO_WINDOW_PREFERENCE_COOKIE,
  rememberVideoExplorerPreference,
  type VideoSort
} from "@/lib/video-explorer";

const DERIVED_LOCK_REASON =
  "Unavailable until advanced derived intelligence is authorized.";
const GUIDE_DISMISSED_KEY = "gnn.video-explorer.guide-dismissed.v1";
const GUIDE_CHANGED_EVENT = "gnn-video-explorer-guide-changed";
const FILTERS_OPEN_KEY = "gnn.video-explorer.more-filters.v1";
const FILTERS_OPEN_CHANGED_EVENT = "gnn-video-explorer-more-filters-changed";

function subscribeGuide(callback: () => void) {
  window.addEventListener(GUIDE_CHANGED_EVENT, callback);
  return () => window.removeEventListener(GUIDE_CHANGED_EVENT, callback);
}

function guideDismissedSnapshot() {
  try {
    return window.localStorage.getItem(GUIDE_DISMISSED_KEY) === "true";
  } catch {
    return false;
  }
}

function subscribeFiltersOpen(callback: () => void) {
  window.addEventListener(FILTERS_OPEN_CHANGED_EVENT, callback);
  return () =>
    window.removeEventListener(FILTERS_OPEN_CHANGED_EVENT, callback);
}

function filtersOpenSnapshot(): "open" | "closed" | "unset" {
  try {
    const value = window.localStorage.getItem(FILTERS_OPEN_KEY);
    return value === "open" || value === "closed" ? value : "unset";
  } catch {
    return "unset";
  }
}

export interface ActiveVideoFilter {
  key: string;
  label: string;
  href: string;
}

export function VideoExplorerGuide() {
  const dismissed = useSyncExternalStore(
    subscribeGuide,
    guideDismissedSnapshot,
    () => false
  );

  if (dismissed) return null;
  return (
    <details className="video-explorer-guide">
      <summary role="button">
        <Info aria-hidden="true" />
        How to use Video Explorer
        <ChevronDown aria-hidden="true" />
      </summary>
      <div className="video-explorer-guide__body">
        <ol>
          <li>
            Choose the <strong>Published within</strong> period. It filters by
            the original YouTube publication time in Asia/Karachi.
          </li>
          <li>
            Search <strong>Channel</strong> and choose one or several monitored
            channels.
          </li>
          <li>
            Use <strong>Sort by</strong> or a sortable table header to order
            current totals or raw measured change.
          </li>
          <li>
            Open a video to inspect the stored public observations behind its
            current values and changes.
          </li>
          <li>
            Remember: current views are lifetime totals, not views gained during
            the selected publication window.
          </li>
        </ol>
        <p>
          Open <strong>More filters</strong> for format comparison, custom dates,
          and page size. Use <strong>Columns</strong> for optional raw metrics.
          The URL records the active view.
        </p>
        <p>
          Views gained and observation-window pace compare valid stored public
          observations. Negative changes are labelled as source corrections.
        </p>
        <button
          className="button button--quiet"
          type="button"
          onClick={() => {
            try {
              window.localStorage.setItem(GUIDE_DISMISSED_KEY, "true");
              window.dispatchEvent(new Event(GUIDE_CHANGED_EVENT));
            } catch {
              // The disclosure remains usable when browser storage is unavailable.
            }
          }}
        >
          <Check aria-hidden="true" />
          Got it
        </button>
      </div>
    </details>
  );
}

export function VideoExplorerControls({
  search,
  window: publishedWindow,
  publishedFrom,
  publishedTo,
  channels,
  selectedChannels,
  format,
  eventType,
  eventState,
  eventTypeSource,
  compareFormats,
  sort,
  limit,
  topic,
  derivedEnabled,
  activeFilters = [],
  moreFilterCount = activeFilters.length
}: {
  search: string;
  window: string;
  publishedFrom: string;
  publishedTo: string;
  channels: ChannelSummary[];
  selectedChannels: string[];
  format: string;
  eventType: string;
  eventState: string;
  eventTypeSource: string;
  compareFormats: boolean;
  sort: VideoSort;
  limit: number;
  topic?: string;
  derivedEnabled: boolean;
  activeFilters?: ActiveVideoFilter[];
  moreFilterCount?: number;
}) {
  const [activeWindow, setActiveWindow] = useState(publishedWindow);
  const [channelSearch, setChannelSearch] = useState("");
  const [selected, setSelected] = useState(() => new Set(selectedChannels));
  const [activeFormat, setActiveFormat] = useState(format);
  const [compare, setCompare] = useState(compareFormats);
  const [activeSort, setActiveSort] = useState<VideoSort>(sort);
  const storedFiltersOpen = useSyncExternalStore(
    subscribeFiltersOpen,
    filtersOpenSnapshot,
    () => "unset"
  );
  const [filtersOpenOverride, setFiltersOpenOverride] = useState<boolean | null>(
    null
  );
  const filtersOpen =
    filtersOpenOverride ?? storedFiltersOpen === "open";
  const rememberFiltersOpen = (open: boolean) => {
    setFiltersOpenOverride(open);
    try {
      window.localStorage.setItem(FILTERS_OPEN_KEY, open ? "open" : "closed");
      window.dispatchEvent(new Event(FILTERS_OPEN_CHANGED_EVENT));
    } catch {
      // Browser storage is an enhancement, not a requirement.
    }
  };
  const visibleChannels = useMemo(() => {
    const query = channelSearch.trim().toLocaleLowerCase();
    if (!query) return channels;
    return channels.filter((channel) =>
      `${channel.name} ${channel.handle ?? ""}`.toLocaleLowerCase().includes(query)
    );
  }, [channelSearch, channels]);

  const toggleChannel = (id: string, checked: boolean) => {
    setSelected((current) => {
      const next = new Set(current);
      if (checked) next.add(id);
      else next.delete(id);
      return next;
    });
  };

  return (
    <>
      <form className="video-filters video-filters--compact" action="/videos" method="get" role="search">
        {topic ? <input type="hidden" name="topic" value={topic} /> : null}
        {selected.size ? (
          <input type="hidden" name="channels" value={[...selected].join(",")} />
        ) : null}
        <div className="video-filters__primary">
          <label className="search-field">
            <span className="sr-only">Search monitored videos</span>
            <Search aria-hidden="true" />
            <input
              type="search"
              name="q"
              defaultValue={search}
              placeholder="Search videos"
            />
          </label>

          <label className="select-field">
            <span>Published within</span>
            <select
              name="window"
              value={activeWindow}
              onChange={(event) => {
                setActiveWindow(event.target.value);
                if (event.target.value !== "custom") {
                  rememberVideoExplorerPreference(
                    VIDEO_WINDOW_PREFERENCE_COOKIE,
                    event.target.value
                  );
                }
                if (event.target.value === "custom") rememberFiltersOpen(true);
              }}
            >
              {VIDEO_WINDOWS.map((option) => (
                <option key={option.value || "any"} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>

          <details className="channel-picker">
            <summary>
              <span>Channel</span>
              <strong>
                {selected.size === 0
                  ? "All active monitored channels"
                  : `${selected.size} selected`}
              </strong>
            </summary>
            <div className="channel-picker__panel">
              <label className="channel-picker__search">
                <Search aria-hidden="true" />
                <span className="sr-only">Search channels</span>
                <input
                  type="search"
                  value={channelSearch}
                  onChange={(event) => setChannelSearch(event.target.value)}
                  placeholder="Search channels"
                />
              </label>
              <button
                className="channel-picker__all"
                type="button"
                onClick={() => setSelected(new Set())}
                aria-pressed={selected.size === 0}
              >
                All active monitored channels
              </button>
              <div className="channel-picker__options">
                {visibleChannels.map((channel) => {
                  const id = String(channel.id);
                  return (
                    <label key={id}>
                      <input
                        type="checkbox"
                        checked={selected.has(id)}
                        onChange={(event) => toggleChannel(id, event.target.checked)}
                      />
                      <span>
                        {channel.name}
                        {channel.handle ? <small>{channel.handle}</small> : null}
                      </span>
                    </label>
                  );
                })}
                {visibleChannels.length === 0 ? (
                  <p>No monitored channels match that search.</p>
                ) : null}
              </div>
            </div>
          </details>

          <label className="select-field video-sort-field">
            <span>Sort by</span>
            <select
              name="sort"
              value={activeSort}
              aria-describedby={!derivedEnabled ? "derived-sort-lock-reason" : undefined}
              onChange={(event) => {
                const value = event.target.value as VideoSort;
                setActiveSort(value);
                rememberVideoExplorerPreference(VIDEO_SORT_PREFERENCE_COOKIE, value);
              }}
            >
              {VIDEO_SORTS.map((option) => {
                const locked =
                  "derived" in option && option.derived && !derivedEnabled;
                return (
                  <option
                    key={option.value}
                    value={option.value}
                    disabled={locked}
                    title={locked ? DERIVED_LOCK_REASON : undefined}
                  >
                    {option.label}
                    {locked ? " — unavailable" : ""}
                  </option>
                );
              })}
            </select>
          </label>

          <details
            className="more-video-filters"
            open={filtersOpen}
            onToggle={(event) => {
              const open = (event.currentTarget as HTMLDetailsElement).open;
              rememberFiltersOpen(open);
            }}
          >
            <summary className="button button--secondary" role="button">
              <Filter aria-hidden="true" />
              More filters
              {moreFilterCount ? (
                <span className="filter-count">
                  ({moreFilterCount} active)
                </span>
              ) : null}
            </summary>
            <div className="more-video-filters__panel">
              {activeWindow === "custom" ? (
                <div className="custom-date-range" aria-label="Custom publication date range">
                  <label>
                    <span>From date</span>
                    <input
                      type="date"
                      name="published_from"
                      defaultValue={publishedFrom}
                      required
                    />
                  </label>
                  <label>
                    <span>Through date</span>
                    <input
                      type="date"
                      name="published_to"
                      defaultValue={publishedTo}
                      required
                    />
                  </label>
                  <small>Dates are interpreted in Asia/Karachi.</small>
                </div>
              ) : null}

              <fieldset className="format-controls">
                <legend>Format</legend>
                <div className="segmented-control">
                  {([
                    ["", "All"],
                    ["standard", "Standard"],
                    ["short", "Shorts"],
                    ["livestream", "All livestreams"],
                    ["upcoming_livestream", "Upcoming"],
                    ["live_now", "Live now"],
                    ["completed_livestream", "Completed livestreams"],
                    ["premiere", "Premieres"],
                    ["live_event_unconfirmed", "Type unconfirmed"]
                  ] as const).map(([value, label]) => (
                    <label key={label}>
                      <input
                        type="radio"
                        name="format"
                        value={value}
                        checked={activeFormat === value}
                        onChange={() => {
                          setActiveFormat(value);
                          if (value) setCompare(false);
                        }}
                      />
                      <span>{label}</span>
                    </label>
                  ))}
                </div>
                <label className="compare-toggle">
                  <input
                    type="checkbox"
                    name="compare"
                    value="1"
                    checked={compare}
                    onChange={(event) => {
                      setCompare(event.target.checked);
                      if (event.target.checked) setActiveFormat("");
                    }}
                  />
                  <span>Compare formats</span>
                </label>
              </fieldset>

              <div className="field-grid event-filter-grid">
                <label className="select-field">
                  <span>Event type</span>
                  <select name="event_type" defaultValue={eventType}>
                    <option value="">All event types</option>
                    <option value="standard">Standard</option>
                    <option value="short">Short</option>
                    <option value="livestream">Livestream</option>
                    <option value="premiere">Premiere</option>
                    <option value="live_event_unconfirmed">
                      Live event — type unconfirmed
                    </option>
                  </select>
                </label>
                <label className="select-field">
                  <span>Event state</span>
                  <select name="event_state" defaultValue={eventState}>
                    <option value="">All event states</option>
                    <option value="not_applicable">Not applicable</option>
                    <option value="upcoming">Upcoming</option>
                    <option value="in_progress">In progress</option>
                    <option value="completed">Completed</option>
                  </select>
                </label>
                <label className="select-field">
                  <span>Type confidence/source</span>
                  <select
                    name="event_type_source"
                    defaultValue={eventTypeSource}
                  >
                    <option value="">All confidence states</option>
                    <option value="api_confirmed">API confirmed</option>
                    <option value="admin_confirmed">Admin confirmed</option>
                    <option value="inferred">Inferred</option>
                    <option value="unconfirmed">Unconfirmed</option>
                  </select>
                </label>
              </div>

              <label className="select-field page-size-filter">
                <span>Rows per page</span>
                <select name="limit" defaultValue={String(limit)}>
                  <option value="25">25</option>
                  <option value="50">50</option>
                  <option value="100">100</option>
                </select>
              </label>

              {!derivedEnabled ? (
                <p className="filter-limitation" id="derived-sort-lock-reason">
                  {DERIVED_LOCK_REASON} Missing derived values are not treated as zero.
                </p>
              ) : null}
            </div>
          </details>

          <button className="button video-filter-submit" type="submit">
            Apply
          </button>
        </div>
      </form>

      {activeFilters.length ? (
        <nav className="active-video-filters" aria-label="Active video filters">
          <span>Active filters</span>
          <div>
            {activeFilters.map((filter) => (
              <a key={filter.key} href={filter.href} className="active-filter-link">
                {filter.label}
                <X aria-hidden="true" />
                <span className="sr-only">Remove {filter.label}</span>
              </a>
            ))}
          </div>
          {/* A document navigation reliably resets same-route URL state in this app. */}
          {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
          <a className="clear-video-filters" href="/videos">
            Reset filters
          </a>
        </nav>
      ) : null}
    </>
  );
}
