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
  StateTag,
  TableFrame,
  Timestamp
} from "@/components/ui";
import { formatDateTime, formatNumber, sentenceCase } from "@/lib/format";
import type { ReportDetail } from "@/lib/types";

export function ReportView({
  report,
  print = false,
  deliveryControl,
  workflowControl
}: {
  report: ReportDetail;
  print?: boolean;
  deliveryControl?: ReactNode;
  workflowControl?: ReactNode;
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
              {workflowControl}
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

      {report.raw_only_reporting ? (
        <RawOnlyReportSections report={report} />
      ) : report.basic_reporting ? (
        <BasicStoredReportSections report={report} />
      ) : (
        <>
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
          <h2>Owned-newsroom performance</h2>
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
          description="The report does not have authorized owned-channel metrics for this coverage window."
        />
      )}

      <div className="dashboard-grid">
        <Section title="Missed opportunities" description="High-response topics where a distinct owned-newsroom gap remained.">
          <OpportunityList items={report.missed_opportunities ?? []} />
        </Section>
        <Section title="Saturated stories" description="Generic angles with concentrated monitored coverage.">
          <TopicMatrix topics={report.saturated_topics ?? []} />
        </Section>
      </div>

      <Section title="Recommended actions" description="Prioritized decisions with owners, evidence, deadlines, and success measures.">
        <RecommendationList recommendations={report.recommended_actions ?? []} />
      </Section>
        </>
      )}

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

function RawOnlyReportSections({ report }: { report: ReportDetail }) {
  const videos = report.video_table ?? [];
  return (
    <>
      <Notice tone="success" title="Pre-approval raw-only report">
        This immutable snapshot contains raw YouTube metadata and statistics, simple
        observation movement, freshness, timestamps, and source links only.
      </Notice>
      <Section title="Report summary" description={`Data cutoff: ${formatDateTime(report.data_cutoff)}`}>
        <DevelopmentList items={report.executive_briefing ?? []} />
      </Section>
      <Section
        title="Raw monitored uploads"
        description="Rows are ordered by publication time and are not ranked by performance."
      >
        {videos.length ? (
          <TableFrame label="Raw report uploads">
            <table className="data-table data-table--reports">
              <thead><tr><th>Video</th><th>Channel</th><th>Published</th><th>Views</th><th>Likes</th><th>Comments</th><th>6h movement</th><th>24h movement</th><th>Freshness</th></tr></thead>
              <tbody>
                {videos.map((video) => (
                  <tr key={String(video.video_id)}>
                    <th scope="row"><a href={video.youtube_url} target="_blank" rel="noreferrer">{video.title}</a></th>
                    <td>{video.channel_name}</td>
                    <td><Timestamp value={video.published_at} /></td>
                    <td>{formatNumber(video.current_views)}</td>
                    <td>{formatNumber(video.current_likes)}</td>
                    <td>{formatNumber(video.current_comments)}</td>
                    <td>{formatNumber(video.views_gained_6h)}</td>
                    <td>{formatNumber(video.views_gained_24h)}</td>
                    <td><StateTag state={video.freshness_status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableFrame>
        ) : (
          <EmptyState compact title="No stored uploads in this window" description="No rows were fabricated." />
        )}
      </Section>
    </>
  );
}

function BasicStoredReportSections({ report }: { report: ReportDetail }) {
  const groups = report.program_groups ?? [];
  const videos = report.video_table ?? [];
  const unassigned = report.unassigned_uploads ?? [];
  return (
    <>
      <Notice tone="success" title="Basic report available from stored data">
        Generated from an immutable database snapshot. No YouTube request was made during
        report generation.
      </Notice>
      {report.advanced_intelligence && !report.advanced_intelligence.available ? (
        <Notice tone="neutral" title="Advanced intelligence is separate">
          {report.advanced_intelligence.message}
        </Notice>
      ) : null}
      <Section
        title="Report summary"
        description={`Data cutoff: ${formatDateTime(report.data_cutoff)}`}
      >
        <DevelopmentList items={report.executive_briefing ?? []} />
      </Section>
      {report.period_comparison ? (
        <Section
          title="48-hour comparison"
          description={report.period_comparison.limitation}
        >
          <TableFrame label="48-hour period comparison">
            <table className="data-table data-table--reports">
              <thead>
                <tr>
                  <th scope="col">Publication period</th>
                  <th scope="col">Uploads</th>
                  <th scope="col">Stored current views</th>
                  <th scope="col">Missing totals</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <th scope="row">Most recent 24 hours</th>
                  <td data-label="Uploads">{formatNumber(report.period_comparison.recent_24h.upload_count)}</td>
                  <td data-label="Stored current views">{formatNumber(report.period_comparison.recent_24h.stored_current_views)}</td>
                  <td data-label="Missing totals">{formatNumber(report.period_comparison.recent_24h.missing_current_views)}</td>
                </tr>
                <tr>
                  <th scope="row">Previous 24 hours</th>
                  <td data-label="Uploads">{formatNumber(report.period_comparison.prior_24h.upload_count)}</td>
                  <td data-label="Stored current views">{formatNumber(report.period_comparison.prior_24h.stored_current_views)}</td>
                  <td data-label="Missing totals">{formatNumber(report.period_comparison.prior_24h.missing_current_views)}</td>
                </tr>
              </tbody>
            </table>
          </TableFrame>
        </Section>
      ) : null}
      <Section
        title="Channel coverage"
        description="Stored uploads and public lifetime totals by active monitored channel."
      >
        <DataScope scope="public" />
        <ChannelTable channels={report.competitor_scoreboard ?? []} />
      </Section>
      <Section
        title="Programs and broadcast slots"
        description="Ranking uses the selected stored total or same-age checkpoint. Combined upload views are not unique reach."
      >
        {groups.length ? (
          <TableFrame label="Program report summary">
            <table className="data-table data-table--reports">
              <thead>
                <tr>
                  <th scope="col">Rank</th>
                  <th scope="col">Channel</th>
                  <th scope="col">Program</th>
                  <th scope="col">Clips</th>
                  <th scope="col">Clip views</th>
                  <th scope="col">Full-program views</th>
                  <th scope="col">Combined upload views</th>
                </tr>
              </thead>
              <tbody>
                {groups.map((group) => (
                  <tr key={String(group.program_id)}>
                    <td data-label="Rank">{group.ranking ?? "—"}</td>
                    <td data-label="Channel">{group.channel_name}</td>
                    <th scope="row">{group.program_name}</th>
                    <td data-label="Clips">{formatNumber(group.clip_count)}</td>
                    <td data-label="Clip views">{formatNumber(group.clip_views)}</td>
                    <td data-label="Full-program views">{formatNumber(group.full_program_views)}</td>
                    <td data-label="Combined upload views">{formatNumber(group.combined_upload_views)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableFrame>
        ) : (
          <EmptyState
            compact
            title="No mapped program uploads"
            description="The report is still valid. Videos without a complete Program Registry mapping appear below."
          />
        )}
      </Section>
      <Section
        title="Uploads"
        description="Original titles, direct sources, stored observations, mapping state, and freshness."
      >
        <StoredVideoTable videos={videos} label="Stored report uploads" />
      </Section>
      {unassigned.length ? (
        <Section
          title="Unassigned uploads"
          description="Incomplete Program Registry data does not block report generation."
        >
          <StoredVideoTable videos={unassigned} label="Unassigned report uploads" />
        </Section>
      ) : null}
    </>
  );
}

function StoredVideoTable({
  videos,
  label
}: {
  videos: NonNullable<ReportDetail["video_table"]>;
  label: string;
}) {
  if (!videos.length) {
    return (
      <EmptyState
        compact
        title="No stored uploads in this window"
        description="The report contains no qualifying stored rows and has not been filled with demo data."
      />
    );
  }
  return (
    <TableFrame label={label}>
      <table className="data-table data-table--reports">
        <thead>
          <tr>
            <th scope="col">Video</th>
            <th scope="col">Channel</th>
            <th scope="col">Program</th>
            <th scope="col">Published</th>
            <th scope="col">Current views</th>
            <th scope="col">6h movement</th>
            <th scope="col">24h movement</th>
            <th scope="col">Type</th>
            <th scope="col">Freshness</th>
          </tr>
        </thead>
        <tbody>
          {videos.map((video) => (
            <tr key={String(video.video_id)}>
              <th scope="row">
                <a href={video.youtube_url} target="_blank" rel="noreferrer">
                  {video.title}
                </a>
              </th>
              <td data-label="Channel">{video.channel_name}</td>
              <td data-label="Program">{video.program_name ?? "Unassigned"}</td>
              <td data-label="Published"><Timestamp value={video.published_at} /></td>
              <td data-label="Current views">{formatNumber(video.current_views)}</td>
              <td data-label="6h movement">{formatNumber(video.views_gained_6h)}</td>
              <td data-label="24h movement">{formatNumber(video.views_gained_24h)}</td>
              <td data-label="Type"><StateTag state={video.upload_classification} /></td>
              <td data-label="Freshness"><StateTag state={video.freshness_status} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableFrame>
  );
}
