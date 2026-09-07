import type { Metadata } from "next";
import Link from "next/link";
import { KeyRound, Mail, ShieldCheck, Users } from "lucide-react";
import { apiGet, collectionFromPayload } from "@/lib/api";
import type {
  ApiCollection,
  AppSettings,
  ChannelSummary,
  YouTubeOAuthStatus
} from "@/lib/types";
import {
  ChannelAddForm,
  ChannelPriorityForm,
  ChangePasswordForm,
  MutationForm,
  SettingsForm
} from "@/components/forms";
import { OwnedYouTubeOAuthCard } from "@/components/owned-youtube-oauth-card";
import {
  DataScope,
  DefinitionList,
  ErrorState,
  FreshnessIndicator,
  Notice,
  PageHeader,
  ResourceBoundary,
  Section,
  StateTag
} from "@/components/ui";
import {
  addChannel,
  changePassword,
  deleteChannel,
  updateChannel,
  updateSettings
} from "@/app/_mutations";

export const metadata: Metadata = { title: "Settings" };

export default async function SettingsPage() {
  const [settingsResult, channelsResult] = await Promise.all([
    apiGet<AppSettings>("/settings"),
    apiGet<ApiCollection<ChannelSummary> | ChannelSummary[]>("/channels", { limit: 100 })
  ]);
  const isAdministrator =
    settingsResult.ok &&
    ["administrator", "platform_admin"].includes(
      settingsResult.data.user_role ?? ""
    );
  const oauthStatusResult = isAdministrator
    ? await apiGet<YouTubeOAuthStatus>("/oauth/youtube/status")
    : null;

  return (
    <>
      <PageHeader
        eyebrow="Administration"
        title="Settings"
        description="Organization, collection, reporting, alerts, owned analytics, providers, users, retention, and compliance."
      />
      <ResourceBoundary result={settingsResult}>
        {(settings) => (
          <>
            <Section title="Organization and schedule" description="Reporting timestamps are displayed in the configured organization timezone.">
              {isAdministrator ? (
                <SettingsForm action={updateSettings} settings={settings} />
              ) : (
                <>
                  <DefinitionList
                    items={[
                      {
                        label: "Organization",
                        value: settings.organization_name ?? "Not configured"
                      },
                      {
                        label: "Display/brand name",
                        value:
                          settings.branding_name ??
                          settings.organization_name ??
                          "Not configured"
                      },
                      {
                        label: "Default appearance",
                        value: settings.default_appearance === "light" ? "Light" : "Dark"
                      },
                      {
                        label: "Brand accent",
                        value: settings.branding_accent ?? "Product default"
                      },
                      {
                        label: "Organization icon",
                        value: settings.branding_logo_data_url
                          ? "Custom icon configured"
                          : "Owned-channel image or generated initials"
                      },
                      {
                        label: "Timezone",
                        value: settings.timezone ?? "Asia/Karachi"
                      },
                      {
                        label: "Daily report",
                        value: settings.reporting_time ?? "Not configured"
                      },
                      {
                        label: "Alert sensitivity",
                        value: settings.alert_sensitivity ?? "Standard"
                      },
                      {
                        label: "Automatic channel refresh",
                        value:
                          settings.automatic_channel_refresh_enabled === false
                            ? "Off"
                            : "Every 15 minutes on Karachi quarter-hours"
                      }
                    ]}
                  />
                  <Notice tone="neutral" title="Read-only settings">
                    An administrator manages organization, reporting, and alert settings.
                  </Notice>
                </>
              )}
            </Section>

            <div className="dashboard-grid">
              <Section title="Owned newsroom analytics" description="Optional first-party scope, kept separate from competitor data.">
                <OwnedYouTubeOAuthCard
                  userRole={settings.user_role}
                  initialStatus={
                    oauthStatusResult?.ok ? oauthStatusResult.data : null
                  }
                  runtimeConfigured={
                    settings.credential_status?.youtube_oauth === true
                  }
                  credentialConnected={
                    settings.credential_status?.youtube_oauth_connected === true
                  }
                  authorizationUsable={
                    settings.owned_channel_connected === true
                  }
                  statusError={
                    oauthStatusResult && !oauthStatusResult.ok
                      ? `Authorization status is unavailable. ${oauthStatusResult.error.message}`
                      : null
                  }
                />
              </Section>
              <Section title="Delivery" description="Credentials remain encrypted server-side and are never returned to the browser.">
                <div className="integration-card">
                  <Mail aria-hidden="true" />
                  <div>
                    <h3>Email delivery</h3>
                    <StateTag state={settings.email_configured ? "configured" : "not_configured"} />
                    <p>Daily and 48-hour report delivery through the configured SMTP adapter.</p>
                  </div>
                </div>
              </Section>
            </div>

            <Section title="Security and governance" description="Role and compliance controls are enforced server-side.">
              <h3>Account password</h3>
              <p className="section-description">
                Changing your password revokes every active session for this account
                and requires a fresh sign-in.
              </p>
              <ChangePasswordForm action={changePassword} />
              <div className="settings-links">
                <Link href="/settings/compliance">
                  <ShieldCheck aria-hidden="true" />
                  <span><strong>Compliance and retention</strong><small>Policy review, retention boundaries, terms, and privacy</small></span>
                </Link>
                <Link href="/onboarding">
                  <Users aria-hidden="true" />
                  <span><strong>Setup and access review</strong><small>Organization readiness and role-aware onboarding</small></span>
                </Link>
                <div>
                  <KeyRound aria-hidden="true" />
                  <span><strong>API credentials</strong><small>Managed through server environment or secret storage; values are never displayed here</small></span>
                </div>
              </div>
            </Section>
          </>
        )}
      </ResourceBoundary>

      <Section
        title="Competitor management"
        description="Resolve each channel once, store its upload playlist, and assign monitoring priority."
      >
        {isAdministrator ? (
          <ChannelAddForm action={addChannel} />
        ) : settingsResult.ok ? (
          <Notice tone="neutral" title="Read-only channel inventory">
            An administrator can add, prioritize, pause, or resume monitored channels.
          </Notice>
        ) : null}
        {channelsResult.ok ? (
          <ManagedChannelList
            channels={collectionFromPayload(channelsResult.data).items}
            isAdministrator={isAdministrator}
          />
        ) : (
          <ErrorState
            status={channelsResult.error.status}
            message={channelsResult.error.message}
            correlationId={channelsResult.error.correlationId}
          />
        )}
      </Section>
    </>
  );
}

function ManagedChannelList({
  channels,
  isAdministrator
}: {
  channels: ChannelSummary[];
  isAdministrator: boolean;
}) {
  if (!channels.length) {
    return (
      <Notice tone="neutral" title="No channels configured">
        Add the newsroom’s public channel and the first priority competitors to begin collection.
      </Notice>
    );
  }
  return (
    <div className="managed-channel-list">
      {channels.map((channel) => (
        <article key={channel.id}>
          <div>
            <strong dir="auto">{channel.name}</strong>
            <span>{channel.is_owned ? <DataScope scope="public" /> : "Competitor"}</span>
          </div>
          <FreshnessIndicator freshness={channel.freshness} compact />
          {isAdministrator ? (
            <div className="channel-management-controls">
              <StateTag state={channel.active ? "active" : "paused"} />
              <ChannelPriorityForm
                action={updateChannel}
                channelId={String(channel.id)}
                priority={channel.priority_tier}
              />
              <MutationForm
                action={updateChannel}
                fields={{
                  channel_id: String(channel.id),
                  is_active: String(channel.active === false)
                }}
                label={channel.active === false ? "Resume" : "Pause"}
                tone="secondary"
              />
              {!channel.is_owned && channel.youtube_channel_id ? (
                <MutationForm
                  action={deleteChannel}
                  fields={{
                    channel_id: String(channel.id),
                    youtube_channel_id: channel.youtube_channel_id,
                    channel_name: channel.name
                  }}
                  label="Delete"
                  tone="danger"
                  icon="reject"
                  confirmMessage={`Delete ${channel.name} and its stored channel/video data? Historical audit and job records may remain. This cannot be undone.`}
                />
              ) : null}
            </div>
          ) : (
            <div className="channel-state-summary">
              <StateTag state={channel.priority_tier} />
              <StateTag state={channel.active ? "active" : "paused"} />
            </div>
          )}
          <Link className="row-link" href={channel.is_owned ? "/settings" : `/competitors/${channel.id}`}>
            Review
          </Link>
        </article>
      ))}
    </div>
  );
}
