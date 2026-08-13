import type { Metadata } from "next";
import { PageHeader } from "@/components/ui";

export const metadata: Metadata = { title: "Team" };

export default function TeamPage() {
  return (
    <>
      <PageHeader
        eyebrow="Organization"
        title="Team"
        description="Organization membership and role management will live in this workspace."
      />
      <section className="placeholder-workspace" aria-label="Team workspace">
        <div className="placeholder-workspace__copy">
          <h2>Team workspace</h2>
          <p>No member-management workflow is connected here yet. The route is intentionally empty until the organization implementation is ready.</p>
        </div>
      </section>
    </>
  );
}
