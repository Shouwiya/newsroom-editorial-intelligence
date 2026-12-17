// Actual beta/cache verification. No direct YouTube requests or report mutations.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import { chromium } from '@playwright/test';

const origin = 'http://127.0.0.3:4421';
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce' });
  const login = await context.request.post(`${origin}/api/auth/login`, { data: {
    email: 'admin@demo.gnn.local', password: 'DemoPassword!123', privacy_policy_accepted: true,
  } });
  assert.equal(login.status(), 200);
  const read = async () => {
    const response = await context.request.get(`${origin}/api/ai-beta/programme-playlists`);
    assert.equal(response.status(), 200);
    assert.match(response.headers()['cache-control'], /no-store/);
    return response.json();
  };
  const first = await read();
  assert.equal(first.scope, 'geo_monthly_playlists');
  assert.equal(first.report_ingestion_automatic, false);
  assert.equal(first.enabled, true);
  assert.equal(first.clips_changed, false);
  assert.ok(first.requests_used <= 150);
  assert.ok(first.sources.length > 0);
  assert.ok(first.sources.every(s => ['full','clips','long_form'].includes(s.kind)));
  if(first.last_completed_scope==='full_programme_playlists_only'){
    assert.equal(first.sources.length,7);
    assert.ok(first.sources.every(s=>s.kind==='full'));
    assert.ok(first.sources.some(s => s.title.includes('Novermber') && s.month === 11));
  }
  assert.ok(first.sources.filter(s=>s.kind==='long_form').every(s=>s.program==='Shahzaib Khanzada'));
  assert.ok(first.sources.filter(s=>s.state==='supporting').every(s=>s.samples.length>0 && s.samples.every(v=>v.show_matches && v.channel_matches)));
  const page = await context.newPage(), errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(`${origin}/reports?demo=classifier&channel=Geo&view=uploads`, { timeout: 120000 });
  const summary = page.getByText('Monthly playlist sources · Geo', { exact: true });
  await summary.waitFor();
  await summary.focus();
  await page.keyboard.press('Enter');
  const panel = summary.locator('..');
  await panel.getByRole('region', { name: 'Report Card playlist sources' }).waitFor();
  assert.match(await panel.innerText(), /Video classification and clip-to-episode grouping are unchanged/);
  assert.match(await panel.innerText(), /Source discovery does not collect new report videos/);
  assert.ok((await panel.innerText()).includes(`${first.requests_used}/150 API requests`));
  await fs.mkdir('artifacts/ui-review', { recursive: true });
  for (const [width, height] of [[1440, 1000], [768, 1000], [360, 1000], [844, 390]]) {
    for (const theme of ['dark', 'light']) {
      await page.setViewportSize({ width, height });
      const toggle = page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true });
      if (await toggle.count()) await toggle.click();
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), `${width}/${theme}: overflow`);
      await panel.evaluate(el => el.scrollIntoView({ block: 'start', behavior: 'instant' }));
      await page.evaluate(() => window.scrollBy({ top: -96, behavior: 'instant' }));
      await page.screenshot({ path: `artifacts/ui-review/programme-sources-${width}-${theme}.png`, animations: 'disabled' });
    }
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`${origin}/reports?demo=classifier&view=published&report_date=2026-10-27&basis=publication`, { timeout: 120000 });
  await page.getByRole('table', { name: 'M - Th research prediction worksheet' }).waitFor();
  await page.getByText('Monthly playlist sources · Geo', { exact: true }).waitFor();
  const last = await read();
  assert.equal(last.requests_used, first.requests_used, 'Opening/filtering the page must not scan YouTube');
  assert.equal(last.last_attempt_at, first.last_attempt_at);
  assert.deepEqual(errors, []);
  const result = { sourceCount: first.sources.length, requests: first.requests_used,
    cadence: last.schedule, widths: [1440, 768, 360, 844], themes: ['dark', 'light'],
    keyboard: 'passed', cachedReads: 'no additional YouTube requests', dailyReport: 'rendered', errors };
  await fs.writeFile('artifacts/ui-review/programme-sources-check.json',JSON.stringify(result,null,2));
  console.log(JSON.stringify(result));
} finally { await browser.close(); }
