import type { Metadata } from "next";
import { apiGet, collectionFromPayload } from "@/lib/api";
import type { Alert, ApiCollection, AppSettings } from "@/lib/types";
import { youtubeDerivedAnalyticsApproved } from "@/lib/youtube-policy";
import { getSearchValue, queryFromSearchParams } from "@/lib/format";
import { AlertList } from "@/components/data-views";
import { FilterBar, Pagination } from "@/components/filters";
import { MutationForm } from "@/components/forms";
import { Notice, PageHeader, ResourceBoundary, Section } from "@/components/ui";
import { mutateAlert } from "@/app/_mutations";

export const metadata: Metadata = { title: "Alerts" };

const allowedQuery = ["q", "severity", "status", "type", "cursor"] as const;

export default async function AlertsPage({
  searchParams
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const settingsResult = await apiGet<AppSettings>("/settings");
  if (!settingsResult.ok || !youtubeDerivedAnalyticsApproved(settingsResult.data)) {
    return (
      <>
        <PageHeader eyebrow="Policy-controlled analytics" title="Alerts" />
        <Notice tone="neutral" title="Unavailable before external YouTube approval">
          Derived alerts remain disabled.
        </Notice>
      </>
    );
  }
  const query = queryFromSearchParams(params, allowedQuery);
  const result = await apiGet<ApiCollection<Alert> | Alert[]>("/alerts", query);
  return (
    <>
      <PageHeader
        eyebrow="Exception inbox"
        title="Alerts"
        description="Threshold crossings with evidence, recommended action, ownership, cooldown, and resolution state."
      />
      <Section title="Alert queue" description="Acknowledging an alert records attention; resolving it records that the condition or required action closed.">
        <FilterBar
          action="/alerts"
          search={{
            value: getSearchValue(params, "q"),
            placeholder: "Search alerts",
            label: "Search alerts"
          }}
          selects={[
            {
              name: "severity",
              label: "Severity",
              value: getSearchValue(params, "severity"),
              options: [
                { value: "critical", label: "Critical" },
                { value: "warning", label: "Warning" },
                { value: "info", label: "Information" }
              ]
            },
            {
              name: "status",
              label: "State",
              value: getSearchValue(params, "status"),
              options: [
                { value: "active", label: "Active" },
                { value: "acknowledged", label: "Acknowledged" },
                { value: "resolved", label: "Resolved" }
              ]
            },
            {
              name: "type",
              label: "Type",
              value: getSearchValue(params, "type"),
              options: [
                { value: "competitor_video_breakout", label: "Competitor breakout" },
                { value: "quota_threshold", label: "Quota threshold" }
              ]
            }
          ]}
        />
        <ResourceBoundary result={result}>
          {(payload) => {
            const collection = collectionFromPayload(payload);
            return (
              <>
                <AlertList
                  alerts={collection.items}
                  actions={(alert) => (
                    <>
                      {!alert.acknowledged_at ? (
                        <MutationForm
                          action={mutateAlert}
                          fields={{ id: String(alert.id), action: "acknowledge" }}
                          label="Acknowledge"
                          tone="secondary"
                          icon="check"
                        />
                      ) : null}
                      {!alert.resolved_at ? (
                        <MutationForm
                          action={mutateAlert}
                          fields={{ id: String(alert.id), action: "resolve" }}
                          label="Resolve"
                          icon="check"
                        />
                      ) : null}
                    </>
                  )}
                />
                <Pagination
                  pathname="/alerts"
                  nextCursor={collection.next_cursor}
                  previousCursor={collection.previous_cursor}
                  params={query}
                />
              </>
            );
          }}
        </ResourceBoundary>
      </Section>
    </>
  );
}
