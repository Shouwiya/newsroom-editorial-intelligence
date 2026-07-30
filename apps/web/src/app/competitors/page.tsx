import type { Metadata } from "next";
import { Plus } from "lucide-react";
import { apiGet, collectionFromPayload } from "@/lib/api";
import type { ApiCollection, ChannelSummary } from "@/lib/types";
import { getSearchValue, queryFromSearchParams } from "@/lib/format";
import { ChannelTable } from "@/components/data-views";
import { FilterBar, Pagination } from "@/components/filters";
import {
  ActionLink,
  DataScope,
  PageHeader,
  ResourceBoundary,
  Section
} from "@/components/ui";

export const metadata: Metadata = { title: "Competitors" };

const allowedQuery = ["q", "priority", "momentum", "freshness", "cursor"] as const;

export default async function CompetitorsPage({
  searchParams
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const query = queryFromSearchParams(params, allowedQuery);
  const result = await apiGet<ApiCollection<ChannelSummary> | ChannelSummary[]>(
    "/channels",
    { ...query, kind: "competitor" }
  );

  return (
    <>
      <PageHeader
        eyebrow="Public competitor intelligence"
        title="Competitor scoreboard"
        description="Compare monitored channels at equivalent ages and within the selected reporting window."
        meta={<DataScope scope="public" />}
        actions={
          <>
            <ActionLink href="/settings" secondary><Plus aria-hidden="true" />Manage channels</ActionLink>
          </>
        }
      />
      <Section
        title="Monitored channels"
        description="Raw scale is shown alongside normalized performance so larger channels do not dominate the interpretation."
      >
        <FilterBar
          action="/competitors"
          search={{
            value: getSearchValue(params, "q"),
            placeholder: "Search channels",
            label: "Search monitored channels"
          }}
          selects={[
            {
              name: "priority",
              label: "Priority",
              value: getSearchValue(params, "priority"),
              options: [
                { value: "high", label: "High" },
                { value: "standard", label: "Standard" },
                { value: "low", label: "Low" }
              ]
            },
            {
              name: "momentum",
              label: "Momentum",
              value: getSearchValue(params, "momentum"),
              options: [
                { value: "breakout", label: "Breakout" },
                { value: "accelerating", label: "Accelerating" },
                { value: "stable", label: "Stable" },
                { value: "slowing", label: "Slowing" },
                { value: "insufficient_data", label: "Insufficient data" }
              ]
            },
            {
              name: "freshness",
              label: "Freshness",
              value: getSearchValue(params, "freshness"),
              options: [
                { value: "fresh", label: "Fresh" },
                { value: "delayed", label: "Delayed" },
                { value: "stale", label: "Stale" },
                { value: "unknown", label: "Unknown" }
              ]
            }
          ]}
        />
        <ResourceBoundary result={result}>
          {(payload) => {
            const collection = collectionFromPayload(payload);
            return (
              <>
                <div className="result-summary" role="status">
                  {collection.total === null || collection.total === undefined
                    ? `${collection.items.length} channels in this page`
                    : `${collection.total} monitored channels`}
                </div>
                <ChannelTable channels={collection.items} />
                <Pagination
                  pathname="/competitors"
                  nextCursor={collection.next_cursor}
                  previousCursor={collection.previous_cursor}
                  params={query}
                />
              </>
            );
          }}
        </ResourceBoundary>
      </Section>
    </>
  );
}
