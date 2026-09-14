import { chromium } from '@playwright/test';
import { mkdir } from 'node:fs/promises';
import assert from 'node:assert/strict';
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext();
  const response = await context.request.post('http://127.0.0.3:4421/api/auth/login', {
    data: { email: 'admin@demo.gnn.local', password: 'DemoPassword!123', privacy_policy_accepted: true }
  });
  assert.equal(response.status(), 200, await response.text());
  const session = await response.json();
  const report = await context.request.post('http://127.0.0.3:4421/api/reports/generate', {
    headers: { 'x-csrf-token': session.csrf_token }, data: { report_type: 'daily' }
  });
  assert.equal(report.status(), 201, await report.text());
  console.log('Generated a synthetic daily report in beta storage only.');
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('http://127.0.0.3:4421/ai');
  await page.getByRole('heading', { name: 'AI Evidence Lab' }).waitFor();
  await page.getByRole('button', { name: 'Find evidence' }).click();
  await page.getByText(/5 candidates/).waitFor({ timeout: 90000 });
  await mkdir('artifacts/ui-review', { recursive: true });
  for (const width of [1440, 768, 360]) {
    await page.setViewportSize({ width, height: 1000 });
    for (const theme of ['dark', 'light']) {
      const target = page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true });
      if (await target.count()) await target.click();
      await page.getByRole('button', { name: `Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`, exact: true }).waitFor();
      await page.waitForFunction(expected => document.documentElement.dataset.theme === expected, theme);
      await page.waitForTimeout(600); // Let the existing theme/motion transition settle before capture.
      await page.screenshot({ path: `artifacts/ui-review/ai-beta-${width}-${theme}.png`, fullPage: true });
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `Overflow at ${width}/${theme}`);
    }
  }
  for (const route of ['/', '/competitors', '/videos', '/reports']) {
    await page.goto(`http://127.0.0.3:4421${route}`);
    assert.equal(await page.getByText('Application error', { exact: false }).count(), 0);
    console.log('Rendered', route);
  }
  assert.deepEqual(errors, []);
  console.log('AI search, six viewport/theme screenshots, dashboard routes and runtime checks passed.');
} finally { await browser.close(); }
