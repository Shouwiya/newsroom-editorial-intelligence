import { expect, test, type Page } from "@playwright/test";

const email = process.env.E2E_EMAIL;
const password = process.env.E2E_PASSWORD;
const mutationsAllowed = process.env.E2E_ALLOW_MUTATIONS === "true";

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email!);
  await page.getByLabel("Password").fill(password!);
  await page.getByRole("checkbox", { name: /Privacy Notice/ }).check();
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL("/");
  await expect(page.getByRole("heading", { name: "Today", level: 1 })).toBeVisible();
}

test.describe("isolated synthetic operational flow", () => {
  test.skip(
    !email || !password || !mutationsAllowed,
    "Operational mutations require the managed synthetic runtime or an explicitly disposable target."
  );

  test("authenticated dashboard exposes raw synthetic source data", async ({ page }) => {
    await signIn(page);

    await expect(page.getByText("Synthetic demo data", { exact: true }).first()).toBeVisible();
    await expect(page.getByTestId("today-upload-cards")).toBeVisible();
    await page.getByRole("button", { name: "Table", exact: true }).click();
    await expect(page.getByRole("table", { name: "Recent public upload evidence" })).toBeVisible();
    await expect(page.getByText("[SYNTHETIC]", { exact: false }).first()).toBeVisible();

    await page.goto("/videos");
    await expect(page.getByRole("heading", { name: "Video explorer", level: 1 })).toBeVisible();
    await expect(page.getByRole("region", { name: "Video Explorer gallery" })).toBeVisible();
    await page.getByRole("button", { name: "Table", exact: true }).click();
    await expect(
      page.getByRole("region", { name: "Video Explorer results" }).getByRole("table")
    ).toBeVisible();
    await expect(page.getByText("[SYNTHETIC]", { exact: false }).first()).toBeVisible();

    await page.goto("/competitors");
    await expect(page.getByRole("heading", { name: "Competitive board", level: 1 })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Upload activity map" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Share of observed uploads" })).toBeVisible();
    await expect(page.locator(".cb-donut-slice").first()).toBeVisible();
    const firstMapEvent = page.locator(".cb-map-event").first();
    await expect(firstMapEvent).toBeVisible();
    await firstMapEvent.hover();
    await expect(page.locator(".cb-event-inspector strong")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Raw evidence remains available" })).toBeVisible();
    await expect(page.getByRole("combobox", { name: "Head-to-head focus" })).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "Top channels by raw evidence" })).toHaveCount(0);
    await expect(
      page.getByRole("region", { name: "Monitored channel metadata" }).getByRole("table")
    ).toBeVisible();
    await expect(page.getByRole("link", { name: /Demo Newsroom/i }).first()).toBeVisible();
  });

  test("video explorer keeps raw filters and removes derived controls", async ({
    page
  }) => {
    await signIn(page);
    await page.goto(
      "/videos?window=48h&sort=-views&limit=25&format=standard&compare=1&topic=budget&event_type=short"
    );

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
      page.getByRole("option", { name: "Recent velocity — highest first" })
    ).toHaveCount(0);
    await page.getByRole("button", { name: /More filters/ }).click();

    await page.getByRole("button", { name: "Table", exact: true }).click();
    const viewsHeader = page.getByRole("columnheader", { name: /^Current views/ });
    await expect(viewsHeader).toHaveAttribute("aria-sort", "descending");
    await viewsHeader.getByRole("link").click();
    await expect(page).toHaveURL(/(?:\?|&)sort=views(?:&|$)/);
    await expect(page.getByRole("combobox", { name: "Sort by" })).toHaveValue(
      "views"
    );
    // URL changes can precede the streamed results. Wait for the new server
    // result before selecting its default gallery's table presentation.
    await expect(page.getByText(/Sorted by current views — lowest first/)).toBeVisible();
    await page.getByRole("button", { name: "Table", exact: true }).click();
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
    await expect(page.getByRole("radio", { name: "Standard" })).toHaveCount(0);
    await expect(page.getByRole("checkbox", { name: "Compare formats" })).toHaveCount(0);
    await expect(page.getByRole("combobox", { name: "Event type" })).toHaveCount(0);
    await expect(page.getByRole("combobox", { name: "Event state" })).toBeVisible();
    await page.getByRole("button", { name: "Apply" }).click();
    await expect(page).toHaveURL(/(?:\?|&)channels=[^&]+/);
    await expect(page).not.toHaveURL(/(?:\?|&)format=/);
    await expect(page).not.toHaveURL(/(?:\?|&)compare=/);
    await expect(page).not.toHaveURL(/(?:\?|&)topic=/);
    await expect(page).not.toHaveURL(/(?:\?|&)event_type=/);
    await expect(
      page.getByRole("combobox", { name: "Published within" })
    ).toHaveValue("48h");
    await expect(page.getByRole("combobox", { name: "Sort by" })).toHaveValue(
      "views"
    );

    await expect(page.getByRole("button", { name: "Previous" }).first()).toBeDisabled();
    await expect(page.getByText(/Page 1 of \d+/).first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Next" }).first()).toBeDisabled();
  });

  test("derived intelligence routes remain unavailable before approval", async ({
    page
  }) => {
    await signIn(page);
    await page.goto("/recommendations");

    await expect(
      page.getByText("Unavailable before external YouTube approval")
    ).toBeVisible();
    await expect(page.getByRole("button", { name: "Build evidence-backed directions" })).toHaveCount(0);

    await page.goto("/topics");
    await expect(
      page.getByText("Unavailable before external YouTube approval")
    ).toBeVisible();

    await page.goto("/reviews");
    await expect(page.getByText("No automated inference is available")).toBeVisible();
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
        name: "Newsroom 48 Hour Raw Report",
        level: 1
      })
    ).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText("Pre-approval raw-only report")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Executive summary" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Detailed evidence" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Methodology" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Underlying CSV" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Why the winners won" })).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "Programs and broadcast slots" })).toHaveCount(0);

    await page.getByRole("link", { name: "Print view" }).click();
    await expect(
      page.getByText("Pre-approval raw-only report")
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

  test("administrator customization persists in the application shell", async ({ page }) => {
    await signIn(page);
    await page.goto("/settings");

    const organizationName = page.getByRole("textbox", { name: "Organization name" });
    const brandingName = page.getByRole("textbox", { name: "Display/brand name" });
    await expect(organizationName).toHaveValue("GNN Synthetic Demo Workspace");
    await expect(brandingName).toHaveValue("GNN");

    await organizationName.fill("  5A   Verification Workspace  ");
    await brandingName.fill("  5A   Brand  ");
    let saveResponse = page.waitForResponse(
      (response) =>
        response.request().method() === "POST" &&
        new URL(response.url()).pathname === "/settings"
    );
    await page.getByRole("button", { name: "Save settings" }).click();
    expect((await saveResponse).status()).toBeLessThan(400);

    await expect(page.getByText("5A Verification Workspace", { exact: true })).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Open 5A Brand account and organization settings" })
    ).toBeVisible();

    await page.reload();
    await expect(organizationName).toHaveValue("5A Verification Workspace");
    await expect(brandingName).toHaveValue("5A Brand");
    await expect(page.getByText("5A Verification Workspace", { exact: true })).toBeVisible();

    await organizationName.fill("GNN Synthetic Demo Workspace");
    await brandingName.fill("GNN");
    saveResponse = page.waitForResponse(
      (response) =>
        response.request().method() === "POST" &&
        new URL(response.url()).pathname === "/settings"
    );
    await page.getByRole("button", { name: "Save settings" }).click();
    expect((await saveResponse).status()).toBeLessThan(400);
    await expect(page.getByText("GNN Synthetic Demo Workspace", { exact: true })).toBeVisible();
  });
});
