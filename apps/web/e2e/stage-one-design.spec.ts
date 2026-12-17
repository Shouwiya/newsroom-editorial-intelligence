import { expect, test } from "@playwright/test";
import { resolve } from "node:path";

test("Signal shell and Today are readable across desktop, tablet, phone, and both themes", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "chromium", "Exact viewports are exercised in this desktop-browser test.");
  test.setTimeout(180_000);
  const runtimeErrors: string[] = [];
  page.on("pageerror", (error) => runtimeErrors.push(error.message));
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/login");
  await page.getByLabel("Email").fill(process.env.E2E_EMAIL!);
  await page.getByLabel("Password").fill(process.env.E2E_PASSWORD!);
  await page.getByRole("checkbox", { name: /Privacy Notice/ }).check();
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Today", exact: true })).toBeVisible();

  for (const width of [1440, 1200, 768, 360]) {
    await page.setViewportSize({ width, height: width === 768 ? 1024 : 1000 });
    for (const theme of ["dark", "light"]) {
      const currentTheme = await page.locator("html").getAttribute("data-theme");
      if (currentTheme !== theme) await page.getByRole("button", { name: `Switch to ${theme} mode` }).click();
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      await expect(page.getByRole("region", { name: "Activity over time" })).toBeVisible();
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
      const band = page.getByTestId("today-summary");
      await expect(band.locator("[data-metric]")).toHaveCount(4);
      await expect.poll(() => band.evaluate((element) => getComputedStyle(element).gridTemplateColumns.split(/\s+/).length)).toBe(width > 650 && width <= 1190 ? 4 : 2);
      await expect(page.getByLabel("Time range")).toBeVisible();
      await expect(page.locator(".nei-org-context b")).toBeVisible();
      if (width > 1190) {
        const summary = (await band.boundingBox())!;
        const chart = (await page.getByRole("region", { name: "Activity over time" }).boundingBox())!;
        const uploads = (await page.getByRole("region", { name: "Recent public uploads" }).boundingBox())!;
        const feed = (await page.getByRole("complementary", { name: "Newsroom activity timeline" }).boundingBox())!;
        expect(chart.x).toBeGreaterThan(summary.x + summary.width);
        expect(chart.width).toBeGreaterThan(summary.width * 1.5);
        expect(feed.x).toBeGreaterThan(uploads.x + uploads.width);
        expect(uploads.width).toBeGreaterThan(feed.width * 1.5);
      }
      const textContrast = await page.locator(".nei-org-context b").evaluate((element) => {
        const canvas = document.createElement("canvas");
        canvas.width = canvas.height = 1;
        const context = canvas.getContext("2d")!;
        const luminance = (color: string) => {
          context.fillStyle = color;
          context.fillRect(0, 0, 1, 1);
          const rgb = context.getImageData(0, 0, 1, 1).data;
          const linear = Array.from(rgb).slice(0, 3).map((value) => {
            const channel = value / 255;
            return channel <= .04045 ? channel / 12.92 : ((channel + .055) / 1.055) ** 2.4;
          });
          const [red = 0, green = 0, blue = 0] = linear;
          return red * .2126 + green * .7152 + blue * .0722;
        };
        const foreground = luminance(getComputedStyle(element).color);
        const background = luminance(getComputedStyle(document.querySelector(".nei-topbar")!).backgroundColor);
        const organizationRatio = (Math.max(foreground, background) + .05) / (Math.min(foreground, background) + .05);
        const axis = document.querySelector(".nei-chart-axis")!;
        const chart = document.querySelector('section[aria-labelledby="nei-workspace-title"]')!;
        const axisForeground = luminance(getComputedStyle(axis).fill);
        const chartBackground = luminance(getComputedStyle(chart).backgroundColor);
        const axisRatio = (Math.max(axisForeground, chartBackground) + .05) / (Math.min(axisForeground, chartBackground) + .05);
        return Math.min(organizationRatio, axisRatio);
      });
      expect(textContrast).toBeGreaterThanOrEqual(4.5);
      await expect(page.locator(".nei-chart-axis").first()).toHaveCSS("stroke", "none");
      expect(await page.getByLabel("Time range").evaluate((element) => element.getBoundingClientRect().height)).toBeGreaterThanOrEqual(44);
      const firstCard = page.getByTestId("today-upload-cards").getByRole("article").first();
      await expect(firstCard).toBeVisible();
      await expect(firstCard.getByText("Views", { exact: true })).toBeVisible();
      await expect(firstCard.getByRole("link", { name: /^Open .* on YouTube$/ })).toBeVisible();
      await page.screenshot({ path: resolve(__dirname, `../../../artifacts/ui-review/today-studio-${width}-${theme}.png`), fullPage: true });
      if (width === 1440 || width === 360) {
        await page.screenshot({ path: resolve(__dirname, `../../../artifacts/ui-review/today-studio-${width}-${theme}-viewport.png`) });
      }
    }
    if (width <= 900) {
      await page.getByRole("button", { name: "Open navigation" }).click();
      await expect(page.getByRole("dialog", { name: "Primary" })).toBeVisible();
      await expect(page.getByRole("link", { name: "Organization Settings" })).toBeVisible();
      await page.keyboard.press("Escape");
      await expect(page.getByRole("button", { name: "Open navigation" })).toBeFocused();
    }
  }

  await page.getByRole("button", { name: "Table", exact: true }).click();
  await expect(page.getByRole("table", { name: "Recent public upload evidence" })).toBeVisible();
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
  await page.getByRole("button", { name: "Cards", exact: true }).click();
  await page.getByRole("searchbox", { name: "Search videos" }).fill("no-matching-upload-for-layout-check");
  await expect(page.getByText("No uploads match the current evidence filter.")).toBeVisible();
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
  await page.getByRole("searchbox", { name: "Search videos" }).clear();
  await page.setViewportSize({ width: 844, height: 390 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("link", { name: "Organization Settings" }).scrollIntoViewIfNeeded();
  await expect(page.getByRole("link", { name: "Organization Settings" })).toBeInViewport();
  await page.keyboard.press("Escape");

  await page.getByRole("button", { name: "Upload activity", exact: true }).click();
  await expect(page.getByText("Raw public uploads by publication interval")).toBeVisible();
  await page.getByRole("button", { name: "View movement", exact: true }).click();
  await expect(page.getByText("Views added between stored observations")).toBeVisible();
  await page.getByLabel("Time range").selectOption("6h");
  await expect(page).toHaveURL(/window=6h/);
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expect(page.locator("#nei-newsroom-canvas")).toHaveAttribute("data-theme", "light");
  await page.setViewportSize({ width: 360, height: 1000 });
  await page.getByLabel("Evidence freshness").selectOption("attention");
  await expect(page).toHaveURL(/freshness=attention/);
  await expect(page.getByText("No comparable view movement in this scope")).toBeVisible();
  await expect(page.getByText("No uploads match the current evidence filter.")).toBeVisible();
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
  await page.screenshot({ path: resolve(__dirname, "../../../artifacts/ui-review/today-studio-360-light-empty.png"), fullPage: true });
  expect(runtimeErrors).toEqual([]);
});
