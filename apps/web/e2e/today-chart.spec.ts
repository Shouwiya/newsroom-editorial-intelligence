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
  await expect(page.getByRole("heading", { name: "Today", level: 1 })).toBeVisible();
}

test("Today chart supports stable pointer, selection, keyboard, and mode interactions", async ({
  page
}, testInfo) => {
  test.skip(
    testInfo.project.name !== "chromium",
    "The complete chart interaction matrix runs once in desktop Chromium."
  );
  test.skip(!email || !password, "Authenticated chart coverage requires the isolated E2E runtime.");

  const pageErrors: Error[] = [];
  let comparisonRequests = 0;
  page.on("pageerror", (error) => pageErrors.push(error));
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (url.pathname.endsWith("/dashboard/today-v2") && url.searchParams.has("channel_id")) {
      comparisonRequests += 1;
    }
  });

  await signIn(page);
  const chart = page.getByRole("region", { name: "View movement chart" });
  const svg = chart.getByRole("img", { name: /View movement across/ });
  await expect(chart.locator(".nei-chart-point").first()).toBeVisible({ timeout: 10_000 });
  await expect(page.locator(".nei-chart-total span")).toHaveText("selected window");

  await svg.scrollIntoViewIfNeeded();
  const bounds = await svg.boundingBox();
  expect(bounds).not.toBeNull();
  for (const position of [0.15, 0.5, 0.85]) {
    await page.mouse.move(bounds!.x + bounds!.width * position, bounds!.y + bounds!.height * 0.5);
    await expect(chart.getByRole("tooltip")).toContainText("views added");
  }
  await page.mouse.move(bounds!.x, Math.max(0, bounds!.y - 12));
  await expect(chart.getByRole("tooltip")).toBeHidden();

  const selectableBucket = chart
    .getByRole("button", { name: /View movement, .*: (?!unavailable)/ })
    .first();
  await selectableBucket.click();
  await expect(selectableBucket).toHaveAttribute("aria-pressed", "true");
  await expect(chart.getByText("Selected bucket")).toBeAttached();
  await selectableBucket.click();
  await expect(selectableBucket).toHaveAttribute("aria-pressed", "true");
  await selectableBucket.press("Enter");
  await selectableBucket.press("Space");
  await expect(selectableBucket).toHaveAttribute("aria-pressed", "true");

  const seriesSelector = page.getByLabel("Visible monitored networks");
  const seriesButtons = seriesSelector.getByRole("button");
  const seriesCount = await seriesButtons.count();
  expect(seriesCount).toBeGreaterThan(1);
  await seriesButtons.nth(1).click();
  await expect(seriesButtons.nth(1)).toHaveAttribute("aria-pressed", "false");
  await seriesButtons.nth(1).click();
  await expect(seriesButtons.nth(1)).toHaveAttribute("aria-pressed", "true");

  await page.getByRole("button", { name: "Upload activity" }).click();
  const uploadChart = page.getByRole("region", { name: "Upload activity chart" });
  await expect(uploadChart.getByRole("img", { name: /Uploads published across/ })).toBeVisible();
  await page.getByRole("button", { name: "View movement" }).click();
  await expect(page.getByRole("region", { name: "View movement chart" })).toBeVisible();

  for (const viewport of [
    { width: 768, height: 900 },
    { width: 390, height: 844 }
  ]) {
    await page.setViewportSize(viewport);
    const responsiveChart = page.getByRole("region", { name: "View movement chart" });
    const responsiveSvg = responsiveChart.getByRole("img", { name: /View movement across/ });
    await responsiveSvg.scrollIntoViewIfNeeded();
    const responsiveBounds = await responsiveSvg.boundingBox();
    expect(responsiveBounds).not.toBeNull();

    for (const position of [0.15, 0.5, 0.85]) {
      await page.mouse.move(
        responsiveBounds!.x + responsiveBounds!.width * position,
        responsiveBounds!.y + responsiveBounds!.height * 0.5
      );
      const tooltip = responsiveChart.getByRole("tooltip");
      await expect(tooltip).toContainText("views added");
      const tooltipBounds = await tooltip.boundingBox();
      expect(tooltipBounds).not.toBeNull();
      expect(tooltipBounds!.x).toBeGreaterThanOrEqual(0);
      expect(tooltipBounds!.x + tooltipBounds!.width).toBeLessThanOrEqual(viewport.width);
    }

    await page.mouse.move(responsiveBounds!.x, Math.max(0, responsiveBounds!.y - 12));
    await expect(responsiveChart.getByRole("tooltip")).toBeHidden();
    const responsiveBucket = responsiveChart
      .getByRole("button", { name: /View movement, .*: (?!unavailable)/ })
      .first();
    await responsiveBucket.click();
    await expect(responsiveBucket).toHaveAttribute("aria-pressed", "true");
  }

  expect(comparisonRequests).toBeLessThanOrEqual(seriesCount);
  expect(pageErrors.filter((error) => error.name === "AbortError")).toEqual([]);
});
