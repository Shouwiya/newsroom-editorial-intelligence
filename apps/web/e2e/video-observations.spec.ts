import { expect, test } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";

test("video check ledger filters, paginates and fits both themes", async ({ page }, info) => {
  test.setTimeout(120_000);
  test.skip(info.project.name !== "chromium", "Explicit viewport matrix");
  test.skip(!process.env.E2E_EMAIL || !process.env.E2E_PASSWORD, "Disposable login required");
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
  await expect(page.getByRole("heading", { name: "Today", exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Collection Health", exact: true }).click();
  await page.getByRole("link", { name: "Video check history", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Video check history" })).toBeVisible();
  const rows = page.locator(".data-table tbody tr");
  await expect(rows.first()).toBeVisible();
  const channel = page.getByRole("combobox", { name: "Channel", exact: true });
  await expect(channel).toBeVisible();
  const names = await channel.locator("option").allTextContents();
  expect(names.length).toBeGreaterThan(2);
  await channel.selectOption({ index: 1 });
  await page.getByRole("button", { name: "Apply", exact: true }).click();
  await expect(rows.first()).toContainText(names[1]!);
  await page.getByLabel("Search videos").fill("no-video-can-match-this-query-1299");
  await page.getByRole("button", { name: "Apply", exact: true }).click();
  await expect(page.getByText("No videos match this scope.", { exact: false })).toBeVisible();
  await page.getByRole("link", { name: "Clear filters" }).click();
  await expect(channel).toHaveValue("");
  await expect(rows.first()).not.toContainText("No videos match");
  const next = page.getByRole("link", { name: "Next", exact: true });
  if (await next.count()) {
    await next.click();
    await expect(page.getByText("Page 2", { exact: true })).toBeVisible();
    await page.getByRole("link", { name: "Previous", exact: true }).click();
  }
  const screenshots = resolve("../../artifacts/ui-review/video-observations");
  await mkdir(screenshots, { recursive: true });
  for (const theme of ["light", "dark"]) {
    if (await page.locator("html").getAttribute("data-theme") !== theme) {
      await page.getByRole("button", { name: `Switch to ${theme} mode`, exact: true }).click();
    }
    for (const width of [1440, 768, 360]) {
      await page.setViewportSize({ width, height: 1000 });
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      await expect(page.getByRole("region", { name: "Video observation ledger" })).toBeVisible();
      await page.screenshot({ path: resolve(screenshots, `ledger-${width}-${theme}.png`), fullPage: true });
    }
  }
  expect(errors).toEqual([]);
});

test("read-only account sees the ledger without collection controls", async ({ page }, info) => {
  test.skip(info.project.name !== "chromium", "Role behavior does not vary by viewport");
  test.skip(process.env.E2E_EMAIL !== "admin@demo.gnn.local", "Known disposable fixture accounts only");
  await page.goto("/login");
  await page.getByLabel("Email").fill("executive@demo.gnn.local");
  await page.getByLabel("Password").fill("DemoPassword!123");
  await page.getByRole("checkbox", { name: /Privacy Notice/ }).check();
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Today", exact: true })).toBeVisible();
  await page.goto("/system/observations");
  await expect(page.getByRole("region", { name: "Video observation ledger" })).toBeVisible();
  await expect(page.getByText("Your role can inspect evidence but cannot request collection.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Start timed rechecks" })).toHaveCount(0);
});
