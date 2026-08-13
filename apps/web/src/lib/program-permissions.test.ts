import { describe, expect, it } from "vitest";
import { canManageProgramRegistry } from "@/lib/program-permissions";

describe("Program Registry permissions", () => {
  it.each(["administrator", "platform_admin"])(
    "allows %s to manage manual registry records",
    (role) => {
      expect(canManageProgramRegistry(role)).toBe(true);
    }
  );

  it.each(["editor", "analyst", "executive", "viewer", "owner", undefined])(
    "keeps %s read-only",
    (role) => {
      expect(canManageProgramRegistry(role)).toBe(false);
    }
  );
});
