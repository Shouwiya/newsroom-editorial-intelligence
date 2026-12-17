import { chromium } from '@playwright/test';
import assert from 'node:assert/strict';
import { mkdir } from 'node:fs/promises';
const origin = process.env.REAL_METADATA_DEMO_URL || 'http://127.0.0.4:4431';
assert.ok(/^http:\/\/127\.0\.0\.[14]:\d+$/.test(origin), 'Local demo only');
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const login = await context.request.post(`${origin}/api/auth/login`, { data: {
    email: 'admin@demo.gnn.local', password: 'DemoPassword!123', privacy_policy_accepted: true
  }});
  assert.equal(login.status(), 200, 'Local demo login must work');
  const response = await context.request.get(`${origin}/api/metadata-demo/report`);
  assert.equal(response.status(), 200);
  const report = await response.json();
  assert.equal(report.synthetic, false);
  assert.equal(report.dataset_total, 2500);
  assert.equal(report.channels.length, 5);
  assert.ok(report.channels.every(c => c.videos === 500));
  assert.equal(report.items.length, 50);
  assert.ok(report.items.every(v => v.classification === 'unassigned' && v.episode_date === null));
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(`${origin}/reports`, { timeout: 120000 });
  await page.getByRole('heading', { name: 'Collected uploads' }).waitFor();
  assert.equal(await page.getByText('Unassigned · not classified', { exact: true }).count(), 50);
  await mkdir('artifacts/ui-review', { recursive: true });
  for (const width of [1440, 768, 360]) for (const theme of ['dark', 'light']) {
    await page.setViewportSize({ width, height: 1000 });
    await page.evaluate(t => { document.documentElement.dataset.theme = t; document.documentElement.style.colorScheme = t; }, theme);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `Overflow ${width}/${theme}`);
    await page.screenshot({ path: `artifacts/ui-review/real-report-${width}-${theme}.png`, animations: 'disabled' });
  }
  await page.getByRole('combobox', { name: 'Channel', exact: true }).selectOption(report.channels[0].id);
  await page.getByRole('button', { name: 'Apply filters' }).click();
  await page.waitForURL(/channel_id=/);
  await page.getByText('of 500 matching videos', { exact: false }).waitFor();
  const [download] = await Promise.all([
    page.waitForEvent('download'), page.getByRole('link', { name: 'Download evidence CSV' }).click()
  ]);
  assert.equal(await download.failure(), null);
  const raw = await context.request.get(`${origin}/api/metadata-demo/report.csv?channel_id=${report.channels[0].id}`);
  assert.equal(raw.status(), 200);
  assert.ok((await raw.text()).includes('confirmed_episode_date'));
  assert.equal((await context.request.get(`${origin}/api/ai-beta/program-report`)).status(), 404);
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ dataset: report.dataset_total, channels: 5, viewports: [1440, 768, 360], themes: ['dark', 'light'], source: 'real API metadata', classification: 'unassigned', browserErrors: errors }));
} finally { await browser.close(); }
