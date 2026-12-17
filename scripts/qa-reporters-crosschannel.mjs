// Existing local beta only. No YouTube playback, collection, source writes or training.
import assert from 'node:assert/strict';
import { mkdir, readFile } from 'node:fs/promises';
import { chromium } from '@playwright/test';

const origin = 'http://127.0.0.3:4421';
const folder = 'data/private-classifier-demo';
const baseline = JSON.parse(await readFile(`${folder}/run-20261108-geo-longform-v1/predictions.json`, 'utf8'));
const current = JSON.parse(await readFile(`${folder}/run-20261108-reporters-crosschannel-v1/predictions.json`, 'utf8'));
const byId = new Map(current.items.map(row => [row.video_id, row]));
for (const row of baseline.items) assert.deepEqual(byId.get(row.video_id).classification, row.classification);
assert.deepEqual(current.items.filter(row => row.channel !== 'ARY'), baseline.items.filter(row => row.channel !== 'ARY'));
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce' });
  const login = await context.request.post(`${origin}/api/auth/login`, { data: {
    email: 'admin@demo.gnn.local', password: 'DemoPassword!123', privacy_policy_accepted: true,
  } });
  assert.equal(login.status(), 200);
  const get = async path => {
    const response = await context.request.get(`${origin}/api/ai-beta/${path}`, { timeout: 120000 });
    assert.equal(response.status(), 200);
    return response.json();
  };
  const before = await get('programme-playlists');
  const review = await get('classifier-review?view=uploads&channel=ARY&program=The%20Reporters&limit=50');
  assert.equal(review.reporters_research.supplemental_uploads, 26);
  assert.equal(review.reporters_research.api_requests, 43);
  assert.equal(review.accuracy, null);
  let clips = 0, full = 0;
  const used = new Set(), summaries = [];
  for (let day = 22; day <= 28; day++) {
    const report = await get(`classifier-review/daily-report?report_date=2026-10-${day}&basis=episode`);
    const column = report.slots[0].columns[2];
    assert.equal(column.program, 'The Reporters');
    for (const row of [...column.clips, ...column.full]) {
      assert.ok(!used.has(row.id)); used.add(row.id);
      assert.equal(row.episode_date, report.report_date);
      assert.equal(row.confidence, null);
      assert.ok(row.reporters_evidence && !row.reporters_evidence.exclude_reason);
      if (row.classification === 'full_program') assert.equal(row.source_channel_name, 'ARY News');
      else assert.equal(row.source_channel_name, 'The Reporters');
    }
    assert.equal(column.clip_views, column.clips.length ? column.clips.reduce((sum, row) => sum + row.views, 0) : null);
    assert.ok(column.review.every(row => !row.included));
    clips += column.clips.length; full += column.full.length;
    summaries.push({ date: report.report_date, clips: column.clips.length, full: column.full.length, views: column.total_views });
  }
  assert.equal(clips, 8); assert.equal(full, 4);
  const page = await context.newPage(), errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.goto(`${origin}/reports?demo=classifier&view=daily&report_date=2026-10-26`, { timeout: 120000 });
  await page.getByRole('region', { name: 'Reporters source scope' }).waitFor();
  const daily = await get('classifier-review/daily-report?report_date=2026-10-26');
  const chosen = daily.slots[0].columns[2].clips[0];
  await page.getByText('Inspect upload evidence · 7PM', { exact: true }).click();
  await page.getByRole('combobox', { name: 'Video evidence', exact: true }).selectOption(chosen.id);
  await page.getByLabel('Reporters cross-channel evidence').waitFor();
  assert.match(await page.getByLabel('Reporters cross-channel evidence').innerText(), /Actual uploader: The Reporters/);
  assert.equal(await page.getByRole('link', { name: 'ARY preferred full programme', exact: true }).getAttribute('href'),
    `https://www.youtube.com/watch?v=${chosen.reporters_evidence.canonical_video_id}`);
  await mkdir('artifacts/ui-review', { recursive: true });
  for (const width of [1440, 768, 360]) for (const theme of ['dark', 'light']) {
    await page.setViewportSize({ width, height: 1000 });
    const toggle = page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true });
    if (await toggle.count()) await toggle.click();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `${width}/${theme}: overflow`);
    await page.getByRole('region', { name: 'Real upload evidence' }).scrollIntoViewIfNeeded();
    await page.screenshot({ path: `artifacts/ui-review/reporters-${width}-${theme}.png`, animations: 'disabled' });
  }
  await mkdir('outputs/reporters-crosschannel', { recursive: true });
  const [download] = await Promise.all([
    page.waitForEvent('download', { timeout: 180000 }),
    page.getByRole('button', { name: 'Download daily Excel (.xlsx)', exact: true }).click(),
  ]);
  assert.equal(await download.failure(), null);
  await download.saveAs('outputs/reporters-crosschannel/research-program-report-2026-10-26.xlsx');
  const [week] = await Promise.all([
    page.waitForEvent('download', { timeout: 240000 }),
    page.getByRole('button', { name: 'Download all 7 daily files (.zip)', exact: true }).click(),
  ]);
  assert.equal(await week.failure(), null);
  await week.saveAs('outputs/reporters-crosschannel/research-daily-program-reports.zip');
  await page.goto(`${origin}/reports?demo=classifier&view=uploads&channel=ARY&program=The%20Reporters`, { timeout: 120000 });
  await page.getByRole('heading', { name: 'ARY / The Reporters cross-channel evidence' }).waitFor();
  const after = await get('programme-playlists');
  assert.equal(after.requests_used, before.requests_used);
  assert.equal(after.last_attempt_at, before.last_attempt_at);
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ summaries, clips, full, uploadsAdded: 26, widths: [1440, 768, 360],
    themes: ['dark', 'light'], downloads: 'one daily XLSX and all seven daily files ZIP', runtimeErrors: errors,
    pageTriggeredYouTubeRequests: 0, modelPredictionsChanged: 0 }));
} finally { await browser.close(); }
