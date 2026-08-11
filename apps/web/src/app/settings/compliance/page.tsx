import type { Metadata } from "next";
import Link from "next/link";
import { LockKeyhole, ShieldCheck } from "lucide-react";
import { apiGet, isDemoBuild } from "@/lib/api";
import type { AppSettings } from "@/lib/types";
import { ComplianceForm } from "@/components/forms";
import {
  DataScope,
  Notice,
  PageHeader,
  ResourceBoundary,
  Section,
  StateTag,
  Timestamp
} from "@/components/ui";
import { updateCompliance } from "@/app/_mutations";

export const metadata: Metadata = { title: "Compliance and retention" };

export default async function CompliancePage() {
  const result = await apiGet<AppSettings>("/settings");
  return (
    <>
      <PageHeader
        eyebrow="Data governance"
        title="Compliance and retention"
        description="Scope, policy authorization, retention, provenance, deletion, and administrative review."
        meta={isDemoBuild ? <DataScope scope="synthetic" /> : <DataScope scope="public" />}
      />

      {isDemoBuild ? (
        <Notice tone="info" title="Synthetic demo analysis is active">
          Demo calculations operate only on visibly synthetic fixtures and do not authorize live YouTube-derived intelligence.
        </Notice>
      ) : (
        <Notice tone="critical" title="Live advanced derived intelligence is locked">
          Policy review and any required external authorization must be documented before enablement. An administrator’s internal acceptance is a review record—not permission.
        </Notice>
      )}

      <ResourceBoundary result={result}>
        {(settings) => (
          <>
            <Section title="Data-scope boundaries" description="Each scope has a distinct legal and retention basis.">
              <div className="compliance-scopes">
                <article>
                  <DataScope scope="public" />
                  <h3>Public non-authorized data</h3>
                  <p>Official YouTube Data API metadata and public statistics. Default retention is 30 days unless a reviewed policy basis permits otherwise.</p>
                  <StateTag state="30_day_default" />
                </article>
                <article>
                  <DataScope scope="owned" />
                  <h3>Owned-channel authorized analytics</h3>
                  <p>First-party analytics requires valid workspace OAuth authorization and uses a separately reviewed retention policy.</p>
                  <StateTag state={settings.owned_channel_connected ? "authorized" : "not_authorized"} />
                </article>
                <article className="compliance-scope--locked">
                  <LockKeyhole aria-hidden="true" />
                  <h3>Advanced live derived intelligence</h3>
                  <p>Disabled by the frontend policy gate until required policy authorization is evidenced. Internal acceptance alone cannot unlock it.</p>
                  <StateTag state={isDemoBuild ? "synthetic_only" : "policy_review_required"} />
                </article>
              </div>
              {!isDemoBuild && settings.compliance?.advanced_derived_metrics_enabled ? (
                <Notice tone="critical" title="Configuration conflict detected">
                  The backend reports advanced metrics enabled, but this live interface continues to treat them as locked until compliant authorization evidence is available.
                </Notice>
              ) : null}
            </Section>

            <Section title="Retention configuration" description="Public and owned scopes must never inherit one another’s retention period.">
              {["administrator", "platform_admin"].includes(settings.user_role ?? "") ? (
                <ComplianceForm
                  action={updateCompliance}
                  publicRetentionDays={settings.compliance?.retention_days ?? 30}
                  accepted={settings.compliance?.accepted === true}
                  runtimePolicyAuthorized={
                    settings.compliance?.runtime_policy_authorized === true
                  }
                  reviewReference={
                    settings.compliance?.review_reference ?? null
                  }
                />
              ) : (
                <Notice tone="neutral" title="Read-only retention policy">
                  An administrator manages retention boundaries and policy review records.
                </Notice>
              )}
            </Section>

            <Section title="Administrative checklist" description="Evidence of review, not a substitute for legal or platform approval.">
              {settings.compliance?.checklist?.length ? (
                <ul className="compliance-checklist">
                  {settings.compliance.checklist.map((item) => (
                    <li key={item.label}>
                      <ShieldCheck aria-hidden="true" />
                      <div><strong>{item.label}</strong>{item.detail ? <p>{item.detail}</p> : null}</div>
                      <StateTag state={item.complete ? "complete" : "incomplete"} />
                    </li>
                  ))}
                </ul>
              ) : (
                <Notice tone="warning" title="Checklist evidence unavailable">
                  Complete the policy, deletion, token encryption, retention, and administrative audit checklist before production use.
                </Notice>
              )}
              {settings.compliance?.accepted_at ? (
                <p className="audit-line">
                  Last internal review recorded <Timestamp value={settings.compliance.accepted_at} />
                  {settings.compliance.accepted_by ? ` by ${settings.compliance.accepted_by}` : ""}.
                </p>
              ) : null}
            </Section>

            <Section title="Legal notices" description="Placeholders must be replaced with approved client language before external production access.">
              <div className="legal-links">
                <Link href="/terms">Public Terms of Use</Link>
                <Link href="/privacy">Public Privacy Notice</Link>
                <Link href="/data-deletion">Public data deletion process</Link>
              </div>
            </Section>
          </>
        )}
      </ResourceBoundary>
    </>
  );
}
