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
  await page.goto(`${origin}/reports`);
  await page.getByRole('heading', { name: 'Social Media Analytics', exact: true }).waitFor();
  await page.getByRole('button', { name: /Inspect SYNTHETIC.*Khabar Hai.*Clip 1/ }).click();
  await page.getByRole('region', { name: 'Upload evidence' }).waitFor();
  assert.match(await page.getByRole('region', { name: 'Upload evidence' }).innerText(), /Stored observation history/);
  const videoUrl = await page.getByRole('link', { name: 'Open this stored synthetic video' }).getAttribute('href');
  assert.match(videoUrl, /^\/videos\//);
  await page.getByRole('button', { name: 'Close evidence' }).click();
  const [download] = await Promise.all([
    page.waitForEvent('download', { timeout: 120000 }),
    page.getByRole('button', { name: 'Download Excel (.xlsx)' }).click()
  ]);
  await mkdir('outputs/program-report-beta', { recursive: true });
  await download.saveAs('outputs/program-report-beta/program-report.xlsx');
  assert.equal(await download.failure(), null);
  const emptyExport = await context.request.get(`${origin}/api/ai-beta/program-report/export.xlsx?report_date=1900-01-01`);
  assert.equal(emptyExport.status(), 200, await emptyExport.text());
  assert.equal((await emptyExport.body()).subarray(0, 2).toString(), 'PK');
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
      assert.equal(await page.locator('[data-cell="B2"] button').evaluate(button => button.getBoundingClientRect().height <= button.parentElement.getBoundingClientRect().height), true, `${width}/${theme} clipped evidence value`);
      await page.screenshot({ path: `artifacts/ui-review/program-report-${width}-${theme}.png`, fullPage: true });
    }
  }
  for (const slot of ['8PM', '10PM', '7PM']) {
    await page.getByRole('button', { name: slot, exact: true }).click();
    assert.equal(await page.getByRole('button', { name: slot, exact: true }).getAttribute('aria-pressed'), 'true');
    await page.waitForFunction(() => document.querySelector('[aria-label="Reference Excel worksheet"]')?.scrollTop >= 0);
  }
  await page.getByText(/Review queue ·/).click();
  await page.getByRole('button', { name: /SYNTHETIC.*Debate highlights/ }).first().click();
  assert.match(await page.getByRole('region', { name: 'Upload evidence' }).innerText(), /Excluded/);
  const dates = await page.locator('select[name="report_date"] option').evaluateAll(options => options.map(option => option.value));
  assert.ok(dates.length >= 7);
  await page.getByLabel('Episode date').selectOption(dates[1]);
  await page.getByRole('button', { name: 'Load report' }).click();
  await page.waitForURL(`**/reports?report_date=${dates[1]}`);
  await page.getByText(`${dates[1]} · Episode date · PKT`, { exact: true }).waitFor();
  await page.goto(`${origin}${videoUrl}`);
  assert.equal(await page.getByText('Application error', { exact: false }).count(), 0);
  assert.deepEqual(errors, []);
  console.log('Report: six viewport/theme screenshots, no page overflow, slot switching and evidence checks passed.');
} finally { await browser.close(); }
