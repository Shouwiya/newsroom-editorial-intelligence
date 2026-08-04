import type { Metadata } from "next";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { Notice, PageHeader, Section } from "@/components/ui";

export const metadata: Metadata = { title: "Privacy placeholder" };
export const dynamic = "force-dynamic";

export default function PrivacyPlaceholderPage() {
  return (
    <>
      <Link className="back-link" href="/settings/compliance"><ArrowLeft aria-hidden="true" />Compliance</Link>
      <PageHeader eyebrow="Legal placeholder" title="Privacy notice" description="Draft disclosure structure for review by GNN’s authorized privacy and legal owners." />
      <Notice tone="warning" title="Not an approved privacy notice">
        Replace this placeholder with jurisdiction-appropriate language before production use.
      </Notice>
      <Section title="Intended disclosures" description="The final notice should remain consistent with actual deployment configuration.">
        <ol className="legal-outline">
          <li>Organization-user account and audit data collected</li>
          <li>Public YouTube data, owned authorized analytics, and manual inputs</li>
          <li>Purpose, source, provenance, and legal basis by data scope</li>
          <li>Retention, metadata refresh, deletion, and backup behavior</li>
          <li>Processors, delivery providers, storage location, and cross-border handling</li>
          <li>OAuth token protection and user revocation</li>
          <li>Rights requests, security contact, and incident notification</li>
        </ol>
      </Section>
    </>
  );
}
