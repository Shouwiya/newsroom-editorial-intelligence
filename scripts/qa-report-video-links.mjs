// Download/render real beta exports. Does not edit source observations or reference XLSX.
import { chromium } from '@playwright/test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

const before = process.argv.includes('--before');
const directory = 'outputs/report-video-links-20261029';
const origin = 'http://127.0.0.3:4421';
const runtime = path.join(os.homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules');
const runtimeRequire = createRequire(path.join(runtime, '../package.json'));
const { SpreadsheetFile } = await import(pathToFileURL(runtimeRequire.resolve('@oai/artifact-tool')).href);
await fs.mkdir(directory, { recursive: true });
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext();
  assert.equal((await context.request.post(`${origin}/api/auth/login`, { data: {
    email: 'admin@demo.gnn.local', password: 'DemoPassword!123', privacy_policy_accepted: true
  }})).status(), 200);
  const daily = await (await context.request.get(`${origin}/api/ai-beta/classifier-review/daily-report?report_date=2026-10-27`)).json();
  const response = await context.request.get(`${origin}/api/ai-beta/classifier-review/daily-report.xlsx?report_date=2026-10-27`, { timeout: 180000 });
  assert.equal(response.status(), 200, await response.text().then(() => 'Excel export failed'));
  const bytes = await response.body();
  const file = before ? 'before.xlsx' : 'research-program-report-2026-10-27.xlsx';
  await fs.writeFile(path.join(directory, file), bytes);
  if (before) await fs.writeFile(path.join(directory, 'daily.json'), JSON.stringify(daily));
  const book = await SpreadsheetFile.importXlsx(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength));
  const sheet = book.worksheets.getItem('M - Th');
  for (const [i, first, full, total] of [[0, 2, 12, 13], [1, 22, 32, 33], [2, 40, 50, 51]]) {
    for (let c = 0; c < 5; c++) {
      const letter = String.fromCharCode(66 + c), column = daily.slots[i].columns[c];
      for (const [address, value] of [
        ...Array.from({ length: 10 }, (_, j) => [`${letter}${first + j}`, column.clips[j]?.views ?? null]),
        [`${letter}${full}`, column.full_views], [`${letter}${total}`, column.total_views]
      ]) {
        const actual = sheet.getRange(address).values[0][0];
        assert.ok(value === null ? actual == null || actual === '' : actual === value, `${address}: values unchanged`);
      }
    }
  }
  const png = await book.render({ sheetName: 'M - Th', range: 'A38:F51', scale: 1.5, format: 'png' });
  await fs.writeFile(path.join(directory, before ? 'before.png' : 'after.png'), new Uint8Array(await png.arrayBuffer()));
  const errors = await book.inspect({ kind: 'match', searchTerm: '#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!', options: { useRegex: true, maxResults: 10 }, maxChars: 1000 });
  console.log(JSON.stringify({ stage: before ? 'before' : 'after', numericValues: 'matched all reference cells', formulaErrors: errors.ndjson }));
  if (!before) {
    const week = await context.request.get(`${origin}/api/ai-beta/classifier-review/week.zip`, { timeout: 180000 });
    assert.equal(week.status(), 200);
    await fs.writeFile(path.join(directory, 'week.zip'), await week.body());
  }
} finally { await browser.close(); }
