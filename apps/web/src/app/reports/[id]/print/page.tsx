import type { Metadata } from "next";
import { apiGet } from "@/lib/api";
import type { ReportDetail } from "@/lib/types";
import { PrintBrand } from "@/components/app-shell";
import { PrintButton } from "@/components/print-button";
import { ReportView } from "@/components/report-view";
import { Notice, ResourceBoundary } from "@/components/ui";

export const metadata: Metadata = { title: "Print report" };

export default async function PrintReportPage({
  params
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const result = await apiGet<ReportDetail>(`/reports/${encodeURIComponent(id)}`);
  return (
    <div className="print-page">
      <PrintBrand />
      <div className="print-toolbar"><PrintButton /></div>
      <ResourceBoundary result={result}>
        {(report) => (
          <>
            {report.synthetic_data?.present ? (
              <Notice tone="warning" title="Synthetic data — not for editorial use">
                {report.synthetic_data.warning ??
                  "This report contains synthetic demonstration data. The watermark must remain visible in printed and saved copies."}
              </Notice>
            ) : null}
            <ReportView report={report} print />
            {report.synthetic_data?.present ? (
              <div className="demo-watermark">
                SYNTHETIC DATA — NOT FOR EDITORIAL USE
              </div>
            ) : null}
          </>
        )}
      </ResourceBoundary>
    </div>
  );
}
