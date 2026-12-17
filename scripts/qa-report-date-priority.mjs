// Default episode-date view, explicit publication view, exports and live regression.
// Uses existing local beta observations only; no YouTube calls or source changes.
import assert from 'node:assert/strict';
import { mkdir } from 'node:fs/promises';
import { chromium } from '@playwright/test';

const origin='http://127.0.0.3:4421';
const full='1kV07cNmkCI';
const clip26='M-88VYGiOm0',clip27='9wkI4EP4HSs';
const approvedVlogs=['fZrkx08-9Z8','WSJM6r8XOfs'];
const unapprovedVlogs=['WvNiubafoIg','qD_Bj8ah9bs'];
const browser=await chromium.launch({headless:true});
try {
  const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
  const login=await context.request.post(`${origin}/api/auth/login`,{data:{
    email:'admin@demo.gnn.local',password:'DemoPassword!123',privacy_policy_accepted:true,
  }});
  assert.equal(login.status(),200);
  const sources=async()=>{
    const response=await context.request.get(`${origin}/api/ai-beta/programme-playlists`);
    assert.equal(response.status(),200);return response.json();
  };
  const before=await sources();
  const page=await context.newPage(),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  const dateUrl=day=>`${origin}/reports?demo=classifier&view=daily&report_date=2026-10-${day}`;
  const programmeLink=id=>page.locator(`[data-cell] a[href="https://www.youtube.com/watch?v=${id}"]`);
  await page.goto(`${dateUrl(26)}&basis=publication`,{timeout:120000});
  await page.getByRole('combobox',{name:'Episode date',exact:true}).waitFor();
  assert.equal(new URL(page.url()).searchParams.get('basis'),'episode','Legacy programme link must be canonicalized');
  assert.equal(await page.getByRole('link',{name:'Episode-date report',exact:true}).getAttribute('aria-current'),'page');
  assert.equal(await programmeLink(full).count(),1);
  assert.equal(await programmeLink(clip26).count(),1);
  assert.equal(await programmeLink(clip27).count(),0);
  for(const id of approvedVlogs)assert.equal(await programmeLink(id).count(),1);
  for(const id of unapprovedVlogs)assert.equal(await programmeLink(id).count(),0);
  await page.getByRole('region',{name:'YouTube format reporting scope'}).waitFor();
  let includedFormats=0;
  const seen=new Set();
  for(let day=22;day<=28;day++){
    const response=await context.request.get(`${origin}/api/ai-beta/classifier-review/daily-report?report_date=2026-10-${day}&basis=episode`);
    assert.equal(response.status(),200);
    const report=await response.json();
    for(const slot of report.slots)for(const col of slot.columns){
      const rows=[...col.clips,...col.full];
      for(const row of rows){
        assert.equal(row.episode_date,report.report_date);
        assert.ok(!seen.has(row.id),'A saved upload cannot enter multiple episode dates');
        seen.add(row.id);
        if(row.content_format){
          includedFormats++;
          assert.equal(col.channel,'Geo');assert.equal(col.program,'Shahzaib Khanzada');
          assert.equal(row.classification,'clip');assert.equal(row.confidence,null);
          assert.ok(row.reason.includes('not a confirmed TV programme excerpt'));
          assert.ok(['explicit_title','geo_description_header'].includes(row.episode_method));
        }
      }
      if(col.clips.length)assert.equal(col.clip_views,col.clips.reduce((sum,row)=>sum+row.views,0));
    }
  }
  assert.equal(includedFormats,20);
  const [download,request]=await Promise.all([
    page.waitForEvent('download',{timeout:180000}),
    page.waitForRequest(r=>r.url().includes('/daily-report.xlsx')),
    page.getByRole('button',{name:'Download daily Excel (.xlsx)',exact:true}).click(),
  ]);
  assert.equal(new URL(request.url()).searchParams.get('basis'),'episode');
  assert.equal(await download.failure(),null);
  assert.equal(download.suggestedFilename(),'research-program-report-2026-10-26.xlsx');
  await mkdir('outputs/report-date-priority',{recursive:true});
  await download.saveAs('outputs/report-date-priority/report-2026-10-26.xlsx');
  const [weekDownload]=await Promise.all([
    page.waitForEvent('download',{timeout:240000}),
    page.getByRole('button',{name:'Download all 7 daily files (.zip)',exact:true}).click(),
  ]);
  assert.equal(await weekDownload.failure(),null);
  await weekDownload.saveAs('outputs/report-date-priority/research-daily-program-reports.zip');
  await mkdir('artifacts/ui-review',{recursive:true});
  for(const [width,height] of [[1440,1000],[375,900],[844,390]])for(const theme of ['dark','light']){
    await page.setViewportSize({width,height});
    const toggle=page.getByRole('button',{name:`Switch to ${theme} mode`,exact:true});
    if(await toggle.count())await toggle.click();
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),`${width}/${theme}: overflow`);
    await page.getByRole('navigation',{name:'Report date basis'}).scrollIntoViewIfNeeded();
    await page.screenshot({path:`artifacts/ui-review/report-date-default-${width}-${theme}.png`,animations:'disabled'});
  }
  await page.goto(`${dateUrl(27)}&basis=publication`,{timeout:120000});
  await page.getByRole('combobox',{name:'Episode date',exact:true}).waitFor();
  assert.equal(new URL(page.url()).searchParams.get('basis'),'episode');
  assert.equal(await programmeLink(full).count(),0,'26 October episode must not enter the 27 October episode report');
  assert.equal(await programmeLink(clip26).count(),0,'Tehran clip belongs to 26 October, not its upload day');
  assert.equal(await programmeLink(clip27).count(),1,'28 October upload belongs to the 27 October programme');
  const [download27,request27]=await Promise.all([
    page.waitForEvent('download',{timeout:180000}),
    page.waitForRequest(r=>r.url().includes('/daily-report.xlsx')),
    page.getByRole('button',{name:'Download daily Excel (.xlsx)',exact:true}).click(),
  ]);
  assert.equal(new URL(request27.url()).searchParams.get('basis'),'episode');
  assert.equal(await download27.failure(),null);
  await download27.saveAs('outputs/report-date-priority/report-2026-10-27.xlsx');
  await page.getByRole('link',{name:'Uploads published on this date',exact:true}).click();
  await page.getByRole('combobox',{name:'Upload date',exact:true}).waitFor();
  assert.equal(new URL(page.url()).searchParams.get('view'),'published');
  await page.getByRole('heading',{name:'Upload-day evidence',exact:true}).waitFor();
  await page.getByText('This is upload-day evidence, not the programme report.',{exact:true}).waitFor();
  assert.equal(await programmeLink(full).count(),1,'Explicit publication view must still work');
  assert.equal(await programmeLink(clip26).count(),1);
  for(const id of approvedVlogs)assert.equal(await programmeLink(id).count(),1);
  for(const id of unapprovedVlogs)assert.equal(await programmeLink(id).count(),0);
  // Submitting another day must stay in the explicit evidence view, not daily.
  assert.equal(await page.locator('input[name="view"]').inputValue(),'published');
  for(const width of [1440,375])for(const theme of ['dark','light']){
    await page.setViewportSize({width,height:1000});
    const toggle=page.getByRole('button',{name:`Switch to ${theme} mode`,exact:true});
    if(await toggle.count())await toggle.click();
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),`published/${width}/${theme}: overflow`);
    await page.getByRole('note').scrollIntoViewIfNeeded();
    await page.screenshot({path:`artifacts/ui-review/report-upload-evidence-${width}-${theme}.png`,animations:'disabled'});
  }
  await page.goto(`${dateUrl(28)}&basis=publication`,{timeout:120000});
  await page.getByRole('combobox',{name:'Episode date',exact:true}).waitFor();
  assert.equal(await programmeLink(clip27).count(),0,'Do not move a 27 October chunk to 28 October');
  const after=await sources();
  assert.equal(after.requests_used,before.requests_used);assert.equal(after.last_attempt_at,before.last_attempt_at);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({defaultBasis:'episode',fullEpisodeDate:'2026-10-26',publicationDate:'2026-10-27',
    approvedVlogs,unapprovedVlogs,includedFormats,legacyLinks:'26/27/28 redirected',clip26,clip27,
    download:'actual 26 and 27 October episode Excel',widths:[1440,375,844],themes:['dark','light'],
    runtimeErrors:errors,pageYouTubeRequests:0}));
}finally{await browser.close();}
