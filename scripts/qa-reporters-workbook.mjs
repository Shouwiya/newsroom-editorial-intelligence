// Read-only verification/rendering of actual downloaded research workbooks.
import fs from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
const runtime = path.join(os.homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules');
const resolveRuntime = createRequire(path.join(runtime, '../package.json'));
const { FileBlob, SpreadsheetFile } = await import(pathToFileURL(resolveRuntime.resolve('@oai/artifact-tool')).href);
const book = await SpreadsheetFile.importXlsx(await FileBlob.load('outputs/reporters-crosschannel/research-program-report-2026-10-26.xlsx'));
const evidence = book.worksheets.getItem('Upload evidence');
const rows = evidence.getRange('A5:S100').values;
const clips = rows.filter(row => row[1] === 'The Reporters' && row[10] === 'Included');
const copies = rows.filter(row => row[1] === 'The Reporters' && row[10] === 'Excluded');
const full = rows.filter(row => row[1] === 'ARY News' && row[10] === 'Included');
assert.equal(clips.length, 3); assert.equal(copies.length, 1); assert.equal(full.length, 1);
assert.ok(clips.every(row => row[9] === 'clip' && /Provisional/.test(row[11])));
assert.equal(full[0][9], 'full_program');
assert.ok(copies[0][11].includes('Secondary-channel'));
assert.equal(clips.reduce((total, row) => total + row[7], full[0][7]), 6516);
// Original reference shape/charts and other channel values were checked in the ZIP verifier.
await fs.mkdir('artifacts/ui-review', { recursive: true });
const clipRow = 5 + rows.findIndex(row => row[1] === 'The Reporters');
for (const [sheetName, range, suffix] of [
  ['M - Th', 'A1:X18', 'report'],
  ['Upload evidence', `A${clipRow}:L${clipRow + 4}`, 'evidence'],
]) {
  const png = await book.render({ sheetName, range, scale: 1, format: 'png' });
  await fs.writeFile(`artifacts/ui-review/reporters-native-${suffix}.png`, new Uint8Array(await png.arrayBuffer()));
}
const errors = await book.inspect({ kind: 'match', searchTerm: '#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!',
  options: { useRegex: true, maxResults: 10 }, maxChars: 1000 });
assert.ok(!errors.ndjson.includes('"kind":"cell"'), errors.ndjson);
console.log(JSON.stringify({ actualUploaderPreserved: true, clips: clips.length, excludedFullCopies: copies.length,
  preferredFull: full.length, total: 6516, rendered: ['M - Th', 'Upload evidence'], formulaErrors: errors.ndjson }));
