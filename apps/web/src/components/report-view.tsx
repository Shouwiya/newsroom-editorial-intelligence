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
  VideoTable,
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
  Timestamp,
} from "@/components/ui";
import {
  formatDate,
  formatDateTime,
  formatNumber,
  sentenceCase,
} from "@/lib/format";
import type {
  RawReportPresentation,
  ReportDetail,
  StoredReportVideo,
} from "@/lib/types";

export function ReportView({
  report,
  print = false,
  deliveryControl,
  workflowControl,
}: {
  report: ReportDetail;
  print?: boolean;
  deliveryControl?: ReactNode;
  workflowControl?: ReactNode;
}) {
  return (
    <article
      className={
        print
          ? "intelligence-report intelligence-report--print"
          : "intelligence-report"
      }
    >
      <PageHeader
        eyebrow={sentenceCase(report.report_type)}
        title={report.title ?? "Editorial intelligence report"}
        description={`Coverage: ${formatDateTime(report.coverage_start)} – ${formatDateTime(
          report.coverage_end,
        )}`}
        meta={
          <>
            <FreshnessIndicator freshness={report.freshness} />
            <span>
              Generated <Timestamp value={report.generated_at} />
            </span>
            {report.version ? <span>Version {report.version}</span> : null}
          </>
        }
        actions={
          print ? null : (
            <>
              <Link
                className="button button--secondary"
                href={`/reports/${report.id}/print`}
              >
                <Printer aria-hidden="true" />
                Print view
              </Link>
              {report.pdf_url ? (
                <Link
                  className="button button--secondary"
                  href={report.pdf_url}
                >
                  <Download aria-hidden="true" />
                  PDF
                </Link>
              ) : null}
              <Link
                className="button button--secondary"
                href={report.csv_url ?? `/api/reports/${report.id}/export.csv`}
              >
                <Download aria-hidden="true" />
                Underlying CSV
              </Link>
              {report.xlsx_export?.available ? (
                <Link
                  className="button button--secondary"
                  href={report.xlsx_export.url}
                >
                  <Download aria-hidden="true" />
                  Download Excel
                </Link>
              ) : (
                <button
                  className="button button--secondary"
                  type="button"
                  disabled
                  title="Excel export requires the approved spreadsheet runtime."
                >
                  <Download aria-hidden="true" />
                  Download Excel
                </button>
              )}
              {workflowControl}
            </>
          )
        }
      />

      {report.freshness?.state === "stale" ||
      report.freshness?.state === "unknown" ? (
        <Notice tone="warning" title="Report freshness requires attention">
          This report remains available for audit, but its evidence should be
          checked against the observation timestamps before use.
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
          <Section
            title="Executive briefing"
            description="What changed, what matters, and what leadership must decide."
          >
            <DevelopmentList items={report.executive_briefing ?? []} />
          </Section>

          <Section
            title="Competitor scoreboard"
            description="Channels normalized by comparable video age and recent history."
          >
            <DataScope scope="public" />
            <ChannelTable channels={report.competitor_scoreboard ?? []} />
          </Section>

          <Section
            title="Top-performing videos"
            description="The concise report list links back to auditable source records."
          >
            <VideoTable videos={report.top_videos ?? []} />
          </Section>

          <Section
            title="Why the winners won"
            description="Patterns are correlational unless stronger evidence is stated."
          >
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
              {report.owned_metrics.map((metric) => (
                <MetricReadout key={metric.label} metric={metric} />
              ))}
            </div>
          ) : (
            <EmptyState
              compact
              title="Owned analytics not included"
              description="The report does not have authorized owned-channel metrics for this coverage window."
            />
          )}

          <div className="dashboard-grid">
            <Section
              title="Missed opportunities"
              description="High-response topics where a distinct owned-newsroom gap remained."
            >
              <OpportunityList items={report.missed_opportunities ?? []} />
            </Section>
            <Section
              title="Saturated stories"
              description="Generic angles with concentrated monitored coverage."
            >
              <TopicMatrix topics={report.saturated_topics ?? []} />
            </Section>
          </div>

          <Section
            title="Recommended actions"
            description="Prioritized decisions with owners, evidence, deadlines, and success measures."
          >
            <RecommendationList
              recommendations={report.recommended_actions ?? []}
            />
          </Section>
        </>
      )}

      {!report.raw_only_reporting ? (
        <Section
          title="Methodology and limitations"
          description="Metric provenance and model context for this report version."
        >
          {report.methodology?.length ? (
            <div className="methodology-list">
              {report.methodology.map((method, index) => (
                <article key={`${method.source}-${index}`}>
                  <h3>{method.source}</h3>
                  <dl>
                    <div>
                      <dt>Definition</dt>
                      <dd>{method.definition ?? "Not supplied"}</dd>
                    </div>
                    <div>
                      <dt>Observation window</dt>
                      <dd>{method.observation_window ?? "Not supplied"}</dd>
                    </div>
                    <div>
                      <dt>Sample size</dt>
                      <dd>{method.sample_size ?? "Not supplied"}</dd>
                    </div>
                    <div>
                      <dt>Confidence</dt>
                      <dd>{method.confidence ?? "Not supplied"}</dd>
                    </div>
                    <div>
                      <dt>Limitation</dt>
                      <dd>{method.limitation ?? "Not supplied"}</dd>
                    </div>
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
      ) : null}
    </article>
  );
}

function RawOnlyReportSections({ report }: { report: ReportDetail }) {
  const videos = [...(report.video_table ?? [])].sort((left, right) =>
    String(right.published_at).localeCompare(String(left.published_at)),
  );
  const rowsById = new Map(
    videos.map((video) => [String(video.video_id), video]),
  );
  const presentation = report.raw_report ?? {};
  const summary = presentation.executive_summary ?? {
    upload_count: videos.length,
    monitored_channel_count: new Set(videos.map((video) => video.channel_id))
      .size,
    channels_with_uploads: new Set(videos.map((video) => video.channel_id))
      .size,
    current_views_available: videos.filter(
      (video) => video.current_views != null,
    ).length,
    recent_movement_available: videos.filter(
      (video) =>
        video.views_gained_24h != null || video.views_gained_6h != null,
    ).length,
    attention_channel_count: report.freshness?.state === "fresh" ? 0 : 1,
  };
  const keyVideos = (
    presentation.key_upload_ids?.length
      ? presentation.key_upload_ids.map((id) => rowsById.get(String(id)))
      : videos.slice(0, 6)
  ).filter((video): video is StoredReportVideo => Boolean(video));
  const recentActivity =
    presentation.recent_activity ?? fallbackRecentActivity(videos);
  const channelSections =
    presentation.channel_sections ?? fallbackChannelSections(videos);
  const exceptions =
    presentation.exceptions ?? fallbackExceptions(report, videos);
  const methodology = report.raw_methodology;
  return (
    <div className="raw-report">
      <Notice tone="success" title="Pre-approval raw-only report">
        A concise management view of stored YouTube API observations. Recent
        movement is simple subtraction calculated independently by Newsroom
        Editorial Intelligence.
      </Notice>

      <section className="raw-report-section raw-report-executive">
        <div className="raw-report-section__heading">
          <div>
            <p className="eyebrow">At a glance</p>
            <h2>Executive summary</h2>
          </div>
          <p>Data cutoff: {formatDateTime(report.data_cutoff)}</p>
        </div>
        <div className="raw-report-summary-grid">
          <ReportFact value={summary.upload_count} label="Uploads" />
          <ReportFact
            value={summary.monitored_channel_count}
            label="Monitored channels"
          />
          <ReportFact
            value={`${formatNumber(summary.current_views_available)} / ${formatNumber(summary.upload_count)}`}
            label="View totals available"
          />
          <ReportFact
            value={`${formatNumber(summary.recent_movement_available)} / ${formatNumber(summary.upload_count)}`}
            label="Recent movement available"
          />
          <ReportFact
            value={sentenceCase(report.freshness?.state)}
            label="Collection status"
            tone={summary.attention_channel_count > 0 ? "attention" : "normal"}
          />
        </div>
        <p className="raw-report-note">
          Window: {formatDateTime(report.coverage_start)} –{" "}
          {formatDateTime(report.coverage_end)}. These facts are descriptive; no
          recommendation or competitive score is generated.
        </p>
      </section>

      <section className="raw-report-section">
        <ReportSectionHeading
          eyebrow="Fast read"
          title="Key uploads"
          description="Newest uploads first. Publication time is a source field; this is not a performance or channel ranking."
        />
        <CompactUploadTable videos={keyVideos} label="Key uploads" />
      </section>

      <section className="raw-report-section">
        <ReportSectionHeading
          eyebrow="Publishing cadence"
          title="Recent activity"
          description="Factual publication counts during the reporting window."
        />
        {recentActivity.length ? (
          <TableFrame label="Recent publication activity">
            <table className="data-table data-table--reports raw-report-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Uploads</th>
                  <th>Channels</th>
                  <th>Published by</th>
                </tr>
              </thead>
              <tbody>
                {recentActivity.map((activity) => (
                  <tr key={activity.date}>
                    <th scope="row">{formatDate(activity.date)}</th>
                    <td data-label="Uploads">
                      {formatNumber(activity.upload_count)}
                    </td>
                    <td data-label="Channels">
                      {formatNumber(activity.channel_count)}
                    </td>
                    <td data-label="Published by">
                      {activity.channel_names.join(", ") || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableFrame>
        ) : (
          <EmptyState
            compact
            title="No publication activity"
            description="No uploads fall within this reporting window."
          />
        )}
      </section>

      <section className="raw-report-section raw-report-channels">
        <ReportSectionHeading
          eyebrow="Monitored sources"
          title="Channel sections"
          description="Channels are alphabetical and never ranked against one another."
        />
        <div className="raw-report-channel-list">
          {channelSections.map((channel) => {
            const channelVideos = channel.recent_video_ids
              .map((id) => rowsById.get(String(id)))
              .filter((video): video is StoredReportVideo => Boolean(video));
            return (
              <article
                className="raw-report-channel"
                key={String(channel.channel_id)}
              >
                <header>
                  <div>
                    <h3>
                      {channel.youtube_channel_url ? (
                        <a
                          href={channel.youtube_channel_url}
                          target="_blank"
                          rel="noreferrer"
                        >
                          {channel.channel_name}
                        </a>
                      ) : (
                        channel.channel_name
                      )}
                    </h3>
                    <p>
                      {formatNumber(channel.upload_count)} uploads in this
                      window
                    </p>
                  </div>
                  <div className="raw-report-channel__freshness">
                    <StateTag state={channel.freshness_status} />
                    <span>
                      Last success: {formatDateTime(channel.last_success)}
                    </span>
                  </div>
                </header>
                <ChannelUploadTable
                  videos={channelVideos}
                  label={`${channel.channel_name} recent uploads`}
                />
              </article>
            );
          })}
        </div>
      </section>

      <section className="raw-report-section">
        <ReportSectionHeading
          eyebrow="Operational review"
          title="Exceptions and data quality"
          description="Only collection and source-data issues that may affect interpretation."
        />
        {exceptions.length ? (
          <ul className="raw-report-exceptions">
            {exceptions.map((exception, index) => (
              <li key={`${exception.code}-${index}`}>
                <StateTag state="attention" />
                <div>
                  <strong>{exception.title}</strong>
                  <p>{exception.detail ?? "Review the stored evidence."}</p>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState
            compact
            title="No reportable exceptions"
            description="Collection freshness and stored observation availability do not require attention for this snapshot."
          />
        )}
      </section>

      <section className="raw-report-section raw-report-evidence">
        <ReportSectionHeading
          eyebrow="Audit trail"
          title="Detailed evidence"
          description="The complete stored row set, with direct source links and observation provenance."
        />
        <EvidenceTable videos={videos} />
      </section>

      <section className="raw-report-section raw-report-methodology">
        <ReportSectionHeading
          eyebrow="How to read this report"
          title="Methodology"
          description="Source, calculation, freshness, and generation boundaries."
        />
        <div className="raw-report-method-grid">
          <article>
            <h3>Source</h3>
            <p>
              Stored public metadata and statistics previously returned by the
              YouTube Data API.
            </p>
          </article>
          <article>
            <h3>Snapshots</h3>
            <p>
              Counts use the latest valid stored observation no later than the
              report cutoff.
            </p>
          </article>
          <article>
            <h3>Simple calculations</h3>
            <p>
              {methodology?.views_definition ??
                "Movement is simple subtraction between valid stored observations."}
            </p>
          </article>
          <article>
            <h3>Provider calls</h3>
            <p>
              {formatNumber(
                methodology?.provider_requests_during_generation ?? 0,
              )}{" "}
              additional YouTube requests during generation.
            </p>
          </article>
        </div>
        {methodology?.limitations?.length ? (
          <ul className="raw-report-limitations">
            {methodology.limitations.map((limitation) => (
              <li key={limitation}>{limitation}</li>
            ))}
          </ul>
        ) : null}
      </section>
    </div>
  );
}

function ReportFact({
  value,
  label,
  tone = "normal",
}: {
  value: number | string;
  label: string;
  tone?: "normal" | "attention";
}) {
  return (
    <div className={`raw-report-fact raw-report-fact--${tone}`}>
      <strong>{typeof value === "number" ? formatNumber(value) : value}</strong>
      <span>{label}</span>
    </div>
  );
}

function ReportSectionHeading({
  eyebrow,
  title,
  description,
}: {
  eyebrow: string;
  title: string;
  description: string;
}) {
  return (
    <div className="raw-report-section__heading">
      <div>
        <p className="eyebrow">{eyebrow}</p>
        <h2>{title}</h2>
      </div>
      <p>{description}</p>
    </div>
  );
}

function movementLabel(video: StoredReportVideo): string {
  if (video.views_gained_24h != null)
    return `${video.views_gained_24h >= 0 ? "+" : ""}${formatNumber(video.views_gained_24h)} / 24h`;
  if (video.views_gained_6h != null)
    return `${video.views_gained_6h >= 0 ? "+" : ""}${formatNumber(video.views_gained_6h)} / 6h`;
  return "—";
}

function CompactUploadTable({
  videos,
  label,
}: {
  videos: StoredReportVideo[];
  label: string;
}) {
  if (!videos.length)
    return (
      <EmptyState
        compact
        title="No stored uploads in this window"
        description="No rows were fabricated."
      />
    );
  return (
    <TableFrame label={label}>
      <table className="data-table data-table--reports raw-report-table">
        <thead>
          <tr>
            <th>Video</th>
            <th>Channel</th>
            <th>Published</th>
            <th>Current views</th>
            <th>Recent movement</th>
            <th>Freshness / source</th>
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
              <td data-label="Published">
                <Timestamp value={video.published_at} />
              </td>
              <td data-label="Current views">
                {formatNumber(video.current_views)}
              </td>
              <td data-label="Recent movement">{movementLabel(video)}</td>
              <td data-label="Freshness / source">
                <StateTag state={video.freshness_status} />
                <a
                  className="raw-report-source"
                  href={video.youtube_url}
                  target="_blank"
                  rel="noreferrer"
                >
                  YouTube source
                </a>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableFrame>
  );
}

function ChannelUploadTable({
  videos,
  label,
}: {
  videos: StoredReportVideo[];
  label: string;
}) {
  if (!videos.length)
    return (
      <p className="raw-report-empty-line">
        No uploads in this reporting window.
      </p>
    );
  return (
    <TableFrame label={label}>
      <table className="data-table data-table--reports raw-report-table">
        <thead>
          <tr>
            <th>Recent upload</th>
            <th>Published</th>
            <th>Current views</th>
            <th>Recent movement</th>
            <th>Freshness / source</th>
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
              <td data-label="Published">
                <Timestamp value={video.published_at} />
              </td>
              <td data-label="Current views">
                {formatNumber(video.current_views)}
              </td>
              <td data-label="Recent movement">{movementLabel(video)}</td>
              <td data-label="Freshness / source">
                <StateTag state={video.freshness_status} />
                <a
                  className="raw-report-source"
                  href={video.youtube_url}
                  target="_blank"
                  rel="noreferrer"
                >
                  Source
                </a>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableFrame>
  );
}

function EvidenceTable({ videos }: { videos: StoredReportVideo[] }) {
  if (!videos.length)
    return (
      <EmptyState
        compact
        title="No stored evidence"
        description="No rows were fabricated."
      />
    );
  return (
    <TableFrame label="Detailed report evidence">
      <table className="data-table data-table--reports raw-report-table raw-report-evidence-table">
        <thead>
          <tr>
            <th>Video</th>
            <th>Channel</th>
            <th>Published</th>
            <th>Raw statistics</th>
            <th>Observation</th>
            <th>Source status</th>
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
              <td data-label="Published">
                <Timestamp value={video.published_at} />
              </td>
              <td data-label="Raw statistics">
                <span>Views {formatNumber(video.current_views)}</span>
                <span>Likes {formatNumber(video.current_likes)}</span>
                <span>Comments {formatNumber(video.current_comments)}</span>
              </td>
              <td data-label="Observation">
                <span>{formatNumber(video.observation_count)} snapshots</span>
                <span>
                  <Timestamp value={video.last_refreshed_at} />
                </span>
              </td>
              <td data-label="Source status">
                <StateTag state={video.freshness_status} />
                <span>{sentenceCase(video.availability_status)}</span>
                <a
                  className="raw-report-source"
                  href={video.youtube_url}
                  target="_blank"
                  rel="noreferrer"
                >
                  YouTube · {sentenceCase(video.provenance)}
                </a>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableFrame>
  );
}

function fallbackRecentActivity(
  videos: StoredReportVideo[],
): NonNullable<RawReportPresentation["recent_activity"]> {
  const activity = new Map<
    string,
    { date: string; upload_count: number; channel_names: Set<string> }
  >();
  for (const video of videos) {
    const date = video.published_at.slice(0, 10);
    const row = activity.get(date) ?? {
      date,
      upload_count: 0,
      channel_names: new Set<string>(),
    };
    row.upload_count += 1;
    row.channel_names.add(video.channel_name);
    activity.set(date, row);
  }
  return [...activity.values()]
    .sort((left, right) => right.date.localeCompare(left.date))
    .map((item) => ({
      date: item.date,
      upload_count: item.upload_count,
      channel_count: item.channel_names.size,
      channel_names: [...item.channel_names].sort((left, right) =>
        left.localeCompare(right),
      ),
    }));
}

function fallbackChannelSections(
  videos: StoredReportVideo[],
): NonNullable<RawReportPresentation["channel_sections"]> {
  const channels = new Map<string, StoredReportVideo[]>();
  for (const video of videos)
    channels.set(String(video.channel_id), [
      ...(channels.get(String(video.channel_id)) ?? []),
      video,
    ]);
  return [...channels.entries()]
    .map(([channelId, rows]) => ({
      channel_id: channelId,
      youtube_channel_id: rows[0]?.youtube_channel_id,
      youtube_channel_url: rows[0]?.youtube_channel_url,
      channel_name: rows[0]?.channel_name ?? "Unknown channel",
      upload_count: rows.length,
      freshness_status: rows.some((row) => row.freshness_status !== "fresh")
        ? "attention"
        : "fresh",
      last_success:
        rows
          .map((row) => row.last_refreshed_at)
          .filter(Boolean)
          .sort()
          .at(-1) ?? null,
      recent_video_ids: rows.slice(0, 5).map((row) => row.video_id),
    }))
    .sort((left, right) => left.channel_name.localeCompare(right.channel_name));
}

function fallbackExceptions(
  report: ReportDetail,
  videos: StoredReportVideo[],
): NonNullable<RawReportPresentation["exceptions"]> {
  const exceptions: NonNullable<RawReportPresentation["exceptions"]> = [];
  if (report.freshness?.state !== "fresh")
    exceptions.push({
      code: "collection_freshness",
      title: "Collection freshness requires attention",
      detail: report.freshness?.message,
    });
  const missing = videos.filter((video) => !video.observation_count).length;
  if (missing)
    exceptions.push({
      code: "missing_observations",
      title: "Uploads without statistical observations",
      detail: `${missing} upload(s) have no valid stored observation at the cutoff.`,
    });
  return exceptions;
}

function BasicStoredReportSections({ report }: { report: ReportDetail }) {
  const groups = report.program_groups ?? [];
  const videos = report.video_table ?? [];
  const unassigned = report.unassigned_uploads ?? [];
  return (
    <>
      <Notice tone="success" title="Basic report available from stored data">
        Generated from an immutable database snapshot. No YouTube request was
        made during report generation.
      </Notice>
      {report.advanced_intelligence &&
      !report.advanced_intelligence.available ? (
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
                  <td data-label="Uploads">
                    {formatNumber(
                      report.period_comparison.recent_24h.upload_count,
                    )}
                  </td>
                  <td data-label="Stored current views">
                    {formatNumber(
                      report.period_comparison.recent_24h.stored_current_views,
                    )}
                  </td>
                  <td data-label="Missing totals">
                    {formatNumber(
                      report.period_comparison.recent_24h.missing_current_views,
                    )}
                  </td>
                </tr>
                <tr>
                  <th scope="row">Previous 24 hours</th>
                  <td data-label="Uploads">
                    {formatNumber(
                      report.period_comparison.prior_24h.upload_count,
                    )}
                  </td>
                  <td data-label="Stored current views">
                    {formatNumber(
                      report.period_comparison.prior_24h.stored_current_views,
                    )}
                  </td>
                  <td data-label="Missing totals">
                    {formatNumber(
                      report.period_comparison.prior_24h.missing_current_views,
                    )}
                  </td>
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
                    <td data-label="Clip views">
                      {formatNumber(group.clip_views)}
                    </td>
                    <td data-label="Full-program views">
                      {formatNumber(group.full_program_views)}
                    </td>
                    <td data-label="Combined upload views">
                      {formatNumber(group.combined_upload_views)}
                    </td>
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
          <StoredVideoTable
            videos={unassigned}
            label="Unassigned report uploads"
          />
        </Section>
      ) : null}
    </>
  );
}

function StoredVideoTable({
  videos,
  label,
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
              <td data-label="Published">
                <Timestamp value={video.published_at} />
              </td>
              <td data-label="Current views">
                {formatNumber(video.current_views)}
              </td>
              <td data-label="6h movement">
                {formatNumber(video.views_gained_6h)}
              </td>
              <td data-label="24h movement">
                {formatNumber(video.views_gained_24h)}
              </td>
              <td data-label="Type">
                <StateTag state={video.upload_classification} />
              </td>
              <td data-label="Freshness">
                <StateTag state={video.freshness_status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableFrame>
  );
}
