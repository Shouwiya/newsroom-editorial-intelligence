const DEFAULT_ORGANIZATION_NAME = "Newsroom workspace";
const MAX_LABEL_LENGTH = 80;

export interface TenantBrandingInput {
  organizationName?: string | null;
  brandingName?: string | null;
}

export interface TenantBrandIdentity {
  organizationName: string;
  displayName: string;
  initials: string;
}

export const TENANT_IDENTITY_UPDATED_EVENT = "nei:tenant-identity-updated";

export interface TenantIdentityUpdatedDetail {
  organizationName: string;
  brandingName: string;
  accentColor?: string | null;
  logoDataUrl?: string | null;
  defaultAppearance?: "light" | "dark";
}

export function normalizeTenantAccent(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const normalized = value.trim().toUpperCase();
  return /^#[0-9A-F]{6}$/u.test(normalized) ? normalized : null;
}

export function normalizeTenantLogoDataUrl(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const normalized = value.trim();
  return /^data:image\/(?:png|jpeg|webp);base64,[A-Za-z0-9+/]+=*$/u.test(normalized)
    ? normalized
    : null;
}

export interface TenantAccentPalette {
  light: string;
  lightHover: string;
  lightOnAccent: "#FFFFFF" | "#111318";
  dark: string;
  darkHover: string;
  darkOnAccent: "#FFFFFF" | "#111318";
}

function rgb(hex: string): [number, number, number] {
  return [
    Number.parseInt(hex.slice(1, 3), 16),
    Number.parseInt(hex.slice(3, 5), 16),
    Number.parseInt(hex.slice(5, 7), 16)
  ];
}

function hex(values: [number, number, number]): string {
  return `#${values.map((value) => Math.round(value).toString(16).padStart(2, "0")).join("")}`.toUpperCase();
}

function mix(source: string, target: string, amount: number): string {
  const from = rgb(source);
  const to = rgb(target);
  return hex([
    from[0] + (to[0] - from[0]) * amount,
    from[1] + (to[1] - from[1]) * amount,
    from[2] + (to[2] - from[2]) * amount
  ]);
}

function luminance(color: string): number {
  const convert = (value: number) => {
    const normalized = value / 255;
    return normalized <= 0.04045
      ? normalized / 12.92
      : ((normalized + 0.055) / 1.055) ** 2.4;
  };
  const [red, green, blue] = rgb(color);
  return convert(red) * 0.2126 + convert(green) * 0.7152 + convert(blue) * 0.0722;
}

function contrast(left: string, right: string): number {
  const brighter = Math.max(luminance(left), luminance(right));
  const darker = Math.min(luminance(left), luminance(right));
  return (brighter + 0.05) / (darker + 0.05);
}

function readableAccent(source: string, surface: string, target: "#FFFFFF" | "#111318"): string {
  let candidate = source;
  for (let step = 0; step <= 16 && contrast(candidate, surface) < 4.5; step += 1) {
    candidate = mix(source, target, Math.min(0.8, (step + 1) * 0.05));
  }
  return candidate;
}

function onAccent(accent: string): "#FFFFFF" | "#111318" {
  return contrast(accent, "#FFFFFF") >= contrast(accent, "#111318")
    ? "#FFFFFF"
    : "#111318";
}

export function tenantAccentPalette(value: unknown): TenantAccentPalette | null {
  const normalized = normalizeTenantAccent(value);
  if (!normalized) return null;
  const light = readableAccent(normalized, "#FFFFFF", "#111318");
  const dark = readableAccent(normalized, "#131922", "#FFFFFF");
  return {
    light,
    lightHover: mix(light, "#111318", 0.12),
    lightOnAccent: onAccent(light),
    dark,
    darkHover: mix(dark, "#FFFFFF", 0.12),
    darkOnAccent: onAccent(dark)
  };
}

function normalizeLabel(value: unknown): string | undefined {
  if (typeof value !== "string") return undefined;
  const normalized = value.trim().replace(/\s+/gu, " ");
  if (!normalized) return undefined;
  return Array.from(normalized).slice(0, MAX_LABEL_LENGTH).join("");
}

export function tenantInitials(value: string): string {
  const words = value
    .split(/\s+/u)
    .map((word) => Array.from(word).find((character) => /[\p{L}\p{N}]/u.test(character)))
    .filter((character): character is string => Boolean(character));

  if (words.length > 1) {
    return Array.from(`${words[0]}${words[1]}`.toUpperCase()).slice(0, 2).join("");
  }

  const characters = Array.from(value).filter((character) =>
    /[\p{L}\p{N}]/u.test(character)
  );
  return Array.from(characters.slice(0, 2).join("").toUpperCase())
    .slice(0, 2)
    .join("") || "NW";
}

export function tenantBrandIdentity(input: TenantBrandingInput): TenantBrandIdentity {
  const organizationName = normalizeLabel(input.organizationName) ?? DEFAULT_ORGANIZATION_NAME;
  const displayName = normalizeLabel(input.brandingName) ?? organizationName;
  return {
    organizationName,
    displayName,
    initials: tenantInitials(displayName)
  };
}
