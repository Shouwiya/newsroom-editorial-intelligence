import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight, CalendarRange } from "lucide-react";
import { apiGet, isDemoBuild } from "@/lib/api";
import type { TodayDashboard } from "@/lib/types";
import { formatDateTime } from "@/lib/format";
import {
  DevelopmentList,
  OpportunityList,
  OutcomeList,
  RecommendationList,
  AlertList,
  ChannelTable,
  TopicMatrix,
  VideoTable
} from "@/components/data-views";
import {
  DataScope,
  FreshnessIndicator,
  MetricReadout,
  Notice,
  PageHeader,
  ResourceBoundary,
  Section,
  TextLink
} from "@/components/ui";

export const metadata: Metadata = { title: "Today" };

export default async function TodayPage() {
  const result = await apiGet<TodayDashboard>("/dashboard/today");
  return (
    <ResourceBoundary result={result}>
      {(dashboard) => {
        if (dashboard.derived_analytics_enabled === false) {
          return (
            <>
              <PageHeader
                eyebrow="Raw public data"
                title="Today"
                description="Recent monitored uploads and their raw YouTube observations."
                meta={<><DataScope scope="public" /><FreshnessIndicator freshness={dashboard.freshness} /></>}
                actions={<Link className="button button--secondary" href="/reports">Open reports</Link>}
              />
              <Section
                title="Recent monitored uploads"
                description="Ordered by publication time. Raw counts and simple observation movement remain available."
              >
                <VideoTable videos={dashboard.recent_uploads ?? []} derivedEnabled={false} />
              </Section>
            </>
          );
        }
        const windowLabel =
          dashboard.report_window?.label ??
          (dashboard.report_window?.start && dashboard.report_window?.end
            ? `${formatDateTime(dashboard.report_window.start)} – ${formatDateTime(
                dashboard.report_window.end
              )}`
            : "Current operational window");
        return (
          <>
            <PageHeader
              eyebrow="Morning intelligence"
              title="Today"
              description="The evidence that changed, the decisions that are time-sensitive, and the outcomes the newsroom must close."
              meta={
                <>
                  <span className="meta-item"><CalendarRange aria-hidden="true" />{windowLabel}</span>
                  <FreshnessIndicator freshness={dashboard.freshness} />
                  {isDemoBuild || dashboard.data_mode === "demo" || dashboard.data_mode === "synthetic" ? (
                    <DataScope scope="synthetic" />
                  ) : (
                    <DataScope scope="derived" />
                  )}
                </>
              }
              actions={
                <Link className="button button--secondary" href="/reports">
                  Open latest report <ArrowRight aria-hidden="true" />
                </Link>
              }
            />

            {dashboard.quota_state === "degraded" || dashboard.quota_state === "critical" ? (
              <Notice
                tone="critical"
                title="Collection is operating in degraded quota mode"
              >
                Low-priority refreshes may be deferred. Treat stale and missing observations explicitly before acting.
                <Link href="/system/cost"> Review quota evidence.</Link>
              </Notice>
            ) : dashboard.freshness?.state === "stale" ? (
              <Notice tone="warning" title="Some dashboard evidence is stale">
                The latest valid snapshots remain visible, with their observation times. No values have been silently refreshed.
              </Notice>
            ) : null}

            <Section
              title="Three developments to understand"
              description="Ordered by editorial consequence, not raw lifetime scale."
            >
              <DevelopmentList items={dashboard.top_developments ?? []} />
            </Section>

            <div className="dashboard-grid dashboard-grid--primary">
              <Section
                title="Opportunity radar"
                description="Time-sensitive gaps supported by cross-channel evidence."
                actions={<TextLink href="/topics">Open topic radar</TextLink>}
              >
                <OpportunityList items={dashboard.opportunities ?? []} />
              </Section>
              <Section
                title="Decision queue"
                description="The next actions awaiting editorial ownership."
                actions={<TextLink href="/actions">Open board</TextLink>}
              >
                <RecommendationList recommendations={(dashboard.recommended_actions ?? []).slice(0, 3)} />
              </Section>
            </div>

            <Section
              title="Competitor momentum"
              description="Performance normalized for channel history and comparable video age."
              actions={<TextLink href="/competitors">Full scoreboard</TextLink>}
            >
              <DataScope scope="public" />
              <ChannelTable channels={(dashboard.competitor_momentum ?? []).slice(0, 6)} />
            </Section>

            <div className="scope-divider">
              <div>
                <DataScope scope="owned" />
                <h2>Owned-channel first-party performance</h2>
                <p>Authorized metrics are isolated from public competitor observations.</p>
              </div>
              {!dashboard.owned_metrics?.length ? (
                <Link className="button button--secondary" href="/settings">Review owned-channel connection</Link>
              ) : null}
            </div>
            {dashboard.owned_metrics?.length ? (
              <div className="metric-grid">
                {dashboard.owned_metrics.map((metric) => (
                  <MetricReadout key={metric.label} metric={metric} />
                ))}
              </div>
            ) : (
              <Notice tone="neutral" title="Authorized newsroom analytics are not available">
                Public owned-channel statistics can still be collected, but impressions, CTR, watch time, and retention are withheld until valid owned-channel authorization exists.
              </Notice>
            )}

            <Section
              title="Topic saturation"
              description="Coverage density across the configured competitor set—not all of YouTube."
              actions={<TextLink href="/topics">Inspect all topics</TextLink>}
            >
              <TopicMatrix topics={(dashboard.topic_saturation ?? []).slice(0, 6)} />
            </Section>

            <div className="dashboard-grid">
              <Section
                title="Active alerts"
                description="Threshold crossings that still require acknowledgement or resolution."
                actions={<TextLink href="/alerts">Alert inbox</TextLink>}
              >
                <AlertList alerts={(dashboard.alerts ?? []).slice(0, 5)} />
              </Section>
              <Section
                title="Recommendation outcomes"
                description="Expected ranges compared with measured results."
                actions={<TextLink href="/recommendations?status=measuring">Review outcomes</TextLink>}
              >
                <OutcomeList outcomes={dashboard.recent_outcomes ?? []} />
              </Section>
            </div>
          </>
        );
      }}
    </ResourceBoundary>
  );
}
