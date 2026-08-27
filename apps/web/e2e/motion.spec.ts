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

  await expect
    .poll(() =>
      page.locator(".nei-chart-line").first().evaluate((element) =>
        element.getAnimations().map((animation) => (animation as CSSAnimation).animationName)
      )
    )
    .toContain("nei-motion-line-sweep");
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
