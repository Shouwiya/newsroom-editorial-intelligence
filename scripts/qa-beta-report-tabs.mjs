import { chromium } from '@playwright/test';
import assert from 'node:assert/strict';
import { mkdir } from 'node:fs/promises';

const origin = 'http://127.0.0.3:4421';
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const login = await context.request.post(`${origin}/api/auth/login`, { data: {
    email: 'admin@demo.gnn.local', password: 'DemoPassword!123', privacy_policy_accepted: true
  }});
  assert.equal(login.status(), 200);
  const reportResponse = await context.request.get(`${origin}/api/ai-beta/program-report`, { timeout: 120000 });
  assert.equal(reportResponse.status(), 200);
  const baseline = await reportResponse.json();
  assert.equal(baseline.synthetic, true);
  // Known persisted fixture date for worksheet behavior, not classifier tuning/accuracy.
  const date = baseline.available_dates.includes('2026-10-18') ? '2026-10-18' : baseline.available_dates[0];
  const researchResponse = await context.request.get(`${origin}/api/ai-beta/classifier-review`);
  assert.equal(researchResponse.status(), 200, await researchResponse.text());
  const research = await researchResponse.json();
  assert.equal(research.synthetic, false);
  assert.equal(research.research_only, true);
  assert.equal(research.accuracy, null);
  const expectedVideos = Number(process.env.RESEARCH_EXPECTED_VIDEOS || 5415);
  assert.equal(research.totals.videos, expectedVideos);
  const expectedDunya = expectedVideos === 5415 ? 939 : 500;
  assert.ok(research.items.length < 100, 'Initial group previews stay bounded');
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.goto(`${origin}/reports?report_date=${date}`, { timeout: 120000 });
  await page.getByRole('heading', { name: 'Social Media Analytics', exact: true }).waitFor();
  const tabs = page.getByRole('navigation', { name: 'Beta report demos' });
  assert.equal(await tabs.getByRole('link', { name: 'Excel report demo' }).getAttribute('aria-current'), 'page');
  for (const slot of ['8PM', '10PM', '7PM']) {
    await page.getByRole('button', { name: slot, exact: true }).click();
    assert.equal(await page.getByRole('button', { name: slot, exact: true }).getAttribute('aria-pressed'), 'true');
  }
  await page.getByRole('button', { name: 'Add time slot' }).waitFor();
  await page.evaluate(() => { window.__betaTabProbe = 'same-document'; });
  await tabs.getByRole('link', { name: 'Real-data AI review' }).click();
  await page.getByRole('heading', { name: 'Episode candidates & program inboxes' }).waitFor();
  assert.equal(await page.evaluate(() => window.__betaTabProbe), 'same-document');
  assert.equal(page.frames().length, 1, 'Native React content, not an embedded separate website');
  await page.getByText('Not measured', { exact: true }).waitFor();
  assert.equal(await tabs.getByRole('link', { name: 'Real-data AI review' }).getAttribute('aria-current'), 'page');
  assert.equal(await page.locator('[data-cell="B2"]').count(), 0, 'Synthetic worksheet not mixed into real review');
  await mkdir('artifacts/ui-review', { recursive: true });
  for (const width of [1440, 1200, 768, 360]) for (const theme of ['dark', 'light']) {
    await page.setViewportSize({ width, height: 1000 });
    if (await page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true }).count()) {
      await page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true }).click();
    }
    await page.waitForFunction(t => document.documentElement.dataset.theme === t, theme);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `${width}/${theme}: overflow`);
    await page.screenshot({ path: `artifacts/ui-review/beta-classifier-${width}-${theme}.png`, animations: 'disabled' });
  }
  await page.getByRole('link', { name: 'All uploads', exact: true }).click();
  await page.getByRole('heading', { name: 'All model predictions' }).waitFor();
  const form = page.getByRole('form', { name: 'Filter real-data predictions' });
  await form.getByRole('combobox', { name: 'Channel', exact: true }).selectOption('Dunya');
  await form.getByRole('button', { name: 'Apply filters' }).click();
  await page.waitForURL(/channel=Dunya/);
  await page.getByRole('status').filter({ hasText: `${expectedDunya} matching uploads` }).waitFor();
  assert.equal(await form.getByRole('combobox', { name: 'Channel', exact: true }).inputValue(), 'Dunya');
  await page.getByRole('link', { name: 'Next', exact: true }).click();
  await page.getByText(`Page 2 of ${Math.ceil(expectedDunya / 20)}`, { exact: true }).waitFor();
  const [csv] = await Promise.all([
    page.waitForEvent('download'), page.getByRole('link', { name: 'Download prediction / review CSV', exact: true }).click()
  ]);
  assert.equal(await csv.failure(), null);
  const scopedCsv = await (await context.request.get(`${origin}/api/ai-beta/classifier-review/export.csv?channel=Dunya`)).text();
  assert.ok(scopedCsv.includes('confirmed_class,confirmed_program,confirmed_episode_date'));
  await tabs.getByRole('link', { name: 'Excel report demo', exact: true }).click();
  await page.getByRole('heading', { name: 'Social Media Analytics', exact: true }).waitFor();
  assert.equal(new URL(page.url()).searchParams.get('report_date'), date, 'Selected Excel date survives AI tab filters and pagination');
  assert.equal(await page.evaluate(() => window.__betaTabProbe), 'same-document');
  const [xlsx] = await Promise.all([
    page.waitForEvent('download', { timeout: 120000 }), page.getByRole('button', { name: 'Download Excel (.xlsx)' }).click()
  ]);
  assert.equal(await xlsx.failure(), null);
  await mkdir('outputs/program-report-beta', { recursive: true });
  await xlsx.saveAs('outputs/program-report-beta/tabs-regression.xlsx');
  for (const width of [1440, 768, 360]) for (const theme of ['dark', 'light']) {
    await page.setViewportSize({ width, height: 1000 });
    if (await page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true }).count()) await page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true }).click();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `Excel ${width}/${theme}: overflow`);
    await page.screenshot({ path: `artifacts/ui-review/beta-excel-tabs-${width}-${theme}.png`, animations: 'disabled' });
  }
  const after = await (await context.request.get(`${origin}/api/ai-beta/program-report`)).json();
  assert.equal(after.synthetic, true);
  assert.deepEqual(after.slots.map(s => s.columns.map(c => c.total_views)), baseline.slots.map(s => s.columns.map(c => c.total_views)));
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ tabs: 'same beta shell, client-side navigation', realUploads: expectedVideos,
    classifierViewports: [1440, 1200, 768, 360], themes: ['dark', 'light'],
    filters: 'passed', pagination: 'passed', csv: 'passed', excelDownload: 'passed',
    syntheticReportTotals: 'unchanged', browserErrors: errors }));
} finally { await browser.close(); }
