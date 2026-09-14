import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";

test("Video Explorer workspace supports both presentations, themes and viewport sizes", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "chromium", "Exact viewport sizes are exercised in desktop Chromium.");
  test.skip(!process.env.E2E_EMAIL || !process.env.E2E_PASSWORD, "Requires a disposable authenticated runtime.");
  test.setTimeout(180_000);
  const directory = resolve(__dirname, "../../../artifacts/ui-review/video-explorer");
  mkdirSync(directory, { recursive: true });
  await page.goto("/login");
  await page.getByLabel("Email").fill(process.env.E2E_EMAIL!);
  await page.getByLabel("Password").fill(process.env.E2E_PASSWORD!);
  await page.getByRole("checkbox", { name: /Privacy Notice/ }).check();
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL("/");
  await page.goto("/videos?window=48h&limit=25");
  await expect(page.getByRole("button", { name: "Gallery", exact: true })).toHaveAttribute("aria-pressed", "true");
  await page.setViewportSize({ width: 1440, height: 1000 });
  const card = page.locator(".video-gallery-card").first();
  await card.hover();
  await expect.poll(() => card.evaluate((element) => getComputedStyle(element, "::before").opacity)).toBe("1");
  expect(await card.evaluate((element) => getComputedStyle(element, "::before").backgroundImage)).toContain("linear-gradient");
  await expect.poll(() => card.evaluate((element) => getComputedStyle(element).transform)).not.toBe("none");
  await page.screenshot({ path: resolve(directory, "gallery-hover.png") });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect.poll(() => card.evaluate((element) => getComputedStyle(element).transform)).toBe("none");
  expect(await card.locator(".video-gallery-card__image").evaluate((element) => getComputedStyle(element, "::after").animationName)).toBe("none");
  await page.emulateMedia({ reducedMotion: "no-preference" });
  for (const theme of ["dark", "light"] as const) {
    await page.evaluate((value) => localStorage.setItem("nei-color-theme", value), theme);
    await page.reload();
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    for (const width of [1440, 768, 360]) {
      await page.setViewportSize({ width, height: 1000 });
      await expect(page.getByRole("heading", { name: "Publication workspace" })).toBeVisible();
      for (const mode of ["Table", "Gallery"] as const) {
        await page.getByRole("button", { name: mode, exact: true }).click();
        await expect(page.getByRole("button", { name: mode, exact: true })).toHaveAttribute("aria-pressed", "true");
        if (mode === "Gallery") await expect(page.locator(".video-gallery-card").first()).toBeVisible();
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
        await page.waitForFunction(() => Boolean(document.getElementById("main-content")?.dataset.motionReady));
        await page.evaluate(async () => {
          await document.fonts.ready;
          for (let position = 0; position < document.documentElement.scrollHeight; position += Math.max(innerHeight * .8, 480)) {
            scrollTo({ top: position, behavior: "instant" });
            await new Promise((resolveStep) => setTimeout(resolveStep, 80));
          }
          scrollTo({ top: 0, behavior: "instant" });
        });
        await page.waitForTimeout(1300);
        await page.screenshot({ path: resolve(directory, `videos-${width}-${theme}-${mode.toLowerCase()}.png`), fullPage: true, animations: "disabled" });
      }
      await page.getByRole("button", { name: /More filters/ }).click();
      await expect(page.getByRole("combobox", { name: "Rows per page" })).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
      await page.getByRole("button", { name: /More filters/ }).click();
    }
  }
  await page.getByRole("region", { name: "Video Explorer gallery" }).getByRole("link").first().click();
  await expect(page).toHaveURL(/\/videos\/[^?]+\?return_to=/);
});
