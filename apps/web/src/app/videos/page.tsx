import type { Metadata } from "next";
import { cookies } from "next/headers";
import { Download, Info } from "lucide-react";
import {
  VideoExplorerControls,
  VideoExplorerGuide,
  type ActiveVideoFilter
} from "@/components/video-explorer-controls";
import { VideoExplorerPagination } from "@/components/video-explorer-pagination";
import { VideoExplorerTable } from "@/components/video-explorer-table";
import { apiGet, collectionFromPayload, type ApiResult } from "@/lib/api";
import { getSearchValue } from "@/lib/format";
import type {
  ApiCollection,
  AppSettings,
  ChannelSummary,
  Video
} from "@/lib/types";
import { youtubeDerivedAnalyticsApproved } from "@/lib/youtube-policy";
import {
  DERIVED_SORT_FIELDS,
  DEFAULT_VIDEO_SORT,
  DEFAULT_VIDEO_WINDOW,
  VIDEO_SORTS,
  VIDEO_SORT_PREFERENCE_COOKIE,
  VIDEO_WINDOW_PREFERENCE_COOKIE,
  normalizeVideoSort,
  normalizeVideoWindow,
  videoExplorerHref,
  videoSortLabel,
  videoWindowLabel,
  type VideoSort
} from "@/lib/video-explorer";
import {
  ActionLink,
  DataScope,
  PageHeader,
  OperationalStrip,
  ResourceBoundary,
  Section
} from "@/components/ui";

export const metadata: Metadata = { title: "Video explorer" };

type SearchParams = Record<string, string | string[] | undefined>;
type VideoResult = ApiResult<ApiCollection<Video> | Video[]>;
type SortCapabilities = NonNullable<ApiCollection<Video>["sort_capabilities"]>;

interface LoadedVideoResults {
  combined: VideoResult | null;
  standard: VideoResult | null;
  livestream: VideoResult | null;
  shorts: VideoResult | null;
}

const CURSOR_KEYS = [
  "cursor",
  "standard_cursor",
  "livestream_cursor",
  "short_cursor"
];

function selectedChannelIds(params: SearchParams): string[] {
  const raw = params.channels;
  const values = Array.isArray(raw) ? raw : raw ? [raw] : [];
  return [
    ...new Set(
      values
        .flatMap((value) => value.split(","))
        .map((value) => value.trim())
        .filter(Boolean)
    )
  ];
}

function pageSize(params: SearchParams): 25 | 50 | 100 {
  const value = Number(getSearchValue(params, "limit"));
  return value === 25 || value === 100 ? value : 50;
}

function dateInputValue(value: string): string {
  return /^\d{4}-\d{2}-\d{2}/.test(value) ? value.slice(0, 10) : "";
}

function formatSummary(
  format: string,
  compare: boolean,
  includesShorts = false
): string {
  if (compare) {
    return includesShorts
      ? "Standard, livestreams, and Shorts compared"
      : "Standard and livestreams compared";
  }
  const labels: Record<string, string> = {
    standard: "Standard only",
    short: "Shorts only",
    livestream: "All livestreams",
    upcoming_livestream: "Upcoming livestreams only",
    live_now: "Live now only",
    completed_livestream: "Completed livestreams only",
    premiere: "Premieres only"
  };
  return labels[format] ?? "All formats";
}

function channelSummary(ids: string[], channels: ChannelSummary[]): string {
  if (!ids.length) return "All active monitored channels";
  const names = ids.map(
    (id) => channels.find((channel) => String(channel.id) === id)?.name ?? id
  );
  if (names.length <= 2) return names.join(" and ");
  return `${names.length} channels`;
}

async function savedVideoExplorerPreferences(): Promise<{
  window?: string;
  sort?: string;
}> {
  try {
    const store = await cookies();
    return {
      window: store.get(VIDEO_WINDOW_PREFERENCE_COOKIE)?.value,
      sort: store.get(VIDEO_SORT_PREFERENCE_COOKIE)?.value
    };
  } catch {
    // Unit rendering and non-request contexts use the product defaults.
    return {};
  }
}

function activeFilterLinks(
  params: SearchParams,
  {
    search,
    selectedChannels,
    channels,
    format,
    eventType,
    eventState,
    eventTypeSource,
    compareFormats,
    limit,
    topic
  }: {
    search: string;
    selectedChannels: string[];
    channels: ChannelSummary[];
    format: string;
    eventType: string;
    eventState: string;
    eventTypeSource: string;
    compareFormats: boolean;
    limit: number;
    topic: string;
  }
): ActiveVideoFilter[] {
  const filters: ActiveVideoFilter[] = [];
  const remove = (updates: Record<string, string | null>) =>
    videoExplorerHref(params, updates, CURSOR_KEYS);
  if (search) {
    filters.push({
      key: "search",
      label: `Search: “${search}”`,
      href: remove({ q: null })
    });
  }
  if (selectedChannels.length) {
    filters.push({
      key: "channels",
      label: `Channels: ${channelSummary(selectedChannels, channels)}`,
      href: remove({ channels: null })
    });
  }
  if (format) {
    filters.push({
      key: "format",
      label: `Format: ${formatSummary(format, false)}`,
      href: remove({ format: null })
    });
  }
  if (eventType) {
    filters.push({
      key: "event_type",
      label: `Event type: ${eventType.replaceAll("_", " ")}`,
      href: remove({ event_type: null })
    });
  }
  if (eventState) {
    filters.push({
      key: "event_state",
      label: `Event state: ${eventState.replaceAll("_", " ")}`,
      href: remove({ event_state: null })
    });
  }
  if (eventTypeSource) {
    filters.push({
      key: "event_type_source",
      label: `Type source: ${eventTypeSource.replaceAll("_", " ")}`,
      href: remove({ event_type_source: null })
    });
  }
  if (compareFormats) {
    filters.push({
      key: "compare",
      label: "Comparing formats",
      href: remove({ compare: null })
    });
  }
  if (limit !== 50) {
    filters.push({
      key: "limit",
      label: `${limit} rows per page`,
      href: remove({ limit: null })
    });
  }
  if (topic) {
    filters.push({
      key: "topic",
      label: `Topic: ${topic}`,
      href: remove({ topic: null })
    });
  }
  return filters;
}

function queryString(query: Record<string, string>): string {
  return new URLSearchParams(query).toString();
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

function formatPktTimestamp(value: string): string | null {
  const parsed = new Date(value);
  if (!Number.isFinite(parsed.getTime())) return null;
  return `${new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Karachi",
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: true
  }).format(parsed)} PKT`;
}

function successfulResults(results: LoadedVideoResults): VideoResult[] {
  return [
    results.combined,
    results.standard,
    results.livestream,
    results.shorts
  ].filter((result): result is VideoResult => result?.ok === true);
}

function sortCapabilitiesFrom(
  results: LoadedVideoResults
): SortCapabilities | null {
  for (const result of successfulResults(results)) {
    if (!result.ok) continue;
    const capabilities = collectionFromPayload(result.data).sort_capabilities;
    if (capabilities && Object.keys(capabilities).length) return capabilities;
  }
  return null;
}

function derivedAvailability(
  capabilities: SortCapabilities | null,
  settingsFallback: boolean
): boolean {
  if (!capabilities) return settingsFallback;
  const relevant = Object.entries(capabilities).filter(([sort]) =>
    DERIVED_SORT_FIELDS.has(sort.replace(/^-/, ""))
  );
  return relevant.length > 0 && relevant.every(([, value]) => value.available === true);
}

function requestedSortAvailable(
  capabilities: SortCapabilities | null,
  sort: VideoSort,
  settingsFallback: boolean
): boolean {
  if (!capabilities) return settingsFallback;
  return capabilities[sort]?.available === true;
}

function includesConflict(results: LoadedVideoResults): boolean {
  return [
    results.combined,
    results.standard,
    results.livestream,
    results.shorts
  ].some((result) => result?.ok === false && result.status === 409);
}

export default async function VideosPage({
  searchParams
}: {
  searchParams: Promise<SearchParams>;
}) {
  const params = await searchParams;
  const [settingsResult, channelsResult, preferences] = await Promise.all([
    apiGet<AppSettings>("/settings"),
    apiGet<ApiCollection<ChannelSummary> | ChannelSummary[]>("/channels", {
      limit: 200
    }),
    savedVideoExplorerPreferences()
  ]);
  const channels = channelsResult.ok
    ? collectionFromPayload(channelsResult.data).items
    : [];
  const settingsDerivedFallback =
    settingsResult.ok && youtubeDerivedAnalyticsApproved(settingsResult.data);

  const selectedChannels = selectedChannelIds(params);
  const defaultActiveChannels = channels
    .filter((channel) => channel.active !== false)
    .map((channel) => String(channel.id));
  const requestedWindow = Object.hasOwn(params, "window")
    ? getSearchValue(params, "window")
    : preferences.window;
  const window = normalizeVideoWindow(requestedWindow, DEFAULT_VIDEO_WINDOW);
  const publishedFrom = getSearchValue(params, "published_from");
  const publishedTo = getSearchValue(params, "published_to");
  const format = settingsDerivedFallback ? getSearchValue(params, "format") : "";
  const eventType = settingsDerivedFallback ? getSearchValue(params, "event_type") : "";
  const eventState = getSearchValue(params, "event_state");
  const eventTypeSource = settingsDerivedFallback
    ? getSearchValue(params, "event_type_source")
    : "";
  const compareFormats =
    settingsDerivedFallback && getSearchValue(params, "compare") === "1";
  const limit = pageSize(params);
  const preferredSort = Object.hasOwn(params, "sort")
    ? getSearchValue(params, "sort")
    : preferences.sort;
  const requestedSort = normalizeVideoSort(preferredSort, true);
  const requestedDerived = DERIVED_SORT_FIELDS.has(
    requestedSort.replace(/^-/, "")
  );
  let sort: VideoSort = requestedDerived ? DEFAULT_VIDEO_SORT : requestedSort;

  const filterQueryWithoutSort: Record<string, string> = {};
  const search = getSearchValue(params, "q");
  const topic = settingsDerivedFallback ? getSearchValue(params, "topic") : "";
  if (search) filterQueryWithoutSort.q = search;
  if (topic) filterQueryWithoutSort.topic = topic;
  const queriedChannels = selectedChannels.length
    ? selectedChannels
    : defaultActiveChannels;
  if (queriedChannels.length) {
    filterQueryWithoutSort.channels = queriedChannels.join(",");
  }
  if (window) filterQueryWithoutSort.window = window;
  if (eventType) filterQueryWithoutSort.event_type = eventType;
  if (eventState) filterQueryWithoutSort.event_state = eventState;
  if (eventTypeSource) {
    filterQueryWithoutSort.event_type_source = eventTypeSource;
  }
  if (window === "custom" && publishedFrom) {
    filterQueryWithoutSort.published_from = publishedFrom;
  }
  if (window === "custom" && publishedTo) {
    filterQueryWithoutSort.published_to = publishedTo;
  }

  const loadVideos = async (
    activeSort: VideoSort,
    includeCursors: boolean
  ): Promise<LoadedVideoResults> => {
    const baseQuery = {
      ...filterQueryWithoutSort,
      sort: activeSort,
      limit: String(limit)
    };
    if (compareFormats) {
      const [standard, livestream, shorts] = await Promise.all([
        apiGet<ApiCollection<Video> | Video[]>("/videos", {
          ...baseQuery,
          format: "standard",
          ...(includeCursors
            ? { cursor: getSearchValue(params, "standard_cursor") }
            : {})
        }),
        apiGet<ApiCollection<Video> | Video[]>("/videos", {
          ...baseQuery,
          format: "livestream",
          ...(includeCursors
            ? { cursor: getSearchValue(params, "livestream_cursor") }
            : {})
        }),
        apiGet<ApiCollection<Video> | Video[]>("/videos", {
          ...baseQuery,
          format: "short",
          ...(includeCursors
            ? { cursor: getSearchValue(params, "short_cursor") }
            : {})
        })
      ]);
      return { combined: null, standard, livestream, shorts };
    }
    const combined = await apiGet<ApiCollection<Video> | Video[]>("/videos", {
      ...baseQuery,
      ...(format ? { format } : {}),
      ...(includeCursors ? { cursor: getSearchValue(params, "cursor") } : {})
    });
    return { combined, standard: null, livestream: null, shorts: null };
  };

  let loadedResults = await loadVideos(sort, !requestedDerived);
  let capabilities = sortCapabilitiesFrom(loadedResults);
  let derivedEnabled = derivedAvailability(
    capabilities,
    settingsDerivedFallback
  );
  if (
    requestedDerived &&
    successfulResults(loadedResults).length > 0 &&
    requestedSortAvailable(
      capabilities,
      requestedSort,
      settingsDerivedFallback
    )
  ) {
    const requestedResults = await loadVideos(requestedSort, true);
    if (!includesConflict(requestedResults)) {
      loadedResults = requestedResults;
      sort = requestedSort;
      capabilities = sortCapabilitiesFrom(loadedResults);
      derivedEnabled = derivedAvailability(
        capabilities,
        settingsDerivedFallback
      );
    } else {
      derivedEnabled = false;
    }
  }

  const {
    combined: combinedResult,
    standard: standardResult,
    livestream: livestreamResult,
    shorts: shortsResult
  } = loadedResults;
  const filterQuery: Record<string, string> = {
    ...filterQueryWithoutSort,
    sort
  };
  const activeFilters = activeFilterLinks(params, {
    search,
    selectedChannels,
    channels,
    format,
    eventType,
    eventState,
    eventTypeSource,
    compareFormats,
    limit,
    topic
  });
  const moreFilterCount =
    Number(window === "custom") +
    Number(Boolean(format)) +
    Number(Boolean(eventType)) +
    Number(Boolean(eventState)) +
    Number(Boolean(eventTypeSource)) +
    Number(compareFormats) +
    Number(limit !== 50) +
    Number(Boolean(topic));
  const sortLinks = Object.fromEntries(
    VIDEO_SORTS.map(({ value }) => [
      value,
      videoExplorerHref(params, { sort: value }, CURSOR_KEYS)
    ])
  ) as Partial<Record<VideoSort, string>>;
  const currentExplorerUrl = videoExplorerHref(params, {});

  const activeWindow = videoWindowLabel(window, publishedFrom, publishedTo);
  const activeChannels = channelSummary(selectedChannels, channels);
  const hasComparedShorts =
    shortsResult?.ok === true &&
    (collectionFromPayload(shortsResult.data).total ??
      collectionFromPayload(shortsResult.data).items.length) > 0;
  const activeFormat = formatSummary(format, compareFormats, hasComparedShorts);
  const exportQuery = {
    ...filterQuery,
    ...(format && !compareFormats ? { format } : {})
  };
  const resultCount = compareFormats
    ? [standardResult, livestreamResult, shortsResult].reduce<number>(
        (total, result) =>
          total +
          (result?.ok
            ? (collectionFromPayload(result.data).total ??
              collectionFromPayload(result.data).items.length)
            : 0),
        0
      )
    : combinedResult?.ok
      ? (collectionFromPayload(combinedResult.data).total ??
        collectionFromPayload(combinedResult.data).items.length)
      : 0;
  const countComplete = compareFormats
    ? [standardResult, livestreamResult, shortsResult].every((result) => result?.ok)
    : combinedResult?.ok === true;

  return (
    <div className="video-workspace">
      <PageHeader
        eyebrow="Evidence explorer"
        title="Video explorer"
        description="Find the upload. Inspect the evidence. Follow what changed."
        meta={<DataScope scope="public" />}
        actions={
          <ActionLink href={`/api/videos/export.csv?${queryString(exportQuery)}`} secondary>
            <Download aria-hidden="true" />
            Export filtered rows
          </ActionLink>
        }
      />
      <Section
        title="Monitored uploads"
        description="One publication scope for every result. Filters and sorting stay in the URL."
        className="video-workspace__scope"
      >
        <VideoExplorerControls
          key={[
            search,
            window,
            publishedFrom,
            publishedTo,
            selectedChannels.join(","),
            format,
            eventType,
            eventState,
            eventTypeSource,
            compareFormats ? "compare" : "combined",
            sort,
            limit,
            topic
          ].join("|")}
          search={search}
          window={window}
          publishedFrom={dateInputValue(publishedFrom)}
          publishedTo={dateInputValue(publishedTo)}
          channels={channels}
          selectedChannels={selectedChannels}
          format={compareFormats ? "" : format}
          eventType={eventType}
          eventState={eventState}
          eventTypeSource={eventTypeSource}
          compareFormats={compareFormats}
          sort={sort}
          limit={limit}
          topic={topic || undefined}
          derivedEnabled={derivedEnabled}
          activeFilters={activeFilters}
          moreFilterCount={moreFilterCount}
        />
      </Section>
      <OperationalStrip
        label="Video Explorer selected scope"
        items={[
          { label: "Matching uploads", value: countComplete ? resultCount.toLocaleString("en") : "Unavailable", note: "Stored records in the filtered scope" },
          { label: "Publication window", value: activeWindow, note: "Original YouTube publication time" },
          { label: "Channel scope", value: activeChannels, note: activeFormat },
          { label: "Result order", value: videoSortLabel(sort), note: "Applied across all matching results" }
        ]}
      />
      <Section
        title="Publication workspace"
        description="Browse visually or inspect the full evidence table."
        className="video-workspace__results"
        actions={<VideoExplorerGuide />}
      >
        <CollectionStatusLine results={loadedResults} />
        <p className="video-window-summary" role="note">
          Views are public lifetime totals. Movement columns use stored observations.
        </p>

        <div className="video-results-summary" role="status">
          <span>
            {resultCount} videos · {activeWindow} · {activeChannels} · {activeFormat} · Sorted by{" "}
            {videoSortLabel(sort).toLocaleLowerCase()}
          </span>
        </div>

        {compareFormats &&
        standardResult &&
        livestreamResult &&
        shortsResult ? (
          <div className="format-comparison">
            <FormatResultSection
              title="Standard"
              result={standardResult}
              params={params}
              cursorParam="standard_cursor"
              sort={sort}
              sortLinks={sortLinks}
              derivedEnabled={derivedEnabled}
              returnTo={currentExplorerUrl}
              hasActiveFilters={activeFilters.length > 0}
            />
            <FormatResultSection
              title="Livestream"
              result={livestreamResult}
              params={params}
              cursorParam="livestream_cursor"
              sort={sort}
              sortLinks={sortLinks}
              derivedEnabled={derivedEnabled}
              returnTo={currentExplorerUrl}
              hasActiveFilters={activeFilters.length > 0}
            />
            {shortsResult.ok && hasComparedShorts ? (
              <FormatResultSection
                title="Shorts"
                result={shortsResult}
                params={params}
                cursorParam="short_cursor"
                sort={sort}
                sortLinks={sortLinks}
                derivedEnabled={derivedEnabled}
                returnTo={currentExplorerUrl}
                hasActiveFilters={activeFilters.length > 0}
              />
            ) : null}
          </div>
        ) : combinedResult ? (
          <ResourceBoundary result={combinedResult}>
            {(payload) => {
              const collection = collectionFromPayload(payload);
              return (
                <>
                  <VideoExplorerPagination
                    collection={collection}
                    params={params}
                  />
                  <VideoExplorerTable
                    videos={collection.items}
                    sort={sort}
                    sortLinks={sortLinks}
                    derivedEnabled={derivedEnabled}
                    returnTo={currentExplorerUrl}
                    hasActiveFilters={activeFilters.length > 0}
                  />
                  <VideoExplorerPagination
                    collection={collection}
                    params={params}
                  />
                </>
              );
            }}
          </ResourceBoundary>
        ) : null}
      </Section>
    </div>
  );
}

function CollectionStatusLine({
  results
}: {
  results: LoadedVideoResults;
}) {
  const result = successfulResults(results)[0];
  if (!result?.ok) return null;
  const collection = collectionFromPayload(result.data);
  const status = collection.collection_status;
  const latestSuccessful =
    status?.latest_successful_collection_at ??
    status?.database_collected_at ??
    collection.data_last_collected ??
    null;
  if (!status && !latestSuccessful) return null;
  const state = status?.state ?? "unknown";
  const statusDetail =
    status?.status_tooltip ??
    status?.message ??
    "This status describes the latest successful public-data collection stored by the service.";
  return (
    <div
      className={`video-collection-status video-collection-status--${state}`}
      role="status"
    >
      <span className="video-collection-status__dot" aria-hidden="true" />
      <strong>{status?.label ?? "Collection status"}</strong>
      {status?.message ? <span>{status.message}</span> : null}
      <span>
        Latest successful collection:{" "}
        {latestSuccessful && formatPktTimestamp(latestSuccessful) ? (
          <>
            <time
              dateTime={latestSuccessful}
              title={new Date(latestSuccessful).toISOString()}
            >
              {formatPktTimestamp(latestSuccessful)}
            </time>{" "}
            · {relativeTimestamp(latestSuccessful)}
          </>
        ) : (
          "time unavailable"
        )}
      </span>
      <details className="video-collection-status__details">
        <summary role="button">
          <Info aria-hidden="true" />
          View details
        </summary>
        <div className="video-collection-status__panel">
          <dl>
            {[
              ["Latest system activity", status?.latest_system_activity_at],
              ["Latest successful discovery", status?.latest_successful_discovery_at],
              ["Latest video statistics", status?.latest_video_statistics_at]
            ].map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>
                  {value && formatPktTimestamp(value) ? (
                    <time dateTime={value} title={new Date(value).toISOString()}>
                      {formatPktTimestamp(value)} · {relativeTimestamp(value)}
                    </time>
                  ) : (
                    "Not recorded"
                  )}
                </dd>
              </div>
            ))}
          </dl>
          {status?.channels?.length ? (
            <ul className="video-collection-status__channels">
              {status.channels.map((channel) => (
                <li key={String(channel.channel_id)}>
                  <strong>{channel.channel_name}</strong>
                  <span>{channel.state.replaceAll("_", " ")}</span>
                  <span>{channel.reason}</span>
                </li>
              ))}
            </ul>
          ) : null}
          <p>{statusDetail}</p>
        </div>
      </details>
      <a href={status?.health_path ?? "/system/health"}>System Health</a>
    </div>
  );
}

function FormatResultSection({
  title,
  result,
  params,
  cursorParam,
  sort,
  sortLinks,
  derivedEnabled,
  returnTo,
  hasActiveFilters
}: {
  title: string;
  result: VideoResult;
  params: SearchParams;
  cursorParam: string;
  sort: VideoSort;
  sortLinks: Partial<Record<VideoSort, string>>;
  derivedEnabled: boolean;
  returnTo: string;
  hasActiveFilters: boolean;
}) {
  return (
    <section className="format-result-section" aria-labelledby={`${cursorParam}-title`}>
      <ResourceBoundary result={result}>
        {(payload) => {
          const collection = collectionFromPayload(payload);
          const count = collection.total ?? collection.items.length;
          return (
            <>
              <header className="format-result-section__header">
                <h3 id={`${cursorParam}-title`}>{title}</h3>
                <span>{count} videos</span>
              </header>
              <VideoExplorerPagination
                collection={collection}
                params={params}
                cursorParam={cursorParam}
                label={`${title} videos`}
              />
              <VideoExplorerTable
                videos={collection.items}
                emptyTitle={`No ${title.toLocaleLowerCase()} videos match this view`}
                sort={sort}
                sortLinks={sortLinks}
                derivedEnabled={derivedEnabled}
                returnTo={returnTo}
                hasActiveFilters={hasActiveFilters}
              />
              <VideoExplorerPagination
                collection={collection}
                params={params}
                cursorParam={cursorParam}
                label={`${title} videos`}
              />
            </>
          );
        }}
      </ResourceBoundary>
    </section>
  );
}
