import { expect, test } from "@playwright/test";

test("structured program setup persists without enabling classification", async ({ page }, testInfo) => {
  test.skip(process.env.E2E_ALLOW_MUTATIONS !== "true", "Disposable demo database required");
  test.setTimeout(120_000);
  await page.goto("/login");
  await page.getByLabel("Email", { exact: true }).fill(process.env.E2E_EMAIL!);
  await page.getByLabel("Password", { exact: true }).fill(process.env.E2E_PASSWORD!);
  await page.getByRole("checkbox", { name: /Privacy Notice/ }).check();
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL("/");
  await page.goto("/programs#new-program");
  const form = page.locator(".program-form");
  const name = `QA evening ${testInfo.project.name} ${Date.now()}`;
  await form.getByRole("combobox", { name: "Channel", exact: true }).selectOption({ index: 1 });
  await form.getByLabel("Program name", { exact: true }).fill(name);
  await form.getByLabel("Alternative program names / spellings").fill(`${name} alternate`);
  await form.getByLabel("Minimum minutes").fill("25");
  await form.getByLabel("Maximum minutes").fill("55");
  await form.getByRole("button", { name: "Add schedule period" }).click();
  await form.getByLabel("Broadcast slot", { exact: true }).fill("21:30");
  await form.getByRole("combobox", { name: "Timezone", exact: true }).selectOption("Asia/Karachi");
  await form.getByRole("checkbox", { name: "MON", exact: true }).check();
  await form.getByRole("checkbox", { name: "FRI", exact: true }).check();
  await form.getByLabel("Playlist URL", { exact: true }).fill("https://www.youtube.com/playlist?list=PLsetupExample123");
  for (const width of [1440, 768, 360]) {
    await page.setViewportSize({ width, height: 1000 });
    for (const theme of ["dark", "light"]) {
      const toggle = page.getByRole("button", { name: `Switch to ${theme} mode`, exact: true });
      if (await toggle.count()) await toggle.click();
      await page.waitForFunction(t => document.documentElement.dataset.theme === t, theme);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      await page.evaluate(() => {
        if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
        window.scrollTo(0, 0);
      });
      await page.screenshot({ path: testInfo.outputPath(`program-setup-${width}-${theme}.png`), fullPage: true });
    }
  }
  await form.getByRole("button", { name: "Create program", exact: true }).click();
  await expect(form.getByRole("status")).toContainText("Program registry entry created.");
  const response = await page.request.get(`/api/programs?q=${encodeURIComponent(name)}`);
  expect(response.ok()).toBe(true);
  const { items } = await response.json();
  expect(items).toHaveLength(1);
  await page.goto(`/programs/${items[0].id}`);
  await expect(page.getByLabel("Minimum minutes")).toHaveValue("25");
  await expect(page.getByLabel("Maximum minutes")).toHaveValue("55");
  await expect(page.getByLabel("Broadcast slot", { exact: true })).toHaveValue("21:30");
  await expect(page.getByRole("checkbox", { name: "FRI", exact: true })).toBeChecked();
  await expect(page.getByRole("checkbox", { name: "TUE", exact: true })).not.toBeChecked();
  await page.getByLabel("Maximum minutes").fill("65");
  await page.getByRole("button", { name: "Save program", exact: true }).click();
  await expect(page.locator(".program-form").getByRole("status")).toContainText("updated");
  await page.reload();
  await expect(page.getByLabel("Maximum minutes")).toHaveValue("65");
});
