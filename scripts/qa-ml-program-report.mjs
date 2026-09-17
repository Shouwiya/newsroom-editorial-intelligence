import { chromium } from '@playwright/test';
import { mkdir, writeFile } from 'node:fs/promises';
import assert from 'node:assert/strict';
const browser = await chromium.launch({headless:true});
try {
  const context = await browser.newContext({viewport:{width:1440,height:1000}});
  const origin='http://127.0.0.3:4421';
  const login=await context.request.post(`${origin}/api/auth/login`,{data:{email:'admin@demo.gnn.local',password:'DemoPassword!123',privacy_policy_accepted:true}});
  assert.equal(login.status(),200);
  const response=await context.request.get(`${origin}/api/ai-beta/program-report`,{timeout:120000});
  assert.equal(response.status(),200,await response.text());
  let report=await response.json();
  // Explicit fixed date for reproducible QA; no moving "best score" selection.
  const date='2026-07-15';
  const selected=await context.request.get(`${origin}/api/ai-beta/program-report?report_date=${date}`,{timeout:120000});
  report=await selected.json();
  assert.equal(report.classification_source,'calibrated_ml');
  const evidence=report.slots.flatMap(s=>s.columns.flatMap(c=>[...c.clips,...c.full,...c.review]));
  assert.ok(evidence.length);
  assert.ok(evidence.every(r=>r.method==='ml_metadata_v1' && r.prediction_details?.feature_hash));
  assert.ok(evidence.some(r=>r.included),'Must exercise non-empty ML totals');
  assert.ok(evidence.every(r=>!('truth' in r) && !('ground_truth' in r)));
  for(const slot of report.slots) for(const c of slot.columns) {
    const included=[...c.clips,...c.full];
    assert.equal(c.total_views,included.length?included.reduce((sum,r)=>sum+r.views,0):null);
  }
  await mkdir('outputs/ml-program-report',{recursive:true});
  await writeFile('outputs/ml-program-report/report.json',JSON.stringify(report,null,2));
  const page=await context.newPage();
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(`${origin}/reports?report_date=${date}`,{timeout:120000});
  await page.getByText(/ML-classified synthetic evidence/).waitFor();
  await page.getByRole('button',{name:/Inspect /}).first().click();
  await page.getByRole('region',{name:'Classifier evidence'}).waitFor();
  await mkdir('artifacts/ui-review',{recursive:true});
  for(const width of [1440,768,360]) for(const theme of ['dark','light']) {
    await page.setViewportSize({width,height:1000});
    await page.evaluate(t=>{document.documentElement.dataset.theme=t;document.documentElement.style.colorScheme=t;},theme);
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    await page.screenshot({path:`artifacts/ui-review/ml-report-${width}-${theme}.png`,fullPage:true});
  }
  await page.getByRole('button',{name:'Close evidence'}).click();
  const [download]=await Promise.all([page.waitForEvent('download',{timeout:120000}),page.getByRole('button',{name:'Download Excel (.xlsx)'}).click()]);
  await download.saveAs('outputs/ml-program-report/program-report.xlsx');
  assert.equal(await download.failure(),null);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({date,rows:evidence.length,included:evidence.filter(r=>r.included).length,totals:report.slots.map(s=>[s.label,s.columns.map(c=>c.total_views)])}));
} finally {await browser.close();}
