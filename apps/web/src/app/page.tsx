import type { Metadata } from "next";
import { TodayIntelligence } from "@/components/today-intelligence";
import { ResourceBoundary } from "@/components/ui";
import { apiGet } from "@/lib/api";
import type {
  TodayDashboardV2,
  TodayFreshnessFilter,
  TodayWindowKey
} from "@/lib/types";

export const metadata: Metadata = { title: "Today" };

type SearchParams = Record<string, string | string[] | undefined>;

function first(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

function windowKey(value: string | undefined): TodayWindowKey {
  return value === "6h" || value === "12h" || value === "24h" || value === "48h" || value === "7d" ? value : "12h";
}

function freshness(value: string | undefined): TodayFreshnessFilter {
  return value === "fresh" || value === "attention" ? value : "all";
}

export default async function TodayPage({
  searchParams = Promise.resolve({})
}: {
  searchParams?: Promise<SearchParams>;
}) {
  const params = await searchParams;
  const selectedWindow = windowKey(first(params.window));
  const selectedChannel = first(params.channel) || undefined;
  const selectedFreshness = freshness(first(params.freshness));
  const result = await apiGet<TodayDashboardV2>("/dashboard/today-v2", {
    window: selectedWindow,
    channel_id: selectedChannel,
    freshness: selectedFreshness
  });

  return (
    <ResourceBoundary result={result}>
      {(dashboard) => <TodayIntelligence dashboard={dashboard} />}
    </ResourceBoundary>
  );
}
