import { describe, expect, it } from "vitest";
import {
  tenantBrandIdentity,
  tenantAccentPalette,
  normalizeTenantAccent,
  normalizeTenantLogoDataUrl,
  tenantInitials
} from "@/lib/tenant-branding";

describe("tenant branding adapter", () => {
  it("uses configured branding for display while preserving organization identity", () => {
    expect(
      tenantBrandIdentity({
        organizationName: "Gourmet News Network Workspace",
        brandingName: "GNN"
      })
    ).toEqual({
      organizationName: "Gourmet News Network Workspace",
      displayName: "GNN",
      initials: "GN"
    });
  });

  it("falls back safely when tenant labels are blank", () => {
    expect(
      tenantBrandIdentity({ organizationName: "  ", brandingName: null })
    ).toEqual({
      organizationName: "Newsroom workspace",
      displayName: "Newsroom workspace",
      initials: "NW"
    });
  });

  it("creates compact Unicode-aware initials", () => {
    expect(tenantInitials("Geo News")).toBe("GN");
    expect(tenantInitials("اردو نیوز")).toHaveLength(2);
  });

  it("normalizes safe tenant accents and produces contrast-aware theme variants", () => {
    expect(normalizeTenantAccent(" #1267a5 ")).toBe("#1267A5");
    expect(normalizeTenantAccent("orange")).toBeNull();
    const palette = tenantAccentPalette("#FACC15");
    expect(palette).not.toBeNull();
    expect(palette?.light).toMatch(/^#[0-9A-F]{6}$/u);
    expect(palette?.dark).toMatch(/^#[0-9A-F]{6}$/u);
    expect(palette?.light).not.toBe(palette?.dark);
  });

  it("accepts only embedded raster tenant marks", () => {
    expect(normalizeTenantLogoDataUrl("data:image/png;base64,iVBORw0KGgo=")).toBe(
      "data:image/png;base64,iVBORw0KGgo="
    );
    expect(normalizeTenantLogoDataUrl("https://example.test/logo.png")).toBeNull();
    expect(normalizeTenantLogoDataUrl("data:image/svg+xml;base64,PHN2Zz4=")).toBeNull();
  });
});
