// Focused regression for saved research metadata, not the live collector/database.
import { chromium } from '@playwright/test';
import assert from 'node:assert/strict';
import { mkdir, readFile } from 'node:fs/promises';

const origin = 'http://127.0.0.3:4421';
const baseline = JSON.parse(await readFile('data/private-classifier-demo/run-20261029-week/predictions.json', 'utf8'));
const rebuilt = JSON.parse(await readFile('data/private-classifier-demo/run-20261029-news-edge-datefix-v2/predictions.json', 'utf8'));
assert.deepEqual(rebuilt.items.map(r => r.classification), baseline.items.map(r => r.classification));
assert.deepEqual(rebuilt.items.filter(r => r.channel !== 'GNN'), baseline.items.filter(r => r.channel !== 'GNN'));
assert.deepEqual(rebuilt.items.map(r => [r.video_id, r.title, r.observed_at, r.record_hash]),
  baseline.items.map(r => [r.video_id, r.title, r.observed_at, r.record_hash]));

const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce' });
  // Verify the external destination without loading YouTube or playing a video.
  await context.route('https://www.youtube.com/**', route => route.fulfill({ status: 200, contentType: 'text/plain', body: 'External navigation verified.' }));
  assert.equal((await context.request.post(`${origin}/api/auth/login`, { data: {
    email: 'admin@demo.gnn.local', password: 'DemoPassword!123', privacy_policy_accepted: true
  }})).status(), 200);
  const scope = await (await context.request.get(`${origin}/api/ai-beta/classifier-review?view=uploads&channel=GNN&program=News%20Edge&limit=50`)).json();
  assert.equal(scope.total, 28);
  assert.equal(scope.totals.videos, 5415);
  assert.equal(scope.accuracy, null);
  assert.deepEqual(scope.totals.counts, { clip: 5232, full_program: 168, unknown: 15 });
  assert.equal(scope.playlist_programs.find(p => p.program === 'News Edge').playlist_id, 'PLNSD0EXJ-HpK_gY2a53RntX_mfd2JMX_w');
  for (const [id, date] of [['qpbblX_7h00', '2026-10-26'], ['JMoaSYzmd5s', '2026-10-27']]) {
    const row = scope.items.find(r => r.video_id === id);
    assert.equal(row.program, 'News Edge');
    assert.equal(row.episode_date, date);
    assert.equal(row.episode_method, 'explicit_title');
    assert.equal(row.classification.prediction, 'full_program');
  }
  // The supplied 29 October video must not silently enter a 22–28 October intake.
  assert.ok(!rebuilt.items.some(r => r.video_id === '_Aqo6BdTOMc'));
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await mkdir('artifacts/ui-review', { recursive: true });
  for (const [day, id, clips] of [['2026-10-26', 'qpbblX_7h00', 3], ['2026-10-27', 'JMoaSYzmd5s', 5]]) {
    const response = await context.request.get(`${origin}/api/ai-beta/classifier-review/daily-report?report_date=${day}`);
    assert.equal(response.status(), 200);
    const data = await response.json();
    const gnn = data.slots[2].columns[0];
    assert.equal(gnn.full.length, 1);
    assert.equal(gnn.full[0].id, id);
    assert.equal(gnn.clips.length, clips);
    assert.ok(gnn.clips.every(r => r.episode_method === 'upload_sequence' && /Tentative/.test(r.reason)));
    assert.equal(gnn.total_views, [...gnn.clips, ...gnn.full].reduce((n, r) => n + r.views, 0));
    await page.goto(`${origin}/reports?demo=classifier&view=daily&report_date=${day}&basis=episode`, { timeout: 120000 });
    await page.getByRole('navigation', { name: 'Real report time slots' }).getByRole('button', { name: '10PM', exact: true }).click();
    const fullCell = page.locator('[data-cell="B50"] a');
    assert.equal(await fullCell.getAttribute('title'), gnn.full[0].title);
    assert.equal(await fullCell.getAttribute('href'), `https://www.youtube.com/watch?v=${id}`);
    assert.equal(await fullCell.evaluate(a => getComputedStyle(a).color), 'rgb(5, 99, 193)');
    assert.match(await fullCell.evaluate(a => getComputedStyle(a).textDecorationLine), /underline/);
    await fullCell.focus();
    const [popup] = await Promise.all([context.waitForEvent('page'), page.keyboard.press('Enter')]);
    await popup.waitForLoadState('domcontentloaded');
    assert.equal(popup.url(), `https://www.youtube.com/watch?v=${id}`);
    await popup.close();
    const clipCell = page.locator('[data-cell="B40"] a');
    assert.equal(await clipCell.getAttribute('href'), `https://www.youtube.com/watch?v=${gnn.clips[0].id}`);
    const [clipPopup] = await Promise.all([context.waitForEvent('page'), clipCell.click()]);
    await clipPopup.waitForLoadState('domcontentloaded');
    assert.equal(clipPopup.url(), `https://www.youtube.com/watch?v=${gnn.clips[0].id}`);
    await clipPopup.close();
    assert.ok(page.url().includes(`report_date=${day}`), 'Opening a video keeps the report scope');
    assert.equal(await page.locator('[data-cell="B51"] a').count(), 0);
    await page.getByText('Inspect upload evidence · 10PM', { exact: true }).click();
    await page.getByRole('combobox', { name: 'Video evidence' }).selectOption(id);
    assert.equal(await page.getByRole('region', { name: 'Real upload evidence' }).getByRole('link', { name: 'View original YouTube upload' }).getAttribute('href'), `https://www.youtube.com/watch?v=${id}`);
    await page.getByRole('button', { name: 'Close evidence' }).click();
  }
  for (const width of [1440, 768, 360, 844]) for (const theme of ['dark', 'light']) {
    await page.setViewportSize({ width, height: width === 844 ? 390 : 1000 });
    const toggle = page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true });
    if (await toggle.count()) await toggle.click();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `${width}/${theme}: no page overflow`);
    await page.getByRole('navigation', { name: 'Real report time slots' }).getByRole('button', { name: '7PM', exact: true }).click();
    await page.getByRole('region', { name: 'Reference Excel worksheet' }).scrollIntoViewIfNeeded();
    assert.equal(await page.locator('[data-cell="B2"] a').evaluate(a => getComputedStyle(a).color), 'rgb(5, 99, 193)');
    await page.screenshot({ path: `artifacts/ui-review/worksheet-video-links-${width}-${theme}.png`, animations: 'disabled' });
  }
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ newsEdge26: '1 full + 3 provisional clips', newsEdge27: '1 full + 5 provisional clips',
    frozenPredictions: 'unchanged', sourceMetadata: 'unchanged', otherChannels: 'unchanged', directVideoLinks: 'blue, underlined and keyboard-openable in a new tab', browserErrors: errors }));
} finally { await browser.close(); }
