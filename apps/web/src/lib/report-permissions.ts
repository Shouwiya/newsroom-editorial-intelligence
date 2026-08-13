import type { UserRole } from "@/lib/types";

const REPORT_REGENERATION_ROLES = new Set<UserRole>([
  "analyst",
  "editor",
  "administrator",
  "platform_admin"
]);

const REPORT_APPROVAL_AND_DELIVERY_ROLES = new Set<UserRole>([
  "editor",
  "administrator",
  "platform_admin"
]);

export function reportWorkflowAccess(role: string | null | undefined) {
  const normalizedRole = role as UserRole | undefined;
  return {
    canRegenerate: normalizedRole
      ? REPORT_REGENERATION_ROLES.has(normalizedRole)
      : false,
    canApproveOrDeliver: normalizedRole
      ? REPORT_APPROVAL_AND_DELIVERY_ROLES.has(normalizedRole)
      : false
  };
}
