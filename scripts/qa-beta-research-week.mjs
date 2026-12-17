import { chromium } from '@playwright/test';
import assert from 'node:assert/strict';
import { mkdir } from 'node:fs/promises';
const origin = 'http://127.0.0.3:4421';
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  assert.equal((await context.request.post(`${origin}/api/auth/login`, { data: {
    email: 'admin@demo.gnn.local', password: 'DemoPassword!123', privacy_policy_accepted: true
  }})).status(), 200);
  const days = Array.from({ length: 7 }, (_, i) => `2026-10-${22 + i}`);
  const counts = [];
  for (const day of days) {
    const response = await context.request.get(`${origin}/api/ai-beta/classifier-review/daily-report?report_date=${day}`);
    assert.equal(response.status(), 200, await response.text());
    const report = await response.json();
    assert.equal(report.synthetic, false);
    assert.equal(report.research_only, true);
    assert.equal(report.dataset_total, 5415);
    assert.deepEqual(report.available_dates, days);
    assert.equal(report.report_date, day);
    const linked = report.slots.flatMap(s => s.columns.flatMap(c => [...c.clips, ...c.full]));
    assert.ok(linked.every(r => r.episode_date === day && r.synthetic === false));
    for (const s of report.slots) for (const c of s.columns) {
      const included = [...c.clips, ...c.full];
      assert.equal(c.total_views, included.length ? included.reduce((n, r) => n + r.views, 0) : null);
    }
    counts.push({ day, linked: linked.length, published: report.published_on_date, unresolved: report.unresolved_on_date });
  }
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.goto(`${origin}/reports?demo=classifier&view=daily&report_date=2026-10-28&basis=episode`, { timeout: 120000 });
  await page.getByRole('heading', { name: 'Daily program & clip report' }).waitFor();
  await page.getByRole('table', { name: 'M - Th research prediction worksheet' }).waitFor();
  assert.match(await page.locator('[data-cell="I1"]').innerText(), /RESEARCH PREDICTIONS/);
  assert.ok(await page.getByRole('link', { name: /^Open .* on YouTube/ }).count() > 0, 'Actual linked candidate cells exist');
  await page.getByText('Inspect upload evidence · 7PM', { exact: true }).click();
  const first = await page.getByRole('combobox', { name: 'Video evidence' }).locator('option').nth(1).getAttribute('value');
  assert.ok(first, 'Included evidence can be inspected separately');
  await page.getByRole('combobox', { name: 'Video evidence' }).selectOption(first);
  await page.getByRole('region', { name: 'Real upload evidence' }).waitFor();
  const closeBox = await page.getByRole('button', { name: 'Close evidence' }).boundingBox();
  assert.ok(closeBox && closeBox.x >= 0 && closeBox.x + closeBox.width <= 1440, 'Inspector controls stay inside the workspace, not off the wide worksheet');
  assert.match(await page.getByRole('link', { name: 'View original YouTube upload' }).getAttribute('href'), /^https:\/\/www.youtube.com\/watch\?v=/);
  await page.getByRole('button', { name: 'Close evidence' }).click();
  await mkdir('artifacts/ui-review', { recursive: true });
  for (const width of [1440, 768, 360]) for (const theme of ['dark', 'light']) {
    await page.setViewportSize({ width, height: 1000 });
    if (await page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true }).count()) await page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true }).click();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `${width}/${theme} overflow`);
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }));
    await page.screenshot({ path: `artifacts/ui-review/research-daily-${width}-${theme}.png`, animations: 'disabled' });
  }
  for (const slot of ['8PM', '10PM', '7PM']) {
    await page.getByRole('button', { name: slot, exact: true }).click();
    assert.equal(await page.getByRole('button', { name: slot, exact: true }).getAttribute('aria-pressed'), 'true');
  }
  await page.getByRole('combobox', { name: 'Episode date' }).selectOption('2026-10-22');
  await page.getByRole('button', { name: 'Load daily report' }).click();
  await page.waitForURL(/report_date=2026-10-22/);
  await page.getByRole('combobox', { name: 'Episode date' }).waitFor();
  await page.getByText('DAILY RESEARCH REPORT · REAL METADATA, UNVERIFIED LINKS', { exact: true }).waitFor();
  await mkdir('outputs/research-week-20261029', { recursive: true });
  const [daily] = await Promise.all([page.waitForEvent('download', { timeout: 120000 }),
    page.getByRole('button', { name: 'Download daily Excel (.xlsx)' }).click()]);
  assert.equal(await daily.failure(), null);
  await daily.saveAs('outputs/research-week-20261029/research-program-report-2026-10-22.xlsx');
  const [week] = await Promise.all([page.waitForEvent('download', { timeout: 240000 }),
    page.getByRole('button', { name: 'Download all 7 daily files (.zip)' }).click()]);
  assert.equal(await week.failure(), null);
  await week.saveAs('outputs/research-week-20261029/research-daily-program-reports.zip');
  await page.getByRole('navigation', { name: 'Beta report demos' }).getByRole('link', { name: 'Excel report demo' }).click();
  await page.getByRole('heading', { name: 'Social Media Analytics', exact: true }).waitFor();
  await page.getByText('SYNTHETIC REPORT · NOT YOUTUBE PERFORMANCE DATA', { exact: true }).waitFor();
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ total: 5415, days: counts, dailyXlsx: 'passed', weekZip: 'passed',
    referenceLayout: 'preserved', views: [1440, 768, 360], themes: ['dark', 'light'], browserErrors: errors }));
} finally { await browser.close(); }
