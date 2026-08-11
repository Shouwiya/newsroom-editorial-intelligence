import type { AppSettings } from "@/lib/types";

export function youtubeDerivedAnalyticsApproved(
  settings: AppSettings | null | undefined
): boolean {
  return (
    settings?.compliance?.runtime_policy_authorized === true &&
    settings.compliance?.advanced_derived_metrics_enabled === true
  );
}
