// Actual beta browser/export regression. Publication dates are NEVER episode assignments.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
import { chromium } from '@playwright/test';

const referenceChannels = process.argv.includes('--reference-channels');
const publisherRule = process.argv.includes('--publisher-rule');
const nuqtaOrder = process.argv.includes('--nuqta-order');
const nuqta = process.argv.includes('--nuqta') || nuqtaOrder;
const browserOnly = process.argv.includes('--browser-only');
const directory = nuqtaOrder ? 'outputs/nuqta-upload-order-20261106' : nuqta ? 'outputs/dunya-nuqta-20261106' : publisherRule ? 'outputs/straight-talk-policy-20261103' : referenceChannels ? 'outputs/reference-channels-20261103' : 'outputs/report-publication-20261029';
await fs.mkdir(directory, { recursive: true });
const runtime = path.join(os.homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules');
const resolveRuntime = createRequire(path.join(runtime, '../package.json'));
const SpreadsheetFile = !browserOnly || process.argv.includes('--before')
  ? (await import(pathToFileURL(resolveRuntime.resolve('@oai/artifact-tool')).href)).SpreadsheetFile : null;
if (process.argv.includes('--before')) {
  const bytes = await fs.readFile('reference/SM Analytics.xlsx');
  const book = await SpreadsheetFile.importXlsx(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength));
  const png = await book.render({ sheetName: 'M - Th', range: 'A1:X18', scale: 1, format: 'png' });
  await fs.writeFile(`${directory}/reference-before.png`, new Uint8Array(await png.arrayBuffer()));
  console.log('Original reference rendered read-only before checking the generated publication report.');
  process.exit(0);
}

const origin = 'http://127.0.0.3:4421';
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce' });
  assert.equal((await context.request.post(`${origin}/api/auth/login`, { data: {
    email: 'admin@demo.gnn.local', password: 'DemoPassword!123', privacy_policy_accepted: true
  }})).status(), 200);
  const day = '2026-10-27';
  const report = await (await context.request.get(`${origin}/api/ai-beta/classifier-review/daily-report?report_date=${day}&basis=publication`)).json();
  assert.equal(report.report_basis, 'publication');
  const sourcePath = nuqtaOrder ? 'data/private-classifier-demo/run-20261106-nuqta-order-v1/predictions.json' : nuqta ? 'data/private-classifier-demo/run-20261106-dunya-nuqta-v2/predictions.json' : referenceChannels ? 'data/private-classifier-demo/run-20261103-reference-four-channels-v3/predictions.json' : 'data/private-classifier-demo/run-20261029-gnn-geo-playlists-v2/predictions.json';
  const source = JSON.parse(await fs.readFile(sourcePath, 'utf8'));
  if (nuqta) {
    const previous = JSON.parse(await fs.readFile('data/private-classifier-demo/run-20261103-reference-four-channels-v3/predictions.json', 'utf8'));
    assert.deepEqual(source.items.filter(r => r.channel !== 'Dunya'), previous.items.filter(r => r.channel !== 'Dunya'));
    assert.deepEqual(source.items.map(r => r.classification), previous.items.map(r => r.classification));
    const col = report.slots[0].columns[4];
    assert.equal(col.full[0].id, 'p06ZbchQhJM'); assert.equal(col.clips.length, 5);
    if (nuqtaOrder) {
      assert.equal(col.clips.filter(r => r.episode_date === day && r.episode_method === 'nuqta_upload_sequence').length, 4);
      const beforeFull = col.clips.find(r => r.id === 'JWT2QXbwlC0');
      assert.equal(beforeFull.episode_date, '2026-10-26', 'Do not force a pre-full clip into the later episode');
      const episodeResponse = await context.request.get(`${origin}/api/ai-beta/classifier-review/daily-report?report_date=${day}&basis=episode`);
      assert.equal(episodeResponse.status(), 200);
      const episode = await episodeResponse.json();
      assert.equal(episode.slots[0].columns[4].clips.length, 4);
      assert.equal(episode.slots[0].columns[4].full.length, 1);
      assert.ok(episode.slots[0].columns[4].clips.every(r => r.episode_method === 'nuqta_upload_sequence'));
    } else assert.ok(col.clips.every(r => r.episode_date === null && r.episode_method === 'unresolved'));
  }
  const byId = new Map(source.items.map(row => [row.video_id, row]));
  for (const slot of report.slots) for (const col of slot.columns) for (const row of [...col.full, ...col.clips]) {
    const original = byId.get(row.id);
    assert.equal(row.views, original.view_count);
    if (row.method === 'publisher_playlist_rule') {
      assert.ok((col.channel === 'Samaa' && col.program === 'Straight Talk') ||
        (nuqta && col.channel === 'Dunya' && col.program === 'Nuqta e Nazar'));
      assert.ok(original.playlist_ids.includes(row.report_policy.playlist_id));
      assert.equal(row.classification, 'full_program');
      assert.equal(row.confidence, null);
      assert.equal(row.model_prediction, original.classification.prediction);
      assert.equal(row.report_policy.report_date, day);
    } else assert.equal(row.classification, original.classification.prediction);
    assert.equal(row.episode_date, original.episode_date);
    assert.equal(new Date(row.published_at).getTime(), new Date(original.published_at).getTime());
    assert.equal(row.episode_method === 'upload_sequence', original.episode_method === 'upload_sequence');
    assert.ok(!original.playlist_type_conflict || row.method === 'publisher_playlist_rule', 'unresolved conflicting evidence entered worksheet totals');
  }
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(`${origin}/reports?demo=classifier&view=published&report_date=${day}`, { timeout: 120000 });
  await page.getByRole('combobox', { name: 'Upload date', exact: true }).waitFor();
  assert.equal(await page.getByRole('link', { name: 'Uploads published on this date', exact: true }).getAttribute('aria-current'), 'page');
  assert.match(await page.locator('[data-cell="I1"]').innerText(), /UPLOAD DATE \(PKT\)/);
  for (const [i, cell] of [[0, 'C12'], [1, 'C32'], [2, 'C50']]) {
    const slot = report.slots[i];
    const geo = slot.columns[1];
    assert.ok(geo.clips.length > 0 && geo.full.length === 1);
    assert.equal(geo.full[0].episode_date, null);
    await page.getByRole('navigation', { name: 'Real report time slots' }).getByRole('button', { name: slot.label, exact: true }).click();
    assert.equal(await page.locator(`[data-cell="${cell}"] a`).getAttribute('href'), `https://www.youtube.com/watch?v=${geo.full[0].id}`);
    assert.equal(await page.locator(`[data-cell="${cell}"] a`).evaluate(a => getComputedStyle(a).color), 'rgb(5, 99, 193)');
  }
  await page.getByRole('navigation', { name: 'Real report time slots' }).getByRole('button', { name: '7PM', exact: true }).click();
  if (referenceChannels) {
    assert.equal(report.slots[0].columns[2].full[0].id, 'AleeiWSczTI');
    assert.equal(report.slots[1].columns[2].clips.length + report.slots[1].columns[2].full.length, 0);
    assert.equal(report.slots[2].columns[2].full[0].id, 'Mv9H3JM2M5Y');
    assert.deepEqual(report.slots.map(s => s.columns[3].clips.length), [7, 3, 4]);
    assert.deepEqual(report.slots.map(s => s.columns[3].full.length), [1, 0, 0]);
    assert.ok(report.slots.slice(1).every(s => s.columns[3].review.some(r => /Publisher playlist type conflicts/.test(r.reason))));
    await page.locator('details').filter({ has: page.locator('summary', { hasText: /excluded linked candidates/ }) }).locator('summary').click();
    assert.match(await page.locator('body').innerText(), /Publisher playlist type conflicts/);
  }
  await fs.mkdir('artifacts/ui-review', { recursive: true });
  for (const [width, height] of [[1440, 1000], [768, 1000], [360, 1000], [844, 390]]) for (const theme of ['dark', 'light']) {
    await page.setViewportSize({ width, height });
    const toggle = page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true });
    if (await toggle.count()) await toggle.click();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `${width}/${theme}: page overflow`);
    await page.getByRole('navigation', { name: 'Report date basis' }).scrollIntoViewIfNeeded();
    await page.screenshot({ path: `artifacts/ui-review/${nuqtaOrder ? 'report-nuqta-order' : nuqta ? 'report-nuqta' : publisherRule ? 'report-straight-talk-policy' : referenceChannels ? 'report-reference-channels' : 'report-publication'}-${width}-${theme}.png`, animations: 'disabled' });
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.getByRole('link', { name: 'Episode-date report', exact: true }).click();
  await page.getByRole('combobox', { name: 'Episode date', exact: true }).waitFor();
  assert.equal(await page.locator('[data-cell="C12"] a').count(), 0);
  if (nuqtaOrder) {
    assert.equal(await page.locator('[data-cell="F12"] a').getAttribute('href'), 'https://www.youtube.com/watch?v=p06ZbchQhJM');
    assert.equal(await page.locator('[data-cell="F6"] a').count(), 0, 'Episode report has four clip proposals, not five publication-day uploads');
    await page.getByText('Inspect upload evidence · 7PM', { exact: true }).click();
    await page.getByRole('combobox', { name: 'Video evidence', exact: true }).selectOption('J0GTdmaF2Vk');
    const evidence = page.getByRole('region', { name: 'Real upload evidence', exact: true });
    assert.match(await evidence.innerText(), /Provisional publication interval/);
    assert.match(await evidence.innerText(), /Synopsis cross-check: unavailable/);
    assert.equal(await evidence.getByRole('link', { name: 'Previous full programme', exact: true }).getAttribute('href'), 'https://www.youtube.com/watch?v=p06ZbchQhJM');
    await evidence.scrollIntoViewIfNeeded();
    await page.screenshot({ path: 'artifacts/ui-review/nuqta-order-daily-interval-1440-light.png', animations: 'disabled' });
  }
  assert.match(await page.getByRole('note').innerText(), /Blank does not mean no videos were collected/);
  await page.getByRole('link', { name: `Show the uploads actually published on ${day}`, exact: true }).click();
  await page.getByRole('combobox', { name: 'Upload date', exact: true }).waitFor();
  assert.equal(await page.locator('[data-cell="C12"] a').count(), 1);
  if (referenceChannels) {
    for (const [channel, program] of [['ARY', 'Khabar'], ['Samaa', 'Straight Talk'], ['Samaa', 'Nadeem Malik'], ['Samaa', 'Red Line']]) {
      const query = new URLSearchParams({ demo: 'classifier', view: 'uploads', channel, program });
      const response = await context.request.get(`${origin}/api/ai-beta/classifier-review?view=uploads&channel=${channel}&program=${encodeURIComponent(program)}&limit=50`);
      assert.equal(response.status(), 200);
      const data = await response.json();
      assert.equal(data.playlist_programs.length, nuqta ? 13 : 12);
      assert.ok(data.items.every(row => row.channel === channel && row.program === program && row.episode_method !== 'upload_sequence'));
      await page.goto(`${origin}/reports?${query}`, { timeout: 120000 });
      await page.getByRole('heading', { name: `Playlist-assisted grouping · ${channel} ${program}`, exact: true }).waitFor();
      const card = page.getByRole('region', { name: 'Playlist grouping experiment' }).filter({ has: page.getByRole('heading', { name: `Playlist-assisted grouping · ${channel} ${program}`, exact: true }) });
      await card.locator('details > summary').click();
      assert.match(await card.innerText(), /Publication-order episode linking is disabled/);
      if (channel === 'Samaa' && program === 'Straight Talk') {
        assert.match(await card.innerText(), /4 full uploads use the user-approved Straight Talk playlist rule/);
        assert.equal(data.items.filter(row => row.report_policy).length, 4);
        assert.ok(data.items.filter(row => row.report_policy).every(row => row.classification.prediction === 'clip'));
      }
      for (const [width, height] of [[1440, 1000], [768, 1000], [360, 1000], [844, 390]]) for (const theme of ['dark', 'light']) {
        await page.setViewportSize({ width, height });
        const toggle = page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true });
        if (await toggle.count()) await toggle.click();
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `${channel}/${width}/${theme}: overflow`);
        await card.scrollIntoViewIfNeeded();
        await page.screenshot({ path: `artifacts/ui-review/channel-evidence-${channel}-${program.replaceAll(' ', '-')}-${width}-${theme}.png`, animations: 'disabled' });
      }
    }
  }
  if (nuqta) {
    const response = await context.request.get(`${origin}/api/ai-beta/classifier-review?view=uploads&channel=Dunya&program=Nuqta%20e%20Nazar&limit=50`);
    assert.equal(response.status(), 200);
    const review = await response.json();
    assert.equal(review.total, 26);
    assert.equal(review.items.filter(r => r.episode_method === 'description_match').length, nuqtaOrder ? 3 : 11);
    assert.equal(review.items.filter(r => r.description_scope_exclusion === 'short_form').length, 4);
    if (nuqtaOrder) {
      const links = review.items.filter(r => r.episode_method === 'nuqta_upload_sequence');
      assert.equal(links.length, 14);
      assert.equal(links.filter(r => r.episode_check === 'supported').length, 8);
      const checkedClip = review.items.find(r => r.video_id === 'J0GTdmaF2Vk');
      assert.equal(checkedClip.episode_date, day);
      assert.equal(checkedClip.episode_check, 'unavailable');
      assert.equal(checkedClip.anchor_video_id, 'p06ZbchQhJM');
      assert.equal(checkedClip.next_anchor_video_id, 'Sb-_VffV8w4');
      assert.equal(review.items.filter(r => !r.episode_date && !r.description_scope_exclusion).length, 1);
      assert.equal(review.accuracy, null);
    }
    await page.goto(`${origin}/reports?demo=classifier&view=uploads&channel=Dunya&program=Nuqta%20e%20Nazar`, { timeout: 120000 });
    await page.getByRole('heading', { name: 'Playlist-assisted grouping · Dunya Nuqta e Nazar', exact: true }).waitFor();
    const card = page.getByRole('region', { name: 'Playlist grouping experiment' }).filter({ has: page.getByRole('heading', { name: 'Playlist-assisted grouping · Dunya Nuqta e Nazar', exact: true }) });
    await card.locator('details > summary').click();
    if (nuqtaOrder) {
      assert.match(await card.innerText(), /Description matching is secondary/);
      assert.match(await card.innerText(), /14 provisional episode links/);
      assert.match(await page.locator('body').innerText(), /Late uploads can break this rule/);
      const checkedRow = page.getByRole('article').filter({ has: page.locator('h3 a[href="https://www.youtube.com/watch?v=J0GTdmaF2Vk"]') });
      await checkedRow.getByText('Evidence & model details', { exact: true }).click();
      assert.equal(await checkedRow.getByRole('link', { name: 'Previous full-programme upload', exact: true }).getAttribute('href'), 'https://www.youtube.com/watch?v=p06ZbchQhJM');
      assert.equal(await checkedRow.getByRole('link', { name: 'Next full-programme upload', exact: true }).getAttribute('href'), 'https://www.youtube.com/watch?v=Sb-_VffV8w4');
    } else assert.match(await card.innerText(), /11 clips have tentative exact-synopsis episode links/);
    assert.match(await page.locator('body').innerText(), /Copied descriptions can be wrong/);
    for (const width of [1440, 768, 360]) for (const theme of ['dark', 'light']) {
      await page.setViewportSize({ width, height: 1000 });
      const toggle = page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true });
      if (await toggle.count()) await toggle.click();
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
      await card.scrollIntoViewIfNeeded();
      await page.screenshot({ path: `artifacts/ui-review/${nuqtaOrder ? 'nuqta-order-evidence' : 'nuqta-evidence'}-${width}-${theme}.png`, animations: 'disabled' });
    }
  }
  if (!browserOnly) {
  const response = await context.request.get(`${origin}/api/ai-beta/classifier-review/daily-report.xlsx?report_date=${day}&basis=publication`, { timeout: 180000 });
  assert.equal(response.status(), 200);
  const bytes = await response.body();
  await fs.writeFile(`${directory}/published-uploads-${day}.xlsx`, bytes);
  const book = await SpreadsheetFile.importXlsx(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength));
  const sheet = book.worksheets.getItem('M - Th');
  if (publisherRule) {
    assert.equal(sheet.getRange('E12').values[0][0], 6592);
    const evidenceSheet = book.worksheets.getItem('Upload evidence');
    assert.equal(evidenceSheet.getRange('J4').values[0][0], 'Report upload type');
    const publisherRow = evidenceSheet.getRange('A5:S200').values.find(row => row[0] === '3F9dRxjFnzU');
    assert.ok(publisherRow);
    assert.equal(publisherRow[9], 'full_program');
    assert.equal(publisherRow[10], 'Included');
    assert.match(publisherRow[11], /User-approved SAMAA Straight Talk Full Programs playlist rule/);
    assert.ok(publisherRow[12] == null || publisherRow[12] === '');
  }
  assert.match(sheet.getRange('I1').values[0][0], /UPLOAD DATE \(PKT\)/);
  assert.match(book.worksheets.getItem('Upload evidence').getRange('A1').values[0][0], /NOT broadcast episode/);
  for (const [i, first, full, total] of [[0, 2, 12, 13], [1, 22, 32, 33], [2, 40, 50, 51]]) for (let c = 0; c < 5; c++) {
    const letter = String.fromCharCode(66 + c), col = report.slots[i].columns[c];
    for (const [cell, value] of [...Array.from({ length: 10 }, (_, j) => [`${letter}${first + j}`, col.clips[j]?.views ?? null]), [`${letter}${full}`, col.full_views], [`${letter}${total}`, col.total_views]]) {
      const actual = sheet.getRange(cell).values[0][0];
      assert.ok(value === null ? actual == null || actual === '' : actual === value, `${cell}: source reconciliation`);
    }
  }
  const image = await book.render({ sheetName: 'M - Th', range: 'A1:X18', scale: 1, format: 'png' });
  await fs.writeFile(`${directory}/published-report.png`, new Uint8Array(await image.arrayBuffer()));
  const evidence = await book.render({ sheetName: 'Upload evidence', range: 'A1:L6', scale: 1, format: 'png' });
  await fs.writeFile(`${directory}/published-evidence.png`, new Uint8Array(await evidence.arrayBuffer()));
  const formulaErrors = await book.inspect({ kind: 'match', searchTerm: '#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!', options: { useRegex: true, maxResults: 10 }, maxChars: 1000 });
  assert.ok(!formulaErrors.ndjson.includes('matchValue'), formulaErrors.ndjson);
  const weekly = await context.request.get(`${origin}/api/ai-beta/classifier-review/week.zip?basis=publication`, { timeout: 180000 });
  assert.equal(weekly.status(), 200);
  await fs.writeFile(`${directory}/published-week.zip`, await weekly.body());
  }
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ day, referenceChannels, nuqtaOrder, geo: report.slots.map(s => ({ slot: s.label, clips: s.columns[1].clips.length, full: s.columns[1].full.length })), sourceValues: 'unchanged', episodeDates: 'proposals separate from upload dates', browserErrors: errors, themes: ['dark', 'light'], widths: [1440, 768, 360, 844], exports: browserOnly ? 'not generated in browser-only mode' : directory }));
} finally { await browser.close(); }
