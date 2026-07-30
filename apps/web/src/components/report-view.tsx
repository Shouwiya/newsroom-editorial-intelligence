import { Download, Printer } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import {
  AnalysisList,
  ChannelTable,
  DevelopmentList,
  OpportunityList,
  RecommendationList,
  TopicMatrix,
  VideoTable
} from "@/components/data-views";
import {
  DataScope,
  EmptyState,
  FreshnessIndicator,
  MetricReadout,
  Notice,
  PageHeader,
  Section,
  Timestamp
} from "@/components/ui";
import { formatDateTime, sentenceCase } from "@/lib/format";
import type { ReportDetail } from "@/lib/types";

export function ReportView({
  report,
  print = false,
  deliveryControl
}: {
  report: ReportDetail;
  print?: boolean;
  deliveryControl?: ReactNode;
}) {
  return (
    <article className={print ? "intelligence-report intelligence-report--print" : "intelligence-report"}>
      <PageHeader
        eyebrow={sentenceCase(report.report_type)}
        title={report.title ?? "Editorial intelligence report"}
        description={`Coverage: ${formatDateTime(report.coverage_start)} – ${formatDateTime(
          report.coverage_end
        )}`}
        meta={
          <>
            <FreshnessIndicator freshness={report.freshness} />
            <span>Generated <Timestamp value={report.generated_at} /></span>
            {report.version ? <span>Version {report.version}</span> : null}
          </>
        }
        actions={
          print ? null : (
            <>
              <Link className="button button--secondary" href={`/reports/${report.id}/print`}>
                <Printer aria-hidden="true" />Print view
              </Link>
              {report.pdf_url ? (
                <Link className="button button--secondary" href={report.pdf_url}>
                  <Download aria-hidden="true" />PDF
                </Link>
              ) : null}
              <Link
                className="button button--secondary"
                href={report.csv_url ?? `/api/reports/${report.id}/export.csv`}
              >
                <Download aria-hidden="true" />Underlying CSV
              </Link>
            </>
          )
        }
      />

      {report.freshness?.state === "stale" || report.freshness?.state === "unknown" ? (
        <Notice tone="warning" title="Report freshness requires attention">
          This report remains available for audit, but its evidence should be checked against the observation timestamps before use.
        </Notice>
      ) : null}

      {!print && deliveryControl ? (
        <Section
          title="Email delivery"
          description="Send this immutable report version to a bounded recipient list."
        >
          {deliveryControl}
        </Section>
      ) : null}

      <Section title="Executive briefing" description="What changed, what matters, and what leadership must decide.">
        <DevelopmentList items={report.executive_briefing ?? []} />
      </Section>

      <Section
        title="Competitor scoreboard"
        description="Channels normalized by comparable video age and recent history."
      >
        <DataScope scope="public" />
        <ChannelTable channels={report.competitor_scoreboard ?? []} />
      </Section>

      <Section title="Top-performing videos" description="The concise report list links back to auditable source records.">
        <VideoTable videos={report.top_videos ?? []} />
      </Section>

      <Section title="Why the winners won" description="Patterns are correlational unless stronger evidence is stated.">
        <DataScope scope="derived" />
        <AnalysisList findings={report.winner_findings ?? []} />
      </Section>

      <div className="scope-divider">
        <div>
          <DataScope scope="owned" />
          <h2>GNN performance</h2>
          <p>Only available through authorized owned-channel analytics.</p>
        </div>
      </div>
      {report.owned_metrics?.length ? (
        <div className="metric-grid">
          {report.owned_metrics.map((metric) => <MetricReadout key={metric.label} metric={metric} />)}
        </div>
      ) : (
        <EmptyState
          compact
          title="Owned analytics not included"
          description="The report does not have authorized GNN metrics for this coverage window."
        />
      )}

      <div className="dashboard-grid">
        <Section title="Missed opportunities" description="High-response topics where a distinct GNN gap remained.">
          <OpportunityList items={report.missed_opportunities ?? []} />
        </Section>
        <Section title="Saturated stories" description="Generic angles with concentrated monitored coverage.">
          <TopicMatrix topics={report.saturated_topics ?? []} />
        </Section>
      </div>

      <Section title="Recommended actions" description="Prioritized decisions with owners, evidence, deadlines, and success measures.">
        <RecommendationList recommendations={report.recommended_actions ?? []} />
      </Section>

      <Section title="Methodology and limitations" description="Metric provenance and model context for this report version.">
        {report.methodology?.length ? (
          <div className="methodology-list">
            {report.methodology.map((method, index) => (
              <article key={`${method.source}-${index}`}>
                <h3>{method.source}</h3>
                <dl>
                  <div><dt>Definition</dt><dd>{method.definition ?? "Not supplied"}</dd></div>
                  <div><dt>Observation window</dt><dd>{method.observation_window ?? "Not supplied"}</dd></div>
                  <div><dt>Sample size</dt><dd>{method.sample_size ?? "Not supplied"}</dd></div>
                  <div><dt>Confidence</dt><dd>{method.confidence ?? "Not supplied"}</dd></div>
                  <div><dt>Limitation</dt><dd>{method.limitation ?? "Not supplied"}</dd></div>
                </dl>
              </article>
            ))}
          </div>
        ) : (
          <EmptyState
            compact
            title="Methodology record unavailable"
            description="Do not distribute this report as evidence until its methodology metadata is restored."
          />
        )}
      </Section>
    </article>
  );
}
