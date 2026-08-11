import Link from "next/link";
import { Notice, PageHeader, Section } from "@/components/ui";

const updated = "11 August 2026";

function contactEmail(): string | null {
  const configured = process.env.NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL?.trim();
  return configured && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(configured)
    ? configured
    : null;
}

function LegalNavigation() {
  return (
    <nav className="legal-navigation" aria-label="Public legal pages">
      <Link href="/login">Sign in</Link>
      <Link href="/privacy">Privacy</Link>
      <Link href="/terms">Terms</Link>
      <Link href="/data-deletion">Data deletion</Link>
    </nav>
  );
}

function OperatorContact({ subject }: { subject: string }) {
  const email = contactEmail();
  if (!email) {
    return (
      <Notice tone="warning" title="Operator contact not configured">
        Public deployment is blocked until the operator sets a monitored address in
        <code> NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL</code>.
      </Notice>
    );
  }
  return (
    <p>
      Contact the deployment operator at{" "}
      <a href={`mailto:${email}?subject=${encodeURIComponent(subject)}`}>{email}</a>.
    </p>
  );
}

export function PrivacyNotice() {
  return (
    <main className="public-legal-page" id="main-content">
      <LegalNavigation />
      <PageHeader
        eyebrow="Public information"
        title="Privacy notice"
        description={`Newsroom Editorial Intelligence independent prototype - Updated ${updated}`}
      />
      <Notice tone="neutral" title="Independent prototype">
        Newsroom Editorial Intelligence is an independent product prototype. It is not
        owned, sponsored, endorsed, or commissioned by Google, YouTube, Gourmet News
        Network, or any configured newsroom.
      </Notice>

      <Section title="What this application handles" description="The application uses information needed for authenticated newsroom monitoring and reporting.">
        <ul className="legal-outline">
          <li>Account name, email address, password hash, role, legal-notice acceptance, access expiry, session-revocation state, and security or audit events.</li>
          <li>Essential session cookies: an HTTP-only access-token cookie and a readable anti-forgery cookie used to protect authenticated changes.</li>
          <li>Workspace, channel, program-registry, editorial-note, report, and operational information entered by authorized users.</li>
          <li>Public YouTube channel IDs, names, descriptions, thumbnails, uploads-playlist references, publication data, and public channel statistics.</li>
          <li>Public YouTube video IDs, titles, descriptions, thumbnails, publication time, duration, category ID, lifecycle fields, availability state, and public view, like, and comment counts when available.</li>
          <li>Collection freshness, quota use, job status, report provenance, and service-health records.</li>
        </ul>
        <p>
          The application does not ask for or store a user&apos;s YouTube password. It does
          not currently use advertising cookies or optional analytics/tracking cookies,
          so no optional-cookie banner is shown.
        </p>
      </Section>

      <Section title="How and why information is used" description="Access is limited by workspace and role.">
        <p>
          Account and workspace information supports authentication, authorization,
          security, administration, audit, and user-request handling. Public data from
          YouTube API Services supports channel and video monitoring, raw search and
          sorting, source-linked displays, and stored-data reports.
        </p>
        <p>
          Raw YouTube fields are identified as YouTube-sourced. Simple differences or
          rates calculated from stored observations are created by Newsroom Editorial
          Intelligence and are not supplied by YouTube. Advanced classifications,
          rankings, recommendations, and other derived YouTube analysis remain disabled
          unless YouTube separately accepts that use case.
        </p>
      </Section>

      <Section title="Storage, refresh, retention, and deletion" description="Exact hosting and backup locations depend on the deployment operator.">
        <ul className="legal-outline">
          <li>Public YouTube API metadata and statistics are configured for refresh or deletion within 30 days; user-facing views display timestamps and freshness context.</li>
          <li>Account and workspace data remains while access is active or while needed for security, audit, deletion handling, or the operator&apos;s documented obligations.</li>
          <li>Report files and backups require operator-managed deletion and restore procedures. Public launch remains blocked until the operator has verified those end-to-end procedures.</li>
          <li>A verified user deletion request is handled as soon as possible and within seven calendar days. Deleting data from this application does not delete content or data held by YouTube.</li>
        </ul>
        <p>
          Use the public <Link href="/data-deletion">data deletion request page</Link> to
          request correction or deletion of information related to your application
          account.
        </p>
      </Section>

      <Section title="Optional YouTube account authorization" description="OAuth is not required for public channel and video monitoring.">
        <p>
          If a future deployment enables optional owned-channel authorization, the
          application may store encrypted OAuth credentials and authorized first-party
          analytics within the disclosed scopes. Users can revoke Google account access
          from the{" "}
          <a href="https://security.google.com/settings/security/permissions" rel="noreferrer" target="_blank">Google security settings page</a>.
          The current reviewer configuration does not require OAuth, and it must not be
          enabled until the operator has verified end-to-end authorized-data revocation
          and deletion handling.
        </p>
      </Section>

      <Section title="Security and sharing" description="The application does not sell public YouTube API data or user account information.">
        <p>
          The application uses password hashing, HTTP-only authentication credentials,
          anti-forgery protection, role-based access, session revocation, audit records,
          and secret redaction. No Internet service can be guaranteed completely secure.
          Information is shared with YouTube and Google only through configured API
          requests, and with hosting, delivery, monitoring, or backup providers only when
          the deployment operator actually configures those services.
        </p>
      </Section>

      <Section title="YouTube and Google terms" description="YouTube API Services are a third-party service.">
        <p>
          Review the{" "}
          <a href="https://www.youtube.com/t/terms" rel="noreferrer" target="_blank">YouTube Terms of Service</a>
          {" "}and the{" "}
          <a href="https://policies.google.com/privacy" rel="noreferrer" target="_blank">Google Privacy Policy</a>.
        </p>
      </Section>

      <Section title="Questions, corrections, and complaints" description="The operator must publish a real monitored address before deployment.">
        <OperatorContact subject="Privacy request - Newsroom Editorial Intelligence" />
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
        description={`Newsroom Editorial Intelligence independent prototype - Updated ${updated}`}
      />
      <Notice tone="neutral" title="Independent prototype">
        Newsroom Editorial Intelligence is independent and is not owned, sponsored,
        endorsed, or commissioned by Google, YouTube, Gourmet News Network, or any
        configured newsroom.
      </Notice>

      <Section title="Accounts and authorized use" description="Access is limited to accounts provisioned for a workspace.">
        <ul className="legal-outline">
          <li>Use the service only for lawful evaluation, editorial research, reporting, and administration within your assigned role.</li>
          <li>Keep credentials private, use accurate account information, and promptly report suspected unauthorized access to the deployment operator.</li>
          <li>Do not scrape, bypass quotas or security controls, probe other workspaces, misuse source content, or represent application calculations as facts supplied by YouTube.</li>
        </ul>
      </Section>

      <Section title="YouTube and content-owner terms" description="Source content remains controlled by its owners and the platform that provides it.">
        <p>
          By using features that access YouTube API Services, you agree to be bound by
          the <a href="https://www.youtube.com/t/terms" rel="noreferrer" target="_blank">YouTube Terms of Service</a>.
          You must also respect content owners&apos; rights and applicable platform terms.
          This service does not transfer ownership of titles, descriptions, thumbnails,
          videos, channel information, or other source material.
        </p>
      </Section>

      <Section title="Availability and decisions" description="The prototype and third-party services may change or become unavailable.">
        <p>
          Data may be delayed, incomplete, corrected, removed, or unavailable because of
          provider, network, configuration, quota, or retention limits. Editorial and
          operational decisions remain the user&apos;s responsibility. The operator may
          suspend or revoke an account to protect the service or end an evaluation.
        </p>
      </Section>

      <Section title="Privacy and contact" description="Legal notices remain available before sign-in.">
        <p>
          Read the <Link href="/privacy">Privacy Notice</Link> and use the{" "}
          <Link href="/data-deletion">data deletion request page</Link> for the current
          disclosure and request process.
        </p>
        <OperatorContact subject="Terms question - Newsroom Editorial Intelligence" />
      </Section>
    </main>
  );
}

export function DataDeletionNotice() {
  return (
    <main className="public-legal-page" id="main-content">
      <LegalNavigation />
      <PageHeader
        eyebrow="Public request process"
        title="Request data deletion"
        description="A truthful, operator-handled process for application account data"
      />
      <Notice tone="neutral" title="This is not an automated deletion form">
        Requests are received and handled by the deployment operator. This page does not
        claim that sending an email automatically deletes a database record.
      </Notice>

      <Section title="What you can request" description="Requests concern information held by this application.">
        <ul className="legal-outline">
          <li>Correction or deletion of your application account and personal information associated with it.</li>
          <li>Deletion of workspace information you supplied, subject to verification of your authority and applicable security or audit obligations.</li>
          <li>If optional OAuth was enabled, deletion of Authorized Data obtained under your authorization and revocation of the application&apos;s stored credential.</li>
        </ul>
      </Section>

      <Section title="How to submit a request" description="Do not include a password, API key, OAuth token, or other secret.">
        <ol className="legal-outline">
          <li>Use the monitored operator contact below with the subject &quot;Data deletion request&quot;.</li>
          <li>Provide the email address used for this application, the workspace name, and a clear description of the data you want corrected or deleted.</li>
          <li>The operator will verify account or workspace authority before acting and may ask for non-secret information needed to prevent unauthorized deletion.</li>
          <li>After verification, the operator will handle the request as soon as possible and within seven calendar days, then confirm the outcome or explain any data that must be retained.</li>
        </ol>
        <OperatorContact subject="Data deletion request - Newsroom Editorial Intelligence" />
      </Section>

      <Section title="Important boundary" description="Application deletion and YouTube deletion are separate.">
        <p>
          Deleting information stored by Newsroom Editorial Intelligence does not delete
          a video, channel, comment, account, or other data stored by YouTube. Use a
          YouTube application or an authorized client that supports deletion to change
          information held by YouTube. If optional Google authorization was used, access
          can also be revoked from the{" "}
          <a href="https://security.google.com/settings/security/permissions" rel="noreferrer" target="_blank">Google security settings page</a>.
        </p>
      </Section>
    </main>
  );
}
