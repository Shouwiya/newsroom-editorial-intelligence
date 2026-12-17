import type template from './sm-analytics-layout.json';
type Slot = { label: string; custom?: boolean; columns: { clips: unknown[] }[] };
export type ReferenceLayout = {
  blocks: typeof template.blocks;
  inserts: { before: number; count: number }[];
  rowSources: number[];
  rowMap: Record<number, number>;
  rows: number[];
  cells: { address: string; style: number; value: string | number | null; formula: string | null }[];
  merges: string[];
  charts: typeof template.native.charts;
};
export function resolveReferenceLayout(source: typeof template, slots: Slot[], custom?: Slot | null): ReferenceLayout;
export function referenceLayoutManifest(layout: ReferenceLayout): Omit<ReferenceLayout, 'cells' | 'merges'>;
