import type { Metadata } from "next";
import Link from "next/link";
import { DatabaseBackup } from "lucide-react";
import { apiGet } from "@/lib/api";
import type { MetricValue, QuotaStatus, SystemStatus } from "@/lib/types";
import { formatCompactNumber, formatPercent } from "@/lib/format";
import { ServiceGrid } from "@/components/data-views";
import {
  ErrorState,
  MetricReadout,
  Notice,
  PageHeader,
  ResourceBoundary,
  Section,
  StateTag,
  Timestamp
} from "@/components/ui";

export const metadata: Metadata = { title: "System health" };

export default async function SystemHealthPage() {
  const [statusResult, quotaResult] = await Promise.all([
    apiGet<SystemStatus>("/system/status"),
    apiGet<QuotaStatus>("/system/quota")
  ]);
  return (
    <>
      <PageHeader
        eyebrow="Operational evidence"
        title="Data and system health"
        description="Collector, queue, worker, scheduler, database, model, report, and backup evidence. Unknown is never presented as healthy."
        actions={<Link className="button button--secondary" href="/competitors">Choose a channel to refresh</Link>}
      />
      <ResourceBoundary result={statusResult}>
        {(status) => (
          <>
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
              <Notice tone="warning" title="No current health conclusion is available">
                Service status remains unknown until recent heartbeat evidence exists.
              </Notice>
            ) : null}
            <div className="metric-grid">
              {healthMetrics(status).map((metric) => <MetricReadout key={metric.label} metric={metric} />)}
            </div>
            <Section title="Service evidence" description="The timestamp matters as much as the last reported state.">
              <ServiceGrid services={status.services ?? []} />
            </Section>
            <div className="dashboard-grid">
              <Section title="Backup" description="Latest backup evidence and restore readiness.">
                {status.backup_status ? (
                  <ServiceGrid services={[status.backup_status]} />
                ) : (
                  <Notice tone="warning" title="Backup evidence unavailable">
                    Verify the scheduled backup and run the documented restore test.
                  </Notice>
                )}
                <Link className="text-link" href="/settings">
                  <DatabaseBackup aria-hidden="true" />Review operational settings
                </Link>
              </Section>
              <Section title="Active model" description="Version and freshness evidence for analytical models.">
                {status.model_status ? (
                  <ServiceGrid services={[status.model_status]} />
                ) : (
                  <Notice tone="neutral" title="No active model evidence">
                    Deterministic analytical baselines may still operate without a predictive model.
                  </Notice>
                )}
              </Section>
            </div>
          </>
        )}
      </ResourceBoundary>

      <Section title="YouTube API quota" description="Daily usage and reset evidence from the official API budget.">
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
    </>
  );
}

function healthMetrics(status: SystemStatus): MetricValue[] {
  const provenance = {
    source: "GNN system observability",
    observation_window: "Latest health snapshot",
    last_updated: status.generated_at,
    limitation: "A last-known state is not current unless its heartbeat is recent."
  };
  return [
    { label: "Queue depth", value: formatCompactNumber(status.queue_depth), provenance: { ...provenance, definition: "Jobs currently waiting in the primary queue." } },
    { label: "Failed jobs", value: formatCompactNumber(status.failed_jobs), provenance: { ...provenance, definition: "Collection and report jobs currently recorded as failed." } },
    { label: "Stale channels", value: formatCompactNumber(status.stale_channels), provenance: { ...provenance, definition: "Active channels older than their configured freshness threshold." } },
    { label: "Error rate", value: formatPercent(status.error_rate), provenance: { ...provenance, definition: "Failed observed operations divided by all observed operations in the health window." } }
  ];
}

function QuotaPanel({ quota }: { quota: QuotaStatus }) {
  const percent =
    quota.percent_used ??
    (quota.used !== null && quota.used !== undefined && quota.limit
      ? quota.used / quota.limit
      : null);
  return (
    <div className="quota-panel">
      <div className="quota-panel__header">
        <div>
          <StateTag state={quota.status} />
          <strong>{formatCompactNumber(quota.used)} of {formatCompactNumber(quota.limit)} units used</strong>
        </div>
        <span>Resets <Timestamp value={quota.reset_at} /></span>
      </div>
      <progress
        className="quota-meter"
        aria-label="YouTube API quota used"
        max={100}
        value={Math.min(100, percent === null ? 0 : percent > 1 ? percent : percent * 100)}
      />
      <div className="quota-panel__facts">
        <span>{formatCompactNumber(quota.remaining)} units remaining</span>
        <span>{formatCompactNumber(quota.deferred_jobs)} deferred jobs</span>
        <Link href="/system/cost">Open cost control</Link>
      </div>
      {quota.endpoint_usage?.length ? (
        <table className="compact-table">
          <thead><tr><th scope="col">Endpoint</th><th scope="col">Requests</th><th scope="col">Units</th></tr></thead>
          <tbody>
            {quota.endpoint_usage.map((endpoint) => (
              <tr key={endpoint.endpoint}>
                <th scope="row">{endpoint.endpoint}</th>
                <td>{formatCompactNumber(endpoint.requests)}</td>
                <td>{formatCompactNumber(endpoint.units)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
    </div>
  );
}
