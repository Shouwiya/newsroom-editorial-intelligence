// Current real-metadata beta: no source playback, no new discovery, no label writes.
import assert from 'node:assert/strict';
import { readFile, mkdir, writeFile } from 'node:fs/promises';
import { chromium } from '@playwright/test';

const origin = 'http://127.0.0.3:4421';
const old = JSON.parse(await readFile('data/private-classifier-demo/run-20261107-geo-headers-v1/predictions.json', 'utf8'));
const current = JSON.parse(await readFile('data/private-classifier-demo/run-20261108-geo-report-card-sequence-v1/predictions.json', 'utf8'));
assert.deepEqual(current.items.map(r => r.classification), old.items.map(r => r.classification));
assert.deepEqual(current.items.filter(r => r.channel !== 'Geo'), old.items.filter(r => r.channel !== 'Geo'));
const expectedIds = ['GBwIMVB90hM','ND__N9MCHx8','qfYEhvH9v-Y','MP7JFKinnIw','hKKRxR8MsNw','U8LprTOFJfY'];
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext({ viewport: { width:1440, height:1000 }, reducedMotion:'reduce' });
  const login = await context.request.post(`${origin}/api/auth/login`, { data: {
    email:'admin@demo.gnn.local', password:'DemoPassword!123', privacy_policy_accepted:true,
  } });
  assert.equal(login.status(),200);
  const get = async path => {
    const response = await context.request.get(`${origin}/api/ai-beta/${path}`, { timeout:120000 });
    assert.equal(response.status(),200,await response.text().then(t => t.slice(0,100)));
    return response.json();
  };
  const before = await get('programme-playlists');
  const review = await get('classifier-review?view=uploads&channel=Geo&program=Report%20Card&limit=50');
  assert.equal(review.accuracy,null);
  const summary = review.playlist_programs.find(p => p.channel==='Geo' && p.program==='Report Card');
  assert.equal(summary.geo_sequence_enabled,true);
  assert.equal(summary.geo_sequence_proposals,13);
  for (const id of expectedIds) {
    const item = review.items.find(r=>r.video_id===id);
    assert.equal(item.episode_date,'2026-10-27');
    assert.equal(item.episode_method,'geo_upload_sequence');
    assert.equal(item.anchor_video_id,'T5UWvXoPT8w');
    assert.ok(item.next_anchor_video_id);
  }
  const report = await get('classifier-review/daily-report?report_date=2026-10-27&basis=episode');
  const rc = report.slots[0].columns.find(c=>c.channel==='Geo');
  assert.deepEqual(rc.clips.map(r=>r.id).sort(),expectedIds.sort());
  assert.equal(rc.full.length,1);
  assert.equal(rc.clip_views,13808);
  assert.equal(rc.total_views,23913);
  assert.ok(rc.clips.every(r=>r.confidence===null && /Provisional/.test(r.reason)));
  for (const day of [22,23,24,25,26,27,28]) {
    const data = await get(`classifier-review/daily-report?report_date=2026-10-${day}&basis=episode`);
    for (const slot of data.slots) for (const c of slot.columns) {
      const rows=[...c.clips,...c.full];
      assert.equal(new Set(rows.map(r=>r.id)).size,rows.length);
      assert.equal(c.total_views,rows.length?rows.reduce((sum,r)=>sum+r.views,0):null);
    }
  }
  const page = await context.newPage(), errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(`${origin}/reports?demo=classifier&channel=Geo&program=Report%20Card&view=uploads`,{timeout:120000});
  await page.getByText(/13 provisional Report Card episode links/).waitFor();
  const article=page.locator('article').filter({has:page.getByRole('link',{name:/Revenge Politics in Brazil/})});
  await article.getByText(/Provisional Report Card episode link:/).waitFor();
  await article.locator('summary').click();
  await article.getByRole('link',{name:'Previous Report Card full programme'}).waitFor();
  await mkdir('artifacts/ui-review',{recursive:true});
  for (const [width,height] of [[1440,1000],[768,1000],[360,1000],[844,390]]) for (const theme of ['dark','light']) {
    await page.setViewportSize({width,height});
    const toggle=page.getByRole('button',{name:`Switch to ${theme} mode`,exact:true});
    if(await toggle.count()) await toggle.click();
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),`${width}/${theme}: overflow`);
    await article.evaluate(el=>el.scrollIntoView({block:'center',behavior:'instant'}));
    await page.screenshot({path:`artifacts/ui-review/report-card-sequence-${width}-${theme}.png`,animations:'disabled'});
  }
  await page.goto(`${origin}/reports?demo=classifier&view=daily&report_date=2026-10-27&basis=episode`,{timeout:120000});
  await page.getByRole('table',{name:'M - Th research prediction worksheet'}).waitFor();
  assert.equal(await page.locator('[data-cell="C2"] a').getAttribute('href'),`https://www.youtube.com/watch?v=${rc.clips[0].id}`);
  assert.equal(await page.locator('[data-cell="C12"] a').getAttribute('href'),'https://www.youtube.com/watch?v=T5UWvXoPT8w');
  const exported = await context.request.get(`${origin}/api/ai-beta/classifier-review/daily-report.xlsx?report_date=2026-10-27&basis=episode`,{timeout:180000});
  assert.equal(exported.status(),200);
  const bytes=await exported.body();assert.equal(bytes.subarray(0,2).toString(),'PK');
  await mkdir('outputs/report-card-sequence-20261108',{recursive:true});
  await writeFile('outputs/report-card-sequence-20261108/report-2026-10-27.xlsx',bytes);
  const after=await get('programme-playlists');
  assert.equal(after.requests_used,before.requests_used);assert.equal(after.last_attempt_at,before.last_attempt_at);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({reportDate:'2026-10-27',full:rc.full.length,clips:rc.clips.length,
    savedClipViews:rc.clip_views,savedTotalViews:rc.total_views,provisionalWeekLinks:13,
    pageYouTubeRequests:0,excel:'downloaded',runtimeErrors:errors,widths:[1440,768,360,844],themes:['dark','light']}));
} finally { await browser.close(); }
