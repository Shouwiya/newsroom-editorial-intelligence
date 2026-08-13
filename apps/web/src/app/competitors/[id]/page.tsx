import type { Metadata } from "next";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { apiGet, collectionFromPayload } from "@/lib/api";
import type {
  ApiCollection,
  AppSettings,
  ChannelDetail,
  CollectionStatus,
  MetricValue,
  Video
} from "@/lib/types";
import { formatCompactNumber, formatMultiplier, idPath } from "@/lib/format";
import { TimelineChart } from "@/components/charts";
import { ExternalSourceLink, TopicMatrix, VideoTable } from "@/components/data-views";
import { MutationForm } from "@/components/forms";
import {
  DataScope,
  DefinitionList,
  FreshnessIndicator,
  MetricReadout,
  Notice,
  PageHeader,
  ResourceBoundary,
  Section,
  StateTag,
  Timestamp
} from "@/components/ui";
import { triggerCollection } from "@/app/_mutations";
import { youtubeDerivedAnalyticsApproved } from "@/lib/youtube-policy";

export const metadata: Metadata = { title: "Competitor detail" };

function publicMetric(
  label: string,
  value: number | null | undefined,
  definition: string
): MetricValue {
  return {
    label,
    value: formatCompactNumber(value),
    provenance: {
      source: "YouTube Public Data API",
      observation_window: "Current public channel snapshot",
      definition,
      limitation: "Public channel totals are not impressions, watch time, or audience quality."
    }
  };
}

export default async function CompetitorDetailPage({
  params,
  searchParams
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { id } = await params;
  const mutation = (await searchParams).mutation;
  const [channelResult, videosResult, collectionStatusResult, settingsResult] = await Promise.all([
    apiGet<ChannelDetail>(`/channels/${encodeURIComponent(id)}`),
    apiGet<ApiCollection<Video> | Video[]>(`/channels/${encodeURIComponent(id)}/videos`, {
      limit: 12
    }),
    apiGet<CollectionStatus>("/system/collection-status"),
    apiGet<AppSettings>("/settings")
  ]);

  return (
    <ResourceBoundary result={channelResult}>
      {(channel) => (
        (() => {
          const derivedEnabled =
            channel.derived_analytics_enabled === true &&
            settingsResult.ok &&
            youtubeDerivedAnalyticsApproved(settingsResult.data);
          return <>
          <Link className="back-link" href="/competitors"><ArrowLeft aria-hidden="true" />Competitors</Link>
          <PageHeader
            eyebrow="Competitor profile"
            title={channel.name}
            description={
              channel.description ??
              (derivedEnabled
                ? "Public channel intelligence and comparable-age performance."
                : "Raw public channel metadata and collection evidence.")
            }
            meta={
              <>
                <DataScope scope="public" />
                <FreshnessIndicator freshness={channel.freshness} />
                {channel.priority_tier ? <StateTag state={channel.priority_tier} /> : null}
              </>
            }
            actions={
              <>
                <ExternalSourceLink href={channel.youtube_url} label="Open YouTube channel" />
                {collectionStatusResult.ok &&
                collectionStatusResult.data.manual_refresh.permitted ? (
                  <MutationForm
                    action={triggerCollection}
                    fields={{ channel_id: String(channel.id) }}
                    label="Refresh"
                    tone="secondary"
                    icon="send"
                  />
                ) : null}
              </>
            }
          />
          {mutation === "collection-queued" ? (
            <Notice tone="success" title="Refresh request accepted">
              The service accepted or joined a quota-aware refresh request. The latest
              stored evidence remains visible below; this message does not claim that
              collection has completed.
            </Notice>
          ) : null}

          {collectionStatusResult.ok &&
          !collectionStatusResult.data.manual_refresh.permitted ? (
            <Notice tone="neutral" title="Manual refresh is unavailable">
              {collectionStatusResult.data.manual_refresh.message}
              {collectionStatusResult.data.manual_refresh.available_at ? (
                <>
                  {" "}Available after{" "}
                  <Timestamp
                    value={collectionStatusResult.data.manual_refresh.available_at}
                  />.
                </>
              ) : null}
            </Notice>
          ) : null}

          {!collectionStatusResult.ok ? (
            <Notice tone="warning" title="Refresh availability is unknown">
              The refresh control is hidden because the service could not confirm
              permission and quota-aware availability. Stored channel evidence remains
              available.
            </Notice>
          ) : null}

          {channel.freshness?.state === "stale" ? (
            <Notice tone="warning" title="This channel is stale">
              The last valid snapshot is preserved below. Refresh failures do not erase prior evidence.
            </Notice>
          ) : null}

          <div className="metric-grid">
            {[
              publicMetric("Subscribers", channel.subscriber_count, "Current public subscriber count when available."),
              publicMetric("Channel views", channel.total_view_count, "Current total public channel view count."),
              publicMetric("Public videos", channel.total_video_count, "Current total public video count."),
              ...(derivedEnabled ? [{
                label: "Relative performance",
                value: formatMultiplier(channel.median_relative_performance),
                provenance: {
                  source: "Newsroom Editorial Intelligence derived metric",
                  observation_window: "Selected report window",
                  definition: "Median actual views divided by this channel's historical median at comparable video age.",
                  limitation: "Requires a sufficient comparable sample and does not measure viewer satisfaction."
                }
              }] : [])
            ].map((metric) => <MetricReadout key={metric.label} metric={metric} />)}
          </div>

          {derivedEnabled ? <Section
            title="Performance timeline"
            description="Observed channel performance against its comparable historical baseline."
          >
            <DataScope scope="derived" />
            <TimelineChart
              points={channel.performance_timeline ?? []}
              title={`${channel.name} performance`}
              description="Hover or inspect the raw table for exact timestamps and missing observations."
            />
          </Section> : null}

          <div className="dashboard-grid">
            {derivedEnabled ? <Section title="Recurring editorial patterns" description="Correlations in the monitored history; not causal claims.">
              <div className="pattern-columns">
                <PatternList title="Title structures" items={channel.title_patterns ?? []} />
                <PatternList title="Thumbnail patterns" items={channel.thumbnail_patterns ?? []} />
                <PatternList title="Publication windows" items={channel.strong_publication_windows ?? []} />
              </div>
            </Section> : null}
            <Section title="Channel context" description="Configuration and collection evidence.">
              <DefinitionList
                items={[
                  { label: "Handle", value: channel.handle ?? "Not supplied" },
                  { label: "Priority", value: channel.priority_tier ?? "Not assigned" },
                  { label: "Upload cadence", value: channel.cadence ?? "Not established" },
                  { label: "First monitored", value: channel.first_seen ?? "Unknown" },
                  { label: "Last refresh", value: channel.last_successfully_refreshed ?? "Unknown" }
                ]}
              />
            </Section>
          </div>

          {derivedEnabled && channel.recurring_topics?.length ? (
            <Section title="Strong recurring topics" description="Topic performance within this channel's own history.">
              <TopicMatrix topics={channel.recurring_topics} />
            </Section>
          ) : null}

          <Section
            title="Recent uploads"
            description={
              derivedEnabled
                ? "Latest collected uploads with age-normalized evidence."
                : "Latest collected uploads with raw public metadata and observations."
            }
            actions={<Link className="text-link" href={`/videos?channel=${idPath(channel.id)}`}>Open filtered explorer</Link>}
          >
            <ResourceBoundary result={videosResult}>
              {(payload) => (
                <VideoTable
                  videos={collectionFromPayload(payload).items}
                  derivedEnabled={derivedEnabled}
                />
              )}
            </ResourceBoundary>
          </Section>

          {channel.limitations?.length ? (
            <Notice tone="neutral" title="Data limitations">
              <ul>{channel.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}</ul>
            </Notice>
          ) : null}
        </>;
        })()
      )}
    </ResourceBoundary>
  );
}

function PatternList({
  title,
  items
}: {
  title: string;
  items: ChannelDetail["title_patterns"];
}) {
  return (
    <section className="pattern-list">
      <h3>{title}</h3>
      {items?.length ? (
        <ol>
          {items.map((item) => (
            <li key={item.label}>
              <strong>{item.label}</strong>
              {item.detail ? <span>{item.detail}</span> : null}
              <small>
                {item.performance === null || item.performance === undefined
                  ? "Performance unavailable"
                  : `${formatMultiplier(item.performance)} baseline`}
                {item.sample_size ? ` · n=${item.sample_size}` : ""}
              </small>
            </li>
          ))}
        </ol>
      ) : (
        <p className="muted">No stable pattern meets the sample threshold.</p>
      )}
    </section>
  );
}
