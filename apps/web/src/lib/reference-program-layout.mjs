// Shared by the browser preview and the Artifact Tool exporter. Row numbers are
// one-based; rowSources records which reference row supplies each row's styling.
export function resolveReferenceLayout(template, slots, custom = null) {
  const baseBlocks = custom ? template.blocks.slice(0, 1) : template.blocks;
  const inserts = baseBlocks.map(block => {
    const slot = custom || slots.find(s => !s.custom && s.label === block.label);
    return { before: block.full, count: Math.max(10, ...(slot?.columns.map(c => c.clips.length) || [])) - 10 };
  }).filter(insert => insert.count > 0);
  const limit = custom ? 18 : template.native.rows.length;
  const rowSources = [], rowMap = {};
  for (let row = 1; row <= limit; row++) {
    const extra = inserts.find(insert => insert.before === row)?.count || 0;
    for (let i = 0; i < extra; i++) rowSources.push(row - 1);
    rowMap[row] = rowSources.length + 1;
    rowSources.push(row);
  }
  const address = value => value.replace(/(\$?[A-Z]+\$?)(\d+)/g, (_, col, row) => `${col}${rowMap[row] ?? row}`);
  const blocks = baseBlocks.map(block => Object.fromEntries(Object.entries(block).map(([key, value]) =>
    [key, typeof value === 'number' ? rowMap[value] : custom ? custom.label : value])));
  const original = new Map(template.cells.map(cell => [cell.address, cell]));
  const cells = rowSources.flatMap((source, index) => Array.from({ length: 24 }, (_, c) => {
    const col = String.fromCharCode(65 + c), cell = original.get(`${col}${source}`);
    const duplicate = rowMap[source] !== index + 1;
    return { ...cell, address: `${col}${index + 1}`, style: cell?.style ?? 0,
      value: duplicate ? null : cell?.value ?? null, formula: duplicate ? null : cell?.formula ?? null };
  }));
  for (const block of blocks) for (let row = block.first; row < block.full; row++) {
    cells[(row - 1) * 24].value = `Chunk ${row - block.first + 1}`;
  }
  const prefix = template.native.rows.reduce((out, size) => [...out, out.at(-1) + size], [0]);
  const charts = (custom ? template.native.charts.slice(0, 1) : template.native.charts).map(chart => ({
    ...chart, top: chart.top + inserts.reduce((sum, insert) =>
      sum + (prefix[insert.before - 1] <= chart.top ? insert.count * template.native.rows[insert.before - 2] : 0), 0),
  }));
  return { blocks, inserts, rowSources, rowMap, rows: rowSources.map(row => template.native.rows[row - 1]),
    cells, merges: template.merges.filter(range => Number(range.match(/\d+$/)[0]) <= limit).map(address), charts };
}

// The native preservation adapter consumes the same resolved row plan, not a
// separately implemented Python layout algorithm.
export function referenceLayoutManifest(layout) {
  return Object.fromEntries(['blocks', 'inserts', 'rowSources', 'rowMap', 'rows', 'charts'].map(key => [key, layout[key]]));
}
