import { expect, test } from "@playwright/test";

test("Today and Competitors hydrate and dispose requests without runtime errors", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "chromium", "Desktop navigation lifecycle regression");
  test.skip(!process.env.E2E_EMAIL || !process.env.E2E_PASSWORD, "Requires disposable authenticated runtime");
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error" && /hydrat|AbortError|disposed/i.test(message.text())) errors.push(message.text());
  });
  await page.goto("/login");
  await page.getByLabel("Email").fill(process.env.E2E_EMAIL!);
  await page.getByLabel("Password").fill(process.env.E2E_PASSWORD!);
  await page.getByRole("checkbox", { name: /Privacy Notice/ }).check();
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL("/");
  for (let index = 0; index < 3; index++) {
    await page.getByRole("link", { name: "Competitors", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Competitive board", exact: true })).toBeVisible();
    await page.reload();
    await expect(page.locator("#main-content")).toHaveAttribute("data-motion-ready", /true|reduced/);
    await page.getByRole("link", { name: "Today", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Today", exact: true })).toBeVisible();
  }
  expect(errors).toEqual([]);
});
