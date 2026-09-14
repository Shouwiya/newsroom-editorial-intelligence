import { expect, test, type Page } from "@playwright/test";

const email = process.env.E2E_EMAIL;
const password = process.env.E2E_PASSWORD;

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email!);
  await page.getByLabel("Password").fill(password!);
  await page.getByRole("checkbox", { name: /Privacy Notice/ }).check();
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL("/");
}

async function expectNoPageOverflow(page: Page, context: string) {
  const dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    document: document.documentElement.scrollWidth,
    offenders: [...document.querySelectorAll<HTMLElement>("body *")]
      .filter((element) => {
        if (element.closest(".table-scroll, .nei-table-responsive, .today-chart-scroll")) return false;
        const bounds = element.getBoundingClientRect();
        return bounds.right > window.innerWidth + 1;
      })
      .slice(0, 5)
      .map((element) => ({
        tag: element.tagName.toLowerCase(),
        className: element.className,
        text: element.textContent?.trim().slice(0, 80)
      }))
  }));

  const evidence = `${context}: ${JSON.stringify(dimensions.offenders)}`;
  expect(dimensions.document, evidence).toBeLessThanOrEqual(dimensions.viewport + 1);
  expect(dimensions.offenders, evidence).toEqual([]);
}

async function expectTooltipWithinViewport(page: Page, label: string | RegExp) {
  const tooltip = page.getByRole("tooltip", { name: label });
  await expect(tooltip).toBeVisible();
  const bounds = await tooltip.boundingBox();
  const viewport = page.viewportSize();
  expect(bounds).not.toBeNull();
  expect(viewport).not.toBeNull();
  expect(bounds!.x).toBeGreaterThanOrEqual(0);
  expect(bounds!.y).toBeGreaterThanOrEqual(0);
  expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(viewport!.width);
  expect(bounds!.y + bounds!.height).toBeLessThanOrEqual(viewport!.height);
}

test("core newsroom screens remain usable at the supported phone and tablet widths", async ({
  page
}, testInfo) => {
  test.setTimeout(120_000);
  test.skip(
    testInfo.project.name !== "chromium",
    "Exact responsive-width coverage runs once in the desktop Chromium project."
  );
  test.skip(
    !email || !password,
    "Set E2E_EMAIL and E2E_PASSWORD to exercise authenticated responsive screens."
  );

  await signIn(page);

  for (const width of [360, 390, 430, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });

    for (const path of [
      "/",
      "/videos",
      "/competitors",
      "/programs",
      "/reviews",
      "/settings",
      "/system/health",
      "/reports"
    ]) {
      await page.goto(path);
      await expect(page.getByRole("main")).toBeVisible();
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expectNoPageOverflow(page, `${path} at ${width}px`);
    }
  }
});

test("mobile navigation, filters, and wide data remain touch-accessible", async ({
  page
}, testInfo) => {
  test.skip(
    testInfo.project.name !== "chromium",
    "The focused mobile interaction check runs once in the desktop Chromium project."
  );
  test.skip(
    !email || !password,
    "Set E2E_EMAIL and E2E_PASSWORD to exercise authenticated responsive screens."
  );

  await page.setViewportSize({ width: 360, height: 800 });
  await signIn(page);

  const menu = page.getByRole("button", { name: "Open navigation" });
  await expect(menu).toBeVisible();
  await menu.click();
  const drawer = page.getByRole("dialog", { name: "Primary" });
  await expect(drawer).toBeVisible();
  await drawer.getByRole("link", { name: "Video Explorer" }).click();
  await expect(page).toHaveURL(/\/videos$/);
  await expect(page.getByRole("button", { name: "Open navigation" })).toBeVisible();

  await expect(page.getByRole("searchbox")).toBeVisible();
  await expect(page.getByRole("button", { name: /More filters/ })).toBeVisible();
  await expect(
    page.getByText("Swipe horizontally to view more columns", { exact: true }).first()
  ).toBeHidden();

  await page.getByRole("button", { name: "Table", exact: true }).click();
  const tableRegion = page.getByRole("region", { name: "Video Explorer results" });
  await expect(tableRegion).toBeVisible();
  const scrollability = await tableRegion.evaluate((element) => ({
    clientWidth: element.clientWidth,
    scrollWidth: element.scrollWidth
  }));
  expect(scrollability.scrollWidth).toBeLessThanOrEqual(scrollability.clientWidth + 1);
  await expect(page.locator(".data-table--video-explorer tbody tr").first()).toBeVisible();
  await expect(
    page.locator('.data-table--video-explorer td[data-label="Current views"]').first()
  ).toBeVisible();
  for (const control of [menu, page.getByRole("button", { name: /More filters/ })]) {
    const size = await control.boundingBox();
    expect(size?.width ?? 0).toBeGreaterThanOrEqual(44);
    expect(size?.height ?? 0).toBeGreaterThanOrEqual(44);
  }
  await expectNoPageOverflow(page, "/videos interaction at 360px");

  await page.locator(".data-table--video-explorer tbody .video-cell").first().click();
  await expect(page).toHaveURL(/\/videos\/.+/);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("link", { name: /Back to Video Explorer results/ })).toBeVisible();
  await expectNoPageOverflow(page, "/videos/[id] at 360px");
});

test("Video Explorer metric help stays inside every supported viewport", async ({
  page
}, testInfo) => {
  test.setTimeout(120_000);
  test.skip(
    testInfo.project.name !== "chromium",
    "Exact tooltip collision coverage runs once in the desktop Chromium project."
  );
  test.skip(
    !email || !password,
    "Set E2E_EMAIL and E2E_PASSWORD to exercise authenticated responsive screens."
  );

  await signIn(page);
  for (const width of [360, 390, 430, 768, 1440]) {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/videos");
    const help = page.getByRole("button", { name: "About Video Explorer metrics" });
    await help.click();
    await expectTooltipWithinViewport(
      page,
      /Views are public lifetime totals.*stored observations/
    );
    await page.keyboard.press("Escape");
  }

  await page.setViewportSize({ width: 1440, height: 800 });
  await page.goto("/videos");
  await page.getByRole("button", { name: "Table", exact: true }).click();
  await page.getByRole("button", { name: "Columns" }).click();
  await page.getByRole("checkbox", { name: "Comments" }).check();
  await page.getByRole("button", { name: "Columns" }).click();
  const tableRegion = page.getByRole("region", { name: "Video Explorer results" });
  await tableRegion.evaluate((element) => {
    element.scrollLeft = element.scrollWidth;
  });
  const rightEdgeHelp = page.getByRole("button", { name: "About Comments" });
  await rightEdgeHelp.click();
  await expectTooltipWithinViewport(
    page,
    /Latest publicly available lifetime comment count/
  );
});
