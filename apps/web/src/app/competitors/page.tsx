import type { Metadata } from "next";
import { Plus } from "lucide-react";
import { apiGet, collectionFromPayload } from "@/lib/api";
import type {
  ApiCollection,
  AppSettings,
  ChannelSummary,
  TodayDashboardV2,
  TodayFreshnessFilter,
  TodayWindowKey,
  Video
} from "@/lib/types";
import { youtubeDerivedAnalyticsApproved } from "@/lib/youtube-policy";
import { getSearchValue, queryFromSearchParams } from "@/lib/format";
import { ChannelTable } from "@/components/data-views";
import { CompetitiveBoard } from "@/components/competitive-board";
import { FilterBar, Pagination } from "@/components/filters";
import type { CompetitiveBoardEntry } from "@/lib/competitor-dashboard";
import {
  ActionLink,
  DataScope,
  PageHeader,
  ResourceBoundary,
  Section
} from "@/components/ui";

export const metadata: Metadata = { title: "Competitors" };

const allowedQuery = ["q", "priority", "momentum", "freshness", "cursor"] as const;
// Keep the route responsive while retaining a truthful, explicitly bounded
// publication map. Aggregate upload totals continue to come from the complete
// per-channel dashboard summaries rather than this evidence sample.
const ACTIVITY_LIMIT = 1_000;

function first(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

function windowKey(value: string | undefined): TodayWindowKey {
  return value === "6h" || value === "12h" || value === "24h" || value === "48h" || value === "7d" ? value : "24h";
}

function scopeFreshness(value: string | undefined): TodayFreshnessFilter {
  return value === "fresh" || value === "attention" ? value : "all";
}

function inFreshnessScope(channel: ChannelSummary, filter: TodayFreshnessFilter): boolean {
  if (filter === "all") return true;
  const state = channel.freshness?.state ?? "unknown";
  return filter === "fresh" ? state === "fresh" : state !== "fresh";
}

async function loadActivityVideos(
  channelIds: string[],
  window: TodayWindowKey
): Promise<{ items: Video[]; total: number; complete: boolean }> {
  if (!channelIds.length) return { items: [], total: 0, complete: true };
  const items: Video[] = [];
  let cursor: string | undefined;
  let total = 0;

  do {
    const result = await apiGet<ApiCollection<Video> | Video[]>("/videos", {
      channels: channelIds.join(","),
      window,
      sort: "-published_at",
      limit: 200,
      cursor
    });
    if (!result.ok) return { items, total: Math.max(total, items.length), complete: false };
    const collection = collectionFromPayload(result.data);
    total = collection.total ?? Math.max(total, items.length + collection.items.length);
    items.push(...collection.items);
    cursor = collection.next_cursor ?? undefined;
  } while (cursor && items.length < ACTIVITY_LIMIT);

  return {
    items: items.slice(0, ACTIVITY_LIMIT),
    total,
    complete: !cursor && items.length >= total
  };
}

export default async function CompetitorsPage({
  searchParams
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  if (process.env.E2E_USE_NEXT_START === "true" && first(params.loading_probe) === "1") {
    await new Promise((resolve) => setTimeout(resolve, 900));
  }
  const selectedWindow = windowKey(first(params.window));
  const selectedFreshness = scopeFreshness(first(params.scope_freshness));
  const requestedRivalId = first(params.rival) ?? null;
  const query = queryFromSearchParams(params, allowedQuery);

  const settingsResult = await apiGet<AppSettings>("/settings");
  const derivedEnabled = settingsResult.ok && youtubeDerivedAnalyticsApproved(settingsResult.data);
  if (!derivedEnabled) delete query.momentum;
  const selectedRivalId = derivedEnabled ? requestedRivalId : null;
  const [result, rosterResult, ownedResult] = await Promise.all([
    apiGet<ApiCollection<ChannelSummary> | ChannelSummary[]>("/channels", { ...query, kind: "competitor" }),
    apiGet<ApiCollection<ChannelSummary> | ChannelSummary[]>("/channels", { kind: "competitor", active: true, limit: 200 }),
    apiGet<ApiCollection<ChannelSummary> | ChannelSummary[]>("/channels", { kind: "owned", active: true, limit: 10 })
  ]);

  const roster = rosterResult.ok ? collectionFromPayload(rosterResult.data).items : [];
  const ownedChannels = ownedResult.ok ? collectionFromPayload(ownedResult.data).items : [];
  const ownedChannelIds = new Set(ownedChannels.map((channel) => String(channel.id)));
  const scopedRoster = roster.filter((channel) => inFreshnessScope(channel, selectedFreshness));
  const selectedRival = selectedRivalId
    ? scopedRoster.find((channel) => String(channel.id) === selectedRivalId) ?? null
    : null;
  const rivalChannels = selectedRival ? [selectedRival] : scopedRoster.slice(0, 12);
  const ownedChannel = ownedChannels.find((channel) => inFreshnessScope(channel, selectedFreshness)) ?? null;
  const scopeChannels = [...(ownedChannel ? [ownedChannel] : []), ...rivalChannels];

  const expectedScopeChannelIds = scopeChannels.map((channel) => String(channel.id));
  const [dashboardResults, activity] = await Promise.all([
    Promise.all(
      scopeChannels.map(async (channel) => ({
        channel,
        result: await apiGet<TodayDashboardV2>("/dashboard/today-v2", {
          window: selectedWindow,
          channel_id: String(channel.id),
          freshness: selectedFreshness
        })
      }))
    ),
    loadActivityVideos(expectedScopeChannelIds, selectedWindow)
  ]);
  const entries: CompetitiveBoardEntry[] = dashboardResults.flatMap(({ channel, result: dashboard }) =>
    dashboard.ok ? [{ channel, dashboard: dashboard.data, owned: ownedChannelIds.has(String(channel.id)) }] : []
  );
  const ownedEntry = entries.find((entry) => entry.owned) ?? null;
  const competitorEntries = entries.filter((entry) => !entry.owned);

  return (
    <>
      {entries.length ? (
        <CompetitiveBoard
          ownedEntry={ownedEntry}
          competitorEntries={competitorEntries}
          selectedRivalId={selectedRival ? String(selectedRival.id) : null}
          advancedComparisonsEnabled={derivedEnabled}
          activityVideos={activity.items}
          activityTotal={activity.total}
          activityComplete={activity.complete}
          expectedScopeChannelIds={expectedScopeChannelIds}
        />
      ) : (
        <PageHeader
          eyebrow="Public competitor intelligence"
          title="Competitive board"
          description="Add or refresh an owned channel and monitored competitor to establish the first stored comparison view."
          meta={<DataScope scope="public" />}
          actions={<ActionLink href="/settings" secondary><Plus aria-hidden="true" />Manage channels</ActionLink>}
        />
      )}
      <Section
        title="Monitored channel ledger"
        description={derivedEnabled ? "Manage the configured source roster below the competitive board." : "Raw public scale and collection status only; no cross-channel rank or inferred classification."}
        className="competitor-ledger-section"
      >
        <FilterBar
          action="/competitors"
          search={{ value: getSearchValue(params, "q"), placeholder: "Search channels", label: "Search monitored channels" }}
          selects={[
            { name: "priority", label: "Priority", value: getSearchValue(params, "priority"), options: [{ value: "high", label: "High" }, { value: "standard", label: "Standard" }, { value: "low", label: "Low" }] },
            ...(derivedEnabled ? [{ name: "momentum", label: "Momentum", value: getSearchValue(params, "momentum"), options: [{ value: "breakout", label: "Breakout" }, { value: "accelerating", label: "Accelerating" }, { value: "stable", label: "Stable" }, { value: "slowing", label: "Slowing" }, { value: "insufficient_data", label: "Insufficient data" }] }] : []),
            { name: "freshness", label: "Freshness", value: getSearchValue(params, "freshness"), options: [{ value: "fresh", label: "Fresh" }, { value: "delayed", label: "Delayed" }, { value: "stale", label: "Stale" }, { value: "unknown", label: "Unknown" }] }
          ]}
        />
        <ResourceBoundary result={result}>
          {(payload) => {
            const collection = collectionFromPayload(payload);
            return <><div className="result-summary" role="status">{collection.total === null || collection.total === undefined ? `${collection.items.length} channels in this page` : `${collection.total} monitored channels`}</div><ChannelTable channels={collection.items} derivedEnabled={derivedEnabled} /><Pagination pathname="/competitors" nextCursor={collection.next_cursor} previousCursor={collection.previous_cursor} params={query} /></>;
          }}
        </ResourceBoundary>
      </Section>
    </>
  );
}
