// Read-only visual/formula review of exported workbooks; no re-authoring.
import fs from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
const runtime = process.env.NEI_ARTIFACT_NODE_MODULES || path.join(os.homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules');
const resolveRuntime = createRequire(path.join(runtime, '../package.json'));
const { FileBlob, SpreadsheetFile } = await import(pathToFileURL(resolveRuntime.resolve('@oai/artifact-tool')).href);
for (const directory of process.argv.slice(2)) {
  for (const file of (await fs.readdir(directory)).filter(name => name.endsWith('.xlsx')).sort()) {
    const book = await SpreadsheetFile.importXlsx(await FileBlob.load(path.join(directory, file)));
    book.recalculate();
    const scan = await book.inspect({ kind: 'match', searchTerm: '#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!|#SPILL!|#CALC!',
      options: { useRegex: true, maxResults: 20 }, maxChars: 1800 });
    console.log(JSON.stringify({ file, formulaErrors: scan.ndjson }));
    const day = file.match(/\d{4}-\d{2}-\d{2}/)[0];
    // Each changed block and the separate evidence sheet are visually inspectable.
    if (['2026-10-22', '2026-10-27', '2026-10-28'].includes(day)) {
      for (const [sheetName, range, suffix] of [['M - Th', 'A1:X57', 'report'], ['Upload evidence', 'A1:L7', 'evidence']]) {
        const png = await book.render({ sheetName, range, scale: 1, format: 'png' });
        await fs.writeFile(`artifacts/ui-review/overflow-native-${path.basename(directory)}-${day}-${suffix}.png`, new Uint8Array(await png.arrayBuffer()));
      }
    }
  }
}
