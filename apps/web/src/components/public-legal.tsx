import Link from "next/link";
import { Notice, PageHeader, Section } from "@/components/ui";

const updated = "10 August 2026";

function LegalNavigation() {
  return (
    <nav className="legal-navigation" aria-label="Public legal pages">
      <Link href="/login">Sign in</Link>
      <Link href="/privacy">Privacy</Link>
      <Link href="/terms">Terms</Link>
    </nav>
  );
}

export function PrivacyNotice() {
  return (
    <main className="public-legal-page" id="main-content">
      <LegalNavigation />
      <PageHeader
        eyebrow="Public information"
        title="Privacy notice"
        description={`Newsroom Editorial Intelligence independent prototype · Updated ${updated}`}
      />
      <Notice tone="neutral" title="Independent prototype">
        This software is not sponsored, owned, or commissioned by any configured newsroom,
        Google, or YouTube. The operator of each deployment is responsible for publishing
        its identity and contact method before inviting public users.
      </Notice>
      <Section title="Information handled" description="The application stores only information needed for its configured newsroom workflows.">
        <ul className="legal-outline">
          <li>Account name, email address, password hash, role, session-revocation state, and security/audit events.</li>
          <li>Configured workspace, channel, program, editorial, review, report, and delivery information entered by authorized users.</li>
          <li>Public channel and video metadata and public statistics obtained through the official YouTube Data API.</li>
          <li>Optional first-party YouTube Analytics data and encrypted OAuth credentials only when a channel owner separately enables that integration.</li>
          <li>Operational records such as collection status, quota usage, job history, error references, and service health.</li>
        </ul>
      </Section>
      <Section title="Purpose and source" description="Information supports authenticated monitoring, comparison, reporting, administration, security, and compliance review.">
        <p>
          Public YouTube data is collected from official API responses, not by scraping watch
          pages or downloading competitor audiovisual content. The interface distinguishes
          source data, simple calculations over stored observations, manual editorial input,
          optional authorized analytics, and synthetic demo data.
        </p>
      </Section>
      <Section title="Storage, retention, and security" description="Exact hosting and backup locations depend on the deployment operator.">
        <ul className="legal-outline">
          <li>Production is designed for private PostgreSQL storage, encrypted transport, restricted secrets, role-based access, audit records, and protected backups.</li>
          <li>Public YouTube statistics and refreshable metadata use configured retention limits of no more than 30 days by default; authorized first-party analytics may use a separate documented period.</li>
          <li>Report files, backups, and downstream evidence require the operator&apos;s deletion and restore procedures; disconnecting OAuth does not by itself delete prior reports or observations.</li>
          <li>No Internet service can be guaranteed completely secure. Operators must monitor, patch, restrict access, and test recovery.</li>
        </ul>
      </Section>
      <Section title="Third parties and API services" description="A deployment may use infrastructure and delivery providers selected by its operator.">
        <p>
          Use of YouTube API Services is subject to the YouTube Terms of Service and Google&apos;s
          privacy practices. Review the{" "}
          <a href="https://www.youtube.com/t/terms" rel="noreferrer" target="_blank">YouTube Terms of Service</a>
          {" "}and{" "}
          <a href="https://policies.google.com/privacy" rel="noreferrer" target="_blank">Google Privacy Policy</a>.
          Cloud hosting, email delivery, monitoring, or backup providers receive information
          only when the operator configures those services.
        </p>
        <p>
          A user who enables optional authorized YouTube access can review or revoke Google
          account permissions from the{" "}
          <a href="https://security.google.com/settings/security/permissions" rel="noreferrer" target="_blank">Google security settings page</a>.
        </p>
      </Section>
      <Section title="Deletion, questions, and contact" description="No company identity or address is invented by this prototype.">
        <p>
          Ask the workspace administrator or the operator who issued your account to correct
          or delete account and workspace information, revoke reviewer access, or answer a
          privacy question. Before public launch, the operator must add a monitored contact
          method and a reviewed deletion process appropriate to its jurisdiction and YouTube
          API obligations.
        </p>
      </Section>
    </main>
  );
}

export function TermsNotice() {
  return (
    <main className="public-legal-page" id="main-content">
      <LegalNavigation />
      <PageHeader
        eyebrow="Public information"
        title="Terms of use"
        description={`Newsroom Editorial Intelligence independent prototype · Updated ${updated}`}
      />
      <Notice tone="neutral" title="Prototype evaluation terms">
        These generic terms describe the software&apos;s current technical boundary. A deployment
        operator must obtain appropriate legal review and publish its identity and contact
        method before offering a production service.
      </Notice>
      <Section title="Authorized use" description="Access is limited to accounts provisioned by a workspace administrator.">
        <ul className="legal-outline">
          <li>Use the service only for lawful newsroom evaluation, editorial research, reporting, and administration within your assigned role.</li>
          <li>Keep credentials private, use accurate information, and promptly report suspected unauthorized access to the deployment operator.</li>
          <li>Do not scrape, evade provider controls, bypass quotas or feature gates, probe other tenants, upload material you lack rights to use, or redistribute protected data unlawfully.</li>
        </ul>
      </Section>
      <Section title="YouTube and third-party services" description="The prototype is not endorsed by Google, YouTube, or a configured newsroom.">
        <p>
          YouTube data remains subject to the{" "}
          <a href="https://www.youtube.com/t/terms" rel="noreferrer" target="_blank">YouTube Terms of Service</a>.
          By using features that access YouTube API Services, users also agree to be bound by
          those YouTube terms. Public counts are source observations, not unique audience or guaranteed reach.
          Optional authorized analytics requires separate channel-owner authorization. Users
          must not represent estimates, associations, or editorial suggestions as provider facts.
        </p>
      </Section>
      <Section title="Availability and decisions" description="The service may be changed, suspended, or withdrawn by its deployment operator.">
        <p>
          Data may be delayed, incomplete, corrected, removed, or unavailable because of
          provider, network, configuration, or retention limits. Editorial and business
          decisions remain the user&apos;s responsibility. Advanced AI-derived intelligence is
          disabled unless separately configured and approved; the software does not guarantee
          performance, revenue, audience response, or uninterrupted availability.
        </p>
      </Section>
      <Section title="Accounts, termination, and contact" description="Reviewer and user access is revocable.">
        <p>
          The operator may disable accounts to protect the service or end an evaluation.
          Contact the workspace administrator or the operator who issued your account for
          access, deletion, security, or terms questions. Production launch remains blocked
          until that operator publishes its own identity, contact method, and jurisdiction-
          appropriate final terms.
        </p>
      </Section>
    </main>
  );
}
