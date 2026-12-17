// Existing local beta, headless browser. No playback, collection or source writes.
import assert from 'node:assert/strict';
import { readFile, mkdir } from 'node:fs/promises';
import { chromium } from '@playwright/test';
const directory='data/private-classifier-demo';
const previous=JSON.parse(await readFile(`${directory}/run-20261108-reporters-crosschannel-v1/predictions.json`,'utf8'));
const current=JSON.parse(await readFile(`${directory}/run-20261108-off-record-v1/predictions.json`,'utf8'));
assert.deepEqual(current.items,previous.items); assert.deepEqual(current.groups,previous.groups);
assert.deepEqual(current.collection_scope,previous.collection_scope);
assert.equal(current.off_record_sample_items.length,8);
const origin='http://127.0.0.3:4421', browser=await chromium.launch({headless:true});
try {
  const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
  const endpoint='/api/ai-beta/classifier-review';
  assert.equal((await context.request.get(origin+endpoint)).status(),401);
  assert.equal((await context.request.post(`${origin}/api/auth/login`,{data:{email:'admin@demo.gnn.local',password:'DemoPassword!123',privacy_policy_accepted:true}})).status(),200);
  const get=async path=>{const r=await context.request.get(origin+path,{timeout:120000}); assert.equal(r.status(),200);return r.json();};
  const before=await get('/api/ai-beta/programme-playlists');
  const review=await get(`${endpoint}?view=uploads&channel=ARY&program=Off%20the%20Record`);
  assert.equal(review.total,0); assert.equal(review.totals.videos,5441);
  const sample=review.off_record_research;
  assert.equal(sample.sample_date,'2026-11-05'); assert.equal(sample.api_requests,2);
  assert.equal(sample.clip_candidates,3); assert.equal(sample.full_candidates,1); assert.equal(sample.accuracy,null);
  assert.deepEqual(sample.included_ids.sort(),['QSfhMEkWMg8','IZRq7dqZyvo','-AVf0h7nOaA','qI1Qb9UMFEA'].sort());
  for(const id of sample.included_ids)assert.equal(sample.items.find(r=>r.video_id===id).source_channel_name,'ARY News');
  for(let day=22;day<=28;day++){
    const report=await get(`${endpoint}/daily-report?report_date=2026-10-${day}`);
    assert.equal(report.slots[1].columns[2].total_views,null);
    assert.equal(report.off_record_sample_date,'2026-11-05');
  }
  assert.equal((await context.request.get(`${origin}${endpoint}/daily-report?report_date=2026-11-05`)).status(),422);
  const page=await context.newPage(),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(`${origin}/reports?demo=classifier&view=uploads&channel=ARY&program=Off%20the%20Record#off-record-validation`,{timeout:120000});
  const region=page.getByRole('region',{name:'Off the Record validation sample'});
  await region.waitFor();
  assert.match(await region.innerText(),/1 preferred full candidate and 3 preferred clip candidates/);
  const summary=region.locator('summary');await summary.focus();await page.keyboard.press('Enter');
  await region.getByText('Actual uploader: ARY News.',{exact:false}).first().waitFor();
  assert.equal(await region.locator('article').count(),8);
  assert.equal(await region.getByRole('link',{name:'Metadata-matched clip on the other channel',exact:true}).count(),6);
  await mkdir('artifacts/ui-review',{recursive:true});
  for(const [width,height] of [[1440,1000],[768,1000],[360,900],[844,390]])for(const theme of ['dark','light']){
    await page.setViewportSize({width,height});
    const toggle=page.getByRole('button',{name:`Switch to ${theme} mode`,exact:true});if(await toggle.count())await toggle.click();
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),`${width}/${theme} overflow`);
    await region.evaluate(el=>window.scrollTo(0,el.getBoundingClientRect().top+window.scrollY-100));
    await page.screenshot({path:`artifacts/ui-review/off-record-${width}-${theme}.png`,animations:'disabled'});
  }
  await page.goto(`${origin}/reports?demo=classifier&view=daily&report_date=2026-10-26`,{timeout:120000});
  await page.getByRole('link',{name:'Inspect Off the Record sample',exact:true}).waitFor();
  await page.getByRole('link',{name:'Inspect Off the Record sample',exact:true}).click();
  await region.waitFor();
  await page.waitForFunction(()=>{
    const heading=document.querySelector('#off-record-validation h2');
    if(!heading)return false;
    const top=heading.getBoundingClientRect().top;
    return top>=72 && top<innerHeight;
  });
  const after=await get('/api/ai-beta/programme-playlists');
  assert.equal(before.requests_used,after.requests_used);assert.equal(before.last_attempt_at,after.last_attempt_at);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({sampleUploads:8,preferredClips:3,preferredFull:1,excludedSecondary:4,
    novemberNotInOctober:true,originalRowsChanged:0,widths:[1440,768,360,844],themes:['dark','light'],
    keyboardDisclosure:true,runtimeErrors:errors,pageTriggeredYouTubeRequests:0}));
} finally {await browser.close();}
