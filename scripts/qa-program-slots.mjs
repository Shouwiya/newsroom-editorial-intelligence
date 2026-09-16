// Browser interaction check. Mock only the write to avoid leaving QA slots in the user's beta DB.
// Real persistence/auth/CSRF/isolation are exercised by test_ai_beta_web.py on disposable databases.
import { chromium } from '@playwright/test';
import assert from 'node:assert/strict';
import { mkdir } from 'node:fs/promises';
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext();
  const origin = 'http://127.0.0.3:4421';
  const login = await context.request.post(`${origin}/api/auth/login`, { data: {
    email: 'admin@demo.gnn.local', password: 'DemoPassword!123', privacy_policy_accepted: true
  }});
  assert.equal(login.status(), 200);
  const report = await (await context.request.get(`${origin}/api/ai-beta/program-report`)).json();
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.route('**/api/ai-beta/program-report/slots?*', async route => {
    const payload = route.request().postDataJSON();
    assert.equal(payload.broadcast_time, '09:30');
    assert.ok(route.request().headers()['x-csrf-token']);
    const custom = { label: '9:30AM', custom: true, columns: report.slots[0].columns.map((c, i) => ({
      ...c, program: payload.columns[i].program, clips: [], full: [], review: [],
      clip_views: null, full_views: null, total_views: null, state: 'No mapped program or classified observations'
    })) };
    await route.fulfill({ status: 201, json: { ...report, slots: [...report.slots, custom] } });
  });
  await page.goto(`${origin}/reports`);
  await page.getByRole('button', { name: 'Add time slot' }).click();
  await page.getByLabel('Broadcast time (PKT)').fill('09:30');
  for (let i=0; i<5; i++) await page.locator(`input[name="program_${i}"]`).fill(`Morning ${i + 1}`);
  await mkdir('artifacts/ui-review', { recursive: true });
  for (const width of [1440, 768, 360]) {
    await page.setViewportSize({ width, height: 1000 });
    for (const theme of ['dark', 'light']) {
      const toggle = page.getByRole('button', { name: `Switch to ${theme} mode`, exact: true });
      if (await toggle.count()) await toggle.click();
      await page.waitForFunction(t => document.documentElement.dataset.theme === t, theme);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      await page.getByRole('form', { name: 'New report time slot' }).screenshot({ path: `artifacts/ui-review/program-slot-form-${width}-${theme}.png` });
    }
  }
  await page.getByRole('button', { name: 'Save time slot' }).click();
  await page.getByRole('button', { name: '9:30AM', exact: true }).waitFor();
  assert.equal(await page.getByRole('button', { name: '9:30AM', exact: true }).getAttribute('aria-pressed'), 'true');
  assert.equal(await page.getByRole('button', { name: /^Inspect / }).count(), 0);
  assert.equal(await page.getByRole('rowheader', { name: 'Chunk 10', exact: true }).count(), 1);
  await page.getByRole('button', { name: '7PM', exact: true }).click();
  assert.equal(await page.getByRole('rowheader', { name: 'Chunk 10', exact: true }).count(), 3);
  assert.deepEqual(errors, []);
  console.log('Slot form: 1440/768/360 dark/light, isolated mocked save, selection and original reference navigation passed.');
} finally { await browser.close(); }
