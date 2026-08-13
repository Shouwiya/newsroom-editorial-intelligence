import type { Metadata } from "next";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { apiGet } from "@/lib/api";
import type { AppSettings, ReportDetail } from "@/lib/types";
import {
  deliverReport,
  regenerateReport,
  updateReportApproval
} from "@/app/_mutations";
import { MutationForm, ReportDeliveryForm } from "@/components/forms";
import { ReportView } from "@/components/report-view";
import { Notice, ResourceBoundary } from "@/components/ui";
import { reportWorkflowAccess } from "@/lib/report-permissions";

export const metadata: Metadata = { title: "Report detail" };

export default async function ReportDetailPage({
  params
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const [result, settingsResult] = await Promise.all([
    apiGet<ReportDetail>(`/reports/${encodeURIComponent(id)}`),
    apiGet<AppSettings>("/settings")
  ]);
  return (
    <>
      <Link className="back-link" href="/reports"><ArrowLeft aria-hidden="true" />Report archive</Link>
      <ResourceBoundary result={result}>
        {(report) => {
          const settings = settingsResult.ok ? settingsResult.data : undefined;
          const { canApproveOrDeliver: canDeliver, canRegenerate } =
            reportWorkflowAccess(settings?.user_role);
          const deliveryControl = canDeliver ? (
            settings?.email_configured ? (
              <ReportDeliveryForm
                action={deliverReport}
                reportId={String(report.id)}
                currentRecipients={report.recipients ?? []}
              />
            ) : (
              <Notice tone="neutral" title="Email delivery is unavailable">
                Configure the SMTP adapter before attempting report delivery.
              </Notice>
            )
          ) : null;
          return (
            <ReportView
              report={report}
              deliveryControl={deliveryControl}
              workflowControl={
                <>
                  {canRegenerate ? (
                    <MutationForm
                      action={regenerateReport}
                      fields={{ id: String(report.id) }}
                      label="Regenerate"
                      tone="secondary"
                    />
                  ) : null}
                  {canDeliver ? (
                    <MutationForm
                      action={updateReportApproval}
                      fields={{
                        id: String(report.id),
                        action: report.approval_status === "approved" ? "reopen" : "approve"
                      }}
                      label={report.approval_status === "approved" ? "Return to draft" : "Approve"}
                      tone="secondary"
                      icon={report.approval_status === "approved" ? undefined : "check"}
                    />
                  ) : null}
                </>
              }
            />
          );
        }}
      </ResourceBoundary>
    </>
  );
}
