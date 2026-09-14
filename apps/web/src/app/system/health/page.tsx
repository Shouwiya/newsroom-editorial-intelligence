import type { Metadata } from "next";
import Link from "next/link";
import { DatabaseBackup } from "lucide-react";
import { apiGet, type ApiResult } from "@/lib/api";
import type {
  AuthenticatedUser,
  CollectionStatus,
  MetricValue,
  QuotaStatus,
  SystemCollectionStatus,
  SystemStatus
} from "@/lib/types";
import {
  formatCompactNumber,
  formatNumber,
  formatPercent,
  sentenceCase
} from "@/lib/format";
import { ServiceGrid } from "@/components/data-views";
import {
  ErrorState,
  MetricReadout,
  Notice,
  PageHeader,
  ResourceBoundary,
  Section,
  StateTag,
  TableFrame,
  Timestamp
} from "@/components/ui";

export const metadata: Metadata = { title: "System health" };

export default async function SystemHealthPage() {
  const userResult = await apiGet<AuthenticatedUser>("/auth/me");
  const isAdministrator =
    userResult.ok && ["administrator", "platform_admin"].includes(userResult.data.role);
  const isPlatformAdministrator =
    userResult.ok && userResult.data.role === "platform_admin";

  let collectionResult: ApiResult<CollectionStatus>;
  let statusResult: ApiResult<SystemStatus> | null = null;
  let quotaResult: ApiResult<QuotaStatus> | null = null;
  if (isAdministrator) {
    [statusResult, quotaResult] = await Promise.all([
      apiGet<SystemStatus>("/system/status"),
      isPlatformAdministrator
        ? apiGet<QuotaStatus>("/system/quota")
        : Promise.resolve(null)
    ]);
    const embeddedCollection = collectionResultFromSystemStatus(statusResult);
    if (embeddedCollection) {
      collectionResult = embeddedCollection;
    } else {
      // Preserve the safe collection view if an older or failed status response
      // cannot provide the embedded collection contract.
      collectionResult = await apiGet<CollectionStatus>("/system/collection-status");
    }
  } else {
    collectionResult = await apiGet<CollectionStatus>("/system/collection-status");
  }

  return (
    <>
      <PageHeader
        eyebrow="Operational evidence"
        title="Data and system health"
        description="Collection freshness and the next planned refresh. Organization administrators can inspect service operations; provider quota is platform-owner only."
        actions={
          isAdministrator &&
          collectionResult.ok &&
          collectionResult.data.manual_refresh.permitted ? (
            <Link className="button button--secondary" href="/competitors">
              Choose a channel to refresh
            </Link>
          ) : undefined
        }
      />

      <nav className="observation-controls" aria-label="Collection views"><Link href="/system/health" aria-current="page">Collection Health</Link><Link href="/system/observations">Video check history</Link></nav>

      <Section
        title="Collection schedule"
        description="The latest stored collection evidence and the next refresh currently planned by the service."
        actions={
          collectionResult.ok ? (
            <span className="muted">
              Status observed <Timestamp value={collectionResult.data.observed_at} />
            </span>
          ) : undefined
        }
      >
        <ResourceBoundary result={collectionResult}>
          {(collection) => <CollectionOverview collection={collection} />}
        </ResourceBoundary>
      </Section>

      {isAdministrator && statusResult ? (
        <AdministratorSystemEvidence result={statusResult} />
      ) : null}

      {isPlatformAdministrator && quotaResult ? (
        <Section
          title="YouTube API quota"
          description="Administrative evidence for usable budget, protection thresholds, hourly use, and reset timing."
        >
          {quotaResult.ok ? (
            <QuotaPanel quota={quotaResult.data} />
          ) : (
            <ErrorState
              status={quotaResult.error.status}
              message={quotaResult.error.message}
              correlationId={quotaResult.error.correlationId}
            />
          )}
        </Section>
      ) : null}
    </>
  );
}

function CollectionOverview({ collection }: { collection: CollectionStatus }) {
  const channels = collection.channels ?? [];
  return (
    <div className="collection-health-detail">
      <dl className="health-summary collection-health-summary">
        <div>
          <dt>Latest system activity</dt>
          <dd>
            <Timestamp
              value={collection.latest_system_activity_at}
              fallback="No collection activity recorded"
            />
          </dd>
        </div>
        <div>
          <dt>Latest successful discovery</dt>
          <dd>
            <Timestamp
              value={collection.latest_successful_discovery_at}
              fallback="No successful discovery recorded"
            />
          </dd>
        </div>
        <div>
          <dt>Active channels fresh</dt>
          <dd>
            {formatNumber(collection.fresh_channel_count)} /{" "}
            {formatNumber(collection.active_channel_count)}
          </dd>
        </div>
        <div>
          <dt>Channels overdue</dt>
          <dd>{formatNumber(collection.overdue_channel_count)}</dd>
        </div>
        <div>
          <dt>Latest video statistics</dt>
          <dd>
            <Timestamp
              value={collection.latest_video_statistics_at}
              fallback="No video statistics recorded"
            />
          </dd>
        </div>
        <div>
          <dt>Next planned refresh</dt>
          <dd>
            <Timestamp
              value={collection.next_planned_refresh_at}
              fallback="No refresh currently planned"
            />
          </dd>
        </div>
        <div>
          <dt>Freshness status</dt>
          <dd className="collection-health-summary__status">
            <StateTag state={collection.state}>{collection.label}</StateTag>
            <span>{collection.message}</span>
          </dd>
        </div>
        <div>
          <dt>Collector operation</dt>
          <dd className="collection-health-summary__status">
            <StateTag state={collection.operation_state ?? "unknown"} />
            <span>{collection.operation_message ?? "Operation state unavailable."}</span>
          </dd>
        </div>
      </dl>
      {channels.length ? (
        <details className="collection-channel-details">
          <summary role="button">View channel details</summary>
          <TableFrame label="Channel collection freshness details">
            <table>
              <thead>
                <tr>
                  <th>Channel</th>
                  <th>Status</th>
                  <th>Last success</th>
                  <th>Last video statistics</th>
                  <th>Reason</th>
                </tr>
              </thead>
              <tbody>
                {channels.map((channel) => (
                  <tr key={String(channel.channel_id)}>
                    <td data-label="Channel">{channel.channel_name}</td>
                    <td data-label="Status">
                      <StateTag state={channel.state} />
                    </td>
                    <td data-label="Last success">
                      <Timestamp value={channel.last_success_at} fallback="Never" />
                    </td>
                    <td data-label="Last video statistics">
                      <Timestamp
                        value={channel.last_video_statistics_at}
                        fallback="Never"
                      />
                    </td>
                    <td data-label="Reason">{channel.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableFrame>
        </details>
      ) : null}
    </div>
  );
}

function collectionResultFromSystemStatus(
  result: ApiResult<SystemStatus>
): ApiResult<CollectionStatus> | null {
  // A transport/API failure is shared instead of starting a second 12-second
  // request after the first timeout. The lightweight collection endpoint is
  // only a compatibility fallback for a successful older status contract.
  if (!result.ok) return result;
  if (!isCompleteCollectionStatus(result.data.collection)) return null;
  return {
    ok: true,
    data: result.data.collection,
    status: result.status,
    correlationId: result.correlationId
  };
}

function isCompleteCollectionStatus(
  value: SystemCollectionStatus | null | undefined
): value is CollectionStatus & SystemCollectionStatus {
  return Boolean(
    value &&
      typeof value.observed_at === "string" &&
      typeof value.state === "string" &&
      typeof value.label === "string" &&
      typeof value.message === "string" &&
      typeof value.automatic_refresh_enabled === "boolean" &&
      typeof value.automatic_refresh_interval_minutes === "number" &&
      typeof value.automatic_refresh_timezone === "string" &&
      value.manual_refresh
  );
}

function AdministratorSystemEvidence({
  result
}: {
  result: ApiResult<SystemStatus>;
}) {
  return (
    <ResourceBoundary result={result}>
      {(status) => (
        <>
          <Section
            title="Administrator system evidence"
            description="Service state is supported by timestamps; unknown is never presented as healthy."
          >
            <div className="health-summary">
              <div>
                <span>Overall evidence</span>
                <StateTag state={status.overall_status ?? "unknown"} />
              </div>
              <div>
                <span>Generated</span>
                <Timestamp value={status.generated_at} />
              </div>
              <div>
                <span>Collector last success</span>
                <Timestamp value={status.collector_last_success} />
              </div>
              <div>
                <span>Report last success</span>
                <Timestamp value={status.report_last_success} />
              </div>
            </div>
            {(status.overall_status ?? "unknown") === "unknown" ? (
              <Notice
                tone="warning"
                title="No current health conclusion is available"
              >
                Service status remains unknown until recent heartbeat evidence exists.
              </Notice>
            ) : null}
            <div className="metric-grid">
              {healthMetrics(status).map((metric) => (
                <MetricReadout key={metric.label} metric={metric} />
              ))}
            </div>
          </Section>

          {status.collection && hasOperationalCollectionEvidence(status.collection) ? (
            <AdministratorCollectionPanel collection={status.collection} />
          ) : null}

          <Section
            title="Service evidence"
            description="The timestamp matters as much as the last reported state."
          >
            <ServiceGrid services={status.services ?? []} />
          </Section>

          <div className="dashboard-grid">
            <Section
              title="Backup"
              description="Latest backup evidence and restore readiness."
            >
              {status.backup_status ? (
                <ServiceGrid services={[status.backup_status]} />
              ) : (
                <Notice tone="warning" title="Backup evidence unavailable">
                  Verify the scheduled backup and run the documented restore test.
                </Notice>
              )}
              <Link className="text-link" href="/settings">
                <DatabaseBackup aria-hidden="true" />
                Review operational settings
              </Link>
            </Section>
            <Section
              title="Active model"
              description="Version and freshness evidence for analytical models."
            >
              {status.model_status ? (
                <ServiceGrid services={[status.model_status]} />
              ) : (
                <Notice tone="neutral" title="No active model evidence">
                  Deterministic analytical baselines may still operate without a
                  predictive model.
                </Notice>
              )}
            </Section>
          </div>
        </>
      )}
    </ResourceBoundary>
  );
}

function hasOperationalCollectionEvidence(
  collection: SystemCollectionStatus
): boolean {
  return [
    collection.scheduler_state,
    collection.scheduler_heartbeat_at,
    collection.worker_state,
    collection.worker_heartbeat_at,
    collection.current_job,
    collection.queue_length,
    collection.due_channels,
    collection.due_videos,
    collection.quota_protection_active
  ].some((value) => value !== null && value !== undefined);
}

function AdministratorCollectionPanel({
  collection
}: {
  collection: SystemCollectionStatus;
}) {
  const currentJob =
    typeof collection.current_job === "string"
      ? collection.current_job
      : collection.current_job?.state ??
        (collection.current_job?.id
          ? `Job ${String(collection.current_job.id)}`
          : "No active job");

  return (
    <Section
      title="Collection operations"
      description="Current scheduler, queue, and due-work evidence."
    >
      <dl className="definition-cards collection-operations">
        <div>
          <dt>Scheduler</dt>
          <dd>
            <StateTag state={collection.scheduler_state ?? collection.state} />
          </dd>
        </div>
        <div>
          <dt>Current job</dt>
          <dd>{sentenceCase(currentJob)}</dd>
        </div>
        <div>
          <dt>Queue length</dt>
          <dd>{formatNumber(collection.queue_length)}</dd>
        </div>
        <div>
          <dt>Channels due</dt>
          <dd>{formatNumber(collection.due_channels)}</dd>
        </div>
        <div>
          <dt>Videos due</dt>
          <dd>{formatNumber(collection.due_videos)}</dd>
        </div>
        <div>
          <dt>Scheduler heartbeat</dt>
          <dd>
            <Timestamp value={collection.scheduler_heartbeat_at} />
          </dd>
        </div>
        <div>
          <dt>Worker</dt>
          <dd>
            <StateTag state={collection.worker_state ?? "unknown"} />
          </dd>
        </div>
        <div>
          <dt>Worker heartbeat</dt>
          <dd>
            <Timestamp value={collection.worker_heartbeat_at} />
          </dd>
        </div>
        <div>
          <dt>Failed jobs</dt>
          <dd>{formatNumber(collection.failed_job_count)}</dd>
        </div>
      </dl>
      {collection.quota_protection_active ? (
        <Notice tone="warning" title="Collection quota protection is active">
          Scheduled work may be deferred to preserve the protected API reserve.
        </Notice>
      ) : null}
    </Section>
  );
}

function healthMetrics(status: SystemStatus): MetricValue[] {
  const provenance = {
    source: "Newsroom Editorial Intelligence system observability",
    observation_window: "Latest health snapshot",
    last_updated: status.generated_at,
    limitation: "A last-known state is not current unless its heartbeat is recent."
  };
  return [
    {
      label: "Queue depth",
      value: formatCompactNumber(
        status.collection?.queue_length ?? status.queue_depth
      ),
      provenance: {
        ...provenance,
        definition: "Jobs currently waiting in the primary queue."
      }
    },
    {
      label: "Failed jobs",
      value: formatCompactNumber(status.failed_jobs),
      provenance: {
        ...provenance,
        definition: "Collection and report jobs currently recorded as failed."
      }
    },
    {
      label: "Stale channels",
      value: formatCompactNumber(status.stale_channels),
      provenance: {
        ...provenance,
        definition:
          "Active channels older than their configured freshness threshold."
      }
    },
    {
      label: "Error rate",
      value: formatPercent(status.error_rate),
      provenance: {
        ...provenance,
        definition:
          "Failed observed operations divided by all observed operations in the health window."
      }
    }
  ];
}

function QuotaPanel({ quota }: { quota: QuotaStatus }) {
  const percent = quotaUsagePercent(quota);
  const breakerStatuses = quotaCircuitBreakers(quota.circuit_breaker);
  const activeBreaker = breakerStatuses.find((breaker) => breaker.active);
  const protectionActive =
    quota.protection_active === true || circuitBreakerActive(quota.circuit_breaker);
  const breakerReason = activeBreaker?.reason ?? null;
  const breakerRetryAt = activeBreaker?.retry_at ?? null;

  return (
    <div className="quota-panel">
      <div className="quota-panel__header">
        <div>
          <StateTag state={protectionActive ? "protection_active" : quota.status}>
            {protectionActive ? "Protection active" : undefined}
          </StateTag>
          <strong>
            {formatNumber(quota.used)} of {formatNumber(quota.limit)} units used
          </strong>
        </div>
        <strong>{formatPercent(percent, { alreadyPercent: true, digits: 2 })}</strong>
      </div>
      <progress
        className="quota-meter"
        aria-label="YouTube API quota used"
        max={100}
        value={percent ?? undefined}
      />

      {protectionActive ? (
        <Notice tone="warning" title="Quota protection is active">
          {breakerReason ??
            "Collection may be deferred while the protected quota reserve or circuit breaker is active."}
          {breakerRetryAt ? (
            <>
              {" "}Retry evidence: <Timestamp value={breakerRetryAt} />.
            </>
          ) : null}
        </Notice>
      ) : null}

      <dl className="quota-panel__details">
        <div>
          <dt>Usable remaining</dt>
          <dd>{formatNumber(quota.usable_remaining)} units</dd>
        </div>
        <div>
          <dt>Protected reserve</dt>
          <dd>
            {formatPercent(quota.reserve_percent, {
              alreadyPercent: true,
              digits: 2
            })}
          </dd>
        </div>
        <div>
          <dt>Projected exhaustion</dt>
          <dd>
            <Timestamp
              value={quota.projected_exhaustion_at}
              fallback="No exhaustion projected"
            />
          </dd>
        </div>
        <div>
          <dt>Quota reset</dt>
          <dd>
            <Timestamp value={quota.reset_at} />
          </dd>
        </div>
        <div>
          <dt>Warning thresholds</dt>
          <dd>{formatThresholds(quota.warning_thresholds)}</dd>
        </div>
        <div>
          <dt>Emergency stop</dt>
          <dd>
            {formatPercent(quota.emergency_stop_percent, {
              alreadyPercent: true,
              digits: 2
            })}
          </dd>
        </div>
        <div>
          <dt>Circuit breaker</dt>
          <dd>{formatCircuitBreaker(quota.circuit_breaker)}</dd>
        </div>
      </dl>

      <div className="quota-panel__facts">
        <span>{formatNumber(quota.remaining)} total units remaining</span>
        <Link href="/system/cost">Open cost control</Link>
      </div>

      {quota.hourly_usage?.length ? (
        <HourlyUsageFigure usage={quota.hourly_usage} />
      ) : (
        <Notice tone="neutral" title="No hourly quota usage recorded">
          Endpoint totals remain available below when daily requests have been
          recorded.
        </Notice>
      )}

      {quota.endpoint_usage?.length ? (
        <TableFrame label="YouTube API endpoint usage">
          <table className="compact-table">
            <caption className="sr-only">
              Daily YouTube API requests and quota units by endpoint
            </caption>
            <thead>
              <tr>
                <th scope="col">Endpoint</th>
                <th scope="col">Requests</th>
                <th scope="col">Units</th>
              </tr>
            </thead>
            <tbody>
              {quota.endpoint_usage.map((endpoint) => (
                <tr key={endpoint.endpoint}>
                  <th scope="row">{endpoint.endpoint}</th>
                  <td>{formatNumber(endpoint.requests)}</td>
                  <td>{formatNumber(endpoint.units)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableFrame>
      ) : null}
    </div>
  );
}

function HourlyUsageFigure({
  usage
}: {
  usage: NonNullable<QuotaStatus["hourly_usage"]>;
}) {
  const maximum = Math.max(...usage.map((item) => item.units), 1);
  return (
    <figure className="quota-usage-chart">
      <figcaption>Hourly quota usage by endpoint</figcaption>
      <div className="quota-usage-chart__rows">
        {usage.map((item, index) => (
          <div
            className="quota-usage-chart__row"
            key={`${item.hour_start}-${item.endpoint}-${index}`}
          >
            <Timestamp value={item.hour_start} />
            <span>{item.endpoint}</span>
            <span
              className="quota-usage-chart__bar"
              aria-hidden="true"
              style={{ "--quota-width": `${(item.units / maximum) * 100}%` } as React.CSSProperties}
            />
            <strong>{formatNumber(item.units)} units</strong>
          </div>
        ))}
      </div>
      <TableFrame label="Raw hourly YouTube API usage">
        <table className="compact-table">
          <caption className="sr-only">
            Raw hourly YouTube API requests and quota units by endpoint
          </caption>
          <thead>
            <tr>
              <th scope="col">Hour</th>
              <th scope="col">Endpoint</th>
              <th scope="col">Requests</th>
              <th scope="col">Units</th>
            </tr>
          </thead>
          <tbody>
            {usage.map((item, index) => (
              <tr key={`${item.hour_start}-${item.endpoint}-raw-${index}`}>
                <th scope="row">
                  <Timestamp value={item.hour_start} />
                </th>
                <td>{item.endpoint}</td>
                <td>{formatNumber(item.requests)}</td>
                <td>{formatNumber(item.units)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableFrame>
    </figure>
  );
}

function quotaUsagePercent(quota: QuotaStatus): number | null {
  const explicit = quota.percent_used;
  if (typeof explicit === "number" && Number.isFinite(explicit)) {
    return Math.min(100, Math.max(0, explicit));
  }
  if (
    typeof quota.used === "number" &&
    Number.isFinite(quota.used) &&
    typeof quota.limit === "number" &&
    Number.isFinite(quota.limit) &&
    quota.limit > 0
  ) {
    return Math.min(100, Math.max(0, (quota.used / quota.limit) * 100));
  }
  return null;
}

function circuitBreakerActive(
  breaker: QuotaStatus["circuit_breaker"]
): boolean {
  if (typeof breaker === "boolean") return breaker;
  if (typeof breaker === "string") {
    return ["active", "open", "tripped"].includes(breaker.toLowerCase());
  }
  return quotaCircuitBreakers(breaker).some(
    (status) =>
      status.active === true ||
      ["active", "open", "tripped"].includes(status.state?.toLowerCase() ?? "")
  );
}

function quotaCircuitBreakers(
  breaker: QuotaStatus["circuit_breaker"]
): Array<{
  key?: string | null;
  active?: boolean | null;
  state?: string | null;
  reason?: string | null;
  retry_at?: string | null;
}> {
  if (!breaker || typeof breaker === "boolean" || typeof breaker === "string") {
    return [];
  }
  if (Array.isArray(breaker)) return breaker;
  return breaker.items?.length ? breaker.items : [breaker];
}

function formatCircuitBreaker(
  breaker: QuotaStatus["circuit_breaker"]
): string {
  if (breaker === null || breaker === undefined) return "Unknown";
  if (typeof breaker === "boolean") return breaker ? "Active" : "Inactive";
  if (typeof breaker === "string") return sentenceCase(breaker);
  const statuses = quotaCircuitBreakers(breaker);
  if (!statuses.length) return "Unknown";
  return statuses
    .map((status) => {
      const state = status.active ? "active" : status.state ?? "unknown";
      return status.key
        ? `${sentenceCase(status.key)}: ${sentenceCase(state)}`
        : sentenceCase(state);
    })
    .join(", ");
}

function formatThresholds(
  thresholds: QuotaStatus["warning_thresholds"]
): string {
  if (Array.isArray(thresholds)) {
    return thresholds
      .map((threshold) =>
        formatPercent(threshold, { alreadyPercent: true, digits: 2 })
      )
      .join(", ");
  }
  if (thresholds && typeof thresholds === "object") {
    return Object.entries(thresholds)
      .map(
        ([label, threshold]) =>
          `${sentenceCase(label)} ${formatPercent(threshold, {
            alreadyPercent: true,
            digits: 2
          })}`
      )
      .join(", ");
  }
  return "Not configured";
}
