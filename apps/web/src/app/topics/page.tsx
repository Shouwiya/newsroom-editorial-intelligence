import type { Metadata } from "next";
import { Radar } from "lucide-react";
import { apiGet, collectionFromPayload } from "@/lib/api";
import type { ApiCollection, AppSettings, Topic } from "@/lib/types";
import { youtubeDerivedAnalyticsApproved } from "@/lib/youtube-policy";
import { getSearchValue, queryFromSearchParams } from "@/lib/format";
import { TimelineChart } from "@/components/charts";
import { TopicMatrix } from "@/components/data-views";
import { FilterBar, Pagination } from "@/components/filters";
import {
  DataScope,
  DefinitionList,
  EmptyState,
  Notice,
  PageHeader,
  ResourceBoundary,
  Section,
  StateTag,
  Timestamp
} from "@/components/ui";

export const metadata: Metadata = { title: "Topic radar" };

const allowedQuery = ["q", "state", "coverage", "window", "sort", "cursor", "topic"] as const;

export default async function TopicsPage({
  searchParams
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const settingsResult = await apiGet<AppSettings>("/settings");
  if (!settingsResult.ok || !youtubeDerivedAnalyticsApproved(settingsResult.data)) {
    return (
      <>
        <PageHeader eyebrow="Policy-controlled analytics" title="Topic radar" />
        <Notice tone="neutral" title="Unavailable before external YouTube approval">
          Topic inference and topic intelligence remain disabled.
        </Notice>
      </>
    );
  }
  const query = queryFromSearchParams(params, allowedQuery);
  const selectedTopic = getSearchValue(params, "topic");
  const [topicsResult, selectedResult] = await Promise.all([
    apiGet<ApiCollection<Topic> | Topic[]>("/topics", query),
    selectedTopic ? apiGet<Topic>(`/topics/${encodeURIComponent(selectedTopic)}`) : null
  ]);

  return (
    <>
      <PageHeader
        eyebrow="Story lifecycle intelligence"
        title="Topic radar"
        description="See when coverage is emerging, accelerating, saturated, or fading—and whether a distinct owned-newsroom angle remains."
        meta={<DataScope scope="derived" />}
      />
      <Section
        title="Coverage matrix"
        description="The denominator is the configured monitored set, not all news coverage or all of YouTube."
      >
        <FilterBar
          action="/topics"
          search={{
            value: getSearchValue(params, "q"),
            placeholder: "Search topics or named entities",
            label: "Search topics"
          }}
          selects={[
            {
              name: "state",
              label: "Lifecycle",
              value: getSearchValue(params, "state"),
              options: [
                { value: "emerging", label: "Emerging" },
                { value: "accelerating", label: "Accelerating" },
                { value: "saturated", label: "Saturated" },
                { value: "fading", label: "Fading" }
              ]
            },
            {
              name: "coverage",
              label: "Owned-newsroom coverage",
              value: getSearchValue(params, "coverage"),
              options: [
                { value: "missing", label: "Missing" },
                { value: "early", label: "Early" },
                { value: "covered", label: "Covered" },
                { value: "late", label: "Late" }
              ]
            },
            {
              name: "window",
              label: "Window",
              value: getSearchValue(params, "window"),
              options: [
                { value: "6h", label: "Last 6 hours" },
                { value: "24h", label: "Last 24 hours" },
                { value: "48h", label: "Last 48 hours" },
                { value: "7d", label: "Last 7 days" }
              ]
            }
          ]}
        />
        <ResourceBoundary result={topicsResult}>
          {(payload) => {
            const collection = collectionFromPayload(payload);
            return (
              <>
                <TopicMatrix topics={collection.items} />
                <Pagination
                  pathname="/topics"
                  nextCursor={collection.next_cursor}
                  previousCursor={collection.previous_cursor}
                  params={query}
                />
              </>
            );
          }}
        </ResourceBoundary>
      </Section>

      <Section
        title="Selected topic evidence"
        description="Choose a row in the matrix to inspect its lifecycle and coverage gap."
      >
        {!selectedTopic ? (
          <EmptyState
            compact
            title="No topic selected"
            description="Select a topic from the matrix. The interface does not promote a topic without an explicit evidence record."
          />
        ) : selectedResult ? (
          <ResourceBoundary result={selectedResult}>
            {(topic) => (
              <div className="topic-detail">
                <header>
                  <Radar aria-hidden="true" />
                  <div>
                    <h3 dir="auto">{topic.label}</h3>
                    <StateTag state={topic.state} />
                  </div>
                </header>
                <TimelineChart
                  points={topic.timeline ?? []}
                  title={`${topic.label} monitored attention`}
                  valueLabel="Share of monitored attention"
                />
                <DefinitionList
                  items={[
                    { label: "First seen", value: <Timestamp value={topic.first_seen} /> },
                    { label: "Covering channels", value: topic.covering_channels ?? "Unknown" },
                    { label: "Leading angle", value: topic.top_angle ?? "Not established" },
                    { label: "Owned-newsroom coverage", value: topic.gnn_coverage_status ?? "Unknown" },
                    { label: "Available gap", value: topic.available_gap ?? "No supported gap" },
                    { label: "Useful until", value: <Timestamp value={topic.useful_until} /> }
                  ]}
                />
              </div>
            )}
          </ResourceBoundary>
        ) : null}
      </Section>
    </>
  );
}
