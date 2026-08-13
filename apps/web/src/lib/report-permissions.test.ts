import { describe, expect, it } from "vitest";
import { reportWorkflowAccess } from "@/lib/report-permissions";

describe("report workflow access", () => {
  it.each(["administrator", "platform_admin"])(
    "keeps %s aligned with backend administrator permissions",
    (role) => {
      expect(reportWorkflowAccess(role)).toEqual({
        canRegenerate: true,
        canApproveOrDeliver: true
      });
    }
  );

  it("keeps the executive role read-only", () => {
    expect(reportWorkflowAccess("executive")).toEqual({
      canRegenerate: false,
      canApproveOrDeliver: false
    });
  });

  it("allows analysts to regenerate without granting approval or delivery", () => {
    expect(reportWorkflowAccess("analyst")).toEqual({
      canRegenerate: true,
      canApproveOrDeliver: false
    });
  });

  it("fails closed for missing and unknown roles", () => {
    expect(reportWorkflowAccess(undefined)).toEqual({
      canRegenerate: false,
      canApproveOrDeliver: false
    });
    expect(reportWorkflowAccess("owner")).toEqual({
      canRegenerate: false,
      canApproveOrDeliver: false
    });
  });
});
