// Uses only the installed artifact runtime, not a repository spreadsheet dependency.
import fs from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
import assert from 'node:assert/strict';
import { resolveReferenceLayout, referenceLayoutManifest } from '../apps/web/src/lib/reference-program-layout.mjs';

const runtime = process.env.NEI_ARTIFACT_NODE_MODULES || path.join(os.homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules');
const resolveRuntime = createRequire(path.join(runtime, '../package.json'));
const { Workbook, SpreadsheetFile } = await import(pathToFileURL(resolveRuntime.resolve('@oai/artifact-tool')).href);
const layout = JSON.parse(await fs.readFile(new URL('../apps/web/src/lib/sm-analytics-layout.json', import.meta.url), 'utf8'));
let input = '';
for await (const chunk of process.stdin) input += chunk;
const data = JSON.parse(input);
const research = data.synthetic === false && data.research_only === true;
assert.ok(data.synthetic === true || research, 'Only synthetic or explicitly isolated research reports');
const publication = research && data.report_basis === 'publication';
const scopeLabel = research ? `RESEARCH PREDICTIONS${publication ? ' - UPLOAD DATE (PKT)' : ''}` : 'SYNTHETIC';
const workbook = Workbook.create();
const report = workbook.worksheets.add('M - Th');
const evidence = workbook.worksheets.add('Upload evidence');
const rows = [];
const sources = new Map();
const literal = value => typeof value === 'string' && /^[=+@-]/.test(value) ? `'${value}` : value;
// Excel dates are timezone-less: explicitly convert to PKT and label columns accordingly.
const excelDate = value => value ? new Date(new Date(value).getTime() + 5 * 3600000) : null;
for (const slot of data.slots) for (const column of slot.columns) {
  for (const row of [...column.clips, ...column.full, ...column.review]) {
    sources.set(row.id, rows.length + 5);
    rows.push([row.id, literal(row.source_channel_name ?? column.channel), column.program, slot.label, literal(row.title),
      excelDate(row.published_at), row.duration_seconds, row.views, excelDate(row.observed_at),
      row.classification, row.included ? 'Included' : 'Excluded', row.reason,
      row.confidence ?? null, row.prediction_details?.decision_type ?? null,
      row.prediction_details?.model_version ?? null, row.prediction_details?.feature_version ?? null,
      row.prediction_details?.feature_hash ?? null, excelDate(row.prediction_details?.predicted_at),
      row.prediction_details ? JSON.stringify(row.prediction_details.probabilities) : null]);
  }
}
for (const sheet of [report, evidence]) sheet.showGridLines = false;
evidence.getRange('A1:L1').merge();
evidence.getRange('A1').values = [[research ? `Real YouTube API metadata. ${publication ? 'Grouped by upload publication date in PKT, NOT broadcast episode. Clip-to-episode membership is not established.' : 'Clip/full and program/episode relationships are unverified research proposals.'} Current observed views, not historical seven-day views.` : 'Synthetic upload evidence. Source: isolated beta database; all records simulated.']];
evidence.getRange('A2:L2').merge();
evidence.getRange('A2').values = [[research ? `Source: official YouTube API observations. Frozen model ${data.model?.model_sha256?.slice(0,16) || 'not recorded'}. ${data.reporters_research ? 'ARY/The Reporters combines two uploaders. Source channel below is the actual uploader; secondary full copies are excluded. ' : ''}${publication ? 'Missing episode dates remain unknown; publication dates are not episode dates.' : 'Missing program/date evidence stays excluded.'} Video IDs below identify youtube.com/watch?v=ID sources.` : 'Template labels GNN / Geo / ARY / Samaa / Dunya are display aliases only. Actual fictional identities are listed below; no real broadcaster figures.']];
evidence.getRange('A4:L4').values = [['Video ID', research ? 'Source channel' : 'Synthetic channel', 'Program', 'Slot', 'Title', 'Published (PKT)', 'Duration (seconds)', 'Views', 'Observed (PKT)', data.classification_source === 'publisher_rules_and_unverified_ml' ? 'Report upload type' : research ? 'Predicted upload type' : 'Upload type', 'Included?', 'Reason']];
evidence.getRange('M4:S4').values = [['Maximum class probability', 'Decision type', 'Model version', 'Feature version', 'Feature hash', 'Predicted (PKT)', 'Class probabilities']];
if (rows.length) evidence.getRange(`A5:S${rows.length + 4}`).values = rows;
const end = Math.max(5, rows.length + 4);
evidence.getRange(`A1:L${end}`).format.font = { name: 'Arial', size: 10, color: '#202020' };
evidence.getRange(`A1:L${end}`).format.rowHeight = 28;
evidence.getRange(`A1:L${end}`).format.columnWidth = 22;
evidence.getRange(`A4:A${end}`).format.columnWidth = 40;
evidence.getRange(`B4:B${end}`).format.columnWidth = 32;
evidence.getRange(`C4:C${end}`).format.columnWidth = 28;
evidence.getRange(`A5:D${end}`).format.wrapText = true;
evidence.getRange(`F4:F${end}`).format.columnWidth = 26;
evidence.getRange(`I4:I${end}`).format.columnWidth = 26;
evidence.getRange(`E4:E${end}`).format.columnWidth = 65;
evidence.getRange(`L4:L${end}`).format.columnWidth = 72;
evidence.getRange(`E5:E${end}`).format.wrapText = true;
evidence.getRange(`L5:L${end}`).format.wrapText = true;
evidence.getRange(`A5:L${end}`).format.rowHeight = 48;
evidence.getRange(`F5:F${end}`).setNumberFormat('dd mmm yyyy hh:mm');
evidence.getRange(`I5:I${end}`).setNumberFormat('dd mmm yyyy hh:mm');
evidence.getRange(`G5:H${end}`).setNumberFormat('#,##0');
evidence.getRange('A4:L4').format = { fill: '#D9D9D9', font: { bold: true }, wrapText: true, rowHeight: 34 };
evidence.getRange(`M4:S${end}`).format = { columnWidth: 32, wrapText: true, font: { name: 'Arial', size: 10 } };
evidence.getRange('M4:S4').format.fill = '#D9D9D9';
evidence.getRange(`M5:M${end}`).setNumberFormat('0.0%');
evidence.getRange(`R5:R${end}`).setNumberFormat('dd mmm yyyy hh:mm');
evidence.freezePanes.freezeRows(4);

// Author data/formulas with Artifact Tool. Native template styling/charts are preserved
// by the backend's package-preservation adapter after this calculated workbook is exported.
const resolved = resolveReferenceLayout(layout, data.slots);
const sheetLayouts = { 1: referenceLayoutManifest(resolved) };
for (const cell of resolved.cells) if (cell.value !== null && !cell.formula) report.getRange(cell.address).values = [[cell.value]];
report.getRange('I1').values = [[`Social Media Analytics- Current Affairs- ${data.report_date}- ${scopeLabel}`]];
const checks = [];
const dependencies = [];
const targets = resolved.blocks.map(block => ({ block, slot: data.slots.find(s => !s.custom && s.label === block.label), sheet: report }));
for (const slot of data.slots.filter(s => s.custom)) {
  const sheet = workbook.worksheets.add(`Slot ${slot.label.replace(':', '.')}`);
  const customLayout = resolveReferenceLayout(layout, data.slots, slot);
  sheetLayouts[Object.keys(sheetLayouts).length + 2] = referenceLayoutManifest(customLayout);
  for (const cell of customLayout.cells) if (cell.value !== null && !cell.formula) sheet.getRange(cell.address).values = [[cell.value]];
  sheet.getRange('A1').values = [[slot.label]];
  sheet.getRange('I1').values = [[`Social Media Analytics- ${slot.label}- ${data.report_date}- ${scopeLabel}`]];
  for (let c=0; c<5; c++) sheet.getRange(`${String.fromCharCode(66+c)}1`).values = [[literal(`${['GNN','Geo','ARY','Samaa','Dunya'][c]}\n${slot.columns[c].program}`)]];
  targets.push({ block: customLayout.blocks[0], slot, sheet });
}
for (const { block, slot, sheet: report } of targets) {
  assert.equal(slot?.columns.length, 5, 'The exact template requires five channel columns');
  const { first, full, total, result } = block;
  report.getRange(`B${first}:F${total}`).clear({ applyTo: 'contents' });
  for (let c = 0; c < slot.columns.length; c++) {
    const col = String.fromCharCode(66 + c), column = slot.columns[c];
    assert.ok(column.clips.length <= full - first, 'Resolved rows must contain every included clip');
    for (let i = 0; i < column.clips.length; i++) {
      report.getRange(`${col}${first + i}`).formulas = [[`='Upload evidence'!H${sources.get(column.clips[i].id)}`]];
      dependencies.push([report, `${col}${first + i}`, `H${sources.get(column.clips[i].id)}`]);
    }
    if (column.full[0]) report.getRange(`${col}${full}`).formulas = [[`='Upload evidence'!H${sources.get(column.full[0].id)}`]];
    const clipRange = `${col}${first}:${col}${full - 1}`;
    const countCol = String.fromCharCode(74 + c * 3), viewsCol = String.fromCharCode(75 + c * 3), fullCol = String.fromCharCode(76 + c * 3);
    report.getRange(`${col}${total}`).formulas = [[`=IF(COUNT(${col}${first}:${col}${full})=0,"",SUM(${col}${first}:${col}${full}))`]];
    report.getRange(`${countCol}${result}`).formulas = [[`=COUNT(${clipRange})`]];
    report.getRange(`${viewsCol}${result}`).formulas = [[`=IF(COUNT(${clipRange})=0,"",SUM(${clipRange}))`]];
    report.getRange(`${fullCol}${result}`).formulas = [[`=IF(ISNUMBER(${col}${full}),${col}${full},"")`]];
    checks.push([report, `${col}${total}`, column.total_views], [report, `${countCol}${result}`, column.clips.length]);
  }
}
workbook.recalculate();
for (const [report, address, expected] of checks) {
  const value = report.getRange(address).values[0][0];
  assert.equal(expected === null ? (value === '' || value === null) : value === expected, true, `Mismatch ${address}: ${value} vs ${expected}`);
}
// Verify formula dependencies, then restore the input before exporting.
if (dependencies.length) {
  const [report, target, source] = dependencies[0];
  const previous = evidence.getRange(source).values[0][0];
  evidence.getRange(source).values = [[previous + 100]];
  workbook.recalculate();
  assert.equal(report.getRange(target).values[0][0], previous + 100);
  evidence.getRange(source).values = [[previous]];
  workbook.recalculate();
}
if (process.env.NEI_XLSX_REVIEW_DIRECTORY) {
  const directory = process.env.NEI_XLSX_REVIEW_DIRECTORY;
  await fs.mkdir(directory, { recursive: true });
  for (const [name, range, file] of [['M - Th', 'A1:X18', 'report'], ['Upload evidence', 'A4:L10', 'evidence']]) {
    const image = await workbook.render({ sheetName: name, range, scale: 1, format: 'png' });
    await fs.writeFile(path.join(directory, `${file}.png`), new Uint8Array(await image.arrayBuffer()));
  }
  console.log((await workbook.inspect({ kind: 'match', searchTerm: '#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!', options: { useRegex: true, maxResults: 10 } })).ndjson);
}
const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(process.argv[2]);
await fs.writeFile(`${process.argv[2]}.layout.json`, JSON.stringify(sheetLayouts));
