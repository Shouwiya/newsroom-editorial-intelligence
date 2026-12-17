import assert from 'node:assert/strict';
import { mkdir } from 'node:fs/promises';
import { chromium } from '@playwright/test';

const origin = 'http://127.0.0.1:4441';
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const response = await context.request.get(`${origin}/predictions.json`);
  assert.equal(response.status(), 200);
  const report = await response.json();
  assert.equal(report.format, 'private-classifier-research-v1');
  assert.equal(report.synthetic, false);
  assert.equal(report.accuracy, null);
  assert.equal(report.ground_truth_count, 0);
  assert.equal(report.items.length, 2500);
  assert.equal(Object.values(report.counts).reduce((a, b) => a + b, 0), 2500);
  assert.equal(new Set(report.items.map(r => r.channel)).size, 5);
  assert.equal(new Set(report.items.map(r => r.video_id)).size, 2500);
  assert.ok(report.items.every(r => r.source === 'youtube_api' && !r.video_id.startsWith('ML_BETA')));
  const byId = new Map(report.items.map(r => [r.video_id, r]));
  for (const group of report.groups) for (const id of group.videos) {
    const row = byId.get(id);
    assert.equal(group.channel, row.channel);
    assert.equal(group.program, row.program);
    assert.equal(group.episode_date, row.episode_date);
  }
  const page = await context.newPage();
  const errors = [], external = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
  page.on('request', request => { if (!request.url().startsWith(origin)) external.push(request.url()); });
  await page.goto(origin);
  await page.getByRole('heading', { name: 'Episode candidates & program inboxes' }).waitFor();
  await page.getByText('Not measured', { exact: true }).waitFor();
  await mkdir('artifacts/ui-review', { recursive: true });
  for (const width of [1440, 1200, 768, 360]) for (const theme of ['dark', 'light']) {
    await page.setViewportSize({ width, height: 1000 });
    const current = await page.locator('html').getAttribute('data-theme');
    if (current !== theme) await page.getByRole('button', { name: `${theme === 'light' ? 'Light' : 'Dark'} mode` }).click();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `Overflow: ${width}/${theme}`);
    await page.screenshot({ path: `artifacts/ui-review/private-ai-${width}-${theme}.png`, animations: 'disabled' });
  }
  await page.getByRole('button', { name: 'All uploads', exact: true }).click();
  assert.equal(await page.locator('.upload').count(), 20);
  await page.getByRole('combobox', { name: 'Channel', exact: true }).selectOption('Dunya');
  await page.getByRole('status').filter({ hasText: '500 uploads' }).waitFor();
  assert.ok((await page.locator('.upload').allTextContents()).every(t => t.startsWith('Dunya')));
  await page.getByRole('button', { name: 'Next', exact: true }).click();
  await page.getByText('Page 2 of 25', { exact: true }).waitFor();
  await page.getByRole('combobox', { name: 'Model prediction' }).selectOption('full_program');
  assert.ok((await page.locator('.prediction-panel .badge').allTextContents()).every(t => t === 'Proposed full program'));
  await page.getByRole('combobox', { name: 'Channel', exact: true }).selectOption('');
  await page.getByRole('combobox', { name: 'Model prediction' }).selectOption('');
  await page.getByRole('button', { name: 'Unassigned', exact: true }).click();
  assert.equal(await page.locator('.upload').count(), 20);
  await page.getByRole('searchbox', { name: 'Search titles' }).fill('UNMATCHABLE-TEST-QUERY');
  await page.getByText('No results in this view.', { exact: false }).waitFor();
  await page.getByRole('searchbox', { name: 'Search titles' }).fill('');
  await page.getByRole('button', { name: 'Episode groups', exact: true }).click();
  const [download] = await Promise.all([
    page.waitForEvent('download'), page.getByRole('link', { name: 'Download predictions + blank review columns' }).click()
  ]);
  assert.equal(await download.failure(), null);
  const csv = await (await context.request.get(`${origin}/predictions.csv`)).text();
  assert.ok(csv.includes('predicted_class,model_score,proposed_program,proposed_episode_date,source_url,confirmed_class'));
  assert.ok(await page.locator('.episode').count() > 0);
  // Source title XSS stays inert, even with adversarial metadata in the JSON response.
  const malicious = structuredClone(report);
  malicious.items[0].title = '</script><img src=x onerror="window.injected=true">';
  await page.route('**/predictions.json', route => route.fulfill({ json: malicious }));
  await page.reload();
  await page.getByRole('heading', { name: 'Episode candidates & program inboxes' }).waitFor();
  await page.getByRole('button', { name: 'All uploads', exact: true }).click();
  await page.getByText(malicious.items[0].title, { exact: true }).waitFor();
  assert.equal(await page.evaluate(() => window.injected), undefined);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.setViewportSize({ width: 844, height: 390 });
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
  assert.deepEqual(external, []);
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ realUploads: report.items.length, predictions: report.counts,
    episodeCandidates: report.groups.filter(g => g.episode_date).length,
    programInboxes: report.groups.filter(g => !g.episode_date).length,
    accuracy: null, viewports: [1440, 1200, 768, 360], themes: ['dark', 'light'],
    filters: 'passed', pagination: 'passed', csv: 'passed', xss: 'passed', externalRequests: external, browserErrors: errors }));
} finally { await browser.close(); }
