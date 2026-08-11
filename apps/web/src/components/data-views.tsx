import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  CalendarClock,
  CheckCircle2,
  CircleDot,
  Clock3,
  ExternalLink,
  Info,
  Lightbulb,
  LockKeyhole,
  Target
} from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { AttentionBar, Sparkline } from "@/components/charts";
import {
  Deadline,
  EmptyState,
  FreshnessIndicator,
  MethodologyDisclosure,
  MomentumTag,
  StateTag,
  TableFrame,
  Thumbnail,
  Timestamp
} from "@/components/ui";
import {
  formatAge,
  formatCompactNumber,
  formatDate,
  formatDuration,
  formatMultiplier,
  formatPercent,
  idPath,
  sentenceCase
} from "@/lib/format";
import type {
  Alert,
  AnalysisFinding,
  ChannelSummary,
  Development,
  Opportunity,
  OutcomeSummary,
  Recommendation,
  ReportSummary,
  ServiceHealth,
  Topic,
  Video
} from "@/lib/types";
import type { VideoSort } from "@/lib/video-explorer";

function uniqueStrings(...groups: Array<string[] | undefined>): string[] {
  const seen = new Set<string>();
  return groups.flatMap((group) =>
    (group ?? []).flatMap((item) => {
      const cleaned = item.trim();
      const key = cleaned.toLocaleLowerCase();
      if (!cleaned || seen.has(key)) return [];
      seen.add(key);
      return [cleaned];
    })
  );
}

export function DevelopmentList({ items }: { items: Development[] }) {
  if (items.length === 0) {
    return (
      <EmptyState
        compact
        title="No briefing findings yet"
        description="Findings appear after enough valid snapshots exist for comparison. No substitute narrative has been generated."
      />
    );
  }
  return (
    <ol className="development-list">
      {items.slice(0, 3).map((item, index) => (
        <li key={item.id}>
          <span className="development-index">{String(index + 1).padStart(2, "0")}</span>
          <div className="development-copy">
            <div className="development-heading">
              <h3>{item.title}</h3>
              {item.status ? <MomentumTag state={item.status} /> : null}
            </div>
            {item.summary ? <p>{item.summary}</p> : null}
            <dl className="development-brief">
              {item.why_it_matters ? (
                <div>
                  <dt>Why it matters</dt>
                  <dd>{item.why_it_matters}</dd>
                </div>
              ) : null}
              {item.action ? (
                <div>
                  <dt>Editorial action</dt>
                  <dd>{item.action}</dd>
                </div>
              ) : null}
              {item.useful_until ? (
                <div>
                  <dt>Useful until</dt>
                  <dd><Timestamp value={item.useful_until} /></dd>
                </div>
              ) : null}
              {item.confidence ? (
                <div>
                  <dt>Confidence</dt>
                  <dd>{String(item.confidence)}</dd>
                </div>
              ) : null}
            </dl>
            {item.limitation ? <p className="limitation">Limitation: {item.limitation}</p> : null}
          </div>
        </li>
      ))}
    </ol>
  );
}

export function OpportunityList({ items }: { items: Opportunity[] }) {
  if (items.length === 0) {
    return (
      <EmptyState
        compact
        title="No supported opportunity"
        description="The current evidence does not establish an actionable coverage gap."
      />
    );
  }
  return (
    <div className="opportunity-list">
      {items.map((item) => (
        <article className="opportunity-row" key={item.id}>
          <div className="opportunity-row__icon" aria-hidden="true"><Target /></div>
          <div>
            <div className="opportunity-row__heading">
              <h3>{item.topic}</h3>
              {item.state ? <MomentumTag state={item.state} /> : null}
            </div>
            {item.gap ? <p>{item.gap}</p> : null}
            <div className="opportunity-evidence">
              {item.covering_channels !== null && item.covering_channels !== undefined ? (
                <span>{item.covering_channels} monitored channels</span>
              ) : null}
              {item.relative_performance !== null && item.relative_performance !== undefined ? (
                <span>{formatMultiplier(item.relative_performance)} comparable baseline</span>
              ) : null}
              {item.confidence ? <span>{String(item.confidence)} confidence</span> : null}
            </div>
            {item.action ? <p className="recommended-copy"><strong>Recommended:</strong> {item.action}</p> : null}
          </div>
          {item.topic_id ? (
            <Link className="row-link" href={`/topics?topic=${idPath(item.topic_id)}`}>
              Inspect topic<span className="sr-only"> {item.topic}</span>
            </Link>
          ) : null}
        </article>
      ))}
    </div>
  );
}

export function ChannelTable({
  channels,
  derivedEnabled = true
}: {
  channels: ChannelSummary[];
  derivedEnabled?: boolean;
}) {
  if (channels.length === 0) {
    return (
      <EmptyState
        title="No monitored competitors"
        description={
          derivedEnabled
            ? "Add competitor channels in Settings, run the initial import, and allow enough time for comparable-age snapshots."
            : "Add competitor channels in Settings and run the initial raw metadata import."
        }
        action={<Link className="button" href="/settings">Manage competitors</Link>}
      />
    );
  }
  const usesLatestSampledViews = derivedEnabled && channels.some(
    (channel) => channel.latest_sampled_views !== null && channel.latest_sampled_views !== undefined
  );
  return (
    <TableFrame label={derivedEnabled ? "Competitor scoreboard" : "Monitored channel metadata"}>
      <table className="data-table data-table--channels">
        <thead>
          <tr>
            <th scope="col">Channel</th>
            <th scope="col" className="numeric">Uploads</th>
            {!derivedEnabled ? <th scope="col" className="numeric">Subscribers</th> : null}
            {!derivedEnabled ? <th scope="col" className="numeric">Channel views</th> : null}
            {!derivedEnabled ? <th scope="col" className="numeric">Public videos</th> : null}
            {derivedEnabled ? <>
            <th scope="col" className="numeric">
              {usesLatestSampledViews ? "Latest sampled views" : "Period views"}
            </th>
            <th scope="col">Age-relative</th>
            <th scope="col">Best upload</th>
            <th scope="col">Momentum</th>
            <th scope="col">Strongest topic</th>
            <th scope="col">Prior period</th>
            </> : null}
            <th scope="col">Cadence</th>
            <th scope="col">Freshness</th>
          </tr>
        </thead>
        <tbody>
          {channels.map((channel) => (
            <tr key={channel.id}>
              <th scope="row">
                <Link className="entity-link" href={`/competitors/${idPath(channel.id)}`}>
                  {channel.thumbnail_url ? (
                    <img src={channel.thumbnail_url} alt="" width={36} height={36} loading="lazy" />
                  ) : (
                    <span className="channel-initial" aria-hidden="true">
                      {channel.name.slice(0, 1).toUpperCase()}
                    </span>
                  )}
                  <span>
                    <strong dir="auto">{channel.name}</strong>
                    <small>{channel.handle ?? channel.priority_tier ?? "Monitored channel"}</small>
                  </span>
                </Link>
              </th>
              <td className="numeric">{formatCompactNumber(channel.upload_count)}</td>
              {!derivedEnabled ? <td className="numeric">{formatCompactNumber(channel.subscriber_count)}</td> : null}
              {!derivedEnabled ? <td className="numeric">{formatCompactNumber(channel.total_view_count)}</td> : null}
              {!derivedEnabled ? <td className="numeric">{formatCompactNumber(channel.total_video_count)}</td> : null}
              {derivedEnabled ? <>
              <td className="numeric">
                {formatCompactNumber(
                  usesLatestSampledViews
                    ? channel.latest_sampled_views
                    : channel.report_period_views
                )}
              </td>
              <td>{formatMultiplier(channel.median_relative_performance)}</td>
              <td>
                {channel.best_video ? (
                  <Link className="video-mini" href={`/videos/${idPath(channel.best_video.id)}`}>
                    <Thumbnail src={channel.best_video.thumbnail_url} title={channel.best_video.title} />
                    <span dir="auto">{channel.best_video.title}</span>
                  </Link>
                ) : (
                  "—"
                )}
              </td>
              <td><MomentumTag state={channel.momentum} /></td>
              <td>{channel.strongest_topic ?? "—"}</td>
              <td>
                {channel.period_change === null || channel.period_change === undefined
                  ? "—"
                  : formatPercent(channel.period_change)}
              </td>
              </> : null}
              <td>{channel.cadence ?? "—"}</td>
              <td><FreshnessIndicator freshness={channel.freshness} compact /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableFrame>
  );
}

export function VideoTable({
  videos,
  emptyTitle = "No videos match this view",
  sort,
  sortHref,
  derivedEnabled = true
}: {
  videos: Video[];
  emptyTitle?: string;
  sort?: VideoSort;
  sortHref?: (sort: VideoSort) => string;
  derivedEnabled?: boolean;
}) {
  if (videos.length === 0) {
    return (
      <EmptyState
        title={emptyTitle}
        description="Adjust the filters or wait for the next successful collection. Missing data is not replaced with estimates."
      />
    );
  }
  return (
    <TableFrame label="Video intelligence">
      <table className="data-table data-table--videos">
        <thead>
          <tr>
            <th scope="col">Video</th>
            <SortableVideoHeader
              label="Published"
              field="published_at"
              sort={sort}
              sortHref={sortHref}
              information="The original YouTube publication time, displayed in Asia/Karachi."
            />
            <SortableVideoHeader
              label="Views"
              field="views"
              sort={sort}
              sortHref={sortHref}
              numeric
              information="Latest publicly available lifetime view count reported by the YouTube Data API."
            />
            {derivedEnabled ? <>
            <SortableVideoHeader
              label="Recent velocity"
              field="recent_velocity"
              sort={sort}
              sortHref={sortHref}
              numeric
              derived
              derivedEnabled={derivedEnabled}
              information="Estimated views gained per hour between recent stored observations. Requires multiple snapshots and permitted derived calculations."
            />
            <SortableVideoHeader
              label="Relative performance"
              field="relative_performance"
              sort={sort}
              sortHref={sortHref}
              derived
              derivedEnabled={derivedEnabled}
              information="Compares a video with the channel's historical videos at a similar age. This is independently calculated and is not a YouTube-provided metric."
            />
            <SortableVideoHeader
              label="Momentum"
              field="momentum"
              sort={sort}
              sortHref={sortHref}
              derived
              derivedEnabled={derivedEnabled}
              information="Summary state based on recent growth, acceleration, and channel-relative performance. This is independently calculated and may be unavailable when data or policy permission is insufficient."
            />
            </> : null}
            {derivedEnabled ? <th scope="col">
              <span className="video-header-label">
                Topic
                <HeaderInformation
                  label="Topic"
                  text="An internally assigned topic. It is not a YouTube category unless explicitly labelled otherwise."
                />
              </span>
            </th> : null}
            <SortableVideoHeader
              label={derivedEnabled ? "Duration / format" : "Duration"}
              field="duration"
              sort={sort}
              sortHref={sortHref}
            />
            <SortableVideoHeader
              label="Freshness"
              field="freshness"
              sort={sort}
              sortHref={sortHref}
              information="How recently this video's statistics were successfully refreshed."
            />
          </tr>
        </thead>
        <tbody>
          {videos.map((video) => (
            <tr key={video.id}>
              <th scope="row">
                <Link className="video-cell" href={`/videos/${idPath(video.id)}`}>
                  <Thumbnail src={video.thumbnail_url} title={video.title} />
                  <span>
                    <strong dir="auto">{video.title}</strong>
                    <small dir="auto">{video.channel_name}</small>
                  </span>
                </Link>
              </th>
              <td>
                <span className="stacked-cell">
                  <Timestamp value={video.published_at} fallback="Unknown" />
                  <small>{formatAge(video.age_seconds)} old</small>
                </span>
              </td>
              <td className="numeric">{formatCompactNumber(video.views)}</td>
              {derivedEnabled ? <td className="numeric">
                {video.recent_velocity === null || video.recent_velocity === undefined
                  ? "—"
                  : `${formatCompactNumber(video.recent_velocity)}/h`}
              </td> : null}
              {derivedEnabled ? <td>
                <span className="metric-with-info">
                  {formatMultiplier(video.relative_performance)}
                  {video.provenance ? (
                    <MethodologyDisclosure provenance={video.provenance} label="relative performance" />
                  ) : null}
                </span>
              </td> : null}
              {derivedEnabled ? <td><MomentumTag state={video.momentum} /></td> : null}
              {derivedEnabled ? <td>{video.topic ?? "Unclassified"}</td> : null}
              <td>
                <span className="stacked-cell">
                  {derivedEnabled ? <span>{sentenceCase(video.format)}</span> : null}
                  <small>{formatDuration(video.duration_seconds)}</small>
                </span>
              </td>
              <td><FreshnessIndicator freshness={video.freshness} compact /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableFrame>
  );
}

function HeaderInformation({ label, text }: { label: string; text: string }) {
  return (
    <details className="header-information">
      <summary role="button" aria-label={`About ${label}`}>
        <Info aria-hidden="true" />
      </summary>
      <span className="header-information__tooltip" role="tooltip">
        {text}
      </span>
    </details>
  );
}

function SortableVideoHeader({
  label,
  field,
  sort,
  sortHref,
  information,
  numeric = false,
  derived = false,
  derivedEnabled = true
}: {
  label: string;
  field: string;
  sort?: VideoSort;
  sortHref?: (sort: VideoSort) => string;
  information?: string;
  numeric?: boolean;
  derived?: boolean;
  derivedEnabled?: boolean;
}) {
  const active = sort?.replace(/^-/, "") === field;
  const descending = active && sort?.startsWith("-");
  const nextSort = (descending ? field : `-${field}`) as VideoSort;
  const direction = descending ? "descending" : "ascending";
  const nextDirection = descending ? "ascending" : "descending";
  const locked = derived && !derivedEnabled;
  return (
    <th
      scope="col"
      className={`${numeric ? "numeric " : ""}${active ? "video-sort-active" : ""}`.trim()}
      aria-sort={active ? direction : "none"}
    >
      <span className="video-header-label">
        {sortHref && !locked ? (
          <a
            className="video-sort-control"
            href={sortHref(nextSort)}
            title={`Sort ${label.toLocaleLowerCase()} ${nextDirection}`}
          >
            <span>{label}</span>
            {active ? (
              descending ? (
                <ArrowDown aria-hidden="true" />
              ) : (
                <ArrowUp aria-hidden="true" />
              )
            ) : (
              <ArrowUpDown
                className="video-sort-control__idle"
                aria-hidden="true"
              />
            )}
            <span className="sr-only">
              {active ? `Sorted ${direction}. ` : ""}
              Activate to sort {nextDirection}.
            </span>
          </a>
        ) : (
          <span
            className={`video-sort-control${locked ? " video-sort-control--locked" : ""}`}
            aria-disabled={locked || undefined}
            title={
              locked
                ? "Unavailable until advanced derived intelligence is authorized."
                : undefined
            }
          >
            <span>{label}</span>
            {locked ? <LockKeyhole aria-hidden="true" /> : null}
          </span>
        )}
        {information ? (
          <HeaderInformation label={label} text={information} />
        ) : null}
      </span>
    </th>
  );
}

export function TopicMatrix({ topics }: { topics: Topic[] }) {
  if (topics.length === 0) {
    return (
      <EmptyState
        title="No topic lifecycle is established"
        description="Topic states appear after the system can group recent uploads with enough confidence. Review unclassified videos rather than assuming a trend."
        action={<Link className="button button--secondary" href="/videos">Review videos</Link>}
      />
    );
  }
  return (
    <TableFrame label="Topic lifecycle matrix">
      <table className="data-table data-table--topics">
        <thead>
          <tr>
            <th scope="col">Topic</th>
            <th scope="col">Lifecycle</th>
            <th scope="col">First seen</th>
            <th scope="col" className="numeric">Channels</th>
            <th scope="col">Monitored attention</th>
            <th scope="col">Top angle</th>
            <th scope="col">Owned-newsroom coverage</th>
            <th scope="col">Available gap</th>
            <th scope="col">Useful window</th>
          </tr>
        </thead>
        <tbody>
          {topics.map((topic) => (
            <tr key={topic.id}>
              <th scope="row">
                <Link className="topic-link" href={`/topics?topic=${idPath(topic.id)}`}>
                  <strong dir="auto">{topic.label}</strong>
                  {topic.relative_performance !== null &&
                  topic.relative_performance !== undefined ? (
                    <small>{formatMultiplier(topic.relative_performance)} baseline response</small>
                  ) : null}
                </Link>
              </th>
              <td><StateTag state={topic.state} /></td>
              <td><Timestamp value={topic.first_seen} /></td>
              <td className="numeric">{formatCompactNumber(topic.covering_channels)}</td>
              <td><AttentionBar value={topic.monitored_attention} label={`${topic.label} attention`} /></td>
              <td>{topic.top_angle ?? "Not established"}</td>
              <td><StateTag state={topic.gnn_coverage_status} /></td>
              <td>{topic.available_gap ?? "No supported gap"}</td>
              <td><Timestamp value={topic.useful_until} fallback="Not established" /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableFrame>
  );
}

export function RecommendationList({
  recommendations,
  actions
}: {
  recommendations: Recommendation[];
  actions?: (recommendation: Recommendation) => ReactNode;
}) {
  if (recommendations.length === 0) {
    return (
      <EmptyState
        title="No evidence-backed recommendations"
        description="Recommendations are withheld until the system has sufficient structured evidence. Editors can still record a manual decision."
      />
    );
  }
  return (
    <div className="recommendation-list">
      {recommendations.map((recommendation) => {
        const riskItems = uniqueStrings(
          recommendation.risks,
          recommendation.limitations
        );
        return (
        <article className="recommendation" key={recommendation.id}>
          <header className="recommendation__header">
            <div>
              <div className="recommendation__meta">
                <StateTag state={recommendation.priority ?? "normal"} />
                <StateTag state={recommendation.status} />
                {recommendation.topic ? <span>{recommendation.topic}</span> : null}
              </div>
              <h3>{recommendation.title}</h3>
              {recommendation.what_is_happening ? <p>{recommendation.what_is_happening}</p> : null}
            </div>
            <div className="recommendation__deadline">
              <Deadline value={recommendation.deadline ?? recommendation.valid_until} />
              {recommendation.confidence ? (
                <span>{String(recommendation.confidence)} confidence</span>
              ) : null}
            </div>
          </header>
          <div className="recommendation__body">
            <div className="recommendation__action">
              <Lightbulb aria-hidden="true" />
              <div>
                <strong>Recommended action</strong>
                <p>{recommendation.suggested_action ?? "No action statement supplied."}</p>
                {recommendation.suggested_execution ? (
                  <p className="muted">{recommendation.suggested_execution}</p>
                ) : null}
              </div>
            </div>
            <dl className="recommendation__facts">
              <div>
                <dt>Publication window</dt>
                <dd>{recommendation.publication_window ?? "Not established"}</dd>
              </div>
              <div>
                <dt>Expected range</dt>
                <dd>{recommendation.expected_range ?? "Not established"}</dd>
              </div>
              <div>
                <dt>Owner</dt>
                <dd>{recommendation.assigned_user ?? "Unassigned"}</dd>
              </div>
              <div>
                <dt>Success measure</dt>
                <dd>{recommendation.success_measurement ?? "Not supplied"}</dd>
              </div>
            </dl>
          </div>
          {recommendation.evidence?.length ? (
            <details className="evidence-panel">
              <summary>Inspect evidence ({recommendation.evidence.length})</summary>
              <ul>
                {recommendation.evidence.map((evidence, index) => (
                  <li key={`${evidence.label}-${index}`}>
                    <strong>{evidence.label}</strong>
                    {evidence.value !== null && evidence.value !== undefined ? (
                      <span>{String(evidence.value)}</span>
                    ) : null}
                    {evidence.detail ? <p>{evidence.detail}</p> : null}
                    {evidence.source ? <small>Source: {evidence.source}</small> : null}
                  </li>
                ))}
              </ul>
            </details>
          ) : null}
          {riskItems.length ? (
            <div className="risk-line">
              <AlertTriangle aria-hidden="true" />
              <span>{riskItems.join(" ")}</span>
            </div>
          ) : null}
          <footer className="recommendation__footer">
            <span>
              Generated <Timestamp value={recommendation.generated_at} />
            </span>
            {recommendation.linked_video_id ? (
              <Link
                className="text-link"
                href={`/videos/${idPath(recommendation.linked_video_id)}`}
              >
                View linked video
              </Link>
            ) : null}
            {actions ? actions(recommendation) : null}
          </footer>
        </article>
        );
      })}
    </div>
  );
}

export function ReportTable({ reports }: { reports: ReportSummary[] }) {
  if (reports.length === 0) {
    return (
      <EmptyState
        title="No reports have been generated"
        description="Generate the first report after collection and analytical baselines complete. Empty reports are not backfilled with demo content."
      />
    );
  }
  return (
    <TableFrame label="Report archive">
      <table className="data-table data-table--reports">
        <thead>
          <tr>
            <th scope="col">Report</th>
            <th scope="col">Coverage</th>
            <th scope="col">Generated</th>
            <th scope="col">Freshness</th>
            <th scope="col">Version</th>
            <th scope="col">Approval</th>
            <th scope="col">Delivery</th>
            <th scope="col"><span className="sr-only">Open</span></th>
          </tr>
        </thead>
        <tbody>
          {reports.map((report) => (
            <tr key={report.id}>
              <th scope="row">
                <Link className="report-link" href={`/reports/${idPath(report.id)}`}>
                  <strong>{sentenceCase(report.report_type)}</strong>
                  <small>{report.status ? sentenceCase(report.status) : "Generated report"}</small>
                </Link>
              </th>
              <td data-label="Coverage">
                {formatDate(report.coverage_start)} – {formatDate(report.coverage_end)}
              </td>
              <td data-label="Generated"><Timestamp value={report.generated_at} /></td>
              <td data-label="Freshness"><FreshnessIndicator freshness={report.freshness} compact /></td>
              <td data-label="Version">{report.version ?? "—"}</td>
              <td data-label="Approval"><StateTag state={report.approval_status} /></td>
              <td data-label="Delivery"><StateTag state={report.delivery_status} /></td>
              <td data-label="Open">
                <Link className="row-link" href={`/reports/${idPath(report.id)}`}>
                  View<span className="sr-only"> {sentenceCase(report.report_type)}</span>
                </Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableFrame>
  );
}

export function AlertList({
  alerts,
  actions
}: {
  alerts: Alert[];
  actions?: (alert: Alert) => ReactNode;
}) {
  if (alerts.length === 0) {
    return (
      <EmptyState
        compact
        title="No active alerts"
        description="No alert currently crosses the configured threshold. This is not a system-health guarantee."
      />
    );
  }
  return (
    <div className="alert-list">
      {alerts.map((alert) => (
        <article className={`alert-item alert-item--${alert.severity ?? "info"}`} key={alert.id}>
          <div className="alert-item__severity" aria-hidden="true">
            {alert.resolved_at ? <CheckCircle2 /> : <AlertTriangle />}
          </div>
          <div className="alert-item__copy">
            <div className="alert-item__heading">
              <h3>{alert.title}</h3>
              <StateTag state={alert.severity} />
              <StateTag state={alert.status} />
            </div>
            {alert.trigger ? <p><strong>Trigger:</strong> {alert.trigger}</p> : null}
            {alert.evidence ? <p><strong>Evidence:</strong> {alert.evidence}</p> : null}
            {alert.comparison ? <p><strong>Comparison:</strong> {alert.comparison}</p> : null}
            {alert.recommended_action ? (
              <p className="recommended-copy"><strong>Next action:</strong> {alert.recommended_action}</p>
            ) : null}
            <div className="alert-item__meta">
              <Timestamp value={alert.created_at} />
              <span>{alert.assigned_user ?? "Unassigned"}</span>
              {alert.acknowledged_at ? <span>Acknowledged</span> : null}
            </div>
          </div>
          {actions ? <div className="alert-item__actions">{actions(alert)}</div> : null}
        </article>
      ))}
    </div>
  );
}

export function OutcomeList({ outcomes }: { outcomes: OutcomeSummary[] }) {
  if (outcomes.length === 0) {
    return (
      <EmptyState
        compact
        title="No measured outcomes yet"
        description="Outcomes appear after a published video is linked and reaches a configured measurement window."
      />
    );
  }
  return (
    <ul className="outcome-list">
      {outcomes.map((outcome) => (
        <li key={outcome.id}>
          <CircleDot aria-hidden="true" />
          <div>
            <strong>{outcome.title}</strong>
            <span>{outcome.assessment ?? "Awaiting human assessment"}</span>
          </div>
          <dl>
            <div><dt>Expected</dt><dd>{outcome.expected_range ?? "—"}</dd></div>
            <div><dt>Actual</dt><dd>{outcome.actual ?? "—"}</dd></div>
          </dl>
        </li>
      ))}
    </ul>
  );
}

export function AnalysisList({ findings }: { findings: AnalysisFinding[] }) {
  if (findings.length === 0) {
    return <p className="muted">No supported finding is available for this section.</p>;
  }
  return (
    <div className="analysis-list">
      {findings.map((finding, index) => (
        <article key={`${finding.label}-${index}`}>
          <header>
            <h3>{finding.label}</h3>
            {finding.confidence ? <span>{String(finding.confidence)} confidence</span> : null}
          </header>
          <p>{finding.finding}</p>
          {finding.limitation ? <p className="limitation">Limitation: {finding.limitation}</p> : null}
        </article>
      ))}
    </div>
  );
}

export function ServiceGrid({ services }: { services: ServiceHealth[] }) {
  if (services.length === 0) {
    return (
      <EmptyState
        compact
        title="Health evidence unavailable"
        description="No recent service heartbeat was returned. The interface will not infer that systems are operational."
      />
    );
  }
  return (
    <div className="service-grid">
      {services.map((service) => (
        <article className={`service-row service-row--${service.status}`} key={service.name}>
          <div className="service-row__status" aria-hidden="true" />
          <div>
            <h3>{service.name}</h3>
            <p>{service.detail ?? "No diagnostic detail supplied."}</p>
          </div>
          <StateTag state={service.status} />
          <dl>
            <div>
              <dt>Last evidence</dt>
              <dd><Timestamp value={service.heartbeat_at ?? service.last_success} /></dd>
            </div>
            <div>
              <dt>Latency</dt>
              <dd>{service.latency_ms === null || service.latency_ms === undefined ? "—" : `${service.latency_ms} ms`}</dd>
            </div>
          </dl>
        </article>
      ))}
    </div>
  );
}

export function TinyTrend({ points, label }: { points?: Topic["timeline"]; label: string }) {
  return points?.length ? <Sparkline points={points} label={label} /> : <span>—</span>;
}

export function ExternalSourceLink({ href, label }: { href?: string | null; label: string }) {
  if (!href) return null;
  return (
    <Link className="source-link" href={href} target="_blank" rel="noreferrer">
      {label}
      <ExternalLink aria-hidden="true" />
    </Link>
  );
}

export function ScheduleMeta({ value }: { value?: string | null }) {
  return (
    <span className="schedule-meta">
      <CalendarClock aria-hidden="true" />
      {value ?? "Window not established"}
    </span>
  );
}

export function ClockMeta({ value }: { value?: string | null }) {
  return (
    <span className="schedule-meta">
      <Clock3 aria-hidden="true" />
      <Timestamp value={value} />
    </span>
  );
}
