import { expect, test } from "@playwright/test";

async function signIn(page: import("@playwright/test").Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(process.env.E2E_EMAIL!);
  await page.getByLabel("Password").fill(process.env.E2E_PASSWORD!);
  await page.getByRole("checkbox", { name: /Privacy Notice/ }).check();
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL("/");
  await expect(page.getByRole("heading", { name: "Today" })).toBeVisible();
}

test("unauthenticated visitors are directed to the secure login surface", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/login\?next=%2F/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await expect(page.getByLabel("Email")).toBeVisible();
  await expect(page.getByLabel("Password")).toBeVisible();
  await expect(page.getByRole("checkbox", { name: /Privacy Notice/ })).toHaveAttribute(
    "required",
    ""
  );
  await expect(page.getByText(/No default password is displayed/)).toBeVisible();
});

test("public privacy and terms are available without exposing operational data", async ({ page }) => {
  await page.goto("/privacy");
  await expect(page.getByRole("heading", { name: "Privacy notice" })).toBeVisible();
  await expect(page.getByText("Independent prototype", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Google Privacy Policy" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Terms", exact: true })).toBeVisible();

  await page.goto("/terms");
  await expect(page.getByRole("heading", { name: "Terms of use" })).toBeVisible();
  await expect(page.getByRole("link", { name: "YouTube Terms of Service" })).toBeVisible();

  await page.goto("/data-deletion");
  await expect(page.getByRole("heading", { name: "Request data deletion" })).toBeVisible();
  await expect(page.getByText(/not an automated deletion form/i)).toBeVisible();
});

test("login return paths cannot navigate to another origin", async ({ page }) => {
  await page.goto("/login?next=/%5C%5Cevil.com");
  await expect(page).toHaveURL(/\/login/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});

test.describe("authenticated newsroom smoke", () => {
  test.skip(
    !process.env.E2E_EMAIL || !process.env.E2E_PASSWORD,
    "Set E2E_EMAIL and E2E_PASSWORD to exercise the connected editorial flow."
  );

  test("an authorized user can reach core operational routes", async ({ page }) => {
    await signIn(page);

    for (const [label, path] of [
      ["Competitive board", "/competitors"],
      ["Video explorer", "/videos"],
      ["Topic radar", "/topics"],
      ["Reports", "/reports"],
      ["Data and system health", "/system/health"]
    ] as const) {
      await page.goto(path);
      await expect(page.getByRole("main")).toBeVisible();
      await expect(page.getByRole("heading", { level: 1 })).toContainText(label);
    }
  });

  test("Today decision metrics reflow cleanly and follow the selected theme", async ({ page }) => {
    await signIn(page);
    const metricBand = page.getByTestId("today-summary");
    await expect(metricBand.locator("[data-metric]")).toHaveCount(4);

    const width = page.viewportSize()?.width ?? 1280;
    const expectedColumns = width > 650 && width <= 1190 ? 4 : 2;
    const columnCount = async () =>
      metricBand.evaluate((element) =>
        window.getComputedStyle(element).gridTemplateColumns.trim().split(/\s+/).length
      );
    await expect.poll(columnCount).toBe(expectedColumns);
    await expect.poll(() =>
      metricBand.locator("[data-metric]").evaluateAll((elements) =>
        elements.map((element) => window.getComputedStyle(element).opacity)
      )
    ).toEqual(["1", "1", "1", "1"]);

    const initialSurface = await metricBand.locator("[data-metric]").first().evaluate((element) =>
      window.getComputedStyle(element).backgroundColor
    );
    const themeButton = page.getByRole("button", { name: /Switch to (light|dark) mode/ });
    await themeButton.click();
    await expect.poll(() => page.locator("html").getAttribute("data-theme")).not.toBeNull();
    await expect.poll(async () => {
      const surface = await metricBand.locator("[data-metric]").first().evaluate((element) =>
        window.getComputedStyle(element).backgroundColor
      );
      return surface !== initialSurface;
    }).toBe(true);
  });

  test("account avatar opens Settings and Log out instead of navigating directly", async ({ page }) => {
    await signIn(page);
    const accountButton = page.getByRole("button", { name: /account and organization settings/ });
    await accountButton.click();
    await expect(accountButton).toHaveAttribute("aria-expanded", "true");
    await page.getByRole("link", { name: "Settings", exact: true }).click();
    await expect(page).toHaveURL(/\/settings$/);
    await expect(page.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible();

    await page.getByRole("button", { name: /account and organization settings/ }).click();
    await page.getByRole("button", { name: "Log out" }).click();
    await expect(page).toHaveURL(/\/login/);
    await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  });

  test("Video Explorer preserves its view through public-observation detail", async ({
    page
  }) => {
    await signIn(page);
    await page.goto("/videos?window=48h&sort=-views_gained_6h&limit=25");

    await expect(
      page.getByRole("heading", { name: "Video explorer", level: 1 })
    ).toBeVisible();
    await expect(
      page.getByText("Latest successful collection:", { exact: false })
    ).toBeVisible();
    await expect(page.getByRole("button", { name: /More filters/ })).toBeVisible();
    await page.getByRole("button", { name: "Table", exact: true }).click();
    await expect(page.getByRole("columnheader", { name: /^Current views/ })).toBeVisible();
    await expect(
      page.getByRole("columnheader", { name: /^Views gained — 6h/ })
    ).toBeVisible();
    await expect(
      page.getByRole("columnheader", { name: /^Views gained — 24h/ })
    ).toBeVisible();

    await page.getByRole("button", { name: /How to use Video Explorer/ }).click();
    await expect(
      page.locator(".video-explorer-guide__body ol > li")
    ).toHaveCount(5);

    const listUrl = page.url();
    await page.locator(".data-table--video-explorer tbody .video-cell").first().click();
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Breadcrumb" })).toContainText(
      "Video explorer"
    );
    await expect(page.getByText("Current lifetime views", { exact: true })).toBeVisible();
    const calculationNotice = page.locator(".video-detail-calculation-notice");
    await expect(calculationNotice).toBeVisible();
    await expect(calculationNotice).toContainText("Not a YouTube-provided metric.");
    await expect(
      page.getByRole("heading", { name: "Raw observation charts" })
    ).toBeVisible();

    await page.goBack();
    await expect(page).toHaveURL(listUrl);
    await page.getByRole("button", { name: "Table", exact: true }).click();
    await expect(page.getByRole("combobox", { name: "Published within" })).toHaveValue(
      "48h"
    );

    await page.locator(".data-table--video-explorer tbody .video-cell").first().click();
    await page.getByRole("link", { name: "Back to Video Explorer results" }).click();
    await expect(page).toHaveURL(listUrl);
    await expect(page.getByRole("combobox", { name: "Sort by" })).toHaveValue(
      "-views_gained_6h"
    );
  });
});
