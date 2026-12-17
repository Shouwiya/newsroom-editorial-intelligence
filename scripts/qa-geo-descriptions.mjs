// Real running-beta QA. Reads saved observations; no YouTube discovery/playback.
import assert from 'node:assert/strict';
import { readFile, mkdir, writeFile } from 'node:fs/promises';
import { chromium } from '@playwright/test';

const origin = 'http://127.0.0.3:4421';
const baseline = JSON.parse(await readFile('data/private-classifier-demo/run-20261106-dunya-front-v1/predictions.json', 'utf8'));
const current = JSON.parse(await readFile('data/private-classifier-demo/run-20261107-geo-headers-v1/predictions.json', 'utf8'));
assert.deepEqual(current.items.map(r => r.classification), baseline.items.map(r => r.classification));
assert.deepEqual(current.items.filter(r => r.channel !== 'Geo'), baseline.items.filter(r => r.channel !== 'Geo'));
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce' });
  const login = await context.request.post(`${origin}/api/auth/login`, { data: {
    email: 'admin@demo.gnn.local', password: 'DemoPassword!123', privacy_policy_accepted: true,
  } });
  assert.equal(login.status(), 200);
  const json = async path => {
    const response = await context.request.get(`${origin}/api/ai-beta/${path}`, { timeout: 120000 });
    assert.equal(response.status(), 200, await response.text());
    return response.json();
  };
  const before = await json('programme-playlists');
  const shows = ['Report Card', 'Capital Talk', 'Shahzaib Khanzada'];
  for (const program of shows) {
    const data = await json(`classifier-review?view=uploads&channel=Geo&program=${encodeURIComponent(program)}&limit=50`);
    assert.equal(data.accuracy, null);
    assert.ok(data.items.every(r => r.channel === 'Geo' && r.program === program && r.geo_evidence));
    assert.ok(data.playlist_programs.find(p => p.program === program && p.channel === 'Geo').geo_metadata_enabled);
    assert.ok(data.items.some(r => r.episode_method === 'geo_description_header'));
  }
  const totals = [];
  for (let day = 22; day <= 28; day++) {
    const daily = await json(`classifier-review/daily-report?report_date=2026-10-${day}&basis=episode`);
    const columns = daily.slots.map(s => s.columns.find(c => c.channel === 'Geo'));
    for (const column of columns) {
      const rows = [...column.clips, ...column.full];
      assert.equal(new Set(rows.map(r => r.id)).size, rows.length, 'Deduplicate panelist/monthly playlists');
      assert.ok(rows.every(r => r.episode_date === daily.report_date));
      assert.ok(rows.every(r => !/\bvlogs?\b|#shorts\b/i.test(r.title)));
      assert.equal(column.total_views, rows.length ? rows.reduce((sum, r) => sum + r.views, 0) : null);
    }
    totals.push({ day, shows: columns.map(c => ({ program: c.program, clips: c.clips.length, full: c.full.length })) });
  }
  const page = await context.newPage(), errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.goto(`${origin}/reports?demo=classifier&channel=Geo&program=Capital%20Talk&view=uploads`, { timeout: 120000 });
  const heading = page.getByRole('heading', { name: 'Playlist-assisted grouping · Geo Capital Talk' });
  await heading.waitFor();
  await page.getByText(/Geo playlist cross-check: supported/).first().waitFor();
  const details = page.locator('article details').first();
  await details.locator('summary').click();
  await details.getByLabel('Geo description header evidence').waitFor();
  await mkdir('artifacts/ui-review', { recursive: true });
  for (const [width, height] of [[1440, 1000], [768, 1000], [360, 1000], [844, 390]]) {
    for (const theme of ['dark', 'light']) {
      await page.setViewportSize({ width, height });
      const toggle = page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true });
      if (await toggle.count()) await toggle.click();
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `${width}/${theme} overflow`);
      await details.evaluate(el => el.scrollIntoView({ block: 'center', behavior: 'instant' }));
      await page.screenshot({ path: `artifacts/ui-review/geo-descriptions-${width}-${theme}.png`, animations: 'disabled' });
    }
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`${origin}/reports?demo=classifier&view=daily&report_date=2026-10-27&basis=episode`, { timeout: 120000 });
  await page.getByRole('table', { name: 'M - Th research prediction worksheet' }).waitFor();
  assert.ok(await page.locator('[data-cell="C12"] a').count(), 'Geo full programme is linked in Excel preview');
  const exportResponse = await context.request.get(`${origin}/api/ai-beta/classifier-review/daily-report.xlsx?report_date=2026-10-27&basis=episode`, { timeout: 180000 });
  assert.equal(exportResponse.status(), 200, await exportResponse.text().then(t => t.slice(0, 100)));
  const bytes = await exportResponse.body();
  assert.equal(bytes.subarray(0, 2).toString(), 'PK');
  await mkdir('outputs/geo-descriptions-20261107', { recursive: true });
  await writeFile('outputs/geo-descriptions-20261107/report-2026-10-27.xlsx', bytes);
  const after = await json('programme-playlists');
  assert.equal(after.requests_used, before.requests_used);
  assert.equal(after.last_attempt_at, before.last_attempt_at);
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ dates: totals, browserErrors: errors, frozenPredictions: 'unchanged',
    otherChannels: 'unchanged', newYouTubeRequests: 0, excel: 'downloaded', widths: [1440, 768, 360, 844], themes: ['dark', 'light'] }));
} finally { await browser.close(); }
