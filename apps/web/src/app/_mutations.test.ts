import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  addProgramMatchRule,
  addUploadClassificationRule,
  approveProgramCandidate,
  changePassword,
  correctProgramMatch,
  correctUploadClassification,
  createEditorialNote,
  decideReviewItem,
  deleteProgramMatchRule,
  deleteUploadClassificationRule,
  deleteChannel,
  deliverReport,
  evaluateProgramMatch,
  evaluateUploadClassification,
  generateRecommendation,
  generateReport,
  importKnownPrograms,
  ignoreProgramCandidate,
  saveProgram,
  setProgramActive,
  syncReviewQueue,
  triggerCollection,
  requestObservationRecheck,
  updateCompliance,
  updateEditorialNote,
  updateSettings,
  type MutationState
} from "@/app/_mutations";

const {
  apiMutationMock,
  cookieDeleteMock,
  cookiesMock,
  redirectMock,
  revalidatePathMock
} = vi.hoisted(() => ({
  apiMutationMock: vi.fn(),
  cookieDeleteMock: vi.fn(),
  cookiesMock: vi.fn(),
  redirectMock: vi.fn(),
  revalidatePathMock: vi.fn()
}));

vi.mock("@/lib/api", () => ({
  apiMutation: apiMutationMock
}));

vi.mock("next/cache", () => ({
  revalidatePath: revalidatePathMock
}));

vi.mock("next/headers", () => ({
  cookies: cookiesMock
}));

vi.mock("next/navigation", () => ({
  redirect: redirectMock
}));

const idle: MutationState = { status: "idle", message: "" };

describe("bounded observation recheck mutation", () => {
  it("uses the existing channel refresh API without a tenant selector or forced lookback", async () => {
    apiMutationMock.mockResolvedValue({ ok: true, data: { status: "queued" }, status: 202 });
    const result = await requestObservationRecheck("channel-a");
    expect(apiMutationMock).toHaveBeenCalledWith("/channels/channel-a/refresh", "POST", {});
    expect(result.status).toBe("success");
    expect(result.message).toContain("not confirmation that collection completed");
  });
  it("rejects missing channel and surfaces API denials", async () => {
    expect((await requestObservationRecheck("")).status).toBe("error");
    expect(apiMutationMock).not.toHaveBeenCalled();
    apiMutationMock.mockResolvedValue({ ok: false, status: 403, error: { message: "Forbidden" } });
    expect((await requestObservationRecheck("a")).status).toBe("error");
  });
});

beforeEach(() => {
  apiMutationMock.mockReset();
  cookieDeleteMock.mockReset();
  cookiesMock.mockReset();
  redirectMock.mockReset();
  revalidatePathMock.mockReset();
  apiMutationMock.mockResolvedValue({ ok: true, data: {}, status: 200 });
  cookiesMock.mockResolvedValue({ delete: cookieDeleteMock });
});

describe("report generation mutation", () => {
  it("reports completion after the synchronous generation endpoint succeeds", async () => {
    const form = new FormData();
    form.set("report_type", "48_hour");

    await expect(generateReport(idle, form)).resolves.toEqual({
      status: "success",
      message: "Report generation completed."
    });
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/reports/generate",
      "POST",
      { report_type: "48_hour", checkpoint: "current", channel_ids: [] }
    );
    expect(revalidatePathMock).toHaveBeenCalledWith("/reports");
  });
});

describe("Program Registry mutations", () => {
  it("sends duration bounds, preserves optional blanks and refreshes Reports", async () => {
    const form = new FormData();
    form.set("channel_id", "channel-42");
    form.set("canonical_name", "Evening Show");
    form.set("typical_duration_min_minutes", "25");
    form.set("typical_duration_max_minutes", "55");
    expect((await saveProgram(idle, form)).status).toBe("success");
    expect(apiMutationMock).toHaveBeenLastCalledWith("/programs", "POST", expect.objectContaining({
      typical_duration_min_minutes: 25, typical_duration_max_minutes: 55
    }));
    expect(revalidatePathMock).toHaveBeenCalledWith("/reports");
    form.set("typical_duration_min_minutes", "");
    form.set("typical_duration_max_minutes", "");
    await saveProgram(idle, form);
    expect(apiMutationMock).toHaveBeenLastCalledWith("/programs", "POST", expect.objectContaining({
      typical_duration_min_minutes: null, typical_duration_max_minutes: null
    }));
  });

  it.each(["0", "-1", "1441", "1.5", "abc", "60"])("rejects invalid duration %s before a write", async value => {
    const form = new FormData();
    form.set("channel_id", "channel-42");
    form.set("canonical_name", "Evening Show");
    form.set("typical_duration_min_minutes", value);
    form.set("typical_duration_max_minutes", "50");
    expect((await saveProgram(idle, form)).status).toBe("error");
    expect(apiMutationMock).not.toHaveBeenCalled();
  });
  it("submits structured aliases, hosts, and effective-dated schedules", async () => {
    const form = new FormData();
    form.set("channel_id", "channel-42");
    form.set("canonical_name", "رپورٹ کارڈ");
    form.set("aliases", "[ur] رپورٹ کارڈ\n[en] Report Card");
    form.set("hosts", "Host One\nHost Two");
    form.set("is_active", "true");
    form.append("schedule_index", "0");
    form.set("schedule_broadcast_time_0", "19:00");
    form.append("schedule_days_0", "monday");
    form.append("schedule_days_0", "thursday");
    form.set("schedule_effective_start_0", "2026-08-01");
    form.set("schedule_timezone_0", "Asia/Karachi");

    await expect(saveProgram(idle, form)).resolves.toEqual({
      status: "success",
      message: "Program registry entry created."
    });
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/programs",
      "POST",
      expect.objectContaining({
        channel_id: "channel-42",
        canonical_name: "رپورٹ کارڈ",
        aliases: [
          { alias: "رپورٹ کارڈ", language: "ur" },
          { alias: "Report Card", language: "en" }
        ],
        hosts: [{ name: "Host One" }, { name: "Host Two" }],
        schedules: [
          expect.objectContaining({
            broadcast_time: "19:00",
            broadcast_days: ["monday", "thursday"],
            effective_start: "2026-08-01"
          })
        ]
      })
    );
    expect(revalidatePathMock).toHaveBeenCalledWith("/programs");
  });

  it("rejects incomplete schedules before calling the API", async () => {
    const form = new FormData();
    form.set("channel_id", "channel-42");
    form.set("canonical_name", "Capital Talk");
    form.append("schedule_index", "0");
    form.set("schedule_broadcast_time_0", "20:00");

    await expect(saveProgram(idle, form)).resolves.toEqual({
      status: "error",
      message: "Every schedule needs a broadcast time and at least one broadcast day."
    });
    expect(apiMutationMock).not.toHaveBeenCalled();
  });

  it("submits simple setup without requiring a schedule", async () => {
    const form = new FormData();
    form.set("channel_id", "channel-42");
    form.set("canonical_name", "New Programme");
    form.set("is_active", "true");

    await expect(saveProgram(idle, form)).resolves.toEqual({
      status: "success",
      message: "Program registry entry created."
    });
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/programs",
      "POST",
      expect.objectContaining({
        channel_id: "channel-42",
        canonical_name: "New Programme",
        schedules: []
      })
    );
  });

  it("routes an edited recurring candidate through explicit approval", async () => {
    const form = new FormData();
    form.set("candidate_id", "candidate/42");
    form.set("channel_id", "channel-42");
    form.set("canonical_name", "Edited Candidate");
    form.set("is_active", "true");
    form.set("simple_broadcast_time", "20:00");
    form.set("original_simple_broadcast_time", "20:00");

    await expect(saveProgram(idle, form)).resolves.toEqual({
      status: "success",
      message: "Recurring program candidate approved."
    });
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/programs/candidates/candidate%2F42/approve",
      "POST",
      expect.objectContaining({
        canonical_name: "Edited Candidate",
        schedules: [expect.objectContaining({ broadcast_time: "20:00" })]
      })
    );
  });

  it("changes active state and reports idempotent import results", async () => {
    const stateForm = new FormData();
    stateForm.set("program_id", "program-7");
    stateForm.set("is_active", "false");
    await setProgramActive(idle, stateForm);
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/programs/program-7",
      "PATCH",
      { is_active: false }
    );

    apiMutationMock.mockResolvedValueOnce({
      ok: true,
      status: 200,
      data: {
        created: [{ id: "program-8" }],
        skipped_existing: ["GNN — News Edge"],
        missing_channels: ["DUNYA"]
      }
    });
    const imported = await importKnownPrograms(idle, new FormData());
    expect(imported.message).toContain("1 programs imported; 1 already existed");
    expect(imported.message).toContain("Missing configured channels: DUNYA");

    const candidateForm = new FormData();
    candidateForm.set("candidate_id", "candidate-8");
    await approveProgramCandidate(idle, candidateForm);
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/programs/candidates/candidate-8/approve",
      "POST",
      {}
    );
    await ignoreProgramCandidate(idle, candidateForm);
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/programs/candidates/candidate-8/ignore",
      "POST"
    );
  });
});

describe("deterministic program matching mutations", () => {
  it("evaluates a video and records a reviewed unresolved correction", async () => {
    const evaluateForm = new FormData();
    evaluateForm.set("video_id", "video/42");
    await evaluateProgramMatch(idle, evaluateForm);
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/videos/video%2F42/program-match/evaluate",
      "POST"
    );

    const correctionForm = new FormData();
    correctionForm.set("video_id", "video/42");
    correctionForm.set("program_id", "");
    correctionForm.set("note", "No registry program is supported by the rundown.");
    await correctProgramMatch(idle, correctionForm);
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/videos/video%2F42/program-match",
      "PATCH",
      {
        program_id: null,
        note: "No registry program is supported by the rundown."
      }
    );
  });

  it("adds and removes an approved deterministic rule", async () => {
    const addForm = new FormData();
    addForm.set("program_id", "program/7");
    addForm.set("rule_type", "contains");
    addForm.set("pattern", "Capital Talk");
    await addProgramMatchRule(idle, addForm);
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/programs/program%2F7/match-rules",
      "POST",
      {
        rule_type: "contains",
        pattern: "Capital Talk",
        is_active: true
      }
    );

    const deleteForm = new FormData();
    deleteForm.set("program_id", "program/7");
    deleteForm.set("rule_id", "rule/9");
    await deleteProgramMatchRule(idle, deleteForm);
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/programs/program%2F7/match-rules/rule%2F9",
      "DELETE"
    );
  });
});

describe("administrative review queue mutations", () => {
  it("synchronizes stored evidence without making an external request", async () => {
    apiMutationMock.mockResolvedValueOnce({
      ok: true,
      status: 200,
      data: { evaluated_videos: 12, created: 3, updated: 1, resolved: 2 }
    });
    await expect(syncReviewQueue(idle, new FormData())).resolves.toEqual({
      status: "success",
      message: "Reviewed 12 stored videos; 3 created, 1 updated, and 2 resolved."
    });
    expect(apiMutationMock).toHaveBeenCalledWith("/review-items/sync", "POST");
    expect(revalidatePathMock).toHaveBeenCalledWith("/reviews");
  });

  it("records an edited approval as structured JSON", async () => {
    const form = new FormData();
    form.set("item_id", "review/42");
    form.set("review_action", "edit_and_approve");
    form.set("note", "Approved after narrowing the proposed alias.");
    form.set("edited_proposal", '{"alias":"Khabar Hai - Special"}');
    await decideReviewItem(idle, form);
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/review-items/review%2F42",
      "PATCH",
      {
        action: "edit_and_approve",
        note: "Approved after narrowing the proposed alias.",
        edited_proposal: { alias: "Khabar Hai - Special" }
      }
    );
  });

  it("rejects malformed edited proposal JSON before calling the API", async () => {
    const form = new FormData();
    form.set("item_id", "review-42");
    form.set("review_action", "edit_and_approve");
    form.set("note", "Review basis is present.");
    form.set("edited_proposal", "not json");
    await expect(decideReviewItem(idle, form)).resolves.toEqual({
      status: "error",
      message: "Edited proposal must be a valid JSON object."
    });
    expect(apiMutationMock).not.toHaveBeenCalled();
  });
});

describe("upload classification mutations", () => {
  it("evaluates and manually corrects a stored video", async () => {
    const evaluateForm = new FormData();
    evaluateForm.set("video_id", "video/42");
    await evaluateUploadClassification(idle, evaluateForm);
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/videos/video%2F42/upload-classification/evaluate",
      "POST"
    );

    const correctionForm = new FormData();
    correctionForm.set("video_id", "video/42");
    correctionForm.set("classification", "full_program");
    correctionForm.set("note", "Confirmed against the publishing record.");
    await correctUploadClassification(idle, correctionForm);
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/videos/video%2F42/upload-classification",
      "PATCH",
      {
        classification: "full_program",
        note: "Confirmed against the publishing record."
      }
    );
  });

  it("adds and removes an approved classification rule", async () => {
    const addForm = new FormData();
    addForm.set("program_id", "program/7");
    addForm.set("classification", "clip");
    addForm.set("evidence_type", "title_contains");
    addForm.set("pattern", "Khabar Hai clip");
    await addUploadClassificationRule(idle, addForm);
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/programs/program%2F7/upload-classification-rules",
      "POST",
      {
        classification: "clip",
        evidence_type: "title_contains",
        pattern: "Khabar Hai clip",
        is_active: true
      }
    );

    const deleteForm = new FormData();
    deleteForm.set("program_id", "program/7");
    deleteForm.set("rule_id", "rule/9");
    await deleteUploadClassificationRule(idle, deleteForm);
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/programs/program%2F7/upload-classification-rules/rule%2F9",
      "DELETE"
    );
  });
});

describe("durable workflow mutation redirects", () => {
  it("redirects recommendation generation to a stable success notice", async () => {
    const form = new FormData();
    form.set("topic", "budget");
    form.set("verified_facts", "A synthetic fact for the disposable test.");
    form.set("editorial_angle", "A bounded explainer.");

    await generateRecommendation(idle, form);

    expect(apiMutationMock).toHaveBeenCalledWith(
      "/recommendations/generate",
      "POST",
      expect.objectContaining({
        topic: "budget",
        editorial_angle: "A bounded explainer."
      })
    );
    expect(revalidatePathMock).toHaveBeenCalledWith("/recommendations");
    expect(redirectMock).toHaveBeenCalledWith(
      "/recommendations?mutation=recommendation-generated"
    );
  });

  it("redirects collection refresh to the channel success notice", async () => {
    const form = new FormData();
    form.set("channel_id", "channel/42");

    await triggerCollection(idle, form);

    expect(apiMutationMock).toHaveBeenCalledWith(
      "/channels/channel%2F42/refresh",
      "POST",
      {}
    );
    expect(redirectMock).toHaveBeenCalledWith(
      "/competitors/channel%2F42?mutation=collection-queued"
    );
  });
});

describe("editorial note mutations", () => {
  it("creates a bounded note with an explicit UTC end-of-day deadline", async () => {
    const form = new FormData();
    form.set("video_id", "video-42");
    form.set("note", "Review the opening framing.");
    form.set("deadline", "2026-08-03");

    await expect(createEditorialNote(idle, form)).resolves.toEqual({
      status: "success",
      message: "Editorial note added."
    });
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/videos/video-42/notes",
      "POST",
      {
        note: "Review the opening framing.",
        deadline: "2026-08-03T23:59:59.999Z"
      }
    );
    expect(revalidatePathMock).toHaveBeenCalledWith("/videos/video-42");
  });

  it("rejects empty notes and impossible deadline dates before the API", async () => {
    const empty = new FormData();
    empty.set("video_id", "video-42");
    empty.set("note", "   ");
    await expect(createEditorialNote(idle, empty)).resolves.toEqual({
      status: "error",
      message: "Enter a note before saving."
    });

    const invalidDate = new FormData();
    invalidDate.set("video_id", "video-42");
    invalidDate.set("note", "Review this.");
    invalidDate.set("deadline", "2026-02-31");
    await expect(createEditorialNote(idle, invalidDate)).resolves.toEqual({
      status: "error",
      message: "Enter a valid deadline date."
    });
    expect(apiMutationMock).not.toHaveBeenCalled();
  });

  it("updates completion using the tenant-scoped video note endpoint", async () => {
    const form = new FormData();
    form.set("video_id", "video/42");
    form.set("note_id", "note 7");
    form.set("completed", "true");

    await expect(updateEditorialNote(idle, form)).resolves.toEqual({
      status: "success",
      message: "Note marked complete."
    });
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/videos/video%2F42/notes/note%207",
      "PATCH",
      { completed: true }
    );
    expect(revalidatePathMock).toHaveBeenCalledWith("/videos/video%2F42");
  });
});

describe("competitor channel mutations", () => {
  it("deletes a channel using the exact YouTube identifier confirmation", async () => {
    const form = new FormData();
    form.set("channel_id", "channel/42");
    form.set("youtube_channel_id", "UC delete/exact");
    form.set("channel_name", "Geo News");

    await expect(deleteChannel(idle, form)).resolves.toEqual({
      status: "success",
      message: "Geo News deleted."
    });
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/channels/channel%2F42?confirm=UC%20delete%2Fexact",
      "DELETE"
    );
    expect(revalidatePathMock).toHaveBeenCalledWith("/settings");
    expect(revalidatePathMock).toHaveBeenCalledWith("/competitors");
    expect(revalidatePathMock).toHaveBeenCalledWith("/videos");
    expect(revalidatePathMock).toHaveBeenCalledWith("/system/health");
  });

  it("rejects deletion without both channel identifiers", async () => {
    const form = new FormData();
    form.set("channel_id", "channel-42");

    await expect(deleteChannel(idle, form)).resolves.toEqual({
      status: "error",
      message: "The competitor selection is invalid."
    });
    expect(apiMutationMock).not.toHaveBeenCalled();
  });
});

describe("settings mutations", () => {
  it("changes a password, clears the browser session, and requires reauthentication", async () => {
    const form = new FormData();
    form.set("current_password", "existing-password");
    form.set("new_password", "replacement-password");
    form.set("confirm_password", "replacement-password");

    await expect(changePassword(idle, form)).resolves.toBeUndefined();
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/auth/change-password",
      "POST",
      {
        current_password: "existing-password",
        new_password: "replacement-password"
      }
    );
    expect(cookieDeleteMock).toHaveBeenCalledWith("gnn_access_token");
    expect(cookieDeleteMock).toHaveBeenCalledWith("gnn_csrf_token");
    expect(redirectMock).toHaveBeenCalledWith("/login?password_changed=true");
  });

  it("rejects a short or mismatched password before calling the API", async () => {
    const short = new FormData();
    short.set("current_password", "existing-password");
    short.set("new_password", "too-short");
    short.set("confirm_password", "too-short");
    await expect(changePassword(idle, short)).resolves.toMatchObject({
      status: "error"
    });

    const mismatch = new FormData();
    mismatch.set("current_password", "existing-password");
    mismatch.set("new_password", "replacement-password");
    mismatch.set("confirm_password", "different-password");
    await expect(changePassword(idle, mismatch)).resolves.toEqual({
      status: "error",
      message: "The new password confirmation does not match."
    });
    expect(apiMutationMock).not.toHaveBeenCalled();
  });

  it("sends a supported scheduled report frequency", async () => {
    const form = new FormData();
    form.set("organization_name", "  Gourmet   Newsroom  ");
    form.set("branding_name", "  GNN   Desk  ");
    form.set("timezone", "Asia/Karachi");
    form.set("reporting_time", "08:30");
    form.set("report_frequency", "daily_and_48_hour");
    form.set("alert_sensitivity", "high");

    await expect(updateSettings(idle, form)).resolves.toMatchObject({
      status: "success",
      tenantIdentity: {
        organizationName: "Gourmet Newsroom",
        brandingName: "GNN Desk"
      }
    });
    expect(apiMutationMock).toHaveBeenCalledWith("/settings", "PATCH", {
      organization_name: "Gourmet Newsroom",
      branding_name: "GNN Desk",
      timezone: "Asia/Karachi",
      alert_sensitivity: "high",
      report_frequency: "daily_and_48_hour",
      daily_report_hour: 8,
      daily_report_minute: 30
    });
    expect(revalidatePathMock).not.toHaveBeenCalled();
  });

  it("sends the validated tenant appearance through the existing settings mutation", async () => {
    const form = new FormData();
    form.set("organization_name", "Dunya News Workspace");
    form.set("branding_name", "Dunya News");
    form.set("timezone", "Asia/Karachi");
    form.set("report_frequency", "daily");
    form.set("default_appearance", "light");
    form.set("branding_accent", "#1267a5");

    await expect(updateSettings(idle, form)).resolves.toMatchObject({
      status: "success",
      tenantIdentity: {
        organizationName: "Dunya News Workspace",
        brandingName: "Dunya News",
        accentColor: "#1267A5",
        defaultAppearance: "light"
      }
    });
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/settings",
      "PATCH",
      expect.objectContaining({
        default_appearance: "light",
        branding_accent: "#1267A5"
      })
    );
  });

  it("rejects invalid tenant appearance values before calling the API", async () => {
    const invalidTheme = new FormData();
    invalidTheme.set("organization_name", "Newsroom");
    invalidTheme.set("branding_name", "Desk");
    invalidTheme.set("report_frequency", "daily");
    invalidTheme.set("default_appearance", "sepia");
    await expect(updateSettings(idle, invalidTheme)).resolves.toMatchObject({
      status: "error",
      message: "Select a valid default appearance."
    });

    const invalidAccent = new FormData();
    invalidAccent.set("organization_name", "Newsroom");
    invalidAccent.set("branding_name", "Desk");
    invalidAccent.set("report_frequency", "daily");
    invalidAccent.set("branding_accent", "orange");
    await expect(updateSettings(idle, invalidAccent)).resolves.toMatchObject({
      status: "error",
      message: "Choose a valid six-digit brand accent color."
    });
    expect(apiMutationMock).not.toHaveBeenCalled();
  });

  it("saves the automatic quarter-hour refresh toggle", async () => {
    const enabled = new FormData();
    enabled.set("organization_name", "Gourmet Newsroom");
    enabled.set("branding_name", "GNN");
    enabled.set("timezone", "Asia/Karachi");
    enabled.set("report_frequency", "daily");
    enabled.set("automatic_channel_refresh_control", "present");
    enabled.set("automatic_channel_refresh_enabled", "true");

    await expect(updateSettings(idle, enabled)).resolves.toMatchObject({
      status: "success"
    });
    expect(apiMutationMock).toHaveBeenLastCalledWith("/settings", "PATCH", {
      organization_name: "Gourmet Newsroom",
      branding_name: "GNN",
      timezone: "Asia/Karachi",
      alert_sensitivity: null,
      report_frequency: "daily",
      daily_report_hour: null,
      daily_report_minute: null,
      automatic_channel_refresh_enabled: true
    });

    const disabled = new FormData();
    disabled.set("organization_name", "Gourmet Newsroom");
    disabled.set("branding_name", "GNN");
    disabled.set("timezone", "Asia/Karachi");
    disabled.set("report_frequency", "daily");
    disabled.set("automatic_channel_refresh_control", "present");

    await updateSettings(idle, disabled);
    expect(apiMutationMock).toHaveBeenLastCalledWith(
      "/settings",
      "PATCH",
      expect.objectContaining({ automatic_channel_refresh_enabled: false })
    );
  });

  it("rejects an unsupported report frequency before calling the API", async () => {
    const form = new FormData();
    form.set("organization_name", "Gourmet Newsroom");
    form.set("branding_name", "GNN");
    form.set("report_frequency", "manual");

    await expect(updateSettings(idle, form)).resolves.toEqual({
      status: "error",
      message: "Select a valid report frequency."
    });
    expect(apiMutationMock).not.toHaveBeenCalled();
  });

  it("rejects missing or over-limit organization identity before calling the API", async () => {
    const blank = new FormData();
    blank.set("organization_name", "   ");
    blank.set("branding_name", "GNN");

    await expect(updateSettings(idle, blank)).resolves.toEqual({
      status: "error",
      message: "Organization name and display/brand name are required."
    });

    const tooLong = new FormData();
    tooLong.set("organization_name", "Gourmet Newsroom");
    tooLong.set("branding_name", "B".repeat(81));

    await expect(updateSettings(idle, tooLong)).resolves.toEqual({
      status: "error",
      message: "Organization name or display/brand name exceeds its allowed length."
    });
    expect(apiMutationMock).not.toHaveBeenCalled();
  });

  it("records nested organization acceptance with its review reference", async () => {
    const form = new FormData();
    form.set("compliance_review_reference", "YT-POLICY-2026-07");
    form.set("compliance_acceptance_control", "present");
    form.set("compliance_accepted", "true");

    await expect(updateCompliance(idle, form)).resolves.toMatchObject({
      status: "success",
      message: expect.stringContaining("organization acceptance recorded")
    });
    expect(apiMutationMock).toHaveBeenCalledWith("/settings", "PATCH", {
      public_statistics_retention_days: 30,
      metadata_retention_days: 30,
      owned_statistics_retention_days: 30,
      compliance_review_reference: "YT-POLICY-2026-07",
      compliance: { accepted: true }
    });
  });

  it("requires a review reference before recording acceptance", async () => {
    const form = new FormData();
    form.set("compliance_acceptance_control", "present");
    form.set("compliance_accepted", "true");

    await expect(updateCompliance(idle, form)).resolves.toEqual({
      status: "error",
      message: "Record the reviewed policy reference before accepting."
    });
    expect(apiMutationMock).not.toHaveBeenCalled();
  });

  it("submits accepted false when an administrator unchecks the gated control", async () => {
    const form = new FormData();
    form.set("compliance_review_reference", "YT-POLICY-2026-07");
    form.set("compliance_acceptance_control", "present");

    await expect(updateCompliance(idle, form)).resolves.toMatchObject({
      status: "success",
      message: expect.stringContaining("acceptance revoked")
    });
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/settings",
      "PATCH",
      expect.objectContaining({ compliance: { accepted: false } })
    );
  });

  it("does not mutate acceptance when the runtime gate exposes no control", async () => {
    const form = new FormData();
    form.set("compliance_review_reference", "YT-POLICY-2026-07");

    await updateCompliance(idle, form);

    const body = apiMutationMock.mock.calls[0]?.[2] as Record<string, unknown>;
    expect(body).not.toHaveProperty("compliance");
  });

  it("normalizes and deduplicates bounded report recipients", async () => {
    const form = new FormData();
    form.set("report_id", "report-42");
    form.set(
      "recipients",
      "Editor@Example.test, desk@example.test\neditor@example.test"
    );

    await expect(deliverReport(idle, form)).resolves.toEqual({
      status: "success",
      message: "Report delivered to 2 recipients."
    });
    expect(apiMutationMock).toHaveBeenCalledWith(
      "/reports/report-42/deliver",
      "POST",
      {
        recipients: ["editor@example.test", "desk@example.test"]
      }
    );
  });

  it("rejects invalid report recipients before delivery", async () => {
    const form = new FormData();
    form.set("report_id", "report-42");
    form.set("recipients", "not-an-email");

    await expect(deliverReport(idle, form)).resolves.toEqual({
      status: "error",
      message: "Enter between 1 and 50 valid recipient email addresses."
    });
    expect(apiMutationMock).not.toHaveBeenCalled();
  });
});
