import { expect, test, type Page } from "@playwright/test";

const email = process.env.E2E_EMAIL;
const password = process.env.E2E_PASSWORD;

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email!);
  await page.getByLabel("Password").fill(password!);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL("/");
}

async function expectNoPageOverflow(page: Page) {
  const dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    document: document.documentElement.scrollWidth,
    body: document.body.scrollWidth
  }));

  expect(dimensions.document).toBeLessThanOrEqual(dimensions.viewport + 1);
  expect(dimensions.body).toBeLessThanOrEqual(dimensions.viewport + 1);
}

test("core newsroom screens remain usable at the supported phone and tablet widths", async ({
  page
}, testInfo) => {
  test.skip(
    testInfo.project.name !== "chromium",
    "Exact responsive-width coverage runs once in the desktop Chromium project."
  );
  test.skip(
    !email || !password,
    "Set E2E_EMAIL and E2E_PASSWORD to exercise authenticated responsive screens."
  );

  await signIn(page);

  for (const width of [360, 390, 430, 768]) {
    await page.setViewportSize({ width, height: 900 });

    for (const path of ["/", "/videos", "/settings", "/system/health"]) {
      await page.goto(path);
      await expect(page.getByRole("main")).toBeVisible();
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expectNoPageOverflow(page);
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
  await drawer.getByRole("link", { name: "Video explorer" }).click();
  await expect(page).toHaveURL(/\/videos$/);
  await expect(page.getByRole("button", { name: "Open navigation" })).toBeVisible();

  await expect(page.getByRole("searchbox")).toBeVisible();
  await expect(page.getByRole("button", { name: /More filters/ })).toBeVisible();
  await expect(
    page.getByText("Swipe horizontally to view more columns", { exact: true }).first()
  ).toBeVisible();

  const tableRegion = page.getByRole("region", { name: "Video Explorer results" });
  await expect(tableRegion).toBeVisible();
  const scrollability = await tableRegion.evaluate((element) => ({
    clientWidth: element.clientWidth,
    scrollWidth: element.scrollWidth
  }));
  expect(scrollability.scrollWidth).toBeGreaterThan(scrollability.clientWidth);
  await expectNoPageOverflow(page);
});
