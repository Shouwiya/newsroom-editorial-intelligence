import { expect, test, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";

const email = process.env.E2E_EMAIL;
const password = process.env.E2E_PASSWORD;
const themeStorageKey = "nei-color-theme";
const reviewDirectory = resolve(__dirname, "../../../artifacts/ui-review/approval-readiness");

const productRoutes = [
  "/",
  "/competitors",
  "/videos",
  "/programs",
  "/reports",
  "/reviews",
  "/system/health",
  "/system/cost",
  "/data-quality",
  "/team",
  "/settings",
  "/settings/compliance",
  "/onboarding",
  "/topics",
  "/alerts",
  "/recommendations",
  "/actions"
] as const;

const publicRoutes = [
  "/login",
  "/accept-invitation",
  "/privacy",
  "/terms",
  "/data-deletion",
  "/legal/privacy",
  "/legal/terms"
] as const;

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email!);
  await page.getByLabel("Password").fill(password!);
  await page.getByRole("checkbox", { name: /Privacy Notice/ }).check();
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL("/");
}

async function chooseTheme(page: Page, theme: "dark" | "light") {
  await page.evaluate(
    ({ key, value }) => window.localStorage.setItem(key, value),
    { key: themeStorageKey, value: theme }
  );
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
  await expect(page.locator("#nei-newsroom-canvas")).toHaveAttribute("data-theme", theme);
}

async function choosePublicTheme(page: Page, theme: "dark" | "light") {
  await page.evaluate(
    ({ key, value }) => window.localStorage.setItem(key, value),
    { key: themeStorageKey, value: theme }
  );
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
}

async function expectNoPageOverflow(page: Page, context: string) {
  const dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    document: document.documentElement.scrollWidth,
    offenders: [...document.querySelectorAll<HTMLElement>("body *")]
      .filter((element) => {
        if (
          element.closest(
            ".table-scroll, .nei-table-responsive, .today-chart-scroll, .action-board, .nei-sidebar"
          )
        ) {
          return false;
        }
        const bounds = element.getBoundingClientRect();
        return bounds.right > window.innerWidth + 1;
      })
      .slice(0, 8)
      .map((element) => ({
        tag: element.tagName.toLowerCase(),
        className: String(element.className),
        text: element.textContent?.trim().slice(0, 80)
      }))
  }));

  const evidence = `${context}: ${JSON.stringify(dimensions)}`;
  expect(dimensions.document, evidence).toBeLessThanOrEqual(dimensions.viewport + 1);
  expect(dimensions.offenders, evidence).toEqual([]);
}

async function settleVisuals(page: Page) {
  await page.waitForFunction(() => {
    const main = document.getElementById("main-content");
    return Boolean(main?.dataset.motionReady);
  });
  await page.evaluate(async () => {
    await document.fonts.ready;
    const viewportStep = Math.max(window.innerHeight * 0.8, 480);
    const pageBottom = Math.max(
      document.documentElement.scrollHeight,
      document.body.scrollHeight
    );
    for (let position = 0; position < pageBottom; position += viewportStep) {
      window.scrollTo({ top: position, behavior: "auto" });
      await new Promise((resolveStep) => window.setTimeout(resolveStep, 80));
    }
    window.scrollTo({ top: 0, behavior: "auto" });
  });
  await page.waitForFunction(() =>
    [...document.querySelectorAll<HTMLImageElement>(".youtube-attribution__brand img")]
      .every((image) => image.complete && image.naturalWidth > 0)
  );
  await page.waitForTimeout(1_300);
}

async function saveScreenshot(page: Page, filename: string) {
  mkdirSync(reviewDirectory, { recursive: true });
  await page.screenshot({
    path: resolve(reviewDirectory, filename),
    fullPage: true,
    animations: "disabled"
  });
}

test("all authenticated product surfaces remain legible and contained in both themes", async ({
  page
}, testInfo) => {
  test.setTimeout(300_000);
  test.skip(
    testInfo.project.name !== "chromium",
    "The exact appearance matrix runs once in desktop Chromium."
  );
  test.skip(!email || !password, "Authenticated appearance QA requires E2E credentials.");

  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await signIn(page);

  for (const theme of ["dark", "light"] as const) {
    await chooseTheme(page, theme);
    for (const width of [1440, 360]) {
      await page.setViewportSize({ width, height: width === 360 ? 800 : 1000 });
      for (const path of productRoutes) {
        await page.goto(path, { waitUntil: "domcontentloaded" });
        await expect(page.getByRole("main")).toBeVisible();
        await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
        await expect(page.locator("#nei-newsroom-canvas")).toHaveAttribute(
          "data-theme",
          theme
        );
        await expectNoPageOverflow(page, `${path} in ${theme} at ${width}px`);
      }
    }
  }
});

test("public and legal surfaces remain legible and contained in both themes", async ({
  page
}, testInfo) => {
  test.setTimeout(180_000);
  test.skip(
    testInfo.project.name !== "chromium",
    "The exact public appearance matrix runs once in desktop Chromium."
  );

  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/login", { waitUntil: "domcontentloaded" });
  for (const theme of ["dark", "light"] as const) {
    await choosePublicTheme(page, theme);
    for (const width of [1440, 360]) {
      await page.setViewportSize({ width, height: width === 360 ? 800 : 1000 });
      for (const path of publicRoutes) {
        await page.goto(path, { waitUntil: "domcontentloaded" });
        await expect(page.getByRole("main")).toBeVisible();
        await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
        await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
        await expectNoPageOverflow(page, `${path} in ${theme} at ${width}px`);
      }
    }

    await page.setViewportSize({ width: 1440, height: 1000 });
    await page.goto("/login", { waitUntil: "domcontentloaded" });
    await expect(page.getByRole("link", { name: "Privacy", exact: true })).toBeVisible();
    const youtubeLogo = page.getByRole("img", { name: "Developed with YouTube" });
    await expect(youtubeLogo).toBeVisible();
    await expect.poll(
      () => youtubeLogo.evaluate((image: HTMLImageElement) => image.complete && image.naturalWidth > 0),
      { message: "The official Developed with YouTube artwork should finish loading." }
    ).toBe(true);
    await saveScreenshot(page, `login-1440-${theme}.png`);
  }
});

test("representative analytical and settings surfaces render at approval review sizes", async ({
  page
}, testInfo) => {
  test.setTimeout(240_000);
  test.skip(
    testInfo.project.name !== "chromium",
    "Approval screenshots run once in desktop Chromium."
  );
  test.skip(!email || !password, "Authenticated appearance QA requires E2E credentials.");

  await page.setViewportSize({ width: 1440, height: 1000 });
  await signIn(page);

  for (const theme of ["dark", "light"] as const) {
    await chooseTheme(page, theme);
    for (const [path, slug] of [
      ["/", "today"],
      ["/competitors", "competitors"],
      ["/settings", "settings"]
    ] as const) {
      await page.goto(path, { waitUntil: "domcontentloaded" });
      await settleVisuals(page);
      await expectNoPageOverflow(page, `${path} screenshot in ${theme} at 1440px`);
      await saveScreenshot(page, `${slug}-1440-${theme}.png`);
    }
  }

  for (const width of [1200, 768, 360]) {
    await page.setViewportSize({ width, height: width === 360 ? 800 : 1000 });
    await page.goto("/settings", { waitUntil: "domcontentloaded" });
    await settleVisuals(page);
    await expectNoPageOverflow(page, `/settings screenshot in light at ${width}px`);
    await saveScreenshot(page, `settings-${width}-light.png`);
  }
});

test("administrator brand appearance persists into the shell after reload", async ({
  page
}, testInfo) => {
  test.setTimeout(180_000);
  test.skip(
    testInfo.project.name !== "chromium",
    "Tenant appearance persistence runs once in desktop Chromium."
  );
  test.skip(!email || !password, "Authenticated appearance QA requires E2E credentials.");

  const onePixelPng = Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
    "base64"
  );

  await page.setViewportSize({ width: 1440, height: 1000 });
  await signIn(page);
  await page.evaluate((key) => window.localStorage.removeItem(key), themeStorageKey);
  await page.goto("/settings", { waitUntil: "domcontentloaded" });

  const defaultAppearance = page.getByLabel("Default appearance");
  const brandAccent = page.getByLabel("Brand accent");
  const organizationIcon = page.getByLabel("Organization icon");
  await defaultAppearance.selectOption("light");
  await brandAccent.fill("#1267A5");
  await organizationIcon.setInputFiles({
    name: "review-tenant-mark.png",
    mimeType: "image/png",
    buffer: onePixelPng
  });

  let saveResponse = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/settings"
  );
  await page.getByRole("button", { name: "Save settings" }).click();
  expect((await saveResponse).status()).toBeLessThan(400);
  await expect(page.locator(".form-status", { hasText: "Settings saved." })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expect(page.locator("#nei-newsroom-canvas")).toHaveAttribute(
    "data-tenant-accent",
    "custom"
  );
  await expect(page.locator(".nei-org-logo .nei-org-logo-image")).toBeVisible();

  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(defaultAppearance).toHaveValue("light");
  await expect(brandAccent).toHaveValue("#1267a5");
  await expect(page.locator("html")).toHaveAttribute("data-theme-preference", "organization");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expect(page.locator("#nei-newsroom-canvas")).toHaveAttribute(
    "data-tenant-accent",
    "custom"
  );
  await expect(page.locator(".nei-org-logo .nei-org-logo-image")).toBeVisible();
  await expect(page.locator(".nei-avatar-image")).toHaveAttribute(
    "src",
    /^data:image\/png;base64,/u
  );
  await settleVisuals(page);
  await saveScreenshot(page, "settings-tenant-branding-1440-light.png");

  await page.evaluate(
    ({ key, value }) => window.localStorage.setItem(key, value),
    { key: themeStorageKey, value: "dark" }
  );
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.locator("html")).toHaveAttribute("data-theme-preference", "dark");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.evaluate((key) => window.localStorage.removeItem(key), themeStorageKey);
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.locator("html")).toHaveAttribute("data-theme-preference", "organization");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");

  await defaultAppearance.selectOption("dark");
  await brandAccent.fill("#F28C34");
  await page.getByRole("checkbox", { name: "Remove the uploaded organization icon" }).check();
  saveResponse = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/settings"
  );
  await page.getByRole("button", { name: "Save settings" }).click();
  expect((await saveResponse).status()).toBeLessThan(400);
  await expect(page.locator(".form-status", { hasText: "Settings saved." })).toBeVisible();
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(defaultAppearance).toHaveValue("dark");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.locator(".nei-org-logo .nei-org-logo-image")).toHaveCount(0);
});
