import type { Metadata } from "next";
import Link from "next/link";
import { Check, Circle } from "lucide-react";
import { apiGet, collectionFromPayload } from "@/lib/api";
import type {
  ApiCollection,
  AppSettings,
  ChannelSummary,
  ReportSummary,
  SystemStatus
} from "@/lib/types";
import { MutationForm } from "@/components/forms";
import {
  Notice,
  PageHeader,
  ResourceBoundary,
  Section
} from "@/components/ui";
import { triggerCollection } from "@/app/_mutations";

export const metadata: Metadata = { title: "Setup guide" };

export default async function OnboardingPage() {
  const [settingsResult, channelsResult, statusResult, reportsResult] = await Promise.all([
    apiGet<AppSettings>("/settings"),
    apiGet<ApiCollection<ChannelSummary> | ChannelSummary[]>("/channels", { limit: 100 }),
    apiGet<SystemStatus>("/system/status"),
    apiGet<ApiCollection<ReportSummary> | ReportSummary[]>("/reports", { limit: 1 })
  ]);
  return (
    <>
      <PageHeader
        eyebrow="Guided setup"
        title="Prepare the newsroom baseline"
        description="Complete configuration in evidence order. Optional authorization never blocks public competitor collection."
      />
      <ResourceBoundary result={settingsResult}>
        {(settings) => {
          const channels = channelsResult.ok
            ? collectionFromPayload(channelsResult.data).items
            : [];
          const ownedChannel = channels.some((channel) => channel.is_owned);
          const competitors = channels.filter((channel) => !channel.is_owned);
          const initialImport = statusResult.ok && Boolean(statusResult.data.collector_last_success);
          const baselineReport =
            reportsResult.ok && collectionFromPayload(reportsResult.data).items.length > 0;
          const steps = [
            {
              title: "Create the organization",
              detail: "Name, branding, and administrative timezone.",
              complete: Boolean(settings.organization_name),
              href: "/settings"
            },
            {
              title: "Add the newsroom’s public YouTube channel",
              detail: "Public collection does not grant access to first-party analytics.",
              complete: ownedChannel,
              href: "/settings"
            },
            {
              title: "Add competitor channels",
              detail: "Start with priority competitors; the schema supports expansion beyond 20.",
              complete: competitors.length > 0,
              href: "/settings"
            },
            {
              title: "Mark priority competitors",
              detail: "Priority influences refresh scheduling before quota is exhausted.",
              complete: competitors.some((channel) => Boolean(channel.priority_tier)),
              href: "/settings"
            },
            {
              title: "Set timezone and report schedule",
              detail: "Daily decisions use the organization timezone.",
              complete: Boolean(settings.timezone && settings.reporting_time),
              href: "/settings"
            },
            {
              title: "Configure alert sensitivity",
              detail: "Cooldowns and duplicate suppression prevent alert fatigue.",
              complete: Boolean(settings.alert_sensitivity),
              href: "/settings"
            },
            {
              title: "Connect authorized newsroom analytics",
              detail: "Optional. Required only for impressions, CTR, watch time, and retention.",
              complete: Boolean(settings.owned_channel_connected),
              href: "/settings",
              optional: true
            },
            {
              title: "Review compliance settings",
              detail: "Retention and policy authorization are separate from internal acceptance.",
              complete: Boolean(settings.compliance?.accepted),
              href: "/settings/compliance"
            },
            {
              title: "Run the initial import",
              detail: "Resolve upload playlists, collect metadata, and store the first snapshots.",
              complete: initialImport,
              href: "/system/health",
              action: !initialImport ? (
                <MutationForm
                  action={triggerCollection}
                  fields={{ channel_id: String(channels[0]?.id ?? "") }}
                  label="Run initial import"
                  icon="send"
                />
              ) : null
            },
            {
              title: "Review the first baseline report",
              detail: "Comparable-age metrics may remain insufficient until enough history exists.",
              complete: baselineReport,
              href: "/reports"
            }
          ];
          const completed = steps.filter((step) => step.complete).length;
          return (
            <>
              <div className="onboarding-progress">
                <div>
                  <span>Setup progress</span>
                  <strong>{completed} of {steps.length} checks complete</strong>
                </div>
                <progress
                  className="quota-meter"
                  aria-label="Onboarding progress"
                  max={steps.length}
                  value={completed}
                />
              </div>
              <Section title="Readiness checklist" description="Completion is derived from current service configuration and recent operational evidence.">
                <ol className="setup-list">
                  {steps.map((step, index) => (
                    <li className={step.complete ? "setup-step setup-step--complete" : "setup-step"} key={step.title}>
                      <span className="setup-step__number" aria-hidden="true">
                        {step.complete ? <Check /> : <Circle />}
                      </span>
                      <div>
                        <h3>{index + 1}. {step.title} {step.optional ? <small>Optional</small> : null}</h3>
                        <p>{step.detail}</p>
                      </div>
                      {step.action ?? <Link className="button button--secondary" href={step.href}>{step.complete ? "Review" : "Configure"}</Link>}
                    </li>
                  ))}
                </ol>
              </Section>
              <Notice tone="neutral" title="No fabricated baseline">
                Until the import and comparison windows are valid, Today and reports show instructional empty states rather than sample analytics.
              </Notice>
            </>
          );
        }}
      </ResourceBoundary>
    </>
  );
}
