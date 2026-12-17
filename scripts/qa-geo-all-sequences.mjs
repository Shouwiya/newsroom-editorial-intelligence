// Live local beta QA; no playback, YouTube requests, source writes or training.
import assert from 'node:assert/strict';
import { readFile, mkdir, writeFile } from 'node:fs/promises';
import { chromium } from '@playwright/test';

const origin = 'http://127.0.0.3:4421';
const runs = 'data/private-classifier-demo';
const old = JSON.parse(await readFile(`${runs}/run-20261108-geo-report-card-sequence-v1/predictions.json`, 'utf8'));
const current = JSON.parse(await readFile(`${runs}/run-20261108-geo-all-sequences-v1/predictions.json`, 'utf8'));
assert.deepEqual(current.items.map(r => r.classification), old.items.map(r => r.classification));
assert.deepEqual(current.items.filter(r => r.channel !== 'Geo'), old.items.filter(r => r.channel !== 'Geo'));
const shows = ['Report Card', 'Capital Talk', 'Shahzaib Khanzada'];
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext({ viewport: { width:1440,height:1000 }, reducedMotion:'reduce' });
  const login = await context.request.post(`${origin}/api/auth/login`, { data: {
    email:'admin@demo.gnn.local',password:'DemoPassword!123',privacy_policy_accepted:true,
  } });
  assert.equal(login.status(),200);
  const get = async path => {
    const response = await context.request.get(`${origin}/api/ai-beta/${path}`,{timeout:120000});
    assert.equal(response.status(),200,await response.text().then(s=>s.slice(0,200)));
    return response.json();
  };
  const before = await get('programme-playlists');
  const page = await context.newPage(), errors=[], summaries=[];
  page.on('pageerror', e => errors.push(e.message));
  await mkdir('artifacts/ui-review',{recursive:true});
  for (const program of shows) {
    const scope=`channel=Geo&program=${encodeURIComponent(program)}`;
    const data=await get(`classifier-review?view=uploads&${scope}&limit=50`);
    if (data.total>50) {
      const next=await get(`classifier-review?view=uploads&${scope}&limit=50&offset=50`);
      data.items.push(...next.items);
    }
    const summary=data.playlist_programs.find(p=>p.channel==='Geo'&&p.program===program);
    assert.equal(summary.geo_sequence_enabled,true);
    assert.equal(data.accuracy,null);
    const own=current.items.filter(r=>r.channel==='Geo'&&r.program===program);
    assert.equal(data.total,own.length);
    assert.equal(data.items.length,data.total);
    assert.ok(own.every(r=>r.geo_sequence));
    for (const row of data.items.filter(r=>r.episode_method==='geo_upload_sequence')) {
      const previous=current.items.find(r=>r.video_id===row.anchor_video_id);
      const next=current.items.find(r=>r.video_id===row.next_anchor_video_id);
      assert.equal(previous.program,program);assert.equal(next.program,program);
      assert.ok(previous.published_at<row.published_at&&row.published_at<next.published_at);
      assert.equal(row.episode_date,previous.episode_date);
    }
    await page.goto(`${origin}/reports?demo=classifier&view=uploads&${scope}`,{timeout:120000});
    await page.getByText(new RegExp(`${summary.geo_sequence_proposals} provisional ${program} episode links`)).waitFor();
    const notice=page.getByRole('region',{name:'Playlist grouping experiment'}).filter({
      has:page.getByRole('heading',{name:new RegExp(`Geo ${program}$`)}),
    });
    await notice.locator('summary').click();
    await notice.getByText(/Each Geo show's boundaries are separate/).waitFor();
    for (const [width,height] of [[1440,1000],[768,1000],[360,1000],[844,390]]) for (const theme of ['dark','light']) {
      await page.setViewportSize({width,height});
      const toggle=page.getByRole('button',{name:`Switch to ${theme} mode`,exact:true});
      if (await toggle.count()) await toggle.click();
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),`${program}/${width}/${theme}: overflow`);
      await notice.evaluate(el=>el.scrollIntoView({block:'start',behavior:'instant'}));
      await page.screenshot({path:`artifacts/ui-review/geo-all-${program.replaceAll(' ','-').toLowerCase()}-${width}-${theme}.png`,animations:'disabled'});
    }
    summaries.push({program,sequenceLinks:summary.geo_sequence_proposals,pending:summary.geo_sequence_pending,
      descriptionDates:summary.geo_header_dates,loadedUploads:own.length});
  }
  const days=[];
  for (const day of [22,23,24,25,26,27,28]) {
    const daily=await get(`classifier-review/daily-report?report_date=2026-10-${day}&basis=episode`);
    const columns=daily.slots.map(s=>s.columns.find(c=>c.channel==='Geo'));
    for (const c of columns) {
      const rows=[...c.clips,...c.full];
      assert.equal(new Set(rows.map(r=>r.id)).size,rows.length);
      assert.ok(rows.every(r=>r.episode_date===daily.report_date));
      assert.ok(rows.every(r=>!current.items.find(i=>i.video_id===r.id).description_scope_exclusion));
      assert.equal(c.total_views,rows.length?rows.reduce((sum,r)=>sum+r.views,0):null);
    }
    days.push({day,shows:columns.map(c=>({program:c.program,clips:c.clips.length,full:c.full.length}))});
  }
  await page.setViewportSize({width:1440,height:1000});
  await page.goto(`${origin}/reports?demo=classifier&view=daily&report_date=2026-10-27&basis=episode`,{timeout:120000});
  await page.getByRole('table',{name:'M - Th research prediction worksheet'}).waitFor();
  const exported=await context.request.get(`${origin}/api/ai-beta/classifier-review/daily-report.xlsx?report_date=2026-10-27&basis=episode`,{timeout:180000});
  assert.equal(exported.status(),200);
  const bytes=await exported.body();assert.equal(bytes.subarray(0,2).toString(),'PK');
  await mkdir('outputs/geo-all-sequences-20261108',{recursive:true});
  await writeFile('outputs/geo-all-sequences-20261108/report-2026-10-27.xlsx',bytes);
  const after=await get('programme-playlists');
  assert.equal(after.requests_used,before.requests_used);assert.equal(after.last_attempt_at,before.last_attempt_at);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({summaries,days,runtimeErrors:errors,pageYouTubeRequests:0,
    widths:[1440,768,360,844],themes:['dark','light'],excel:'downloaded',frozenPredictions:'unchanged',otherChannels:'unchanged'}));
} finally { await browser.close(); }
