import { expect, test, type Page } from "@playwright/test";

const email = process.env.E2E_EMAIL;
const password = process.env.E2E_PASSWORD;
const mutationsAllowed = process.env.E2E_ALLOW_MUTATIONS === "true";

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email!);
  await page.getByLabel("Password").fill(password!);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL("/");
  await expect(page.getByRole("heading", { name: "Today", level: 1 })).toBeVisible();
}

test.describe("isolated synthetic operational flow", () => {
  test.skip(
    !email || !password || !mutationsAllowed,
    "Operational mutations require the managed synthetic runtime or an explicitly disposable target."
  );

  test("authenticated dashboard exposes synthetic editorial data", async ({ page }) => {
    await signIn(page);

    await expect(page.getByRole("status").filter({ hasText: "Synthetic demo" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Three developments to understand" })).toBeVisible();
    await expect(page.getByText("[SYNTHETIC]", { exact: false }).first()).toBeVisible();

    await page.goto("/videos");
    await expect(page.getByRole("heading", { name: "Video explorer", level: 1 })).toBeVisible();
    await expect(
      page.getByRole("region", { name: "Video Explorer results" }).getByRole("table")
    ).toBeVisible();
    await expect(page.getByText("[SYNTHETIC]", { exact: false }).first()).toBeVisible();

    await page.goto("/competitors");
    await expect(page.getByRole("heading", { name: "Competitor scoreboard", level: 1 })).toBeVisible();
    await expect(
      page.getByRole("region", { name: "Competitor scoreboard" }).getByRole("table")
    ).toBeVisible();
    await expect(page.getByRole("link", { name: /Demo Newsroom/i }).first()).toBeVisible();
  });

  test("video explorer keeps filters, sorting, comparison, and help in the URL-driven view", async ({
    page
  }) => {
    await signIn(page);
    await page.goto("/videos?window=48h&sort=-views&limit=25");

    await expect(
      page.getByRole("combobox", { name: "Published within" })
    ).toHaveValue("48h");
    await expect(page.getByRole("combobox", { name: "Sort by" })).toHaveValue(
      "-views"
    );
    await page.getByRole("button", { name: /More filters/ }).click();
    await expect(page.getByRole("combobox", { name: "Rows per page" })).toHaveValue(
      "25"
    );
    await expect(
      page
        .locator(".video-window-summary")
        .getByText(/Views are public lifetime totals.*stored observations/i)
    ).toBeVisible();
    await expect(
      page.getByRole("option", {
        name: "Recent velocity — highest first"
      })
    ).not.toHaveAttribute("disabled", "");
    await page.getByRole("button", { name: /More filters/ }).click();

    const viewsHeader = page.getByRole("columnheader", { name: /^Current views/ });
    await expect(viewsHeader).toHaveAttribute("aria-sort", "descending");
    await viewsHeader.getByRole("link").click();
    await expect(page).toHaveURL(/(?:\?|&)sort=views(?:&|$)/);
    await expect(page.getByRole("combobox", { name: "Sort by" })).toHaveValue(
      "views"
    );
    await expect(
      page.getByRole("columnheader", { name: /^Current views/ })
    ).toHaveAttribute("aria-sort", "ascending");

    const viewsInfo = page.getByRole("button", { name: "About Current views" });
    await viewsInfo.focus();
    await viewsInfo.click();
    await expect(
      page.getByRole("tooltip", {
        name: /Latest publicly available lifetime view count/
      })
    ).toBeVisible();

    await page.getByRole("button", { name: /More filters/ }).click();
    await page.locator(".channel-picker > summary").click();
    await page.getByRole("searchbox", { name: "Search channels" }).fill("Demo");
    const firstChannel = page.locator(".channel-picker__options input[type=checkbox]").first();
    await expect(firstChannel).toBeVisible();
    await firstChannel.check();
    await page.locator(".channel-picker > summary").click();
    await page.getByRole("radio", { name: "Standard" }).check();
    await page.getByRole("button", { name: "Apply" }).click();
    await expect(page).toHaveURL(/(?:\?|&)channels=[^&]+/);
    await expect(page).toHaveURL(/(?:\?|&)format=standard(?:&|$)/);
    await expect(
      page.getByRole("combobox", { name: "Published within" })
    ).toHaveValue("48h");
    await expect(page.getByRole("combobox", { name: "Sort by" })).toHaveValue(
      "views"
    );

    await page.getByText("Compare formats", { exact: true }).click();
    await expect(
      page.getByRole("checkbox", { name: "Compare formats" })
    ).toBeChecked();
    await page.getByRole("button", { name: "Apply" }).click();
    await expect(page).toHaveURL(/(?:\?|&)compare=1(?:&|$)/);
    await expect(
      page.getByRole("heading", { name: "Standard", exact: true })
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Livestream", exact: true })
    ).toBeVisible();
    await expect(page.getByRole("button", { name: "Previous" }).first()).toBeDisabled();
    await expect(page.getByText(/Page 1 of \d+/).first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Next" }).first()).toBeDisabled();
  });

  test("editor can generate, inspect evidence for, and accept a recommendation", async ({
    page
  }) => {
    await signIn(page);
    await page.goto("/recommendations");

    await page.getByLabel("Topic").fill("budget");
    await page
      .getByLabel("Verified facts")
      .fill("The E2E synthetic bulletin contains no real-world claims.");
    await page
      .getByLabel("Editorial angle")
      .fill("Demonstrate a bounded, evidence-first newsroom review.");
    await page.getByRole("button", { name: "Build evidence-backed directions" }).click();
    await expect(
      page
        .getByRole("status")
        .filter({ hasText: "Evidence-based directions generated" })
    ).toBeVisible();

    await page.reload();
    const recommendation = page
      .locator("article.recommendation")
      .filter({
        has: page.getByRole("heading", {
          level: 3,
          name: /^Budget recommendation$/i
        })
      })
      .filter({ has: page.getByRole("button", { name: "Accept" }) })
      .first();

    await expect(recommendation).toBeVisible();
    await recommendation.getByText(/Inspect evidence \(\d+\)/).click();
    await expect(
      recommendation.getByText("Source: Synthetic Demo Data").first()
    ).toBeVisible();

    const acceptResponse = page.waitForResponse(
      (response) =>
        response.request().method() === "POST" &&
        new URL(response.url()).pathname === "/recommendations"
    );
    await recommendation.getByRole("button", { name: "Accept" }).click();
    expect((await acceptResponse).status()).toBeLessThan(400);
    await page.reload();
    const acceptedRecommendation = page
      .locator("article.recommendation")
      .filter({
        has: page.getByRole("heading", {
          level: 3,
          name: /^Budget recommendation$/i
        })
      })
      .first();
    await expect(acceptedRecommendation.getByText(/^Accepted$/i)).toBeVisible();
    await expect(acceptedRecommendation.getByRole("button", { name: "Accept" })).toHaveCount(0);
  });

  test("analyst can generate and view an auditable report", async ({ page }) => {
    await signIn(page);
    await page.goto("/reports");

    const generationResponse = page.waitForResponse(
      (response) =>
        response.request().method() === "POST" &&
        new URL(response.url()).pathname === "/reports"
    );
    await page.getByRole("button", { name: "Generate 48-hour comparison" }).click();
    expect((await generationResponse).status()).toBeLessThan(400);

    await page.reload();
    const reportRow = page.locator("tbody tr").filter({ hasText: /48 hour/i }).first();
    await expect(reportRow).toBeVisible();
    await Promise.all([
      page.waitForURL(/\/reports\/[^/?]+$/, { timeout: 10_000 }),
      reportRow.getByRole("link", { name: /View 48 hour/i }).click()
    ]);

    await expect(
      page.getByRole("heading", {
        name: "Newsroom 48 Hour Intelligence Report",
        level: 1
      })
    ).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText("Basic report available from stored data")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Report summary" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Programs and broadcast slots" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Methodology and limitations" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Underlying CSV" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Why the winners won" })).toHaveCount(0);

    await page.getByRole("link", { name: "Print view" }).click();
    await expect(
      page.getByText("Synthetic data — not for editorial use", { exact: true })
    ).toBeVisible();
  });

  test("administrator can pause, resume, and refresh a synthetic channel", async ({ page }) => {
    await signIn(page);
    await page.goto("/settings");

    await expect(page.getByRole("heading", { name: "Settings", level: 1 })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Competitor management" })).toBeVisible();

    const firstChannel = page.locator(".managed-channel-list article").first();
    const channelName = (await firstChannel.locator("strong").first().innerText()).trim();
    let actionResponse = page.waitForResponse(
      (response) =>
        response.request().method() === "POST" &&
        new URL(response.url()).pathname === "/settings"
    );
    await firstChannel.getByRole("button", { name: "Pause" }).click();
    expect((await actionResponse).status()).toBeLessThan(400);

    await page.reload();
    const pausedChannel = page
      .locator(".managed-channel-list article")
      .filter({ hasText: channelName })
      .first();
    await expect(pausedChannel.getByRole("button", { name: "Resume" })).toBeVisible();
    actionResponse = page.waitForResponse(
      (response) =>
        response.request().method() === "POST" &&
        new URL(response.url()).pathname === "/settings"
    );
    await pausedChannel.getByRole("button", { name: "Resume" }).click();
    expect((await actionResponse).status()).toBeLessThan(400);

    await page.reload();
    const activeChannel = page
      .locator(".managed-channel-list article")
      .filter({ hasText: channelName })
      .first();
    await expect(activeChannel.getByRole("button", { name: "Pause" })).toBeVisible();
    await activeChannel.getByRole("link", { name: "Review" }).click();

    await expect(page.getByRole("heading", { name: channelName, level: 1 })).toBeVisible();
    actionResponse = page.waitForResponse(
      (response) =>
        response.request().method() === "POST" &&
        new URL(response.url()).pathname.startsWith("/competitors/")
    );
    await page.getByRole("button", { name: "Refresh" }).click();
    expect((await actionResponse).status()).toBeLessThan(400);
    await page.reload();
    await expect(page.getByRole("heading", { name: channelName, level: 1 })).toBeVisible();
    await expect(page.getByText("[SYNTHETIC]", { exact: false }).first()).toBeVisible();
  });
});
