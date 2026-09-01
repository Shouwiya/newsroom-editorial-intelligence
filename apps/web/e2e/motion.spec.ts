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

test("newsroom entrance motion runs once and respects reduced motion", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "chromium", "The motion lifecycle runs once in desktop Chromium.");
  test.skip(!email || !password, "Authenticated motion coverage requires the isolated E2E runtime.");

  await page.emulateMedia({ reducedMotion: "no-preference" });
  await signIn(page);

  await expect(page.locator("#main-content")).toHaveAttribute("data-motion-ready", "true");
  await expect
    .poll(() =>
      page.evaluate(() => {
        const heading = document.querySelector<HTMLElement>(".nei-page-head");
        const staggeredMetric = document.querySelector<HTMLElement>(".nei-metric-band > *:nth-child(2)");
        const names = (element: HTMLElement | null) =>
          element?.getAnimations().map((animation) => (animation as CSSAnimation).animationName) ?? [];
        return {
          heading: names(heading),
          staggeredMetric: names(staggeredMetric)
        };
      })
    )
    .toEqual({
      heading: expect.arrayContaining(["nei-motion-reveal"]),
      staggeredMetric: expect.arrayContaining(["nei-motion-stagger"])
    });

  const movementLines = page.locator(".nei-chart-line");
  if (await movementLines.count()) {
    await expect
      .poll(() =>
        movementLines.first().evaluate((element) =>
          element.getAnimations().map((animation) => (animation as CSSAnimation).animationName)
        )
      )
      .toContain("nei-motion-line-sweep");
  } else {
    await expect(page.getByText("Stored evidence gap")).toBeVisible();
    await expect(page.locator(".nei-chart-point.is-after-gap").first()).toBeVisible();
  }
  const evidenceGap = page.locator(".nei-chart-evidence-gap").first();
  if (await evidenceGap.count()) {
    await expect
      .poll(() =>
        evidenceGap.evaluate((element) =>
          element.getAnimations().map((animation) => (animation as CSSAnimation).animationName)
        )
      )
      .toContain("nei-motion-gap-rise-bloom");
    const chartBox = await page.locator(".nei-chart-canvas > svg").boundingBox();
    const noticeBox = await page.getByText("Stored evidence gap").boundingBox();
    const chartRegionBox = await page.locator(".nei-chart-region").boundingBox();
    expect(chartBox).not.toBeNull();
    expect(noticeBox).not.toBeNull();
    expect(chartRegionBox).not.toBeNull();
    expect(noticeBox!.y).toBeGreaterThanOrEqual(chartBox!.y + chartBox!.height);
    expect(noticeBox!.y + noticeBox!.height).toBeLessThanOrEqual(chartRegionBox!.y + chartRegionBox!.height);
  }

  const movementChart = page.locator(".nei-chart-canvas > svg").first();
  const movementChartBox = await movementChart.boundingBox();
  expect(movementChartBox).not.toBeNull();
  await page.locator(".nei-chart-bucket").last().focus();
  const hoverTooltip = page.getByRole("tooltip");
  await expect(hoverTooltip).toBeVisible();
  const guideX = Number(await page.locator(".nei-chart-guide").getAttribute("x1"));
  const tooltipBox = await hoverTooltip.boundingBox();
  expect(tooltipBox).not.toBeNull();
  if (guideX > 480) {
    await expect(hoverTooltip).toHaveClass(/is-docked-left/);
    expect(tooltipBox!.x + tooltipBox!.width).toBeLessThan(movementChartBox!.x + movementChartBox!.width * 0.58);
  } else {
    await expect(hoverTooltip).toHaveClass(/is-docked-right/);
    expect(tooltipBox!.x).toBeGreaterThan(movementChartBox!.x + movementChartBox!.width * 0.42);
  }
  if (await evidenceGap.count()) {
    await evidenceGap.evaluate(async (element) => {
      await Promise.all(element.getAnimations().map((animation) => animation.finished.catch(() => undefined)));
    });
  }
  const darkModeButton = page.getByRole("button", { name: "Dark mode" });
  if (await darkModeButton.isVisible()) await darkModeButton.click();
  await page.locator(".nei-chart-region").screenshot({
    path: "../../artifacts/ui-review/today-evidence-gap-final.png"
  });
  await page.setViewportSize({ width: 360, height: 800 });
  await page.locator(".nei-chart-foot").scrollIntoViewIfNeeded();
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth))
    .toBe(true);
  const mobileChartBox = await page.locator(".nei-chart-canvas > svg").boundingBox();
  const mobileNoticeBox = await page.getByText("Stored evidence gap").boundingBox();
  expect(mobileChartBox).not.toBeNull();
  expect(mobileNoticeBox).not.toBeNull();
  expect(mobileNoticeBox!.y).toBeGreaterThanOrEqual(mobileChartBox!.y + mobileChartBox!.height);
  await page.locator(".nei-chart-region").screenshot({
    path: "../../artifacts/ui-review/today-evidence-gap-mobile.png"
  });
  await page.setViewportSize({ width: 1280, height: 720 });
  await expect(page.locator(".nei-page-head")).not.toHaveAttribute("data-motion-state", { timeout: 2_000 });

  await page.getByRole("button", { name: "Upload activity" }).click();
  await expect(page.locator(".nei-upload-bar").first()).toBeVisible();
  await expect
    .poll(() =>
      page.locator(".nei-upload-bar").first().evaluate((element) =>
        element.getAnimations().map((animation) => (animation as CSSAnimation).animationName)
      )
    )
    .toEqual(expect.arrayContaining([expect.stringMatching(/^nei-motion-bar-settle-/)]));

  await page.goto("/competitors");
  await expect(page.getByRole("heading", { name: "Share of observed uploads" })).toBeVisible();
  await expect
    .poll(() =>
      page.locator(".cb-donut-slice").first().evaluate((element) =>
        element.getAnimations().map((animation) => (animation as CSSAnimation).animationName)
      )
    )
    .toContain("cb-motion-donut");
  await expect
    .poll(() =>
      page.locator(".cb-map-events-layer").evaluate((element) =>
        element.getAnimations().map((animation) => (animation as CSSAnimation).animationName)
      )
    )
    .toContain("cb-motion-diagonal-reveal");

  const competitorLanes = page.locator(".cb-lanes");
  await expect(competitorLanes).toHaveAttribute("data-motion-state", "pending");
  await competitorLanes.scrollIntoViewIfNeeded();
  await expect(competitorLanes).toHaveAttribute("data-motion-state", "visible");
  await expect
    .poll(() =>
      competitorLanes.locator('[data-motion-stagger="lanes"] > *').first().evaluate((element) =>
        element.getAnimations().map((animation) => (animation as CSSAnimation).animationName)
      )
    )
    .toContain("nei-motion-stagger");

  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.reload();
  await expect(page.locator("#main-content")).toHaveAttribute("data-motion-ready", "reduced");
  await expect(page.locator(".cb-hero")).not.toHaveAttribute("data-motion-state");
  await expect
    .poll(() => page.locator(".cb-hero").evaluate((element) => element.getAnimations().length))
    .toBe(0);
  await expect
    .poll(() => page.locator(".cb-donut-slice").first().evaluate((element) => element.getAnimations().length))
    .toBe(0);
  await expect
    .poll(() => page.locator(".cb-map-events-layer").evaluate((element) => element.getAnimations().length))
    .toBe(0);
});

test("route loading is structured and animated before data resolves", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "chromium", "The loading boundary is inspected in desktop Chromium.");
  test.skip(!email || !password, "Authenticated loading coverage requires the isolated E2E runtime.");

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await signIn(page);
  const themeButton = page.getByRole("button", { name: "Dark mode" });
  if (await themeButton.isVisible()) await themeButton.click();

  let delayed = false;
  await page.route(/\/competitors(?:\?|$)/, async (route) => {
    if (!delayed && route.request().resourceType() === "fetch") {
      delayed = true;
      await new Promise((resolve) => setTimeout(resolve, 900));
    }
    await route.continue();
  });

  await page.getByRole("link", { name: "Competitors" }).click({ noWaitAfter: true });
  const loader = page.locator(".loading-page");
  await expect(loader).toBeVisible();
  await expect(loader.getByText("Preparing the current view")).toBeVisible();
  await expect(loader.locator(".loading-kpi")).toHaveCount(4);
  await expect(loader.locator(".loading-feed__row")).toHaveCount(5);
  await expect
    .poll(() => loader.evaluate((element) => element.getAnimations({ subtree: true }).length))
    .toBeGreaterThan(0);
  await page.waitForTimeout(260);
  await page.screenshot({
    path: "../../artifacts/ui-review/loading-animated-dark.png",
    fullPage: false
  });

  await expect(page.getByRole("heading", { name: "Competitive board" })).toBeVisible();
});

test("competitive board uses a shared bloom, optional owned loop, and in-place raw leaderboard", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "chromium", "The Competitive Board motion is inspected in desktop Chromium.");
  test.skip(!email || !password, "Authenticated motion coverage requires the isolated E2E runtime.");

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await signIn(page);
  await page.goto("/competitors?window=12h");
  const darkModeButton = page.getByRole("button", { name: "Dark mode" });
  if (await darkModeButton.isVisible()) await darkModeButton.click();

  const fluidLayout = await page.locator(".page-content--fluid").evaluate((element) => {
    const content = element.getBoundingClientRect();
    const main = element.closest("main")?.getBoundingClientRect();
    const board = element.querySelector(".competitive-board-page")?.getBoundingClientRect();
    return {
      contentWidth: content.width,
      mainWidth: main?.width ?? 0,
      boardWidth: board?.width ?? 0
    };
  });
  expect(fluidLayout.contentWidth).toBeGreaterThan(1_150);
  expect(Math.abs(fluidLayout.contentWidth - fluidLayout.mainWidth)).toBeLessThanOrEqual(1);
  expect(Math.abs(fluidLayout.boardWidth - fluidLayout.contentWidth)).toBeLessThanOrEqual(1);

  await expect(page.getByRole("heading", { name: "Share of observed uploads" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Top channels by raw evidence" })).toBeVisible();
  await expect(page.locator(".cb-map-event-bloom")).toHaveCount(0);
  await expect
    .poll(() => page.locator(".cb-map-events-layer").evaluate((element) =>
      element.getAnimations().map((animation) => (animation as CSSAnimation).animationName)
    ))
    .toContain("cb-motion-diagonal-reveal");
  await expect(page.locator(".cb-map-bloom-blur")).toHaveAttribute("stdDeviation", "2.8");
  await expect
    .poll(() => page.locator(".cb-map-event-bloom-layer").evaluate((element) =>
      element.getAnimations().map((animation) => (animation as CSSAnimation).animationName)
    ))
    .toContain("cb-motion-diagonal-bloom");
  await page.locator(".cb-map-events-layer, .cb-map-event-bloom-layer").evaluateAll((elements) => {
    elements.forEach((element) => {
      const animation = element.getAnimations()[0];
      if (animation) {
        animation.pause();
        animation.currentTime = 1_040;
      }
    });
  });
  await page.locator(".cb-activity-map").screenshot({
    path: "../../artifacts/ui-review/competitive-board-shared-bloom-12h-dark.png"
  });

  const bloomToggle = page.getByRole("button", { name: /bloom loop$/ });
  const hasOwnedEvidence = await bloomToggle.count() > 0;
  if (hasOwnedEvidence) {
    await expect(bloomToggle).toHaveAttribute("aria-pressed", "true");
    await expect(page.locator(".cb-map-owned-pulse")).toHaveCount(1);
    await expect(page.locator(".cb-map-owned-pulse")).toHaveAttribute("mask", /url\(#.+\)/);
    await expect
      .poll(() => page.locator(".cb-map-owned-mask-window").evaluate((element) =>
        element.getAnimations().map((animation) => (animation as CSSAnimation).animationName)
      ))
      .toContain("cb-motion-owned-mask-sweep");
    const pulseMotion = await page.locator(".cb-map-owned-mask-window").evaluate((element) => {
      const animation = element.getAnimations().find((candidate) =>
        (candidate as CSSAnimation).animationName === "cb-motion-owned-mask-sweep"
      );
      const timing = animation?.effect?.getComputedTiming();
      return {
        duration: timing?.duration,
        iterations: timing?.iterations,
        keyframeCount: animation?.effect instanceof KeyframeEffect
          ? animation.effect.getKeyframes().length
          : 0
      };
    });
    const animatedOwnedChildren = await page.locator(".cb-map-owned-pulse").evaluate((element) =>
      Array.from(element.children).reduce(
          (count, child) => count + child.getAnimations().length,
          0
        )
    );
    expect(pulseMotion).toEqual({ duration: 3_800, iterations: Infinity, keyframeCount: 2 });
    expect(animatedOwnedChildren).toBe(0);
    await bloomToggle.click();
    await expect(page.locator(".cb-map-owned-pulse")).toHaveCount(0);
    await bloomToggle.click();
    await expect(page.locator(".cb-map-owned-pulse")).toHaveCount(1);
  }

  const visibleRanks = page.locator(".cb-leaderboard-list > li");
  await expect.poll(() => visibleRanks.count()).toBeGreaterThanOrEqual(3);
  expect(await visibleRanks.count()).toBeLessThanOrEqual(5);
  await expect(page.getByLabel("First place")).toBeVisible();
  await expect(page.getByLabel("Second place")).toBeVisible();
  await expect(page.getByLabel("Third place")).toBeVisible();
  const leaderboardUrl = page.url();
  const uploadTab = page.locator(".cb-leaderboard-tabs").getByRole("button", { name: "Upload quantity" });
  const movementTab = page.locator(".cb-leaderboard-tabs").getByRole("button", { name: "View movement" });
  await expect(uploadTab).toHaveAttribute("aria-pressed", "true");
  await page.locator(".cb-leaderboard").scrollIntoViewIfNeeded();
  await page.waitForTimeout(1_700);
  await page.screenshot({
    path: "../../artifacts/ui-review/competitive-board-leaderboard-1440-dark.png",
    fullPage: true
  });
  await page.locator(".cb-leaderboard").screenshot({
    path: "../../artifacts/ui-review/competitive-board-leaderboard-panel-1440-dark.png"
  });

  const lightModeButton = page.getByRole("button", { name: "Light mode" });
  if (await lightModeButton.isVisible()) {
    await lightModeButton.click();
    await page.waitForTimeout(350);
    await page.locator(".cb-leaderboard").screenshot({
      path: "../../artifacts/ui-review/competitive-board-leaderboard-panel-1440-light.png"
    });
    await page.getByRole("button", { name: "Dark mode" }).click();
  }
  await movementTab.click();
  await expect(movementTab).toHaveAttribute("aria-pressed", "true");
  expect(page.url()).toBe(leaderboardUrl);
  await expect
    .poll(() => page.locator(".cb-leaderboard-list > li").first().evaluate((element) =>
      element.getAnimations().map((animation) => (animation as CSSAnimation).animationName)
    ))
    .toContain("cb-motion-rank-arrive");

  await page.setViewportSize({ width: 360, height: 800 });
  await page.locator(".cb-leaderboard").scrollIntoViewIfNeeded();
  await page.waitForTimeout(1_700);
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth))
    .toBe(true);
  await page.screenshot({
    path: "../../artifacts/ui-review/competitive-board-leaderboard-360-dark.png",
    fullPage: false
  });

  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.reload();
  await expect
    .poll(() => page.locator(".cb-map-events-layer").evaluate((element) => element.getAnimations().length))
    .toBe(0);
  await expect
    .poll(() => page.locator(".cb-map-event-bloom-layer").evaluate((element) => element.getAnimations().length))
    .toBe(0);
  if (hasOwnedEvidence) {
    await expect
      .poll(() => page.locator(".cb-map-owned-mask-window").evaluate((element) => element.getAnimations().length))
      .toBe(0);
  }
  await expect
    .poll(() => page.locator(".cb-leaderboard-list > li").first().evaluate((element) => element.getAnimations().length))
    .toBe(0);
});
