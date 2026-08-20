import type { Metadata } from "next";
import Link from "next/link";
import { Activity, FileSearch, ShieldCheck } from "lucide-react";
import { apiGet } from "@/lib/api";
import type { CollectionStatus } from "@/lib/types";
import { OperationalStrip, PageHeader, ResourceBoundary, Section, StateTag, Timestamp } from "@/components/ui";

export const metadata: Metadata = { title: "Data Quality" };

export default async function DataQualityPage() {
  const result = await apiGet<CollectionStatus>("/system/collection-status");
  return (
    <>
      <PageHeader
        eyebrow="Operations"
        title="Data Quality"
        description="See whether stored newsroom evidence is current, comparable, and ready for reporting."
      />
      <Section
        title="Evidence readiness"
        description="Operational quality only. Missing observations remain missing and are never replaced with estimates."
      >
        <ResourceBoundary result={result}>
          {(status) => (
            <>
              <OperationalStrip
                label="Data quality posture"
                items={[
                  { label: "Collection state", value: <StateTag state={status.state}>{status.label}</StateTag>, note: status.message, tone: status.state === "fresh" || status.state === "current" ? "good" : "attention" },
                  { label: "Fresh channels", value: `${status.fresh_channel_count ?? 0} / ${status.active_channel_count ?? 0}`, note: "Active monitored channels" },
                  { label: "Overdue", value: status.overdue_channel_count ?? 0, note: "Channels outside schedule", tone: status.overdue_channel_count ? "attention" : "good" },
                  { label: "Observed", value: <Timestamp value={status.observed_at} />, note: "Current operational snapshot" }
                ]}
              />
              <div className="quality-routes" aria-label="Data quality investigations">
                <Link href="/system/health"><Activity aria-hidden="true" /><span><strong>Collection health</strong><small>Inspect channel freshness, scheduler state, and service evidence.</small></span></Link>
                <Link href="/videos"><FileSearch aria-hidden="true" /><span><strong>Observation evidence</strong><small>Review raw counts, missing windows, and exact refresh timestamps.</small></span></Link>
                <Link href="/settings/compliance"><ShieldCheck aria-hidden="true" /><span><strong>Retention controls</strong><small>Review source boundaries, retention periods, and policy state.</small></span></Link>
              </div>
            </>
          )}
        </ResourceBoundary>
      </Section>
    </>
  );
}
