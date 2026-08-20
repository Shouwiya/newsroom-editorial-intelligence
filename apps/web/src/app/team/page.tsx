import type { Metadata } from "next";
import Link from "next/link";
import { Building2, KeyRound, ShieldCheck } from "lucide-react";
import { apiGet } from "@/lib/api";
import type { AuthenticatedUser } from "@/lib/types";
import { OperationalStrip, PageHeader, ResourceBoundary, Section } from "@/components/ui";
import { sentenceCase } from "@/lib/format";

export const metadata: Metadata = { title: "Team" };

export default async function TeamPage() {
  const result = await apiGet<AuthenticatedUser>("/auth/me");
  return (
    <>
      <PageHeader
        eyebrow="Organization"
        title="Team & access"
        description="Understand the current signed-in identity and the workspace boundary it belongs to."
      />
      <Section
        title="Current access"
        description="Membership management, invitations, and role changes are intentionally outside this release."
      >
        <ResourceBoundary result={result}>
          {(user) => (
            <>
              <OperationalStrip
                label="Current access context"
                items={[
                  { label: "Signed in as", value: user.name, note: user.email },
                  { label: "Role", value: sentenceCase(user.role), note: "Enforced by the API" },
                  { label: "Workspace boundary", value: "This organization", note: "No cross-organization switching" },
                  { label: "Account state", value: user.is_active ? "Active" : "Inactive", note: "Session-backed access", tone: user.is_active ? "good" : "attention" }
                ]}
              />
              <div className="quality-routes" aria-label="Organization access controls">
                <Link href="/settings"><Building2 aria-hidden="true" /><span><strong>Organization identity</strong><small>Manage the workspace and display names when authorized.</small></span></Link>
                <Link href="/settings"><KeyRound aria-hidden="true" /><span><strong>Account security</strong><small>Change the current account password and review provider access.</small></span></Link>
                <Link href="/settings/compliance"><ShieldCheck aria-hidden="true" /><span><strong>Governance</strong><small>Inspect policy authorization, retention, and legal controls.</small></span></Link>
              </div>
            </>
          )}
        </ResourceBoundary>
      </Section>
    </>
  );
}
