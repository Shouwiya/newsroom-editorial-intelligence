import { notFound } from "next/navigation";
import { apiGet } from "@/lib/api";
import { BetaProgramReport, type BetaProgramReportData } from "@/components/beta-program-report";
import { PageHeader, ResourceBoundary } from "@/components/ui";

export default async function ProgramBetaReportPage({ searchParams }: { searchParams: Promise<{ report_date?: string }> }) {
  if (process.env.NEI_AI_BETA !== "true") notFound();
  const result = await apiGet<BetaProgramReportData>("/ai-beta/program-report", { report_date: (await searchParams).report_date });
  return <>
    <PageHeader eyebrow="Synthetic beta · Reports" title="Program & clip report"
      description="The supplied current-affairs workbook, adapted for readable on-screen comparison." />
    <ResourceBoundary result={result}>{data => <BetaProgramReport key={data.report_date} data={data} />}</ResourceBoundary>
  </>;
}
