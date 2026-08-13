import type { Metadata } from "next";
import { PageHeader } from "@/components/ui";

export const metadata: Metadata = { title: "Data Quality" };

export default function DataQualityPage() {
  return (
    <>
      <PageHeader
        eyebrow="Operations"
        title="Data Quality"
        description="This workspace is reserved for collection and observation quality evidence."
      />
      <section className="placeholder-workspace" aria-label="Data Quality workspace">
        <div className="placeholder-workspace__copy">
          <h2>Data Quality workspace</h2>
          <p>No dedicated workflow is connected here yet. The route is intentionally empty until the real data-quality implementation is ready.</p>
        </div>
      </section>
    </>
  );
}
