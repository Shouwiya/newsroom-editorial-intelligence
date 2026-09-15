import { chromium } from '@playwright/test';
import { mkdir } from 'node:fs/promises';
import assert from 'node:assert/strict';
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext();
  const origin = 'http://127.0.0.3:4421';
  const login = await context.request.post(`${origin}/api/auth/login`, {
    data: { email: 'admin@demo.gnn.local', password: 'DemoPassword!123', privacy_policy_accepted: true }
  });
  assert.equal(login.status(), 200, await login.text());
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(`${origin}/reports/program-beta`);
  await page.getByRole('heading', { name: 'Social Media Analytics', exact: true }).waitFor();
  await page.getByRole('button', { name: /Inspect SYNTHETIC.*Khabar Hai.*Clip 1/ }).click();
  await page.getByRole('region', { name: 'Upload evidence' }).waitFor();
  assert.match(await page.getByRole('region', { name: 'Upload evidence' }).innerText(), /3m 0s/);
  await page.getByRole('button', { name: 'Close evidence' }).click();
  await mkdir('artifacts/ui-review', { recursive: true });
  for (const width of [1440, 768, 360]) {
    await page.setViewportSize({ width, height: 1000 });
    for (const theme of ['dark', 'light']) {
      const toggle = page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true });
      if (await toggle.count()) await toggle.click();
      await page.waitForFunction(value => document.documentElement.dataset.theme === value, theme);
      await page.waitForTimeout(600);
      await page.evaluate(() => { document.activeElement?.blur(); window.scrollTo(0, 0); });
      await page.waitForTimeout(200);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `${width}/${theme} overflow`);
      await page.screenshot({ path: `artifacts/ui-review/program-report-${width}-${theme}.png`, fullPage: true });
    }
  }
  for (const slot of ['8PM', '10PM', '7PM']) {
    await page.getByRole('button', { name: slot, exact: true }).click();
    await page.getByRole('region', { name: `${slot} upload matrix`, exact: true }).waitFor();
  }
  await page.getByText(/Review queue ·/).click();
  await page.getByRole('button', { name: /SYNTHETIC.*Khabar Hai.*Debate highlights/ }).click();
  assert.match(await page.getByRole('region', { name: 'Upload evidence' }).innerText(), /Excluded/);
  assert.deepEqual(errors, []);
  console.log('Report: six viewport/theme screenshots, no page overflow, slot switching and evidence checks passed.');
} finally { await browser.close(); }
