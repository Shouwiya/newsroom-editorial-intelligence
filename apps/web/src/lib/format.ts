import type { ApiCollection, Freshness, Identifier } from "@/lib/types";

export const DEFAULT_TIMEZONE = "Asia/Karachi";

export function formatCompactNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return new Intl.NumberFormat("en", {
    notation: Math.abs(value) >= 1_000 ? "compact" : "standard",
    maximumFractionDigits: Math.abs(value) >= 1_000 ? 1 : 0
  }).format(value);
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return new Intl.NumberFormat("en").format(value);
}

export function formatPercent(
  value: number | null | undefined,
  options: { alreadyPercent?: boolean; digits?: number } = {}
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  const normalized = options.alreadyPercent ? value / 100 : value;
  return new Intl.NumberFormat("en", {
    style: "percent",
    maximumFractionDigits: options.digits ?? 1
  }).format(normalized);
}

export function formatMultiplier(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `${value.toFixed(value >= 10 ? 0 : 1)}×`;
}

export function formatCurrency(
  value: number | null | undefined,
  currency = "USD"
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return new Intl.NumberFormat("en", {
    style: "currency",
    currency,
    maximumFractionDigits: 2
  }).format(value);
}

export function formatDateTime(
  value: string | null | undefined,
  timezone = DEFAULT_TIMEZONE
): string {
  if (!value) return "Unknown";
  const date = new Date(value);
  if (Number.isNaN(date.valueOf())) return "Unknown";
  const parts = new Intl.DateTimeFormat("en-GB", {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "numeric",
    minute: "2-digit",
    timeZone: timezone,
    hour12: true
  }).formatToParts(date);
  const part = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((candidate) => candidate.type === type)?.value ?? "";
  const zoneLabel =
    timezone === "Asia/Karachi" ? "PKT" : timezone === "UTC" ? "UTC" : timezone;
  return `${part("day")} ${part("month")} ${part("year")}, ${part("hour")}:${part(
    "minute"
  )} ${part("dayPeriod").toLocaleLowerCase("en")} ${zoneLabel}`;
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "Unknown";
  const date = new Date(value);
  if (Number.isNaN(date.valueOf())) return "Unknown";
  return new Intl.DateTimeFormat("en-PK", { dateStyle: "medium" }).format(date);
}

export function formatAge(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || seconds < 0) return "Unknown";
  if (seconds < 3_600) return `${Math.max(1, Math.floor(seconds / 60))}m`;
  if (seconds < 86_400) return `${Math.floor(seconds / 3_600)}h`;
  return `${Math.floor(seconds / 86_400)}d`;
}

export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || seconds < 0) return "—";
  const hours = Math.floor(seconds / 3_600);
  const minutes = Math.floor((seconds % 3_600) / 60);
  const remainingSeconds = Math.floor(seconds % 60);
  return hours > 0
    ? `${hours}:${minutes.toString().padStart(2, "0")}:${remainingSeconds
        .toString()
        .padStart(2, "0")}`
    : `${minutes}:${remainingSeconds.toString().padStart(2, "0")}`;
}

export function freshnessLabel(freshness?: Freshness | null): string {
  if (!freshness) return "Freshness unknown";
  switch (freshness.state) {
    case "fresh":
      return "Fresh";
    case "delayed":
      return "Delayed";
    case "stale":
      return "Stale";
    default:
      return "Freshness unknown";
  }
}

export function toCollection<T>(
  value: ApiCollection<T> | T[] | null | undefined
): ApiCollection<T> {
  if (!value) return { items: [] };
  if (Array.isArray(value)) return { items: value };
  return { ...value, items: Array.isArray(value.items) ? value.items : [] };
}

export function idPath(id: Identifier): string {
  return encodeURIComponent(String(id));
}

export function getSearchValue(
  params: Record<string, string | string[] | undefined>,
  key: string
): string {
  const value = params[key];
  return Array.isArray(value) ? (value[0] ?? "") : (value ?? "");
}

export function queryFromSearchParams(
  params: Record<string, string | string[] | undefined>,
  allowed: readonly string[]
): Record<string, string> {
  return Object.fromEntries(
    allowed.flatMap((key) => {
      const value = getSearchValue(params, key).trim();
      return value ? [[key, value] as const] : [];
    })
  );
}

export function sentenceCase(value: string | null | undefined): string {
  if (!value) return "Unknown";
  return value
    .replaceAll("_", " ")
    .replace(/\b\w/g, (character) => character.toUpperCase());
}
