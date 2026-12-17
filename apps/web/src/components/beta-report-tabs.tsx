import Link from "next/link";
import styles from "./beta-classifier-review.module.css";

export function BetaReportTabs({ active, reportDate = "" }: { active: "excel" | "classifier"; reportDate?: string }) {
  const suffix = reportDate ? `report_date=${encodeURIComponent(reportDate)}` : "";
  return <nav aria-label="Beta report demos" className={`d-tabs d-tabs-box ${styles.demoTabs}`}>
    <Link href={suffix ? `/reports?${suffix}` : "/reports"} scroll={false} className={`d-tab ${active === "excel" ? "d-tab-active" : ""}`}
      aria-current={active === "excel" ? "page" : undefined}>Excel report demo</Link>
    <Link href={`/reports?demo=classifier${suffix ? `&${suffix}` : ""}`} scroll={false}
      className={`d-tab ${active === "classifier" ? "d-tab-active" : ""}`}
      aria-current={active === "classifier" ? "page" : undefined}>Real-data AI review</Link>
  </nav>;
}
