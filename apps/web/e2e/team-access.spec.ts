import { expect, test, type Page } from "@playwright/test";

const adminEmail = process.env.E2E_EMAIL;
const adminPassword = process.env.E2E_PASSWORD;

async function signIn(page: Page, email: string, password: string) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("checkbox", { name: /Privacy Notice/ }).check();
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL("/");
}

test.describe("organization team access", () => {
  test.skip(!adminEmail || !adminPassword, "Requires the disposable E2E organization.");

  test("admin invite, role change, deactivate, reactivate, and revoke flow", async ({ page, browser }) => {
    test.setTimeout(90_000);
    await signIn(page, adminEmail!, adminPassword!);
    await page.goto("/team");
    await expect(page.getByRole("heading", { name: "Team & access" })).toBeVisible();
    await expect(page.getByText("Current account")).toBeVisible();

    const suffix = Date.now();
    const email = `employee-${suffix}@example.test`;
    const password = "EmployeePassword!123";
    await page.getByLabel("Name", { exact: true }).fill("Assignment Editor");
    await page.getByLabel("Email", { exact: true }).fill(email);
    await page.locator(".team-invite select[name=role]").selectOption("editor");
    await page.getByRole("button", { name: "Create invitation" }).click();
    const invitationUrl = await page.getByLabel("Secure invitation URL").inputValue();
    expect(invitationUrl).toContain("/accept-invitation#token=");

    const employeeContext = await browser.newContext();
    const employee = await employeeContext.newPage();
    await employee.goto(invitationUrl);
    await expect(employee.getByRole("heading", { name: /Join / })).toBeVisible();
    await employee.getByLabel("Create password").fill(password);
    await employee.getByLabel("Confirm password").fill(password);
    await employee.getByRole("button", { name: "Accept invitation" }).click();
    await expect(employee.getByRole("heading", { name: "Invitation accepted" })).toBeVisible();
    await signIn(employee, email, password);

    await page.reload();
    const row = page.getByRole("row").filter({ hasText: email });
    await row.getByRole("combobox").selectOption("analyst");
    page.once("dialog", (dialog) => dialog.accept());
    await row.getByRole("button", { name: "Change" }).click();
    await expect.poll(() => employee.evaluate(async () => (await fetch("/api/auth/me")).status)).toBe(401);
    await signIn(employee, email, password);

    page.once("dialog", (dialog) => dialog.accept());
    await row.getByRole("button", { name: "Deactivate" }).click();
    await expect.poll(() => employee.evaluate(async () => (await fetch("/api/auth/me")).status)).toBe(401);
    await page.reload();
    const inactiveRow = page.getByRole("row").filter({ hasText: email });
    page.once("dialog", (dialog) => dialog.accept());
    await inactiveRow.getByRole("button", { name: "Reactivate" }).click();
    await signIn(employee, email, password);

    const revokedEmail = `revoked-${suffix}@example.test`;
    await page.getByLabel("Name", { exact: true }).fill("Revoked Editor");
    await page.getByLabel("Email", { exact: true }).fill(revokedEmail);
    await page.getByRole("button", { name: "Create invitation" }).click();
    const revokedUrl = await page.getByLabel("Secure invitation URL").inputValue();
    await page.reload();
    const inviteRow = page.getByRole("row").filter({ hasText: revokedEmail });
    page.once("dialog", (dialog) => dialog.accept());
    await inviteRow.getByRole("button", { name: "Revoke" }).click();
    await employee.goto(revokedUrl);
    await expect(employee.getByRole("heading", { name: "Invitation unavailable" })).toBeVisible();
    await employeeContext.close();
  });
});
