import { expect, it } from "vitest";
import template from "./sm-analytics-layout.json";
import { resolveReferenceLayout } from "./reference-program-layout.mjs";

const slots = (counts: number[]) => template.blocks.map((block, i) => ({ label: block.label,
  columns: [0, 1, 2, 3, 4].map(c => ({ clips: Array(c === 4 ? counts[i] ?? 0 : 0).fill(null) })) }));

it.each([0, 10, 11, 25, 100])("resolves %i clips without losing rows or changing dimensions", count => {
  const resolved = resolveReferenceLayout(template, slots([count]));
  const extra = Math.max(0, count - 10);
  expect(resolved.blocks[0]!.full).toBe(12 + extra);
  expect(resolved.blocks[0]!.result).toBe(18 + extra);
  expect(resolved.blocks[1]!.first).toBe(22 + extra);
  expect(resolved.rows).toHaveLength(54 + extra);
  expect(resolved.charts[0]).toEqual(template.native.charts[0]);
  expect(resolved.charts[1]!.top).toBe(template.native.charts[1]!.top + extra * 20);
  expect(resolved.charts[1]!.height).toBe(template.native.charts[1]!.height);
  expect(resolved.cells.find(c => c.address === `A${11 + extra}`)?.value).toBe(`Chunk ${10 + extra}`);
  expect(resolved.merges).toContain(`I${15 + extra}:I${18 + extra}`);
  if (!extra) {
    expect(resolved.rows).toEqual(template.native.rows);
    expect(resolved.blocks).toEqual(template.blocks);
    expect(resolved.merges).toEqual(template.merges);
    expect(resolved.charts).toEqual(template.native.charts);
  }
});

it("accumulates changes across slots and independently resolves custom slots", () => {
  const source = slots([11, 25, 100]);
  const resolved = resolveReferenceLayout(template, source);
  expect(resolved.blocks.map(b => [b.first, b.full, b.result])).toEqual([[2, 13, 19], [23, 48, 52], [56, 156, 160]]);
  const custom = { ...source[1]!, label: "9:30AM", custom: true };
  const customLayout = resolveReferenceLayout(template, [...source, custom], custom);
  expect(customLayout.rows).toHaveLength(33);
  expect(customLayout.blocks[0]).toMatchObject({ label: "9:30AM", first: 2, full: 27, total: 28, result: 33 });
  expect(customLayout.merges).not.toContain("I33:I36");
});
