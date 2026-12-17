import { chromium } from '@playwright/test';
import assert from 'node:assert/strict';
import { mkdir, readFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { homedir } from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
const origin = 'http://127.0.0.3:4421';
const cachePath = 'data/program-playlist-evidence/gnn-all-20261029/manifest.json';
const beforeCache = await readFile(cachePath, 'utf8');
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce' });
  assert.equal((await context.request.post(`${origin}/api/auth/login`, { data: {
    email: 'admin@demo.gnn.local', password: 'DemoPassword!123', privacy_policy_accepted: true
  }})).status(), 200);
  const synthetic = await (await context.request.get(`${origin}/api/ai-beta/program-report`, { timeout: 120000 })).json();
  assert.equal(synthetic.synthetic, true);
  const evidence = await (await context.request.get(`${origin}/api/ai-beta/classifier-review?view=uploads&channel=GNN&program=Khabar%20Hai`)).json();
  assert.equal(evidence.total, 28);
  assert.equal(evidence.totals.videos, 5415);
  const expected = [
    ['Khabar Hai', 16, 2], ['LWDSM', 21, 3], ['News Edge', 16, 1]
  ];
  assert.deepEqual(evidence.totals.counts, { clip: 5232, full_program: 168, unknown: 15 });
  assert.equal(evidence.playlist_programs.filter(p => p.channel === 'GNN').length, 3);
  for (const [program, links, lists] of expected) {
    const summary = evidence.playlist_programs.find(p => p.program === program);
    assert.equal(summary.matched_uploads, 28);
    assert.equal(summary.sequence_proposals, links);
    assert.equal(summary.playlists.length, lists);
    assert.equal(summary.classifications_changed, 0);
    const filtered = await (await context.request.get(`${origin}/api/ai-beta/classifier-review?view=uploads&channel=GNN&program=${encodeURIComponent(program)}`)).json();
    assert.equal(filtered.total, 28);
    assert.ok(filtered.items.every(r => r.program === program && r.channel === 'GNN'));
  }
  assert.equal(evidence.accuracy, null);
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.goto(`${origin}/reports?demo=classifier&channel=GNN&program=Khabar%20Hai&view=uploads`, { timeout: 120000 });
  await page.getByRole('region', { name: 'Playlist grouping experiment' }).first().waitFor();
  assert.equal(await page.getByRole('region', { name: 'Playlist grouping experiment' }).count(), evidence.playlist_programs.length);
  assert.ok(await page.getByText(/Tentative episode link from publication sequence/).count() > 0);
  assert.ok(await page.getByText(/anchor pattern disagrees with the model type/).count() > 0);
  const linkedUpload = page.locator('article').filter({ hasText: 'Tentative episode link from publication sequence' }).first();
  await linkedUpload.getByText('Evidence & model details', { exact: true }).click();
  assert.match(await linkedUpload.getByRole('link', { name: 'Previous dated upload' }).getAttribute('href'), /^https:\/\/www.youtube.com\/watch\?v=/);
  await mkdir('artifacts/ui-review', { recursive: true });
  for (const width of [1440, 768, 360]) for (const theme of ['dark', 'light']) {
    await page.setViewportSize({ width, height: 1000 });
    const toggle = page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true });
    if (await toggle.count()) await toggle.click();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `${width}/${theme}: horizontal overflow`);
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }));
    await page.screenshot({ path: `artifacts/ui-review/gnn-all-playlists-${width}-${theme}.png`, animations: 'disabled' });
    const sourceCards = page.getByRole('region', { name: 'Playlist grouping experiment' });
    for (let i = 0; i < 3; i++) {
      const details = sourceCards.nth(i).locator('details');
      await details.locator('summary').focus();
      await page.keyboard.press('Enter');
      assert.ok(await details.getAttribute('open') !== null, 'Source disclosure keyboard accessible');
      assert.ok(await sourceCards.nth(i).getByRole('link').count() >= 1);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
      await details.locator('summary').click();
    }
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
  const daily = await (await context.request.get(`${origin}/api/ai-beta/classifier-review/daily-report?report_date=2026-10-27`)).json();
  assert.equal(daily.sequence_proposals, 14);
  assert.equal(daily.slots[2].columns[0].full[0].id, 'JMoaSYzmd5s');
  assert.equal(daily.slots[2].columns[0].clips.length, 5);
  const gnn = daily.slots[0].columns[0];
  assert.equal(gnn.clips.length, 6);
  assert.equal(gnn.full.length, 1);
  assert.ok(gnn.clips.every(row => row.episode_method === 'upload_sequence' && /Tentative/.test(row.reason)));
  await page.goto(`${origin}/reports?demo=classifier&view=daily&report_date=2026-10-27&basis=episode`);
  await page.getByText(/14 included episode links are tentative/).waitFor();
  for (let i = 0; i < 3; i++) {
    const label = ['7PM', '8PM', '10PM'][i];
    await page.getByRole('navigation', { name: 'Real report time slots' }).getByRole('button', { name: label, exact: true }).click();
    assert.ok(await page.getByText(expected[i][0], { exact: true }).count() > 0);
    const evidenceSummary = page.getByText(`Inspect upload evidence · ${label}`, { exact: true });
    if (await evidenceSummary.locator('..').getAttribute('open') === null) await evidenceSummary.click();
    const inspect = page.getByRole('combobox', { name: 'Video evidence' });
    const first = await inspect.locator('option').nth(1).getAttribute('value');
    assert.ok(first, `${label}: source evidence is reachable`);
    await inspect.selectOption(first);
    await page.getByRole('region', { name: 'Real upload evidence' }).waitFor();
    assert.match(await page.getByRole('region', { name: 'Real upload evidence' }).innerText(), /Unverified/);
    await page.getByRole('button', { name: 'Close evidence' }).click();
  }
  // Read-only Artifact Tool import of the real API download. No workbook edits/exports.
  const runtime = path.join(homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules');
  const resolveRuntime = createRequire(path.join(runtime, '../package.json'));
  const { SpreadsheetFile } = await import(pathToFileURL(resolveRuntime.resolve('@oai/artifact-tool')).href);
  const exportDays = Array.from({ length: 7 }, (_, i) => `2026-10-${22 + i}`);
  for (const day of exportDays) {
    const target = await (await context.request.get(`${origin}/api/ai-beta/classifier-review/daily-report?report_date=${day}`)).json();
    const download = await context.request.get(`${origin}/api/ai-beta/classifier-review/daily-report.xlsx?report_date=${day}`, { timeout: 180000 });
    assert.equal(download.status(), 200, `Excel export ${day}`);
    const bytes = await download.body();
    const book = await SpreadsheetFile.importXlsx(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength));
    const sheet = book.worksheets.getItem('M - Th');
    for (let i = 0; i < 3; i++) {
      const column = target.slots[i].columns[0];
      const first = [2, 22, 40][i], full = [12, 32, 50][i], total = [13, 33, 51][i];
      for (let j = 0; j < 10; j++) {
        const actual = sheet.getRange(`B${first + j}`).values[0][0];
        const expected = column.clips[j]?.views ?? null;
        assert.ok(expected === null ? actual == null || actual === '' : actual === expected, `${day}/slot${i}/clip${j}: workbook matches source`);
      }
      for (const [row, expected] of [[full, column.full_views], [total, column.total_views]]) {
        const actual = sheet.getRange(`B${row}`).values[0][0];
        assert.ok(expected === null ? actual == null || actual === '' : actual === expected, `${day}/B${row}: total matches source`);
      }
    }
    assert.match(sheet.getRange('I1').values[0][0], /RESEARCH PREDICTIONS/);
    assert.match(book.worksheets.getItem('Upload evidence').getRange('A1').values[0][0], /unverified research proposals/);
  }
  const after = await (await context.request.get(`${origin}/api/ai-beta/program-report`, { timeout: 120000 })).json();
  assert.deepEqual(after.slots.map(s => s.columns.map(c => c.total_views)), synthetic.slots.map(s => s.columns.map(c => c.total_views)));
  assert.equal(await readFile(cachePath, 'utf8'), beforeCache);
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ shows: expected, matchedPerShow: 28, sequenceProposals: 53,
    collectionRequests: JSON.parse(beforeCache).api_requests_used_now, screenshotWidths: [1440, 768, 360],
    themes: ['dark', 'light'], excelDownloadsVerified: exportDays, syntheticTotals: 'unchanged', cache: 'unchanged', browserErrors: errors }));
} finally { await browser.close(); }
