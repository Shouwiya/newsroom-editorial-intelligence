"use server";

import { revalidatePath } from "next/cache";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { apiMutation } from "@/lib/api";

export interface MutationState {
  status: "idle" | "success" | "error";
  message: string;
  correlationId?: string;
  tenantIdentity?: {
    organizationName: string;
    brandingName: string;
    accentColor?: string | null;
    logoDataUrl?: string | null;
    defaultAppearance?: "light" | "dark";
  };
  invitationToken?: string;
}

function requiredString(formData: FormData, key: string): string | null {
  const value = formData.get(key);
  return typeof value === "string" && value.trim() ? value.trim() : null;
}

function exactString(formData: FormData, key: string): string | null {
  const value = formData.get(key);
  return typeof value === "string" ? value : null;
}

function failureMessage(result: Awaited<ReturnType<typeof apiMutation<unknown>>>): MutationState {
  if (result.ok) return { status: "success", message: "Change saved." };
  return {
    status: "error",
    message: result.error.message,
    correlationId: result.error.correlationId
  };
}

export async function mutateRecommendation(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const id = requiredString(formData, "id");
  const action = requiredString(formData, "action");
  if (!id || !action || !["accept", "reject", "assign"].includes(action)) {
    return { status: "error", message: "The recommendation action is invalid." };
  }
  const body =
    action === "assign"
      ? { user_id: requiredString(formData, "user_id") }
      : {};
  const result = await apiMutation<unknown>(
    `/recommendations/${encodeURIComponent(id)}/${action}`,
    "POST",
    body
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath("/recommendations");
  revalidatePath("/actions");
  revalidatePath("/");
  return {
    status: "success",
    message: action === "accept" ? "Recommendation accepted." : action === "reject" ? "Recommendation rejected." : "Assignment updated."
  };
}

export async function linkRecommendationVideo(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const id = requiredString(formData, "id");
  const videoId = requiredString(formData, "video_id");
  if (!id || !videoId || videoId.length < 3 || videoId.length > 128) {
    return {
      status: "error",
      message: "Enter a valid collected video ID (3–128 characters)."
    };
  }

  const adoptedElements = (requiredString(formData, "adopted_elements") ?? "")
    .split(/\r?\n/)
    .map((value) => value.trim())
    .filter(Boolean);
  if (adoptedElements.length > 20) {
    return {
      status: "error",
      message: "Record no more than 20 adopted elements."
    };
  }

  const result = await apiMutation<unknown>(
    `/recommendations/${encodeURIComponent(id)}/link-video`,
    "POST",
    {
      video_id: videoId,
      adopted_elements: adoptedElements
    }
  );
  if (!result.ok) return failureMessage(result);

  revalidatePath("/recommendations");
  revalidatePath("/actions");
  revalidatePath("/");
  revalidatePath(`/videos/${encodeURIComponent(videoId)}`);
  return {
    status: "success",
    message: "Published video linked. Outcome measurement is now active."
  };
}

export async function mutateAlert(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const id = requiredString(formData, "id");
  const action = requiredString(formData, "action");
  if (!id || !action || !["acknowledge", "resolve"].includes(action)) {
    return { status: "error", message: "The alert action is invalid." };
  }
  const result = await apiMutation<unknown>(
    `/alerts/${encodeURIComponent(id)}/${action}`,
    "POST",
    {}
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath("/alerts");
  revalidatePath("/");
  return {
    status: "success",
    message: action === "acknowledge" ? "Alert acknowledged." : "Alert resolved."
  };
}

export async function createEditorialNote(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const videoId = requiredString(formData, "video_id");
  const note = requiredString(formData, "note");
  const deadlineDate = requiredString(formData, "deadline");
  if (!videoId || videoId.length > 128) {
    return { status: "error", message: "The video selection is invalid." };
  }
  if (!note) {
    return { status: "error", message: "Enter a note before saving." };
  }
  if (note.length > 10_000) {
    return {
      status: "error",
      message: "Editorial notes cannot exceed 10,000 characters."
    };
  }

  let deadline: string | null = null;
  if (deadlineDate) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(deadlineDate)) {
      return { status: "error", message: "Enter a valid deadline date." };
    }
    const parsedDeadline = new Date(`${deadlineDate}T23:59:59.999Z`);
    if (
      Number.isNaN(parsedDeadline.getTime()) ||
      parsedDeadline.toISOString().slice(0, 10) !== deadlineDate
    ) {
      return { status: "error", message: "Enter a valid deadline date." };
    }
    deadline = parsedDeadline.toISOString();
  }

  const result = await apiMutation<unknown>(
    `/videos/${encodeURIComponent(videoId)}/notes`,
    "POST",
    { note, deadline }
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath(`/videos/${encodeURIComponent(videoId)}`);
  return { status: "success", message: "Editorial note added." };
}

const memberRoles = ["viewer", "analyst", "editor", "executive", "administrator", "platform_admin"];

export async function inviteMember(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const name = requiredString(formData, "name");
  const email = requiredString(formData, "email")?.toLowerCase();
  const role = requiredString(formData, "role");
  if (!name || !email || !role || !memberRoles.includes(role)) {
    return { status: "error", message: "Enter a name, email, and allowed role." };
  }
  const result = await apiMutation<{ token: string }>("/invitations", "POST", { name, email, role });
  if (!result.ok) return failureMessage(result);
  return {
    status: "success",
    message: "Invitation created. Copy and send this secure invitation link now.",
    invitationToken: result.data.token
  };
}

export async function updateMemberAccess(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const userId = requiredString(formData, "user_id");
  const role = requiredString(formData, "role");
  const activeValue = requiredString(formData, "is_active");
  if (!userId || (role && !memberRoles.includes(role))) {
    return { status: "error", message: "The member update is invalid." };
  }
  const body: { role?: string; is_active?: boolean } = {};
  if (role) body.role = role;
  if (activeValue) body.is_active = activeValue === "true";
  const result = await apiMutation<unknown>(`/users/${encodeURIComponent(userId)}`, "PATCH", body);
  if (!result.ok) return failureMessage(result);
  revalidatePath("/team");
  return { status: "success", message: "Member access updated. Existing sessions were invalidated." };
}

export async function revokeInvitation(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const invitationId = requiredString(formData, "invitation_id");
  if (!invitationId) return { status: "error", message: "The invitation is invalid." };
  const result = await apiMutation<unknown>(`/invitations/${encodeURIComponent(invitationId)}`, "DELETE");
  if (!result.ok) return failureMessage(result);
  revalidatePath("/team");
  return { status: "success", message: "Invitation revoked." };
}

export async function updateEventClassification(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const videoId = requiredString(formData, "video_id");
  const videoType = requiredString(formData, "video_type");
  const note = requiredString(formData, "note");
  if (!videoId || videoId.length > 128) {
    return { status: "error", message: "The video selection is invalid." };
  }
  if (
    !videoType ||
    !["livestream", "premiere", "live_event_unconfirmed"].includes(videoType)
  ) {
    return { status: "error", message: "Select a valid live-event type." };
  }
  if (note && note.length > 2_000) {
    return {
      status: "error",
      message: "The classification note cannot exceed 2,000 characters."
    };
  }
  const result = await apiMutation<unknown>(
    `/videos/${encodeURIComponent(videoId)}/event-classification`,
    "PATCH",
    { video_type: videoType, note }
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath(`/videos/${encodeURIComponent(videoId)}`);
  revalidatePath("/videos");
  return {
    status: "success",
    message:
      videoType === "live_event_unconfirmed"
        ? "Live event returned to the review queue."
        : "Live-event type confirmed."
  };
}

export async function updateEditorialNote(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const videoId = requiredString(formData, "video_id");
  const noteId = requiredString(formData, "note_id");
  const completedValue = requiredString(formData, "completed");
  if (
    !videoId ||
    videoId.length > 128 ||
    !noteId ||
    noteId.length > 128 ||
    !completedValue ||
    !["true", "false"].includes(completedValue)
  ) {
    return { status: "error", message: "The note update is invalid." };
  }

  const completed = completedValue === "true";
  const result = await apiMutation<unknown>(
    `/videos/${encodeURIComponent(videoId)}/notes/${encodeURIComponent(noteId)}`,
    "PATCH",
    { completed }
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath(`/videos/${encodeURIComponent(videoId)}`);
  return {
    status: "success",
    message: completed ? "Note marked complete." : "Note reopened."
  };
}

export async function triggerCollection(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const channelId = requiredString(formData, "channel_id");
  if (!channelId) {
    return {
      status: "error",
      message: "Select a configured channel before starting a manual collection."
    };
  }
  const endpoint = `/channels/${encodeURIComponent(channelId)}/refresh`;
  const result = await apiMutation<unknown>(endpoint, "POST", {});
  if (!result.ok) return failureMessage(result);
  revalidatePath("/system/health");
  revalidatePath("/competitors");
  redirect(
    `/competitors/${encodeURIComponent(channelId)}?mutation=collection-queued`
  );
}

export async function generateReport(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const reportType = requiredString(formData, "report_type") ?? "daily";
  const body: Record<string, unknown> = {
    report_type: reportType,
    checkpoint: requiredString(formData, "checkpoint") ?? "current",
    channel_ids: formData
      .getAll("channel_ids")
      .filter((value): value is string => typeof value === "string" && Boolean(value.trim()))
      .map((value) => value.trim())
  };
  for (const key of [
    "coverage_start",
    "coverage_end",
    "report_date",
    "broadcast_slot"
  ]) {
    const value = requiredString(formData, key);
    if (value) body[key] = value;
  }
  const result = await apiMutation<unknown>("/reports/generate", "POST", body);
  if (!result.ok) return failureMessage(result);
  revalidatePath("/reports");
  return { status: "success", message: "Report generation completed." };
}

export async function requestObservationRecheck(channelId: string): Promise<MutationState> {
  if (typeof channelId !== "string" || !channelId || channelId.length > 100) return { status: "error", message: "Select one channel." };
  const result = await apiMutation<{ status: string }>(`/channels/${encodeURIComponent(channelId)}/refresh`, "POST", {});
  if (!result.ok) return failureMessage(result);
  return { status: "success", message: `Refresh request ${result.data.status}. This is not confirmation that collection completed.` };
}

export async function regenerateReport(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const id = requiredString(formData, "id");
  if (!id) return { status: "error", message: "The report ID is missing." };
  const result = await apiMutation<unknown>(
    `/reports/${encodeURIComponent(id)}/regenerate`,
    "POST",
    {}
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath("/reports");
  return { status: "success", message: "A new stored-data snapshot was generated." };
}

export async function updateReportApproval(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const id = requiredString(formData, "id");
  const action = requiredString(formData, "action");
  if (!id || !action || !["approve", "reopen"].includes(action)) {
    return { status: "error", message: "The report approval action is invalid." };
  }
  const result = await apiMutation<unknown>(
    `/reports/${encodeURIComponent(id)}/approval`,
    "POST",
    { action }
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath(`/reports/${id}`);
  revalidatePath("/reports");
  return {
    status: "success",
    message: action === "approve" ? "Report approved." : "Report returned to draft."
  };
}

export async function generateRecommendation(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const topic = requiredString(formData, "topic");
  const verifiedFacts = requiredString(formData, "verified_facts");
  const editorialAngle = requiredString(formData, "editorial_angle");
  if (!topic || !verifiedFacts || !editorialAngle) {
    return {
      status: "error",
      message: "Topic, verified facts, and editorial angle are required."
    };
  }
  const result = await apiMutation<unknown>("/recommendations/generate", "POST", {
    topic,
    verified_facts: verifiedFacts
      .split(/\r?\n/)
      .map((fact) => fact.trim())
      .filter(Boolean),
    editorial_angle: editorialAngle,
    preferred_format: requiredString(formData, "preferred_format"),
    requested_outputs: ["title_directions", "thumbnail_brief", "publication_window"]
  });
  if (!result.ok) return failureMessage(result);
  revalidatePath("/recommendations");
  redirect("/recommendations?mutation=recommendation-generated");
}

export async function updateSettings(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const organizationName = requiredString(formData, "organization_name")?.replace(/\s+/gu, " ");
  const brandingName = requiredString(formData, "branding_name")?.replace(/\s+/gu, " ");
  if (!organizationName || !brandingName) {
    return {
      status: "error",
      message: "Organization name and display/brand name are required."
    };
  }
  if (Array.from(organizationName).length > 160 || Array.from(brandingName).length > 80) {
    return {
      status: "error",
      message: "Organization name or display/brand name exceeds its allowed length."
    };
  }
  const reportingTime = requiredString(formData, "reporting_time");
  const reportFrequency = requiredString(formData, "report_frequency") ?? "daily";
  if (!["daily", "48_hour", "daily_and_48_hour"].includes(reportFrequency)) {
    return { status: "error", message: "Select a valid report frequency." };
  }
  const [hour, minute] = reportingTime?.split(":").map(Number) ?? [];
  const defaultAppearance = requiredString(formData, "default_appearance");
  if (defaultAppearance && !["light", "dark"].includes(defaultAppearance)) {
    return { status: "error", message: "Select a valid default appearance." };
  }
  const brandingAccent = requiredString(formData, "branding_accent")?.toUpperCase();
  if (brandingAccent && !/^#[0-9A-F]{6}$/u.test(brandingAccent)) {
    return { status: "error", message: "Choose a valid six-digit brand accent color." };
  }
  const logoEntry = formData.get("branding_logo");
  const removeBrandingLogo = requiredString(formData, "remove_branding_logo") === "true";
  let brandingLogoDataUrl: string | undefined;
  if (typeof logoEntry !== "string" && logoEntry && logoEntry.size > 0) {
    if (removeBrandingLogo) {
      return { status: "error", message: "Choose a new organization icon or remove the current one, not both." };
    }
    if (!["image/png", "image/jpeg", "image/webp"].includes(logoEntry.type)) {
      return { status: "error", message: "Organization icons must be PNG, JPEG, or WebP images." };
    }
    if (logoEntry.size > 256 * 1024) {
      return { status: "error", message: "Organization icons must be 256 KiB or smaller." };
    }
    const encoded = Buffer.from(await logoEntry.arrayBuffer()).toString("base64");
    brandingLogoDataUrl = `data:${logoEntry.type};base64,${encoded}`;
  }
  const automaticRefreshControl =
    requiredString(formData, "automatic_channel_refresh_control") === "present";
  const body = {
    organization_name: organizationName,
    branding_name: brandingName,
    ...(defaultAppearance
      ? { default_appearance: defaultAppearance }
      : {}),
    ...(brandingAccent ? { branding_accent: brandingAccent } : {}),
    ...(brandingLogoDataUrl ? { branding_logo_data_url: brandingLogoDataUrl } : {}),
    ...(removeBrandingLogo ? { remove_branding_logo: true } : {}),
    timezone: requiredString(formData, "timezone"),
    alert_sensitivity: requiredString(formData, "alert_sensitivity"),
    report_frequency: reportFrequency,
    daily_report_hour: Number.isInteger(hour) ? hour : null,
    daily_report_minute: Number.isInteger(minute) ? minute : null,
    ...(automaticRefreshControl
      ? {
          automatic_channel_refresh_enabled:
            requiredString(formData, "automatic_channel_refresh_enabled") === "true"
        }
      : {})
  };
  const result = await apiMutation<unknown>("/settings", "PATCH", body);
  if (!result.ok) return failureMessage(result);
  return {
    status: "success",
    message: "Settings saved.",
    tenantIdentity: {
      organizationName,
      brandingName,
      ...(brandingAccent ? { accentColor: brandingAccent } : {}),
      ...(brandingLogoDataUrl ? { logoDataUrl: brandingLogoDataUrl } : {}),
      ...(removeBrandingLogo ? { logoDataUrl: null } : {}),
      ...(defaultAppearance === "light" || defaultAppearance === "dark"
        ? { defaultAppearance }
        : {})
    }
  };
}

export async function changePassword(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const currentPassword = exactString(formData, "current_password");
  const newPassword = exactString(formData, "new_password");
  const confirmation = exactString(formData, "confirm_password");
  if (!currentPassword) {
    return { status: "error", message: "Enter your current password." };
  }
  if (!newPassword || newPassword.length < 12 || newPassword.length > 1024) {
    return {
      status: "error",
      message: "The new password must contain between 12 and 1,024 characters."
    };
  }
  if (newPassword !== confirmation) {
    return { status: "error", message: "The new password confirmation does not match." };
  }
  if (newPassword === currentPassword) {
    return {
      status: "error",
      message: "Choose a new password that differs from the current password."
    };
  }

  const result = await apiMutation<unknown>("/auth/change-password", "POST", {
    current_password: currentPassword,
    new_password: newPassword
  });
  if (!result.ok) return failureMessage(result);

  const cookieStore = await cookies();
  cookieStore.delete("gnn_access_token");
  cookieStore.delete("gnn_csrf_token");
  redirect("/login?password_changed=true");
}

export async function addChannel(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const youtubeChannelId = requiredString(formData, "youtube_channel_id");
  const name = requiredString(formData, "name");
  const kind = requiredString(formData, "kind") ?? "competitor";
  if (!youtubeChannelId || !name) {
    return { status: "error", message: "Channel ID and display name are required." };
  }
  if (!["competitor", "owned"].includes(kind)) {
    return { status: "error", message: "Select a valid channel scope." };
  }
  const result = await apiMutation<unknown>("/channels", "POST", {
    youtube_channel_id: youtubeChannelId,
    name,
    handle: requiredString(formData, "handle"),
    kind,
    priority: requiredString(formData, "priority") ?? "standard",
    collection_frequency_minutes: 15,
    is_active: true
  });
  if (!result.ok) return failureMessage(result);
  revalidatePath("/settings");
  revalidatePath("/competitors");
  revalidatePath("/onboarding");
  return {
    status: "success",
    message:
      kind === "owned"
        ? "Owned newsroom channel added and queued for resolution."
        : "Competitor added and queued for resolution."
  };
}

export async function updateChannel(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const channelId = requiredString(formData, "channel_id");
  if (!channelId) {
    return { status: "error", message: "The channel selection is invalid." };
  }

  const priority = requiredString(formData, "priority");
  const activeValue = requiredString(formData, "is_active");
  const body: { priority?: string; is_active?: boolean } = {};

  if (priority) {
    if (!["high", "standard", "low"].includes(priority)) {
      return { status: "error", message: "Select a valid monitoring priority." };
    }
    body.priority = priority;
  }
  if (activeValue) {
    if (!["true", "false"].includes(activeValue)) {
      return { status: "error", message: "The monitoring state is invalid." };
    }
    body.is_active = activeValue === "true";
  }
  if (Object.keys(body).length === 0) {
    return { status: "error", message: "Choose a channel setting to update." };
  }

  const result = await apiMutation<unknown>(
    `/channels/${encodeURIComponent(channelId)}`,
    "PATCH",
    body
  );
  if (!result.ok) return failureMessage(result);

  revalidatePath("/settings");
  revalidatePath("/competitors");
  revalidatePath("/onboarding");
  revalidatePath(`/competitors/${encodeURIComponent(channelId)}`);
  return {
    status: "success",
    message:
      body.is_active === true
        ? "Channel monitoring resumed."
        : body.is_active === false
          ? "Channel monitoring paused."
          : "Channel priority updated."
  };
}

function programAliases(value: string | null) {
  const languagePrefix = /^\[(en|ur|mixed|other)\]\s+(.+)$/i;
  return Array.from(
    new Map(
      (value ?? "")
        .split(/\r?\n/)
        .map((line) => line.trim())
        .filter(Boolean)
        .map((line) => {
          const match = line.match(languagePrefix);
          const alias = match?.[2]?.trim() ?? line;
          const language = match?.[1]?.toLowerCase() ?? null;
          return [alias.normalize("NFKC").toLocaleLowerCase(), { alias, language }];
        })
    ).values()
  );
}

function programSchedules(formData: FormData) {
  return formData.getAll("schedule_index").flatMap((rawIndex) => {
    if (typeof rawIndex !== "string" || !/^\d+$/.test(rawIndex)) return [];
    const broadcastTime = requiredString(formData, `schedule_broadcast_time_${rawIndex}`);
    const broadcastDays = formData
      .getAll(`schedule_days_${rawIndex}`)
      .filter((value): value is string => typeof value === "string");
    if (!broadcastTime || broadcastDays.length === 0) return [];
    return [{
      broadcast_time: broadcastTime,
      broadcast_days: broadcastDays,
      effective_start: requiredString(formData, `schedule_effective_start_${rawIndex}`),
      effective_end: requiredString(formData, `schedule_effective_end_${rawIndex}`),
      expected_upload_start: requiredString(
        formData,
        `schedule_expected_upload_start_${rawIndex}`
      ),
      expected_upload_end: requiredString(
        formData,
        `schedule_expected_upload_end_${rawIndex}`
      ),
      timezone:
        requiredString(formData, `schedule_timezone_${rawIndex}`) ?? "Asia/Karachi",
      notes: requiredString(formData, `schedule_notes_${rawIndex}`)
    }];
  });
}

export async function saveProgram(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const programId = requiredString(formData, "program_id");
  const candidateId = requiredString(formData, "candidate_id");
  const channelId = requiredString(formData, "channel_id");
  const canonicalName = requiredString(formData, "canonical_name");
  const activeValue = requiredString(formData, "is_active") ?? "true";
  const simpleBroadcastTime = requiredString(formData, "simple_broadcast_time");
  const originalBroadcastTime = requiredString(
    formData,
    "original_simple_broadcast_time"
  );
  const schedules = programSchedules(formData);
  const durationFields = ["typical_duration_min_minutes", "typical_duration_max_minutes"] as const;
  const durations: Partial<Record<typeof durationFields[number], number | null>> = {};
  for (const field of durationFields) {
    if (!formData.has(field)) continue;
    const raw = requiredString(formData, field);
    if (raw !== null && (!/^\d+$/.test(raw) || Number(raw) < 1 || Number(raw) > 1440)) {
      return { status: "error", message: "Typical durations must be whole minutes between 1 and 1440." };
    }
    durations[field] = raw === null ? null : Number(raw);
  }
  if (durations.typical_duration_min_minutes != null && durations.typical_duration_max_minutes != null &&
    durations.typical_duration_min_minutes > durations.typical_duration_max_minutes) {
    return { status: "error", message: "Typical duration minimum cannot exceed maximum." };
  }
  if (!canonicalName || (!programId && !candidateId && !channelId)) {
    return { status: "error", message: "Channel and canonical program name are required." };
  }
  if (schedules.length !== formData.getAll("schedule_index").length) {
    return {
      status: "error",
      message: "Every schedule needs a broadcast time and at least one broadcast day."
    };
  }
  if (!["true", "false"].includes(activeValue)) {
    return { status: "error", message: "Select a valid program state." };
  }
  if (
    simpleBroadcastTime &&
    (schedules.length === 0 || simpleBroadcastTime !== originalBroadcastTime)
  ) {
    const lastSchedule = schedules.at(-1);
    if (lastSchedule) {
      schedules[schedules.length - 1] = {
        ...lastSchedule,
        broadcast_time: simpleBroadcastTime
      };
    } else {
      schedules.push({
        broadcast_time: simpleBroadcastTime,
        broadcast_days: ["monday", "tuesday", "wednesday", "thursday"],
        effective_start: null,
        effective_end: null,
        expected_upload_start: null,
        expected_upload_end: null,
        timezone: "Asia/Karachi",
        notes: null
      });
    }
  }
  const body = {
    ...(programId || candidateId ? {} : { channel_id: channelId }),
    ...durations,
    canonical_name: canonicalName,
    aliases: programAliases(requiredString(formData, "aliases")),
    hosts: (requiredString(formData, "hosts") ?? "")
      .split(/\r?\n/)
      .map((name) => name.trim())
      .filter(Boolean)
      .map((name) => ({ name })),
    schedules,
    official_youtube_playlist_id: requiredString(
      formData,
      "official_youtube_playlist_id"
    ),
    official_youtube_playlist_url: requiredString(
      formData,
      "official_youtube_playlist_url"
    ),
    is_active: activeValue === "true",
    notes: requiredString(formData, "notes")
  };
  const result = await apiMutation<unknown>(
    programId
      ? `/programs/${encodeURIComponent(programId)}`
      : candidateId
        ? `/programs/candidates/${encodeURIComponent(candidateId)}/approve`
        : "/programs",
    programId ? "PATCH" : "POST",
    body
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath("/programs");
  if (programId) revalidatePath(`/programs/${encodeURIComponent(programId)}`);
  revalidatePath("/reports");
  return {
    status: "success",
    message: programId
      ? "Program registry entry updated."
      : candidateId
        ? "Recurring program candidate approved."
        : "Program registry entry created."
  };
}

export async function approveProgramCandidate(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const candidateId = requiredString(formData, "candidate_id");
  if (!candidateId) {
    return { status: "error", message: "The program candidate is invalid." };
  }
  const result = await apiMutation<unknown>(
    `/programs/candidates/${encodeURIComponent(candidateId)}/approve`,
    "POST",
    {}
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath("/programs");
  return { status: "success", message: "Recurring program candidate approved." };
}

export async function ignoreProgramCandidate(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const candidateId = requiredString(formData, "candidate_id");
  if (!candidateId) {
    return { status: "error", message: "The program candidate is invalid." };
  }
  const result = await apiMutation<unknown>(
    `/programs/candidates/${encodeURIComponent(candidateId)}/ignore`,
    "POST"
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath("/programs");
  return { status: "success", message: "Recurring program candidate ignored." };
}

export async function setProgramActive(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const programId = requiredString(formData, "program_id");
  const active = requiredString(formData, "is_active");
  if (!programId || !active || !["true", "false"].includes(active)) {
    return { status: "error", message: "The program state change is invalid." };
  }
  const result = await apiMutation<unknown>(
    `/programs/${encodeURIComponent(programId)}`,
    "PATCH",
    { is_active: active === "true" }
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath("/programs");
  revalidatePath(`/programs/${encodeURIComponent(programId)}`);
  return {
    status: "success",
    message: active === "true" ? "Program activated." : "Program deactivated."
  };
}

export async function importKnownPrograms(
  previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  void previous;
  void formData;
  const result = await apiMutation<{
    created: unknown[];
    skipped_existing: string[];
    missing_channels: string[];
  }>("/programs/import-known", "POST");
  if (!result.ok) return failureMessage(result);
  revalidatePath("/programs");
  const missing = result.data.missing_channels;
  return {
    status: "success",
    message: `${result.data.created.length} programs imported; ${result.data.skipped_existing.length} already existed.${
      missing.length ? ` Missing configured channels: ${missing.join(", ")}.` : ""
    }`
  };
}

export async function evaluateProgramMatch(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const videoId = requiredString(formData, "video_id");
  if (!videoId) return { status: "error", message: "The video selection is invalid." };
  const result = await apiMutation<unknown>(
    `/videos/${encodeURIComponent(videoId)}/program-match/evaluate`,
    "POST"
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath(`/videos/${encodeURIComponent(videoId)}`);
  return { status: "success", message: "Deterministic program matching completed." };
}

export async function correctProgramMatch(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const videoId = requiredString(formData, "video_id");
  const selection = exactString(formData, "program_id");
  const note = requiredString(formData, "note");
  if (!videoId || selection === null || !note) {
    return { status: "error", message: "Select a result and record the review basis." };
  }
  const result = await apiMutation<unknown>(
    `/videos/${encodeURIComponent(videoId)}/program-match`,
    "PATCH",
    { program_id: selection || null, note }
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath(`/videos/${encodeURIComponent(videoId)}`);
  return { status: "success", message: "Manual program-match correction recorded." };
}

export async function addProgramMatchRule(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const programId = requiredString(formData, "program_id");
  const ruleType = requiredString(formData, "rule_type");
  const pattern = requiredString(formData, "pattern");
  if (!programId || !ruleType || !["contains", "regex"].includes(ruleType) || !pattern) {
    return { status: "error", message: "Enter a valid approved match rule." };
  }
  const result = await apiMutation<unknown>(
    `/programs/${encodeURIComponent(programId)}/match-rules`,
    "POST",
    { rule_type: ruleType, pattern, is_active: true }
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath(`/programs/${encodeURIComponent(programId)}`);
  revalidatePath("/programs");
  return { status: "success", message: "Approved match rule added and videos re-evaluated." };
}

export async function deleteProgramMatchRule(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const programId = requiredString(formData, "program_id");
  const ruleId = requiredString(formData, "rule_id");
  if (!programId || !ruleId) {
    return { status: "error", message: "The match rule selection is invalid." };
  }
  const result = await apiMutation<unknown>(
    `/programs/${encodeURIComponent(programId)}/match-rules/${encodeURIComponent(ruleId)}`,
    "DELETE"
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath(`/programs/${encodeURIComponent(programId)}`);
  revalidatePath("/programs");
  return { status: "success", message: "Match rule removed and videos re-evaluated." };
}

export async function syncReviewQueue(
  _previous: MutationState,
  _formData: FormData
): Promise<MutationState> {
  void _previous;
  void _formData;
  const result = await apiMutation<{
    evaluated_videos: number;
    created: number;
    updated: number;
    resolved: number;
  }>("/review-items/sync", "POST");
  if (!result.ok) return failureMessage(result);
  revalidatePath("/reviews");
  return {
    status: "success",
    message: `Reviewed ${result.data.evaluated_videos} stored videos; ${result.data.created} created, ${result.data.updated} updated, and ${result.data.resolved} resolved.`
  };
}

export async function decideReviewItem(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const itemId = requiredString(formData, "item_id");
  const action = requiredString(formData, "review_action");
  const note = requiredString(formData, "note");
  const allowed = ["approve", "reject", "edit_and_approve", "defer", "reopen"];
  if (!itemId || !action || !allowed.includes(action) || !note) {
    return { status: "error", message: "Select a valid decision and record its basis." };
  }
  let editedProposal: Record<string, unknown> = {};
  if (action === "edit_and_approve") {
    const rawProposal = requiredString(formData, "edited_proposal");
    try {
      const parsed: unknown = JSON.parse(rawProposal ?? "");
      if (!parsed || Array.isArray(parsed) || typeof parsed !== "object") throw new Error();
      editedProposal = parsed as Record<string, unknown>;
    } catch {
      return {
        status: "error",
        message: "Edited proposal must be a valid JSON object."
      };
    }
  }
  const result = await apiMutation<unknown>(
    `/review-items/${encodeURIComponent(itemId)}`,
    "PATCH",
    { action, note, edited_proposal: editedProposal }
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath("/reviews");
  return { status: "success", message: "Review decision recorded with audit history." };
}

export async function evaluateUploadClassification(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const videoId = requiredString(formData, "video_id");
  if (!videoId) return { status: "error", message: "The video selection is invalid." };
  const result = await apiMutation<unknown>(
    `/videos/${encodeURIComponent(videoId)}/upload-classification/evaluate`,
    "POST"
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath(`/videos/${encodeURIComponent(videoId)}`);
  revalidatePath("/reviews");
  return { status: "success", message: "Deterministic upload classification completed." };
}

export async function correctUploadClassification(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const videoId = requiredString(formData, "video_id");
  const classification = requiredString(formData, "classification");
  const note = requiredString(formData, "note");
  const allowed = ["clip", "full_program", "unknown", "excluded"];
  if (!videoId || !classification || !allowed.includes(classification) || !note) {
    return { status: "error", message: "Select a classification and record its basis." };
  }
  const result = await apiMutation<unknown>(
    `/videos/${encodeURIComponent(videoId)}/upload-classification`,
    "PATCH",
    { classification, note }
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath(`/videos/${encodeURIComponent(videoId)}`);
  revalidatePath("/reviews");
  return { status: "success", message: "Manual upload classification recorded." };
}

export async function addUploadClassificationRule(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const programId = requiredString(formData, "program_id");
  const classification = requiredString(formData, "classification");
  const evidenceType = requiredString(formData, "evidence_type");
  const pattern = requiredString(formData, "pattern");
  if (!programId || !classification || !evidenceType || !pattern) {
    return { status: "error", message: "Enter a complete approved classification rule." };
  }
  const result = await apiMutation<unknown>(
    `/programs/${encodeURIComponent(programId)}/upload-classification-rules`,
    "POST",
    {
      classification,
      evidence_type: evidenceType,
      pattern,
      is_active: true
    }
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath(`/programs/${encodeURIComponent(programId)}`);
  revalidatePath("/reviews");
  return { status: "success", message: "Approved classification rule added and videos re-evaluated." };
}

export async function deleteUploadClassificationRule(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const programId = requiredString(formData, "program_id");
  const ruleId = requiredString(formData, "rule_id");
  if (!programId || !ruleId) {
    return { status: "error", message: "The classification rule selection is invalid." };
  }
  const result = await apiMutation<unknown>(
    `/programs/${encodeURIComponent(programId)}/upload-classification-rules/${encodeURIComponent(ruleId)}`,
    "DELETE"
  );
  if (!result.ok) return failureMessage(result);
  revalidatePath(`/programs/${encodeURIComponent(programId)}`);
  revalidatePath("/reviews");
  return { status: "success", message: "Classification rule removed and videos re-evaluated." };
}

export async function deleteChannel(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const channelId = requiredString(formData, "channel_id");
  const youtubeChannelId = requiredString(formData, "youtube_channel_id");
  const channelName = requiredString(formData, "channel_name") ?? "Competitor";
  if (!channelId || !youtubeChannelId) {
    return { status: "error", message: "The competitor selection is invalid." };
  }

  const result = await apiMutation<unknown>(
    `/channels/${encodeURIComponent(channelId)}?confirm=${encodeURIComponent(youtubeChannelId)}`,
    "DELETE"
  );
  if (!result.ok) return failureMessage(result);

  revalidatePath("/settings");
  revalidatePath("/competitors");
  revalidatePath("/videos");
  revalidatePath("/system/health");
  return {
    status: "success",
    message: `${channelName} deleted.`
  };
}

export async function updateCompliance(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const publicRetention = Number(requiredString(formData, "public_retention_days") ?? "30");
  const ownedRetention = Number(requiredString(formData, "owned_retention_days") ?? "30");
  const metadataRetention = Number(requiredString(formData, "metadata_retention_days") ?? "30");
  const reviewReference = requiredString(
    formData,
    "compliance_review_reference"
  );
  const acceptanceControl =
    requiredString(formData, "compliance_acceptance_control") === "present";
  const accepted =
    acceptanceControl &&
    requiredString(formData, "compliance_accepted") === "true";
  if (acceptanceControl && accepted && !reviewReference) {
    return {
      status: "error",
      message: "Record the reviewed policy reference before accepting."
    };
  }
  const body = {
    public_statistics_retention_days: Number.isFinite(publicRetention)
      ? publicRetention
      : 30,
    metadata_retention_days: Number.isFinite(metadataRetention) ? metadataRetention : 30,
    owned_statistics_retention_days:
      Number.isFinite(ownedRetention) && ownedRetention >= 30 ? ownedRetention : null,
    compliance_review_reference: reviewReference,
    ...(acceptanceControl ? { compliance: { accepted } } : {})
  };
  const result = await apiMutation<unknown>("/settings", "PATCH", body);
  if (!result.ok) return failureMessage(result);
  revalidatePath("/settings/compliance");
  revalidatePath("/settings");
  return {
    status: "success",
    message: acceptanceControl
      ? accepted
        ? "Compliance settings saved and organization acceptance recorded. This record is not legal advice."
        : "Compliance settings saved and organization acceptance revoked."
      : "Retention and review settings saved. The runtime policy gate remains read-only."
  };
}

export async function deliverReport(
  _previous: MutationState,
  formData: FormData
): Promise<MutationState> {
  const reportId = requiredString(formData, "report_id");
  const recipients = Array.from(
    new Set(
      (requiredString(formData, "recipients") ?? "")
        .split(/[\n,;]+/)
        .map((value) => value.trim().toLowerCase())
        .filter(Boolean)
    )
  );
  const validEmail = /^[^\s@]+@[^\s@]+$/;
  if (!reportId) {
    return { status: "error", message: "The report selection is invalid." };
  }
  if (
    recipients.length === 0 ||
    recipients.length > 50 ||
    recipients.some(
      (recipient) => recipient.length > 320 || !validEmail.test(recipient)
    )
  ) {
    return {
      status: "error",
      message: "Enter between 1 and 50 valid recipient email addresses."
    };
  }

  const result = await apiMutation<unknown>(
    `/reports/${encodeURIComponent(reportId)}/deliver`,
    "POST",
    { recipients }
  );
  if (!result.ok) return failureMessage(result);

  revalidatePath(`/reports/${encodeURIComponent(reportId)}`);
  revalidatePath("/reports");
  return {
    status: "success",
    message: `Report delivered to ${recipients.length} ${
      recipients.length === 1 ? "recipient" : "recipients"
    }.`
  };
}
