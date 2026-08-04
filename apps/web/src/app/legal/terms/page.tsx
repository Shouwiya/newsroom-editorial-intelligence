import type { Metadata } from "next";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { Notice, PageHeader, Section } from "@/components/ui";

export const metadata: Metadata = { title: "Terms placeholder" };
export const dynamic = "force-dynamic";

export default function TermsPlaceholderPage() {
  return (
    <>
      <Link className="back-link" href="/settings/compliance"><ArrowLeft aria-hidden="true" />Compliance</Link>
      <PageHeader eyebrow="Legal placeholder" title="Terms of service" description="Draft structure for review by GNN’s authorized legal and product owners." />
      <Notice tone="warning" title="Not approved legal terms">
        This placeholder must not be represented as final client terms.
      </Notice>
      <Section title="Intended scope" description="Sections to finalize before external access.">
        <ol className="legal-outline">
          <li>Authorized users and role responsibilities</li>
          <li>Permitted internal competitive-intelligence use</li>
          <li>YouTube and third-party source attribution</li>
          <li>Prohibited scraping, evasion, redistribution, and misuse</li>
          <li>Derived-metric limitations and editorial responsibility</li>
          <li>Availability, support, suspension, and termination</li>
          <li>Liability, governing law, and contact details</li>
        </ol>
      </Section>
    </>
  );
}
