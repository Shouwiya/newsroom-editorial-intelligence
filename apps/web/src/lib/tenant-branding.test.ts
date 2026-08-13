import { describe, expect, it } from "vitest";
import {
  tenantBrandIdentity,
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
});
