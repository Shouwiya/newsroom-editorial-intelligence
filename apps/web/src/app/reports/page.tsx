import type { Metadata } from "next";
import { apiGet, collectionFromPayload } from "@/lib/api";
import type { ApiCollection, ChannelSummary, ReportSummary } from "@/lib/types";
import { getSearchValue, queryFromSearchParams } from "@/lib/format";
import { ReportTable } from "@/components/data-views";
import { FilterBar, Pagination } from "@/components/filters";
import { MutationForm, ReportGenerationForm } from "@/components/forms";
import { Notice, OperationalStrip, PageHeader, ResourceBoundary, Section } from "@/components/ui";
import { generateReport } from "@/app/_mutations";
import { BetaProgramReport, type BetaProgramReportData } from "@/components/beta-program-report";

export const metadata: Metadata = { title: "Reports" };

const allowedQuery = ["q", "report_type", "status", "delivery_status", "cursor"] as const;

export default async function ReportsPage({
  searchParams
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  if (process.env.NEI_AI_BETA === "true") {
    const result = await apiGet<BetaProgramReportData>("/ai-beta/program-report", {
      report_date: getSearchValue(params, "report_date") || undefined
    });
    return <>
      <PageHeader eyebrow="Synthetic beta" title="Program & clip report"
        description="Stored synthetic uploads, episode evidence and downloadable Excel reports." />
      <ResourceBoundary result={result}>{data => <BetaProgramReport key={data.report_date} data={data} />}</ResourceBoundary>
    </>;
  }
  const query = queryFromSearchParams(params, allowedQuery);
  const [result, channelsResult] = await Promise.all([
    apiGet<ApiCollection<ReportSummary> | ReportSummary[]>("/reports", query),
    apiGet<ApiCollection<ChannelSummary> | ChannelSummary[]>("/channels", {
      active: "true",
      limit: "100"
    })
  ]);
  const channels = channelsResult.ok
    ? collectionFromPayload(channelsResult.data).items
    : [];
  return (
    <>
      <PageHeader
        eyebrow="Executive intelligence"
        title="Reports"
        description="Daily and 48-hour briefs, period comparisons, delivery history, and auditable methodology."
        actions={
          <div className="button-row">
            <MutationForm
              action={generateReport}
              fields={{ report_type: "daily" }}
              label="Generate daily report"
              icon="send"
            />
            <MutationForm
              action={generateReport}
              fields={{ report_type: "48_hour" }}
              label="Generate 48-hour comparison"
              tone="secondary"
              icon="send"
            />
          </div>
        }
      />
      <Notice tone="success" title="Basic report available from stored data">
        Report generation uses saved metadata and observations and makes no YouTube request.
        Advanced intelligence remains separately gated.
      </Notice>
      <Section
        title="Choose another window"
        description="Use a manual UTC window, a broadcast slot, selected channels, or a same-age checkpoint."
      >
        <details className="raw-data">
          <summary>Configure report</summary>
          <ReportGenerationForm action={generateReport} channels={channels} />
        </details>
      </Section>
      <Section title="Report archive" description="Generated outputs retain coverage, freshness, delivery state, and version.">
        <FilterBar
          action="/reports"
          search={{
            value: getSearchValue(params, "q"),
            placeholder: "Search report archive",
            label: "Search reports"
          }}
          selects={[
            {
              name: "report_type",
              label: "Type",
              value: getSearchValue(params, "report_type"),
              options: [
                { value: "daily", label: "Daily report" },
                { value: "48_hour", label: "48-hour comparison" },
                { value: "weekly", label: "Weekly strategy review" },
                { value: "custom", label: "Custom window" },
                { value: "slot", label: "Broadcast slot" }
              ]
            },
            {
              name: "delivery_status",
              label: "Delivery",
              value: getSearchValue(params, "delivery_status"),
              options: [
                { value: "delivered", label: "Delivered" },
                { value: "pending", label: "Pending" },
                { value: "failed", label: "Failed" },
                { value: "not_requested", label: "Not requested" }
              ]
            },
            {
              name: "status",
              label: "Generation",
              value: getSearchValue(params, "status"),
              options: [
                { value: "generating", label: "Generating" },
                { value: "ready", label: "Ready" },
                { value: "failed", label: "Failed" }
              ]
            }
          ]}
        />
        <ResourceBoundary result={result}>
          {(payload) => {
            const collection = collectionFromPayload(payload);
            const ready = collection.items.filter((report) => report.status === "ready").length;
            const fresh = collection.items.filter((report) => report.freshness?.state === "fresh").length;
            const delivered = collection.items.filter((report) => report.delivery_status === "delivered").length;
            return (
              <>
                <OperationalStrip
                  label="Report archive posture"
                  items={[
                    { label: "Archived reports", value: collection.total ?? collection.items.length, note: "Stored, auditable outputs" },
                    { label: "Ready", value: ready, note: "Generation completed", tone: ready ? "good" : "neutral" },
                    { label: "Fresh", value: fresh, note: "Current source observations", tone: fresh ? "good" : "attention" },
                    { label: "Delivered", value: delivered, note: "External delivery confirmed" }
                  ]}
                />
                <ReportTable reports={collection.items} />
                <Pagination
                  pathname="/reports"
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
