// Read-only rendering of the saved XLSX files using the installed artifact runtime.
import fs from 'node:fs/promises';
import path from 'node:path';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
const directory = process.argv[2];
if (!directory) throw new Error('Pass the extracted research-week directory');
const resolveRuntime = createRequire(path.resolve(directory, 'package.json'));
const { FileBlob, SpreadsheetFile } = await import(pathToFileURL(resolveRuntime.resolve('@oai/artifact-tool')).href);
for (const file of (await fs.readdir(directory)).filter(name => name.endsWith('.xlsx')).sort()) {
  const book = await SpreadsheetFile.importXlsx(await FileBlob.load(path.join(directory, file)));
  const day = file.match(/\d{4}-\d{2}-\d{2}/)[0];
  for (const [sheetName, range, suffix] of [['M - Th', 'A1:X18', 'report'], ['Upload evidence', 'A1:L8', 'evidence']]) {
    const png = await book.render({ sheetName, range, scale: 1, format: 'png' });
    await fs.writeFile(`artifacts/ui-review/native-research-${day}-${suffix}.png`, new Uint8Array(await png.arrayBuffer()));
  }
  const errors = await book.inspect({ kind: 'match', searchTerm: '#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!', options: { useRegex: true, maxResults: 10 }, maxChars: 1000 });
  console.log(JSON.stringify({ day, rendered: ['M - Th', 'Upload evidence'], formulaErrorScan: errors.ndjson }));
}
