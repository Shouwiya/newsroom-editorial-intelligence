// Saved metadata only: browser checks and real daily/weekly download paths.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import { chromium } from '@playwright/test';
import template from '../apps/web/src/lib/sm-analytics-layout.json' with { type: 'json' };
import { resolveReferenceLayout } from '../apps/web/src/lib/reference-program-layout.mjs';

const origin = 'http://127.0.0.3:4421';
const directory = 'outputs/report-overflow-20261106';
await fs.mkdir(directory, { recursive: true });
await fs.mkdir('artifacts/ui-review', { recursive: true });
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce' });
  const login = await context.request.post(`${origin}/api/auth/login`, { data: {
    email: 'admin@demo.gnn.local', password: 'DemoPassword!123', privacy_policy_accepted: true,
  } });
  assert.equal(login.status(), 200);
  const page = await context.newPage(), errors = [];
  page.on('pageerror', error => errors.push(error.message));
  const response = await context.request.get(`${origin}/api/ai-beta/classifier-review/daily-report?report_date=2026-10-27&basis=episode`);
  assert.equal(response.status(), 200);
  const data = await response.json(), resolved = resolveReferenceLayout(template, data.slots);
  const clips = data.slots[1].columns[4].clips;
  assert.equal(clips.length, 11);
  await page.goto(`${origin}/reports?demo=classifier&view=daily&report_date=2026-10-27&basis=episode`, { timeout: 120000 });
  const region = page.getByRole('region', { name: 'Reference Excel worksheet' });
  await region.waitFor();
  for (const [width, height] of [[1440, 1000], [768, 1000], [360, 1000], [844, 390]]) {
    for (const theme of ['dark', 'light']) {
      await page.setViewportSize({ width, height });
      const toggle = page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true });
      if (await toggle.count()) await toggle.click();
      await page.getByRole('button', { name: '8PM', exact: true }).click();
      const block = resolved.blocks[1];
      const last = region.locator(`[data-cell="F${block.full - 1}"] a`);
      assert.equal(await last.getAttribute('href'), `https://www.youtube.com/watch?v=${clips.at(-1).id}`);
      await last.scrollIntoViewIfNeeded();
      assert.equal(await region.locator(`[data-cell="F${block.full}"] a`).getAttribute('href'),
        `https://www.youtube.com/watch?v=${data.slots[1].columns[4].full[0].id}`);
      assert.equal(await region.locator(`[data-cell="F${block.total}"]`).textContent(), String(data.slots[1].columns[4].total_views.toLocaleString('en-US')));
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `${width}/${theme}: page overflow`);
      assert.ok(await region.evaluate(element => element.scrollWidth > element.clientWidth), 'Wide reference stays locally scrollable');
      await region.evaluate(element => element.scrollIntoView({ block: 'start', behavior: 'instant' }));
      await page.screenshot({ path: `artifacts/ui-review/report-overflow-${width}-${theme}.png`, animations: 'disabled' });
      await page.getByRole('button', { name: '10PM', exact: true }).click();
      const targetTop = resolved.rows.slice(0, resolved.blocks[2].header - 1).reduce((sum, size) => sum + size, 0);
      const scrollTop = await region.evaluate(element => element.scrollTop);
      const max = await region.evaluate(element => element.scrollHeight - element.clientHeight);
      assert.ok(Math.abs(scrollTop - Math.min(targetTop, max)) < 2, 'Tabs follow shifted blocks');
    }
  }
  // Click the actual download button rather than only fetching the endpoint.
  const [download] = await Promise.all([
    page.waitForEvent('download', { timeout: 120000 }),
    page.getByRole('button', { name: 'Download daily Excel (.xlsx)' }).click(),
  ]);
  assert.equal(await download.failure(), null);
  await download.saveAs(`${directory}/research-program-report-2026-10-27.xlsx`);
  for (const basis of ['episode', 'publication']) {
    const week = await context.request.get(`${origin}/api/ai-beta/classifier-review/week.zip?basis=${basis}`, { timeout: 240000 });
    assert.equal(week.status(), 200, week.status() === 200 ? '' : await week.text());
    await fs.writeFile(`${directory}/week-${basis}.zip`, await week.body());
  }
  await page.getByRole('navigation', { name: 'Beta report demos' }).getByRole('link', { name: 'Excel report demo' }).click();
  await page.getByRole('table', { name: 'M - Th synthetic worksheet' }).waitFor();
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ widths: [1440, 768, 360, 844], themes: ['dark', 'light'],
    browser: 'headless Chromium', realClipsDisplayed: 11, dailyDownload: 'passed',
    weeklyDownloads: ['episode', 'publication'], syntheticPreview: 'passed', errors, directory }));
} finally { await browser.close(); }
