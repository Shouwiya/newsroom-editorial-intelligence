// Browser/API regression for actual cached observations, never a classifier accuracy test.
import assert from 'node:assert/strict';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { chromium } from '@playwright/test';

const origin = 'http://127.0.0.3:4421';
const run = JSON.parse(await readFile('data/private-classifier-demo/run-20261029-gnn-geo-playlists-v2/predictions.json', 'utf8'));
const baseline = JSON.parse(await readFile('data/private-classifier-demo/run-20261029-week/predictions.json', 'utf8'));
const previous = JSON.parse(await readFile('data/private-classifier-demo/run-20261029-news-edge-datefix-v2/predictions.json', 'utf8'));
assert.deepEqual(run.items.map(r => r.classification), baseline.items.map(r => r.classification));
assert.deepEqual(run.items.filter(r => r.channel === 'GNN' && r.program), previous.items.filter(r => r.channel === 'GNN' && r.program));
// Date parsing may recover a previously unsupported date on an unassigned headline.
const parserFields = new Set(['episode_date', 'date_basis', 'episode_method']);
const withoutParserFields = row => Object.fromEntries(Object.entries(row).filter(([key]) => !parserFields.has(key)));
assert.deepEqual(run.items.filter(r => r.channel === 'GNN').map(withoutParserFields), previous.items.filter(r => r.channel === 'GNN').map(withoutParserFields));
assert.deepEqual(run.items.filter(r => !['GNN', 'Geo'].includes(r.channel)), baseline.items.filter(r => !['GNN', 'Geo'].includes(r.channel)));
for (const key of ['video_id', 'title', 'published_at', 'observed_at', 'record_hash', 'view_count', 'duration_seconds', 'source']) {
  assert.deepEqual(run.items.map(r => r[key]), baseline.items.map(r => r[key]), `${key}: immutable source observations`);
}
const manifest = 'data/program-playlist-evidence/geo-reference-oct-20261029/manifest.json';
const beforeCache = await readFile(manifest, 'utf8');
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce' });
  await context.route('https://www.youtube.com/**', route => route.fulfill({ status: 200, contentType: 'text/plain', body: 'Source destination verified without playback.' }));
  const login = await context.request.post(`${origin}/api/auth/login`, { data: {
    email: 'admin@demo.gnn.local', password: 'DemoPassword!123', privacy_policy_accepted: true
  }});
  assert.equal(login.status(), 200);
  const scopeResponse = await context.request.get(`${origin}/api/ai-beta/classifier-review?view=uploads&channel=Geo&limit=50`);
  assert.equal(scopeResponse.status(), 200);
  const scope = await scopeResponse.json();
  assert.equal(scope.playlist_programs.length, 12);
  assert.equal(scope.playlist_programs.filter(p => p.channel === 'Geo').length, 3);
  assert.equal(scope.totals.videos, 5415);
  assert.deepEqual(scope.totals.counts, { clip: 5232, full_program: 168, unknown: 15 });
  assert.equal(scope.accuracy, null);
  const expected = [['Report Card', 41], ['Capital Talk', 21], ['Shahzaib Khanzada', 11]];
  for (const [program, count] of expected) {
    const response = await context.request.get(`${origin}/api/ai-beta/classifier-review?view=uploads&channel=Geo&program=${encodeURIComponent(program)}&limit=50`);
    assert.equal(response.status(), 200);
    const data = await response.json();
    assert.equal(data.total, count);
    assert.ok(data.items.every(r => r.channel === 'Geo' && r.program === program && r.episode_method !== 'upload_sequence'));
    const summary = data.playlist_programs.find(r => r.channel === 'Geo' && r.program === program);
    assert.equal(summary.matched_uploads, count);
    assert.equal(summary.sequence_enabled, false);
    assert.equal(summary.sequence_proposals, 0);
    assert.equal(summary.classifications_changed, 0);
  }
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(`${origin}/reports?demo=classifier&channel=Geo&program=Report%20Card&view=uploads`, { timeout: 120000 });
  const heading = page.getByRole('heading', { name: 'Playlist-assisted grouping · Geo Report Card' });
  await heading.waitFor();
  const card = heading.locator('..');
  assert.match(await card.innerText(), /Undated uploads stay in the program inbox/);
  await card.locator('summary').click();
  assert.match(await card.innerText(), /Publication-order episode linking is disabled/);
  assert.ok(await card.getByRole('link', { name: /Reema Omer/ }).count() > 0);
  await mkdir('artifacts/ui-review', { recursive: true });
  for (const width of [1440, 768, 360]) for (const theme of ['dark', 'light']) {
    await page.setViewportSize({ width, height: 1000 });
    const toggle = page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true });
    if (await toggle.count()) await toggle.click();
    await heading.scrollIntoViewIfNeeded();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `${width}/${theme}: no page overflow`);
    await page.screenshot({ path: `artifacts/ui-review/geo-playlists-${width}-${theme}.png`, animations: 'disabled' });
  }
  const exportDirectory = 'outputs/geo-playlists-20261029';
  await mkdir(exportDirectory, { recursive: true });
  const days = Array.from({ length: 7 }, (_, i) => `2026-10-${22 + i}`);
  for (const day of days) {
    const response = await context.request.get(`${origin}/api/ai-beta/classifier-review/daily-report?report_date=${day}`);
    assert.equal(response.status(), 200);
    const data = await response.json();
    for (const slot of data.slots) {
      const geo = slot.columns.find(c => c.channel === 'Geo');
      assert.ok([...geo.clips, ...geo.full].every(r => r.episode_date === day && r.episode_method === 'explicit_title'));
      assert.equal(geo.total_views, geo.clips.length || geo.full.length ? [...geo.clips, ...geo.full].reduce((sum, row) => sum + row.views, 0) : null);
    }
  }
  await page.goto(`${origin}/reports?demo=classifier&view=daily&report_date=2026-10-28&basis=episode`, { timeout: 120000 });
  await page.getByRole('region', { name: 'Real daily report preview' }).waitFor();
  await page.getByRole('navigation', { name: 'Real report time slots' }).getByRole('button', { name: '7PM', exact: true }).click();
  const geoCell = page.locator('[data-cell="C12"] a');
  assert.match(await geoCell.getAttribute('href'), /^https:\/\/www.youtube.com\/watch\?v=[A-Za-z0-9_-]{11}$/);
  assert.equal(await geoCell.evaluate(a => getComputedStyle(a).color), 'rgb(5, 99, 193)');
  const archive = await context.request.get(`${origin}/api/ai-beta/classifier-review/week.zip`, { timeout: 180000 });
  assert.equal(archive.status(), 200);
  const bytes = await archive.body();
  assert.equal(bytes.subarray(0, 2).toString(), 'PK');
  await writeFile(`${exportDirectory}/research-daily-program-reports.zip`, bytes);
  const synthetic = await (await context.request.get(`${origin}/api/ai-beta/program-report`, { timeout: 120000 })).json();
  assert.equal(synthetic.synthetic, true);
  assert.deepEqual(errors, []);
  assert.equal(await readFile(manifest, 'utf8'), beforeCache);
  console.log(JSON.stringify({ geoShows: expected, sourceUploads: run.items.length, classificationObjects: 'unchanged', gnnProgramGroups: 'unchanged', geoSequenceGuesses: 0, browserErrors: errors, widths: [1440, 768, 360], themes: ['dark', 'light'], dailyDates: days, archive: `${exportDirectory}/research-daily-program-reports.zip` }));
} finally {
  await browser.close();
}
