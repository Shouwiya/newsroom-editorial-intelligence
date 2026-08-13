export function canManageProgramRegistry(
  role: string | null | undefined
): boolean {
  return role === "administrator" || role === "platform_admin";
}
