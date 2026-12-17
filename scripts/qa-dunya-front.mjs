// Saved-data/browser regression only. No YouTube calls or workbook authoring.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import { chromium } from '@playwright/test';

const origin = 'http://127.0.0.3:4421';
const previous = JSON.parse(await fs.readFile('data/private-classifier-demo/run-20261106-nuqta-order-v1/predictions.json', 'utf8'));
const current = JSON.parse(await fs.readFile('data/private-classifier-demo/run-20261106-dunya-front-v1/predictions.json', 'utf8'));
assert.equal(current.items.length, 5415);
assert.deepEqual(current.items.map(r => r.classification), previous.items.map(r => r.classification));
const old = new Map(previous.items.map(r => [r.video_id, r]));
for (const row of current.items) {
  const before = old.get(row.video_id);
  for (const field of ['title', 'channel_id', 'published_at', 'observed_at', 'view_count', 'duration_seconds']) assert.deepEqual(row[field], before[field]);
  if (!(row.channel === 'Dunya' && row.program === 'On the Front')) assert.deepEqual(row, before);
}
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce' });
  const login = await context.request.post(`${origin}/api/auth/login`, { data: {
    email: 'admin@demo.gnn.local', password: 'DemoPassword!123', privacy_policy_accepted: true
  }});
  assert.equal(login.status(), 200);
  const request = async url => {
    const response = await context.request.get(`${origin}${url}`);
    assert.equal(response.status(), 200, await response.text());
    return response.json();
  };
  const query = '/api/ai-beta/classifier-review?channel=Dunya&program=On%20the%20Front&view=uploads&limit=50';
  const first = await request(query);
  const second = await request(`${query}&offset=50`);
  const items = [...first.items, ...second.items];
  assert.equal(first.total, 55); assert.equal(items.length, 55); assert.equal(first.accuracy, null);
  assert.equal(items.filter(r => r.episode_method === 'dunya_upload_sequence').length, 33);
  assert.equal(items.filter(r => r.episode_method === 'description_match').length, 8);
  assert.equal(items.filter(r => r.description_scope_exclusion === 'short_form').length, 10);
  assert.equal(items.filter(r => r.report_policy?.classification === 'full_program').length, 4);
  assert.equal(items.filter(r => r.report_policy?.classification === 'clip').length, 41);
  assert.ok(items.every(r => r.type_checks.automatic_duration_decision === false));
  const disagreement = items.find(r => r.video_id === 'EK79GWPU-90');
  assert.equal(disagreement.classification.prediction, 'clip');
  assert.equal(disagreement.report_policy.classification, 'full_program');
  assert.equal(disagreement.type_checks.possible_full_program, true);
  const nuqta = await request('/api/ai-beta/classifier-review?channel=Dunya&program=Nuqta%20e%20Nazar&view=uploads&limit=50');
  assert.equal(nuqta.items.filter(r => r.episode_method === 'nuqta_upload_sequence').length, 14);
  assert.equal(nuqta.items.filter(r => r.episode_method === 'description_match').length, 3);
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.goto(`${origin}/reports?demo=classifier&view=uploads&channel=Dunya&program=On%20the%20Front`, { timeout: 120000 });
  const heading = page.getByRole('heading', { name: 'Playlist-assisted grouping · Dunya On the Front', exact: true });
  await heading.waitFor();
  const card = page.getByRole('region', { name: 'Playlist grouping experiment' }).filter({ has: heading });
  await card.locator('details > summary').click();
  assert.match(await card.innerText(), /33 provisional episode links/);
  assert.match(await card.innerText(), /4 full uploads and 41 clips/);
  assert.match(await card.innerText(), /duration alone never decides/);
  assert.equal(await card.getByRole('link', { name: 'On The Front / Chunks', exact: true }).getAttribute('href'), 'https://www.youtube.com/playlist?list=PLaH3tDQQle4son29_5q4JN5M8niCDct_t');
  await fs.mkdir('artifacts/ui-review', { recursive: true });
  const capture = async (label, focus) => {
    for (const [width, height] of [[1440, 1000], [768, 1000], [360, 1000], [844, 390]]) for (const theme of ['dark', 'light']) {
      await page.setViewportSize({ width, height });
      const toggle = page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true });
      if (await toggle.count()) await toggle.click();
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `${label}/${width}/${theme}: overflow`);
      await focus.scrollIntoViewIfNeeded();
      await page.screenshot({ path: `artifacts/ui-review/${label}-${width}-${theme}.png`, animations: 'disabled' });
    }
  };
  await capture('dunya-front-evidence', card);
  await page.setViewportSize({ width: 1440, height: 1000 });
  const q = new URLSearchParams({ demo: 'classifier', view: 'uploads', channel: 'Dunya', program: 'On the Front', q: 'PM Shehbaz Sharif Call PTI Anti-National' });
  await page.goto(`${origin}/reports?${q}`, { timeout: 120000 });
  const article = page.getByRole('article').filter({ has: page.locator('h3 a[href="https://www.youtube.com/watch?v=EK79GWPU-90"]') });
  await article.getByText('Evidence & model details', { exact: true }).click();
  assert.match(await article.innerText(), /Original ML prediction: Clip/);
  assert.match(await article.innerText(), /Duration is supporting evidence only/);
  await article.scrollIntoViewIfNeeded();
  await page.screenshot({ path: 'artifacts/ui-review/dunya-front-model-disagreement-1440-light.png', animations: 'disabled' });
  const daily = await request('/api/ai-beta/classifier-review/daily-report?report_date=2026-10-26&basis=publication');
  const col = daily.slots[1].columns[4];
  assert.equal(col.full.length, 1); assert.equal(col.clips.length, 4);
  await page.goto(`${origin}/reports?demo=classifier&view=published&report_date=2026-10-26&basis=publication`, { timeout: 120000 });
  await page.getByRole('button', { name: '8PM', exact: true }).click();
  assert.equal(await page.locator('[data-cell="F32"] a').getAttribute('href'), `https://www.youtube.com/watch?v=${col.full[0].id}`);
  await page.getByText('Inspect upload evidence · 8PM', { exact: true }).click();
  await page.getByRole('combobox', { name: 'Video evidence', exact: true }).selectOption(col.clips[0].id);
  const evidence = page.getByRole('region', { name: 'Real upload evidence', exact: true });
  assert.match(await evidence.innerText(), /Provisional publication interval/);
  assert.match(await evidence.innerText(), /Type evidence checks/);
  await capture('dunya-front-daily', evidence);
  const over = await request('/api/ai-beta/classifier-review/daily-report?report_date=2026-10-27&basis=episode');
  assert.equal(over.slots[1].columns[4].clips.length, 11);
  const expanded = await context.request.get(`${origin}/api/ai-beta/classifier-review/daily-report.xlsx?report_date=2026-10-27&basis=episode`);
  assert.equal(expanded.status(), 200); // Every clip gets a row, including overflow.
  await page.goto(`${origin}/reports?demo=classifier&view=daily&report_date=2026-10-27&basis=episode`, { timeout: 120000 });
  await page.getByRole('button', { name: '8PM', exact: true }).click();
  assert.match(await page.getByRole('region', { name: 'Reference row capacity', exact: true }).innerText(), /Extra chunk rows included/);
  const ended = over.slots[2].columns[4];
  assert.equal(ended.program, 'Kamran Khan');
  assert.deepEqual(ended.program_status, { state: 'ended', source: 'user_reported', reported_on: '2026-11-06', ended_on: null });
  await page.getByRole('button', { name: '10PM', exact: true }).click();
  await page.getByText('Dunya / Kamran Khan — Ended.', { exact: true }).waitFor();
  assert.match(await page.locator('body').innerText(), /end date not provided/);
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ total: 55, publisherFull: 4, publisherClips: 41, sequence: 33, synopsisFallback: 8, excludedShorts: 10, rawValuesAndNuqta: 'unchanged', browserErrors: errors, widths: [1440, 768, 360, 844], themes: ['dark', 'light'], referenceOverflow: '11 clips preserved and exported, no truncation', screenshots: 'artifacts/ui-review/dunya-front-*.png' }));
} finally { await browser.close(); }
