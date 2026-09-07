"use client";

import { Check, Link2, LoaderCircle, Send, X } from "lucide-react";
import { useActionState, useEffect, useState, type CSSProperties, type ReactNode } from "react";
import { useFormStatus } from "react-dom";
import { useRouter } from "next/navigation";
import type { MutationState } from "@/app/_mutations";
import type { AppSettings, ChannelSummary, Program } from "@/lib/types";
import { TENANT_IDENTITY_UPDATED_EVENT } from "@/lib/tenant-branding";
import { Notice, StateTag } from "@/components/ui";

const initialMutationState: MutationState = { status: "idle", message: "" };

type MutationAction = (
  state: MutationState,
  formData: FormData
) => Promise<MutationState>;

function SubmitButton({
  children,
  tone = "primary"
}: {
  children: ReactNode;
  tone?: "primary" | "secondary" | "danger" | "quiet";
}) {
  const { pending } = useFormStatus();
  return (
    <button
      className={`button${tone === "primary" ? "" : ` button--${tone}`}`}
      type="submit"
      disabled={pending}
    >
      {pending ? <LoaderCircle className="spin" aria-hidden="true" /> : null}
      {children}
    </button>
  );
}

export function MutationForm({
  action,
  fields,
  label,
  tone = "secondary",
  icon,
  confirmMessage
}: {
  action: MutationAction;
  fields: Record<string, string>;
  label: string;
  tone?: "primary" | "secondary" | "danger" | "quiet";
  icon?: "check" | "reject" | "send";
  confirmMessage?: string;
}) {
  const [state, formAction] = useActionState(action, initialMutationState);
  return (
    <form
      className="mutation-form"
      action={formAction}
      onSubmit={(event) => {
        if (confirmMessage && !window.confirm(confirmMessage)) {
          event.preventDefault();
        }
      }}
    >
      {Object.entries(fields).map(([name, value]) => (
        <input key={name} type="hidden" name={name} value={value} />
      ))}
      <SubmitButton tone={tone}>
        {icon === "check" ? <Check aria-hidden="true" /> : null}
        {icon === "reject" ? <X aria-hidden="true" /> : null}
        {icon === "send" ? <Send aria-hidden="true" /> : null}
        {label}
      </SubmitButton>
      {state.status !== "idle" ? (
        <span
          className={`form-status form-status--${state.status}`}
          role={state.status === "error" ? "alert" : "status"}
        >
          {state.message}
          {state.correlationId ? ` Reference ${state.correlationId}.` : ""}
        </span>
      ) : null}
    </form>
  );
}

export function EditorialNoteForm({
  action,
  videoId
}: {
  action: MutationAction;
  videoId: string;
}) {
  const [state, formAction] = useActionState(action, initialMutationState);
  return (
    <form className="editorial-note-form" action={formAction}>
      <input type="hidden" name="video_id" value={videoId} />
      <label className="field-wide">
        <span>Editorial note</span>
        <textarea
          name="note"
          aria-label="Editorial note"
          rows={4}
          minLength={1}
          maxLength={10_000}
          placeholder="Record human context, a review question, or a follow-up action."
          required
        />
        <small>
          Notes are manual editorial context. They do not change collected or
          derived metrics.
        </small>
      </label>
      <label>
        <span>Deadline (optional)</span>
        <input
          name="deadline"
          type="date"
          aria-label="Deadline (optional)"
        />
        <small>The selected date ends at 23:59 UTC.</small>
      </label>
      <div className="form-footer">
        <SubmitButton>Add note</SubmitButton>
        {state.status !== "idle" ? (
          <span
            className={`form-status form-status--${state.status}`}
            role={state.status === "error" ? "alert" : "status"}
          >
            {state.message}
            {state.correlationId ? ` Reference ${state.correlationId}.` : ""}
          </span>
        ) : null}
      </div>
    </form>
  );
}

export function ReportGenerationForm({
  action,
  channels
}: {
  action: MutationAction;
  channels: ChannelSummary[];
}) {
  const [state, formAction] = useActionState(action, initialMutationState);
  const [reportType, setReportType] = useState("custom");
  return (
    <form className="settings-form report-generation-form" action={formAction}>
      <div className="field-grid">
        <label>
          <span>Report type</span>
          <select
            name="report_type"
            value={reportType}
            onChange={(event) => setReportType(event.target.value)}
          >
            <option value="custom">Custom window</option>
            <option value="slot">Broadcast slot</option>
            <option value="daily">Previous 24 hours</option>
            <option value="48_hour">Previous 48 hours</option>
            <option value="weekly">Previous 7 days</option>
          </select>
        </label>
        {reportType === "custom" ? (
          <>
            <label>
              <span>Window start (UTC)</span>
              <input name="coverage_start" type="datetime-local" required />
            </label>
            <label>
              <span>Window end (UTC)</span>
              <input name="coverage_end" type="datetime-local" required />
            </label>
          </>
        ) : null}
        {reportType === "slot" ? (
          <>
            <label>
              <span>Report date</span>
              <input name="report_date" type="date" required />
            </label>
            <label>
              <span>Broadcast slot</span>
              <input name="broadcast_slot" type="time" required />
            </label>
          </>
        ) : null}
        <label>
          <span>View selection</span>
          <select name="checkpoint" defaultValue="current">
            <option value="current">Current stored totals</option>
            <option value="6h">Same-age 6h checkpoint</option>
            <option value="12h">Same-age 12h checkpoint</option>
            <option value="24h">Same-age 24h checkpoint</option>
            <option value="48h">Same-age 48h checkpoint</option>
          </select>
        </label>
        <label className="field-wide">
          <span>Channels (optional)</span>
          <select name="channel_ids" multiple size={Math.min(Math.max(channels.length, 3), 6)}>
            {channels.map((channel) => (
              <option key={String(channel.id)} value={String(channel.id)}>
                {channel.name}
              </option>
            ))}
          </select>
          <small>Leave all unselected to include every active monitored channel.</small>
        </label>
      </div>
      <div className="form-footer">
        <SubmitButton>Generate stored-data report</SubmitButton>
        {state.status !== "idle" ? (
          <span
            className={`form-status form-status--${state.status}`}
            role={state.status === "error" ? "alert" : "status"}
          >
            {state.message}
            {state.correlationId ? ` Reference ${state.correlationId}.` : ""}
          </span>
        ) : null}
      </div>
    </form>
  );
}

export function ProgramMatchReviewForm({
  action,
  videoId,
  programs,
  currentProgramId
}: {
  action: MutationAction;
  videoId: string;
  programs: Program[];
  currentProgramId?: string | null;
}) {
  const [state, formAction] = useActionState(action, initialMutationState);
  return (
    <form className="settings-form" action={formAction}>
      <input type="hidden" name="video_id" value={videoId} />
      <div className="field-grid">
        <label>
          <span>Reviewed program result</span>
          <select name="program_id" defaultValue={currentProgramId ?? ""}>
            <option value="">Keep unresolved</option>
            {programs.map((program) => (
              <option key={program.id} value={program.id}>
                {program.canonical_name}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span>Review basis</span>
          <textarea
            name="note"
            aria-label="Review basis"
            rows={3}
            minLength={3}
            maxLength={2000}
            required
          />
          <small>Record the newsroom evidence supporting the correction.</small>
        </label>
      </div>
      <div className="form-footer">
        <SubmitButton>Record manual correction</SubmitButton>
        {state.status !== "idle" ? (
          <p className={`form-status form-status--${state.status}`} role={state.status === "error" ? "alert" : "status"}>
            {state.message}
          </p>
        ) : null}
      </div>
    </form>
  );
}

export function ProgramMatchRuleForm({
  action,
  programId
}: {
  action: MutationAction;
  programId: string;
}) {
  const [state, formAction] = useActionState(action, initialMutationState);
  return (
    <form className="channel-add-form program-rule-form" action={formAction}>
      <input type="hidden" name="program_id" value={programId} />
      <label>
        <span>Rule type</span>
        <select name="rule_type" defaultValue="contains">
          <option value="contains">Approved contains phrase</option>
          <option value="regex">Approved regular expression</option>
        </select>
      </label>
      <label className="field-wide">
        <span>Pattern</span>
        <input
          name="pattern"
          aria-label="Pattern"
          minLength={2}
          maxLength={500}
          required
        />
        <small>Rules are deterministic and channel-scoped. No fuzzy or semantic matching is used.</small>
      </label>
      <SubmitButton>Add approved rule</SubmitButton>
      {state.status !== "idle" ? (
        <p className={`form-status form-status--${state.status}`} role={state.status === "error" ? "alert" : "status"}>
          {state.message}
        </p>
      ) : null}
    </form>
  );
}

export function ReviewDecisionForm({
  action,
  itemId,
  status,
  proposedChanges
}: {
  action: MutationAction;
  itemId: string;
  status: string;
  proposedChanges: Record<string, unknown>;
}) {
  const [state, formAction] = useActionState(action, initialMutationState);
  const closed = ["approved", "rejected", "resolved"].includes(status);
  return (
    <form className="review-decision-form" action={formAction}>
      <input type="hidden" name="item_id" value={itemId} />
      <label>
        <span>Decision</span>
        <select name="review_action" defaultValue={closed ? "reopen" : "approve"}>
          {closed ? <option value="reopen">Reopen</option> : (
            <>
              <option value="approve">Approve proposal only</option>
              <option value="edit_and_approve">Edit and approve proposal only</option>
              <option value="reject">Reject</option>
              <option value="defer">Defer</option>
              {status === "deferred" ? <option value="reopen">Reopen</option> : null}
            </>
          )}
        </select>
      </label>
      <label>
        <span>Reviewer note</span>
        <textarea
          name="note"
          aria-label="Reviewer note"
          rows={3}
          minLength={3}
          maxLength={2000}
          required
        />
      </label>
      <label>
        <span>Edited proposal JSON</span>
        <textarea
          name="edited_proposal"
          aria-label="Edited proposal JSON"
          rows={3}
          defaultValue={JSON.stringify(proposedChanges, null, 2)}
        />
        <small>Read only unless “Edit and approve proposal only” is selected.</small>
      </label>
      <div className="form-footer">
        <SubmitButton>Record decision</SubmitButton>
        {state.status !== "idle" ? (
          <span className={`form-status form-status--${state.status}`} role={state.status === "error" ? "alert" : "status"}>
            {state.message}
          </span>
        ) : null}
      </div>
    </form>
  );
}

export function UploadClassificationReviewForm({
  action,
  videoId,
  currentClassification
}: {
  action: MutationAction;
  videoId: string;
  currentClassification?: string | null;
}) {
  const [state, formAction] = useActionState(action, initialMutationState);
  return (
    <form className="settings-form" action={formAction}>
      <input type="hidden" name="video_id" value={videoId} />
      <div className="field-grid">
        <label>
          <span>Reviewed upload classification</span>
          <select name="classification" defaultValue={currentClassification ?? "unknown"}>
            <option value="clip">Clip / chunk</option>
            <option value="full_program">Full program</option>
            <option value="unknown">Unknown</option>
            <option value="excluded">Excluded</option>
          </select>
        </label>
        <label>
          <span>Review basis</span>
          <textarea
            name="note"
            aria-label="Upload classification review basis"
            rows={3}
            minLength={3}
            maxLength={2000}
            required
          />
          <small>Duration may support the decision but must not be its only basis.</small>
        </label>
      </div>
      <div className="form-footer">
        <SubmitButton>Record manual upload classification</SubmitButton>
        {state.status !== "idle" ? (
          <span className={`form-status form-status--${state.status}`} role={state.status === "error" ? "alert" : "status"}>
            {state.message}
          </span>
        ) : null}
      </div>
    </form>
  );
}

export function UploadClassificationRuleForm({
  action,
  programId
}: {
  action: MutationAction;
  programId: string;
}) {
  const [state, formAction] = useActionState(action, initialMutationState);
  return (
    <form className="channel-add-form upload-classification-rule-form" action={formAction}>
      <input type="hidden" name="program_id" value={programId} />
      <label>
        <span>Classification</span>
        <select name="classification" defaultValue="clip">
          <option value="clip">Clip / chunk</option>
          <option value="full_program">Full program</option>
          <option value="excluded">Excluded</option>
        </select>
      </label>
      <label>
        <span>Evidence type</span>
        <select name="evidence_type" defaultValue="title_contains">
          <option value="title_contains">Approved title phrase</option>
          <option value="title_regex">Approved title regex</option>
          <option value="playlist">Approved playlist ID</option>
        </select>
      </label>
      <label>
        <span>Pattern or playlist ID</span>
        <input
          name="pattern"
          aria-label="Classification pattern or playlist ID"
          minLength={2}
          maxLength={500}
          required
        />
      </label>
      <SubmitButton>Add approved classification rule</SubmitButton>
      {state.status !== "idle" ? (
        <span className={`form-status form-status--${state.status}`} role={state.status === "error" ? "alert" : "status"}>
          {state.message}
        </span>
      ) : null}
    </form>
  );
}

export function EventClassificationForm({
  action,
  videoId,
  currentType,
  currentNote
}: {
  action: MutationAction;
  videoId: string;
  currentType?: string | null;
  currentNote?: string | null;
}) {
  const [state, formAction] = useActionState(action, initialMutationState);
  const selectedType = [
    "livestream",
    "premiere",
    "live_event_unconfirmed"
  ].includes(currentType ?? "")
    ? currentType!
    : "live_event_unconfirmed";
  return (
    <form className="settings-form event-classification-form" action={formAction}>
      <input type="hidden" name="video_id" value={videoId} />
      <label>
        <span>Confirmed event type</span>
        <select name="video_type" defaultValue={selectedType}>
          <option value="live_event_unconfirmed">Type unconfirmed</option>
          <option value="livestream">Livestream</option>
          <option value="premiere">Premiere</option>
        </select>
      </label>
      <label className="field-wide">
        <span>Confirmation note (optional)</span>
        <textarea
          name="note"
          rows={3}
          maxLength={2_000}
          defaultValue={currentNote ?? ""}
          placeholder="Record the editorial evidence used for this decision."
        />
        <small>
          Public YouTube lifecycle fields do not reliably distinguish a
          livestream from a prerecorded Premiere. Title wording is supporting
          evidence only.
        </small>
      </label>
      <div className="form-footer">
        <SubmitButton>Save event classification</SubmitButton>
        {state.status !== "idle" ? (
          <span
            className={`form-status form-status--${state.status}`}
            role={state.status === "error" ? "alert" : "status"}
          >
            {state.message}
            {state.correlationId ? ` Reference ${state.correlationId}.` : ""}
          </span>
        ) : null}
      </div>
    </form>
  );
}

export function SettingsForm({
  action,
  settings
}: {
  action: MutationAction;
  settings: AppSettings;
}) {
  const [state, formAction] = useActionState(action, initialMutationState);
  const router = useRouter();
  const [accentPreview, setAccentPreview] = useState(
    settings.branding_accent ?? "#F28C34"
  );
  const [logoPreview, setLogoPreview] = useState<string | null>(
    settings.branding_logo_data_url ?? null
  );
  const [removeLogo, setRemoveLogo] = useState(false);
  const updatedOrganizationName = state.tenantIdentity?.organizationName;
  const updatedBrandingName = state.tenantIdentity?.brandingName;
  const updatedAccentColor = state.tenantIdentity?.accentColor;
  const updatedLogoDataUrl = state.tenantIdentity?.logoDataUrl;
  const updatedDefaultAppearance = state.tenantIdentity?.defaultAppearance;
  useEffect(() => {
    if (
      state.status !== "success" ||
      !updatedOrganizationName ||
      !updatedBrandingName
    ) return;
    window.dispatchEvent(new CustomEvent(TENANT_IDENTITY_UPDATED_EVENT, {
      detail: {
        organizationName: updatedOrganizationName,
        brandingName: updatedBrandingName,
        accentColor: updatedAccentColor,
        logoDataUrl: updatedLogoDataUrl,
        defaultAppearance: updatedDefaultAppearance
      }
    }));
    router.refresh();
  }, [
    router,
    state.status,
    updatedAccentColor,
    updatedBrandingName,
    updatedDefaultAppearance,
    updatedLogoDataUrl,
    updatedOrganizationName
  ]);
  const configuredReportFrequency = settings.report_frequency ?? "daily";
  const reportFrequency = [
    "daily",
    "48_hour",
    "daily_and_48_hour"
  ].includes(configuredReportFrequency)
    ? configuredReportFrequency
    : "daily";
  return (
    <form className="settings-form" action={formAction}>
      <fieldset>
        <legend>Organization and reporting</legend>
        <div className="field-grid">
          <label>
            <span>Organization name</span>
            <input
              name="organization_name"
              aria-label="Organization name"
              defaultValue={settings.organization_name ?? ""}
              autoComplete="organization"
              required
              maxLength={160}
            />
            <small>The full company or workspace name shown in organization context.</small>
          </label>
          <label>
            <span>Display/brand name</span>
            <input
              name="branding_name"
              aria-label="Display/brand name"
              defaultValue={settings.branding_name ?? settings.organization_name ?? ""}
              required
              maxLength={80}
            />
            <small>The compact identity shown in the application shell.</small>
          </label>
          <label>
            <span>Timezone</span>
            <select name="timezone" defaultValue={settings.timezone ?? "Asia/Karachi"}>
              <option value="Asia/Karachi">Asia/Karachi (PKT)</option>
              <option value="UTC">UTC</option>
            </select>
          </label>
          <label>
            <span>Daily report time</span>
            <input
              name="reporting_time"
              type="time"
              defaultValue={settings.reporting_time ?? "08:00"}
            />
          </label>
          <label>
            <span>Report frequency</span>
            <select
              name="report_frequency"
              defaultValue={reportFrequency}
            >
              <option value="daily">Daily</option>
              <option value="48_hour">48-hour report</option>
              <option value="daily_and_48_hour">Daily and 48-hour reports</option>
            </select>
          </label>
          <label>
            <span>Alert sensitivity</span>
            <select name="alert_sensitivity" defaultValue={settings.alert_sensitivity ?? "standard"}>
              <option value="low">Low</option>
              <option value="standard">Standard</option>
              <option value="high">High</option>
            </select>
          </label>
        </div>
      </fieldset>
      <fieldset>
        <legend>Brand appearance</legend>
        <div className="branding-settings-grid">
          <div className="branding-preview" style={{ "--branding-preview-accent": accentPreview } as CSSProperties}>
            <span className="branding-preview__mark" aria-hidden="true">
              {logoPreview ? (
                <img src={logoPreview} alt="" width={56} height={56} />
              ) : (
                (settings.branding_name ?? settings.organization_name ?? "NEI")
                  .replace(/[^A-Za-z0-9]/gu, "")
                  .slice(0, 3)
                  .toUpperCase() || "NEI"
              )}
            </span>
            <span>
              <strong>{settings.branding_name ?? settings.organization_name ?? "Newsroom"}</strong>
              <small>Persistent shell preview</small>
            </span>
          </div>
          <label>
            <span>Default appearance</span>
            <select
              aria-label="Default appearance"
              name="default_appearance"
              defaultValue={settings.default_appearance === "light" ? "light" : "dark"}
            >
              <option value="dark">Dark</option>
              <option value="light">Light</option>
            </select>
            <small>Used when a browser has no saved personal theme choice.</small>
          </label>
          <label>
            <span>Brand accent</span>
            <input
              aria-label="Brand accent"
              name="branding_accent"
              type="color"
              value={accentPreview}
              onChange={(event) => setAccentPreview(event.target.value.toUpperCase())}
            />
            <small>Applied to navigation, actions, focus states, tenant identity, and owned-newsroom emphasis. Rival evidence colors stay stable.</small>
          </label>
          <label className="field-wide">
            <span>Organization icon</span>
            <input
              aria-label="Organization icon"
              name="branding_logo"
              type="file"
              accept="image/png,image/jpeg,image/webp"
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (!file || file.size > 256 * 1024) return;
                const reader = new FileReader();
                reader.addEventListener("load", () => {
                  if (typeof reader.result === "string") setLogoPreview(reader.result);
                }, { once: true });
                reader.readAsDataURL(file);
                setRemoveLogo(false);
              }}
            />
            <small>PNG, JPEG, or WebP; square artwork works best; maximum 256 KiB.</small>
          </label>
          {settings.branding_logo_data_url ? (
            <label className="check-field field-wide">
              <input
                type="checkbox"
                name="remove_branding_logo"
                value="true"
                checked={removeLogo}
                onChange={(event) => {
                  setRemoveLogo(event.target.checked);
                  setLogoPreview(event.target.checked ? null : settings.branding_logo_data_url ?? null);
                }}
              />
              <span>Remove the uploaded organization icon</span>
            </label>
          ) : null}
        </div>
        <Notice tone="neutral" title="Source-authentic channel identity">
          Owned and competitor channel icons continue to come from each channel&apos;s public YouTube metadata. The organization icon brands this workspace without relabeling source evidence.
        </Notice>
      </fieldset>
      <fieldset>
        <legend>Automatic channel collection</legend>
        <input
          type="hidden"
          name="automatic_channel_refresh_control"
          value="present"
        />
        <label className="check-field">
          <input
            type="checkbox"
            name="automatic_channel_refresh_enabled"
            value="true"
            defaultChecked={settings.automatic_channel_refresh_enabled !== false}
          />
          <span>
            Refresh monitored channels automatically every 15 minutes
            <small>
              Runs in the background on Karachi quarter-hour boundaries: :00,
              :15, :30, and :45. Turning this off stops new scheduled collection
              jobs; manual refresh remains available.
            </small>
          </span>
        </label>
        <Notice
          tone="neutral"
          title={
            settings.automatic_channel_refresh_enabled === false
              ? "Automatic collection is off"
              : "Automatic collection is on"
          }
        >
          <StateTag
            state={
              settings.automatic_channel_refresh_enabled === false
                ? "paused"
                : "active"
            }
          />{" "}
          Fixed cadence:{" "}
          {settings.automatic_channel_refresh_interval_minutes ?? 15} minutes,
          aligned to{" "}
          {settings.automatic_channel_refresh_timezone ?? "Asia/Karachi"}.
        </Notice>
      </fieldset>
      <fieldset>
        <legend>Intelligence provider</legend>
        <label className="field-wide">
          <span>Language and summary provider</span>
          <select defaultValue={settings.ml_provider ?? "disabled"} disabled>
            <option value="disabled">Disabled — deterministic analysis only</option>
            <option value="local">Local provider</option>
            <option value="hosted">Configured hosted provider</option>
          </select>
          <small>Language generation summarizes structured evidence; it does not independently invent recommendations.</small>
        </label>
      </fieldset>
      <div className="form-footer">
        <SubmitButton>Save settings</SubmitButton>
        {state.status !== "idle" ? (
          <p className={`form-status form-status--${state.status}`} role={state.status === "error" ? "alert" : "status"}>
            {state.message}
          </p>
        ) : null}
      </div>
    </form>
  );
}

export function ChangePasswordForm({
  action
}: {
  action: MutationAction;
}) {
  const [state, formAction] = useActionState(action, initialMutationState);
  return (
    <form className="settings-form" action={formAction}>
      <div className="field-grid">
        <label>
          <span>Current password</span>
          <input
            name="current_password"
            type="password"
            autoComplete="current-password"
            minLength={1}
            maxLength={1024}
            required
          />
        </label>
        <label>
          <span>New password</span>
          <input
            name="new_password"
            type="password"
            autoComplete="new-password"
            minLength={12}
            maxLength={1024}
            required
          />
          <small>Use at least 12 characters and do not reuse the current password.</small>
        </label>
        <label>
          <span>Confirm new password</span>
          <input
            name="confirm_password"
            type="password"
            autoComplete="new-password"
            minLength={12}
            maxLength={1024}
            required
          />
        </label>
      </div>
      <div className="form-footer">
        <SubmitButton>Change password</SubmitButton>
        {state.status !== "idle" ? (
          <p
            className={`form-status form-status--${state.status}`}
            role={state.status === "error" ? "alert" : "status"}
          >
            {state.message}
            {state.correlationId ? ` Reference ${state.correlationId}.` : ""}
          </p>
        ) : null}
      </div>
    </form>
  );
}

export function AssignmentForm({
  action,
  recommendationId,
  currentAssignee
}: {
  action: MutationAction;
  recommendationId: string;
  currentAssignee?: string | null;
}) {
  const [state, formAction] = useActionState(action, initialMutationState);
  return (
    <form className="assignment-form" action={formAction}>
      <input type="hidden" name="id" value={recommendationId} />
      <input type="hidden" name="action" value="assign" />
      <label>
        <span className="sr-only">Assign recommendation</span>
        <input
          name="user_id"
          defaultValue={currentAssignee ?? ""}
          placeholder="Owner user ID"
          required
        />
      </label>
      <SubmitButton tone="quiet">Assign</SubmitButton>
      {state.status !== "idle" ? (
        <span className={`form-status form-status--${state.status}`} role={state.status === "error" ? "alert" : "status"}>
          {state.message}
        </span>
      ) : null}
    </form>
  );
}

export function PublishedVideoLinkForm({
  action,
  recommendationId
}: {
  action: MutationAction;
  recommendationId: string;
}) {
  const [state, formAction] = useActionState(action, initialMutationState);
  return (
    <form className="published-link-form" action={formAction}>
      <input type="hidden" name="id" value={recommendationId} />
      <div className="published-link-form__fields">
        <label>
          <span>Published video ID</span>
          <input
            name="video_id"
            minLength={3}
            maxLength={128}
            placeholder="Collected owned-channel video ID"
            autoComplete="off"
            required
          />
          <small>Use the internal ID shown in Video explorer, not a YouTube URL.</small>
        </label>
        <label>
          <span>Adopted elements (optional)</span>
          <textarea
            name="adopted_elements"
            rows={2}
            placeholder={"Title direction\nThumbnail direction"}
          />
          <small>One implemented element per line; maximum 20.</small>
        </label>
      </div>
      <div className="published-link-form__footer">
        <SubmitButton tone="secondary">
          <Link2 aria-hidden="true" />
          Link published video
        </SubmitButton>
        {state.status !== "idle" ? (
          <span
            className={`form-status form-status--${state.status}`}
            role={state.status === "error" ? "alert" : "status"}
          >
            {state.message}
            {state.correlationId ? ` Reference ${state.correlationId}.` : ""}
          </span>
        ) : null}
      </div>
    </form>
  );
}

export function RecommendationLabForm({ action }: { action: MutationAction }) {
  const [state, formAction] = useActionState(action, initialMutationState);
  return (
    <form className="recommendation-lab-form" action={formAction}>
      <div className="field-grid">
        <label>
          <span>Topic</span>
          <input name="topic" placeholder="Select or enter a monitored topic" required />
        </label>
        <label>
          <span>Preferred format</span>
          <select name="preferred_format" defaultValue="">
            <option value="">Compare formats</option>
            <option value="breaking_update">Breaking update</option>
            <option value="explainer">Explainer</option>
            <option value="short">Short</option>
            <option value="standard_video">Standard video</option>
            <option value="livestream">Livestream</option>
          </select>
        </label>
      </div>
      <label className="field-wide">
        <span>Verified facts</span>
        <textarea
          name="verified_facts"
          rows={5}
          placeholder="Enter only facts the editor has verified. Suggested titles will be constrained to this text."
          required
        />
      </label>
      <label className="field-wide">
        <span>Editorial angle</span>
        <textarea
          name="editorial_angle"
          rows={3}
          placeholder="Describe the distinct audience need, consequence, or explanatory angle."
          required
        />
      </label>
      <div className="form-footer">
        <SubmitButton>Build evidence-backed directions</SubmitButton>
        {state.status !== "idle" ? (
          <p className={`form-status form-status--${state.status}`} role={state.status === "error" ? "alert" : "status"}>
            {state.message}
          </p>
        ) : null}
      </div>
    </form>
  );
}

export function ReportDeliveryForm({
  action,
  reportId,
  currentRecipients = []
}: {
  action: MutationAction;
  reportId: string;
  currentRecipients?: string[];
}) {
  const [state, formAction] = useActionState(action, initialMutationState);
  return (
    <form className="report-delivery-form" action={formAction}>
      <input type="hidden" name="report_id" value={reportId} />
      <label className="field-wide">
        <span>Recipient email addresses</span>
        <textarea
          name="recipients"
          rows={3}
          maxLength={16_000}
          defaultValue={currentRecipients.join("\n")}
          placeholder={"editor@gnn.example\nnewsroom@gnn.example"}
          required
        />
        <small>
          Enter one address per line or separate addresses with commas. Maximum 50
          recipients.
        </small>
      </label>
      <div className="form-footer">
        <SubmitButton>
          <Send aria-hidden="true" />
          Deliver report
        </SubmitButton>
        {state.status !== "idle" ? (
          <p
            className={`form-status form-status--${state.status}`}
            role={state.status === "error" ? "alert" : "status"}
          >
            {state.message}
            {state.correlationId ? ` Reference ${state.correlationId}.` : ""}
          </p>
        ) : null}
      </div>
    </form>
  );
}

export function ComplianceForm({
  action,
  publicRetentionDays = 30,
  accepted = false,
  runtimePolicyAuthorized = false,
  reviewReference
}: {
  action: MutationAction;
  publicRetentionDays?: number;
  accepted?: boolean;
  runtimePolicyAuthorized?: boolean;
  reviewReference?: string | null;
}) {
  const [state, formAction] = useActionState(action, initialMutationState);
  return (
    <form className="settings-form" action={formAction}>
      <fieldset>
        <legend>Retention boundaries</legend>
        <div className="field-grid">
          <label>
            <span>Public metadata retention</span>
            <select name="metadata_retention_days" defaultValue="30">
              <option value="30">30 days — maximum default</option>
              <option value="14">14 days</option>
              <option value="7">7 days</option>
            </select>
            <small>Non-statistical metadata is refreshed or removed within the configured policy window.</small>
          </label>
          <label>
            <span>Public non-authorized data retention</span>
            <select name="public_retention_days" defaultValue={String(publicRetentionDays)}>
              <option value="30">30 days — default</option>
              <option value="14">14 days</option>
              <option value="7">7 days</option>
            </select>
            <small>Applies to public, non-authorized data unless a reviewed policy basis permits otherwise.</small>
          </label>
          <label>
            <span>Owned authorized analytics retention</span>
            <select name="owned_retention_days" defaultValue="30">
              <option value="30">30 days</option>
              <option value="90">90 days</option>
              <option value="365">365 days</option>
            </select>
            <small>This setting is separate and applies only after valid workspace authorization.</small>
          </label>
        </div>
      </fieldset>
      <fieldset>
        <legend>Policy review record</legend>
        <label className="field-wide">
          <span>Review reference</span>
          <input
            name="compliance_review_reference"
            defaultValue={reviewReference ?? ""}
            placeholder="Internal ticket, counsel memo, or dated review reference"
            maxLength={500}
            required={runtimePolicyAuthorized}
          />
          <small>
            Record the reviewed policy or counsel reference. This organization record
            is not legal advice and does not replace platform authorization.
          </small>
        </label>
        {runtimePolicyAuthorized ? (
          <>
            <input
              type="hidden"
              name="compliance_acceptance_control"
              value="present"
            />
            <label className="check-field">
              <input
                type="checkbox"
                name="compliance_accepted"
                value="true"
                defaultChecked={accepted}
              />
              <span>
                Record organization acceptance of the reviewed policy amendment
                <small>
                  Checking records acceptance for this organization; unchecking
                  revokes that acceptance. This administrative record is not legal
                  advice.
                </small>
              </span>
            </label>
          </>
        ) : (
          <Notice tone="neutral" title="Runtime policy gate is read-only">
            <StateTag state={accepted ? "acceptance_recorded" : "not_accepted"} />{" "}
            This deployment has not enabled the runtime policy authorization gate,
            so organization acceptance cannot be changed here and live derived
            intelligence remains disabled.
          </Notice>
        )}
      </fieldset>
      <div className="form-footer">
        <SubmitButton>Save compliance settings</SubmitButton>
        {state.status !== "idle" ? (
          <p className={`form-status form-status--${state.status}`} role={state.status === "error" ? "alert" : "status"}>
            {state.message}
          </p>
        ) : null}
      </div>
    </form>
  );
}

export function ChannelAddForm({ action }: { action: MutationAction }) {
  const [state, formAction] = useActionState(action, initialMutationState);
  return (
    <form className="channel-add-form" action={formAction}>
      <label className="field-wide">
        <span>YouTube channel ID</span>
        <input
          name="youtube_channel_id"
          placeholder="UC…"
          required
        />
      </label>
      <label>
        <span>Display name</span>
        <input name="name" placeholder="Channel name" required />
      </label>
      <label>
        <span>Handle</span>
        <input name="handle" placeholder="@channel" />
      </label>
      <label>
        <span>Channel scope</span>
        <select name="kind" defaultValue="competitor">
          <option value="competitor">Public competitor</option>
          <option value="owned">Owned newsroom public channel</option>
        </select>
        <small>Owned marks the newsroom’s public channel; it does not authorize private analytics.</small>
      </label>
      <label>
        <span>Priority</span>
        <select name="priority" defaultValue="standard">
          <option value="high">High — frequent monitoring</option>
          <option value="standard">Standard monitoring</option>
          <option value="low">Low priority</option>
        </select>
      </label>
      <SubmitButton>Add monitored channel</SubmitButton>
      {state.status !== "idle" ? (
        <p className={`form-status form-status--${state.status}`} role={state.status === "error" ? "alert" : "status"}>
          {state.message}
        </p>
      ) : null}
    </form>
  );
}

export function ChannelPriorityForm({
  action,
  channelId,
  priority
}: {
  action: MutationAction;
  channelId: string;
  priority?: string | null;
}) {
  const [state, formAction] = useActionState(action, initialMutationState);
  return (
    <form className="channel-priority-form" action={formAction}>
      <input type="hidden" name="channel_id" value={channelId} />
      <label>
        <span className="sr-only">Monitoring priority</span>
        <select
          name="priority"
          defaultValue={
            priority && ["high", "standard", "low"].includes(priority)
              ? priority
              : "standard"
          }
          aria-label="Monitoring priority"
        >
          <option value="high">High priority</option>
          <option value="standard">Standard priority</option>
          <option value="low">Low priority</option>
        </select>
      </label>
      <SubmitButton tone="quiet">Save priority</SubmitButton>
      {state.status !== "idle" ? (
        <span
          className={`form-status form-status--${state.status}`}
          role={state.status === "error" ? "alert" : "status"}
        >
          {state.message}
          {state.correlationId ? ` Reference ${state.correlationId}.` : ""}
        </span>
      ) : null}
    </form>
  );
}
