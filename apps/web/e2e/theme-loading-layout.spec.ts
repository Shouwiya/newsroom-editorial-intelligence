import { expect, test } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";

test("light theme survives scope navigation and chart fills resized workspace", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "chromium", "Explicit desktop and mobile viewport matrix");
  test.skip(!process.env.E2E_EMAIL || !process.env.E2E_PASSWORD, "Disposable authenticated runtime required");
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.addInitScript(() => localStorage.setItem("nei-color-theme", "light"));
  await page.goto("/login");
  await page.getByLabel("Email").fill(process.env.E2E_EMAIL!);
  await page.getByLabel("Password").fill(process.env.E2E_PASSWORD!);
  await page.getByRole("checkbox", { name: /Privacy Notice/ }).check();
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL("/");
  const canvas = page.locator("#nei-newsroom-canvas");
  const surface = canvas.locator(".nei-app");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  // Capture the settled theme, not an intermediate colour from the login transition.
  await surface.evaluate(async (element) => {
    await Promise.all(element.getAnimations().map((animation) => animation.finished.catch(() => {})));
  });
  const lightBackground = await surface.evaluate((element) => getComputedStyle(element).backgroundColor);
  expect(lightBackground).not.toBe("rgba(0, 0, 0, 0)");
  // A remounted shell may still carry its server default before its effect runs.
  await canvas.evaluate((element) => element.setAttribute("data-theme", "dark"));
  await expect(surface).toHaveCSS("background-color", lightBackground);
  await page.getByLabel("Time range", { exact: true }).selectOption("24h");
  await expect(page).toHaveURL(/window=24h/);
  await page.waitForLoadState("networkidle");
  await expect(surface).toHaveCSS("background-color", lightBackground);
  await page.getByRole("button", { name: "Upload activity", exact: true }).click();
  await expect(page.getByRole("region", { name: "Upload activity chart" })).toBeVisible();
  const directory = resolve("../../artifacts/ui-review/theme-layout");
  await mkdir(directory, { recursive: true });
  for (const width of [2549, 1440, 768, 360]) {
    await page.setViewportSize({ width, height: 1000 });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    const chart = page.locator(".nei-chart-canvas > svg");
    await expect.poll(() => chart.evaluate((element) => {
      const svg = element as SVGSVGElement;
      return Math.abs(svg.viewBox.baseVal.width - svg.getBoundingClientRect().width);
    })).toBeLessThan(3);
    await expect(page.getByRole("region", { name: "Upload activity chart" })).toBeVisible();
    await page.waitForTimeout(1400); // Capture the settled state, after entrance animations.
    await page.screenshot({ path: resolve(directory, `today-${width}-light.png`), fullPage: true });
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.getByRole("button", { name: "Switch to dark mode", exact: true }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(surface).not.toHaveCSS("background-color", lightBackground);
  await page.screenshot({ path: resolve(directory, "today-1440-dark.png"), fullPage: true });
  expect(errors).toEqual([]);
});
