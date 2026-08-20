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
