import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  ChannelAddForm,
  ChannelPriorityForm,
  ChangePasswordForm,
  ComplianceForm,
  EditorialNoteForm,
  ProgramMatchReviewForm,
  ProgramMatchRuleForm,
  PublishedVideoLinkForm,
  ReviewDecisionForm,
  ReportDeliveryForm,
  SettingsForm,
  UploadClassificationReviewForm,
  UploadClassificationRuleForm
} from "@/components/forms";
import type { Program } from "@/lib/types";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh: vi.fn() })
}));

const mutationAction = vi.fn(async () => ({
  status: "success" as const,
  message: "Saved."
}));

describe("PublishedVideoLinkForm", () => {
  it("collects a bounded video ID and optional adopted elements", () => {
    render(
      <PublishedVideoLinkForm
        action={mutationAction}
        recommendationId="recommendation-1"
      />
    );

    const videoId = screen.getByRole("textbox", { name: /Published video ID/ });
    expect(videoId).toBeRequired();
    expect(videoId).toHaveAttribute("minlength", "3");
    expect(videoId).toHaveAttribute("maxlength", "128");
    expect(
      screen.getByRole("textbox", { name: /Adopted elements/ })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Link published video" })
    ).toBeInTheDocument();
  });
});

describe("EditorialNoteForm", () => {
  it("collects accessible bounded note text and an optional deadline", () => {
    const { container } = render(
      <EditorialNoteForm action={mutationAction} videoId="video-42" />
    );

    expect(
      container.querySelector('input[name="video_id"]')
    ).toHaveValue("video-42");
    const note = screen.getByRole("textbox", { name: "Editorial note" });
    expect(note).toBeRequired();
    expect(note).toHaveAttribute("minlength", "1");
    expect(note).toHaveAttribute("maxlength", "10000");
    expect(
      screen.getByLabelText("Deadline (optional)")
    ).toHaveAttribute("type", "date");
    expect(
      screen.getByRole("button", { name: "Add note" })
    ).toBeInTheDocument();
  });
});

describe("deterministic program matching forms", () => {
  const program: Program = {
    id: "program-1",
    organization_id: "organization-1",
    channel_id: "channel-1",
    channel_name: "GNN",
    canonical_name: "Khabar Hai",
    aliases: [],
    hosts: [],
    schedules: [],
    is_active: true,
    created_at: "2026-08-04T00:00:00Z",
    updated_at: "2026-08-04T00:00:00Z"
  };

  it("allows an administrator to preserve an unresolved reviewed result", () => {
    const { container } = render(
      <ProgramMatchReviewForm
        action={mutationAction}
        videoId="video-42"
        programs={[program]}
      />
    );

    expect(container.querySelector('input[name="video_id"]')).toHaveValue(
      "video-42"
    );
    const selection = screen.getByRole("combobox", {
      name: "Reviewed program result"
    });
    expect(selection).not.toBeRequired();
    expect(screen.getByRole("option", { name: "Keep unresolved" })).toHaveValue(
      ""
    );
    expect(screen.getByRole("option", { name: "Khabar Hai" })).toHaveValue(
      "program-1"
    );
    expect(screen.getByRole("textbox", { name: "Review basis" })).toBeRequired();
  });

  it("collects a bounded approved contains or regex rule", () => {
    render(
      <ProgramMatchRuleForm action={mutationAction} programId="program-1" />
    );

    expect(screen.getByRole("combobox", { name: "Rule type" })).toHaveValue(
      "contains"
    );
    const pattern = screen.getByRole("textbox", { name: "Pattern" });
    expect(pattern).toBeRequired();
    expect(pattern).toHaveAttribute("minlength", "2");
    expect(pattern).toHaveAttribute("maxlength", "500");
    expect(screen.getByRole("button", { name: "Add approved rule" })).toBeInTheDocument();
  });
});

describe("ReviewDecisionForm", () => {
  it("offers approval decisions and preserves the structured proposal", () => {
    const { container } = render(
      <ReviewDecisionForm
        action={mutationAction}
        itemId="review-42"
        status="pending"
        proposedChanges={{ alias: "Khabar Hai Special" }}
      />
    );

    expect(container.querySelector('input[name="item_id"]')).toHaveValue("review-42");
    expect(screen.getByRole("combobox", { name: "Decision" })).toHaveValue("approve");
    expect(screen.getByRole("option", { name: "Edit and approve proposal only" })).toHaveValue(
      "edit_and_approve"
    );
    expect(screen.getByRole("textbox", { name: "Reviewer note" })).toBeRequired();
    expect(screen.getByRole("textbox", { name: "Edited proposal JSON" })).toHaveValue(
      JSON.stringify({ alias: "Khabar Hai Special" }, null, 2)
    );
  });

  it("offers only reopen for a closed decision", () => {
    render(
      <ReviewDecisionForm
        action={mutationAction}
        itemId="review-closed"
        status="rejected"
        proposedChanges={{}}
      />
    );
    const decision = screen.getByRole("combobox", { name: "Decision" });
    expect(decision).toHaveValue("reopen");
    expect(decision).toHaveTextContent("Reopen");
    expect(decision).not.toHaveTextContent("Reject");
  });
});

describe("upload classification forms", () => {
  it("records a manual clip, full-program, unknown, or excluded decision", () => {
    const { container } = render(
      <UploadClassificationReviewForm
        action={mutationAction}
        videoId="video-42"
        currentClassification="full_program"
      />
    );
    expect(container.querySelector('input[name="video_id"]')).toHaveValue("video-42");
    expect(
      screen.getByRole("combobox", { name: "Reviewed upload classification" })
    ).toHaveValue("full_program");
    expect(
      screen.getByRole("option", { name: "Clip / chunk" })
    ).toHaveValue("clip");
    expect(
      screen.getByRole("textbox", { name: "Upload classification review basis" })
    ).toBeRequired();
  });

  it("collects an approved playlist or title rule", () => {
    render(
      <UploadClassificationRuleForm
        action={mutationAction}
        programId="program-7"
      />
    );
    expect(screen.getByRole("combobox", { name: "Classification" })).toHaveValue(
      "clip"
    );
    expect(screen.getByRole("combobox", { name: "Evidence type" })).toHaveValue(
      "title_contains"
    );
    const pattern = screen.getByRole("textbox", {
      name: "Classification pattern or playlist ID"
    });
    expect(pattern).toBeRequired();
    expect(pattern).toHaveAttribute("maxlength", "500");
  });
});

describe("channel management forms", () => {
  it("lets an administrator distinguish competitor and owned public channels", () => {
    render(<ChannelAddForm action={mutationAction} />);

    const scope = screen.getByRole("combobox", { name: /^Channel scope/ });
    expect(scope).toHaveValue("competitor");
    expect(
      screen.getByRole("option", { name: "Public competitor" })
    ).toHaveValue("competitor");
    expect(
      screen.getByRole("option", { name: "Owned newsroom public channel" })
    ).toHaveValue("owned");
    expect(
      screen.getByRole("button", { name: "Add monitored channel" })
    ).toBeInTheDocument();
  });

  it("submits a channel identifier with an editable monitoring priority", () => {
    const { container } = render(
      <ChannelPriorityForm
        action={mutationAction}
        channelId="channel-42"
        priority="high"
      />
    );

    expect(
      screen.getByRole("combobox", { name: "Monitoring priority" })
    ).toHaveValue("high");
    expect(
      container.querySelector('input[name="channel_id"]')
    ).toHaveValue("channel-42");
    expect(
      screen.getByRole("button", { name: "Save priority" })
    ).toBeInTheDocument();
  });
});

describe("administrative settings forms", () => {
  it("exposes editable, bounded, prefilled organization identity fields", () => {
    render(
      <SettingsForm
        action={mutationAction}
        settings={{
          organization_name: "Gourmet News Network",
          branding_name: "GNN",
          default_appearance: "light",
          branding_accent: "#1267A5",
          branding_logo_data_url: "data:image/png;base64,iVBORw0KGgo="
        }}
      />
    );

    const organizationName = screen.getByRole("textbox", {
      name: "Organization name"
    });
    expect(organizationName).toBeEnabled();
    expect(organizationName).toBeRequired();
    expect(organizationName).toHaveAttribute("name", "organization_name");
    expect(organizationName).toHaveAttribute("maxlength", "160");
    expect(organizationName).toHaveValue("Gourmet News Network");

    const brandingName = screen.getByRole("textbox", {
      name: "Display/brand name"
    });
    expect(brandingName).toBeEnabled();
    expect(brandingName).toBeRequired();
    expect(brandingName).toHaveAttribute("name", "branding_name");
    expect(brandingName).toHaveAttribute("maxlength", "80");
    expect(brandingName).toHaveValue("GNN");

    expect(screen.getByRole("combobox", { name: "Default appearance" })).toHaveValue("light");
    const accent = screen.getByLabelText("Brand accent");
    expect(accent).toHaveAttribute("name", "branding_accent");
    expect(accent).toHaveValue("#1267a5");
    const icon = screen.getByLabelText("Organization icon");
    expect(icon).toHaveAttribute("type", "file");
    expect(icon).toHaveAttribute("accept", "image/png,image/jpeg,image/webp");
    expect(screen.getByRole("checkbox", { name: /Remove the uploaded organization icon/i })).toHaveAttribute(
      "name",
      "remove_branding_logo"
    );
    expect(screen.getByText(/competitor channel icons continue to come/i)).toBeInTheDocument();
  });

  it("submits only supported scheduled report frequencies", () => {
    render(
      <SettingsForm
        action={mutationAction}
        settings={{ report_frequency: "48_hour" }}
      />
    );

    const frequency = screen.getByRole("combobox", {
      name: "Report frequency"
    });
    expect(frequency).toBeEnabled();
    expect(frequency).toHaveAttribute("name", "report_frequency");
    expect(frequency).toHaveValue("48_hour");
    expect(
      screen.getByRole("option", { name: "Daily and 48-hour reports" })
    ).toHaveValue("daily_and_48_hour");
    expect(
      screen.queryByRole("option", { name: /Manual only/i })
    ).not.toBeInTheDocument();
  });

  it("exposes the Karachi-aligned automatic refresh toggle", () => {
    const { container } = render(
      <SettingsForm
        action={mutationAction}
        settings={{
          automatic_channel_refresh_enabled: true,
          automatic_channel_refresh_interval_minutes: 15,
          automatic_channel_refresh_timezone: "Asia/Karachi"
        }}
      />
    );

    const toggle = screen.getByRole("checkbox", {
      name: /Refresh monitored channels automatically every 15 minutes/i
    });
    expect(toggle).toBeChecked();
    expect(toggle).toHaveAttribute("name", "automatic_channel_refresh_enabled");
    expect(
      container.querySelector(
        'input[name="automatic_channel_refresh_control"][value="present"]'
      )
    ).toBeInTheDocument();
    expect(screen.getByText(/:00, :15, :30, and :45/)).toBeInTheDocument();
  });

  it("enables organization acceptance and revocation only behind the runtime gate", () => {
    const { container } = render(
      <ComplianceForm
        action={mutationAction}
        accepted
        runtimePolicyAuthorized
        reviewReference="YT-POLICY-2026-07"
      />
    );

    const acceptance = screen.getByRole("checkbox", {
      name: /Record organization acceptance/i
    });
    expect(acceptance).toBeChecked();
    expect(acceptance).toHaveAttribute("name", "compliance_accepted");
    const reviewReference = screen.getByRole("textbox", {
      name: /^Review reference/
    });
    expect(reviewReference).toHaveValue("YT-POLICY-2026-07");
    expect(reviewReference).toBeRequired();
    expect(
      container.querySelector(
        'input[name="compliance_acceptance_control"][value="present"]'
      )
    ).toBeInTheDocument();
    expect(screen.getAllByText(/not legal advice/i)).not.toHaveLength(0);
  });

  it("keeps acceptance read-only when the runtime policy gate is disabled", () => {
    const { container } = render(
      <ComplianceForm
        action={mutationAction}
        accepted
        runtimePolicyAuthorized={false}
        reviewReference="YT-POLICY-2026-07"
      />
    );

    expect(
      screen.getByText("Runtime policy gate is read-only")
    ).toBeInTheDocument();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(
      container.querySelector('input[name="compliance_acceptance_control"]')
    ).not.toBeInTheDocument();
  });
});

describe("ChangePasswordForm", () => {
  it("collects the current password and a confirmed 12-character replacement", () => {
    render(<ChangePasswordForm action={mutationAction} />);

    expect(screen.getByLabelText("Current password")).toHaveAttribute(
      "autocomplete",
      "current-password"
    );
    const newPassword = screen.getByLabelText(/^New password/);
    expect(newPassword).toHaveAttribute("autocomplete", "new-password");
    expect(newPassword).toHaveAttribute("minlength", "12");
    expect(screen.getByLabelText("Confirm new password")).toHaveAttribute(
      "minlength",
      "12"
    );
    expect(
      screen.getByRole("button", { name: "Change password" })
    ).toBeInTheDocument();
  });
});

describe("ReportDeliveryForm", () => {
  it("collects a bounded recipient list for an existing report", () => {
    const { container } = render(
      <ReportDeliveryForm
        action={mutationAction}
        reportId="report-42"
        currentRecipients={["editor@example.test", "desk@example.test"]}
      />
    );

    expect(
      container.querySelector('input[name="report_id"]')
    ).toHaveValue("report-42");
    const recipients = screen.getByRole("textbox", {
      name: /^Recipient email addresses/
    });
    expect(recipients).toHaveValue(
      "editor@example.test\ndesk@example.test"
    );
    expect(recipients).toBeRequired();
    expect(recipients).toHaveAttribute("maxlength", "16000");
    expect(
      screen.getByRole("button", { name: "Deliver report" })
    ).toBeInTheDocument();
  });
});
