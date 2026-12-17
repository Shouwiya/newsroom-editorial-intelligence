"use client";

import { useEffect, useRef, type CSSProperties } from "react";
import layout from "@/lib/sm-analytics-layout.json";
import { resolveReferenceLayout } from "@/lib/reference-program-layout.mjs";
import type { BetaProgramReportData, ProgramEvidence } from "./beta-program-report";
import styles from "./reference-program-sheet.module.css";

const columns = layout.native.columns;
const offsets = (sizes: number[]) => sizes.reduce<number[]>((out, size) => [...out, out.at(-1)! + size], [0]);
const xs = offsets(columns);
const position = (address: string): [number, number] => {
  const match = /^([A-Z]+)(\d+)$/.exec(address)!;
  const letters = match[1]!, digits = match[2]!;
  const col = [...letters].reduce((n, c) => n * 26 + c.charCodeAt(0) - 64, 0) - 1;
  return [col, Number(digits) - 1];
};
const aliases = ["GNN", "Geo", "ARY", "Samaa", "Dunya"];

export function ReferenceProgramSheet({ data, slotIndex, onInspect }: {
  data: BetaProgramReportData; slotIndex: number; onInspect: (row: ProgramEvidence) => void;
}) {
  const scroll = useRef<HTMLDivElement>(null);
  const custom = data.slots[slotIndex]?.custom ? data.slots[slotIndex] : undefined;
  const resolved = resolveReferenceLayout(layout, data.slots, custom);
  const { blocks } = resolved;
  const ys = offsets(resolved.rows);
  const source = new Map(resolved.cells.map(cell => [cell.address, cell]));
  const merged = resolved.merges.map(range => range.split(":").map(position) as [[number, number], [number, number]]);
  const startRow = custom ? 0 : (blocks[slotIndex]?.header ?? 1) - 1;
  const scrollTop = ys[startRow] ?? 0;
  useEffect(() => {
    if (scroll.current) scroll.current.scrollTop = scrollTop;
  }, [scrollTop]);
  const values = new Map<string, string | number | null>();
  const evidence = new Map<string, ProgramEvidence>();
  values.set("I1", `Social Media Analytics- Current Affairs- ${data.report_date}- ${data.synthetic ? "SYNTHETIC" : "RESEARCH PREDICTIONS"}${data.report_basis === "publication" ? " - UPLOAD DATE (PKT)" : ""}`);
  for (const block of blocks) {
    const slot = custom || data.slots.find(s => s.label === block.label);
    if (custom) {
      values.set("A1", custom.label);
      custom.columns.forEach((column, i) => values.set(`${String.fromCharCode(66 + i)}1`, `${aliases[i]}\n${column.program}`));
    }
    for (let c = 0; c < 5; c++) {
      const col = String.fromCharCode(66 + c), channel = slot?.columns[c];
      for (let i = 0; i < block.full - block.first; i++) {
        const row = channel?.clips[i];
        values.set(`${col}${block.first + i}`, row?.views ?? null);
        if (row) evidence.set(`${col}${block.first + i}`, row);
      }
      values.set(`${col}${block.full}`, channel?.full_views ?? null);
      if (channel?.full[0]) evidence.set(`${col}${block.full}`, channel.full[0]);
      values.set(`${col}${block.total}`, channel?.total_views ?? null);
      values.set(`${String.fromCharCode(74+c*3)}${block.result}`, channel?.clips.length ?? 0);
      values.set(`${String.fromCharCode(75+c*3)}${block.result}`, channel?.clip_views ?? null);
      values.set(`${String.fromCharCode(76+c*3)}${block.result}`, channel?.full_views ?? null);
    }
  }
  const addresses = Array.from({ length: resolved.rows.length }, (_, row) =>
    Array.from({ length: 24 }, (_, col) => `${String.fromCharCode(65+col)}${row+1}`)).flat();
  return <div>
    <p className={styles.hint}>Reference cell sizes at 100%. Extra chunk rows expand each block when needed. Scroll inside the sheet. Time buttons select a broadcast block.
      {!data.synthetic && " Blue counts open the source video on YouTube in a new tab."}</p>
    <div ref={scroll} className={styles.scroll} tabIndex={0} role="region" aria-label="Reference Excel worksheet">
      <div className={styles.sheet} style={{ width: xs.at(-1), height: ys.at(-1) }} role="table" aria-label={data.synthetic ? "M - Th synthetic worksheet" : "M - Th research prediction worksheet"}>
        {addresses.map(address => {
          const [col, row] = position(address);
          const merge = merged.find(([a,b]) => col>=a[0] && col<=b[0] && row>=a[1] && row<=b[1]);
          if (merge && (merge[0][0]!==col || merge[0][1]!==row)) return null;
          const cell = source.get(address), format = layout.styles[cell?.style ?? 0]!;
          const end: [number,number] = merge?.[1] ?? [col, row];
          const width = xs[end[0]+1]!-xs[col]!, height = ys[end[1]+1]!-ys[row]!;
          const alignment = format.alignment as { horizontal?: string; vertical?: string; wrapText?: string; textRotation?: string };
          const value = values.has(address) ? values.get(address) : cell?.formula ? null : cell?.value;
          const text = typeof value === "number" ? format.numberFormat === "165" ? value === 0 ? "-" : value.toLocaleString("en-US") : String(value) : value ?? "";
          const css: CSSProperties = { left: xs[col], top: ys[row], width, height,
            background: format.fill, color: format.color, fontFamily: `${format.font}, Carlito, Arial, sans-serif`,
            fontSize: `${format.size}pt`, fontWeight: format.bold ? 700 : 400,
            textAlign: (alignment.horizontal || (typeof value === "number" ? "right" : "left")) as CSSProperties["textAlign"],
            alignItems: alignment.vertical === "center" ? "center" : "end",
            whiteSpace: alignment.wrapText === "1" ? "pre-wrap" : "pre",
          };
          const borders = format.borders as Record<string,string>;
          for (const side of ["left", "right", "top", "bottom"]) {
            let border = borders[side];
            if (merge && ["right", "bottom"].includes(side)) {
              const edge = source.get(`${String.fromCharCode(65+end[0])}${end[1]+1}`);
              border = (layout.styles[edge?.style ?? 0]!.borders as Record<string,string>)[side] || border;
            }
            (css as Record<string,unknown>)[`border${side[0]!.toUpperCase()+side.slice(1)}`] = `${border === "medium" ? 2 : 1}px solid ${border ? "#000" : "#e0e0e0"}`;
          }
          const record = evidence.get(address);
          const sourceLink = record && !data.synthetic && !record.synthetic && record.included
            && typeof value === "number" && /^[A-Za-z0-9_-]{11}$/.test(record.id);
          return <div key={address} className={styles.cell} data-cell={address} style={css} role={col===0 ? "rowheader" : "cell"}>
            {sourceLink ? <a className={`d-link ${styles.videoLink}`} href={`https://www.youtube.com/watch?v=${record.id}`}
              target="_blank" rel="noopener noreferrer" title={record.title}
              aria-label={`Open ${record.title} on YouTube (opens in a new tab)`}>{text}</a> :
              record ? <button onClick={() => onInspect(record)} title={record.title} aria-label={`Inspect ${record.title}: ${text} views`}>{text}</button> :
              <span className={alignment.textRotation === "90" ? styles.rotated : undefined}>{text}</span>}
          </div>;
        })}
        {resolved.charts.map((chart, i) => {
          const slot = custom || data.slots.find(s => !s.custom && s.label === blocks[i]!.label);
          if (!slot) return null;
          const peak = Math.max(1, ...slot.columns.map(c => c.total_views ?? 0));
          const plotTop = chart.height*.18, base = chart.height*.77, plotHeight = base-plotTop;
          return <svg key={i} role="img" aria-label={`${slot.label} included upload views`} className={styles.chart}
            style={{ left: chart.left, top: chart.top, width: chart.width, height: chart.height }} viewBox={`0 0 ${chart.width} ${chart.height}`}>
            <rect x=".5" y=".5" width={chart.width-1} height={chart.height-1} fill="white" stroke="#d9d9d9" />
            <text x={chart.width/2} y={30} textAnchor="middle" fontFamily="Calibri, Arial" fontSize="24">{custom ? `${custom.label} — included upload views` : chart.title}</text>
            {aliases.map((alias,c) => {
              const value = slot.columns[c]?.total_views, band=chart.width*.966937/5, x=chart.width*.0165314 + band*(c+.5);
              const h=value == null ? 0 : value/peak*plotHeight;
              const header=source.get(`${String.fromCharCode(66+c)}${blocks[i]!.header}`)?.value;
              const name=custom ? [alias, slot.columns[c]?.program || "Not configured"] : String(header || alias).split("\n");
              return <g key={alias}>
                {value != null && value>0 && <rect x={x-band*.19} y={base-h} width={band*.38} height={h} fill={i<2 && c===0 ? "#ed7d31" : "white"} stroke={i===2 ? "#4472c4" : "black"} strokeWidth="2.667" />}
                {i===0 && value != null && <text x={x} y={base-h-9} textAnchor="middle" fill="black" fontSize="14.667" fontWeight="bold">{value.toLocaleString("en-US")}</text>}
                <text x={x} y={base+22} textAnchor="middle" fontFamily="Arial" fontSize="14" fontWeight="bold" fill="black">
                  {name.map((line,n) => <tspan key={n} x={x} dy={n ? 16 : 0}>{custom && line.length > 26 ? `${line.slice(0,25)}…` : line}</tspan>)}
                </text>
              </g>;
            })}
          </svg>;
        })}
      </div>
    </div>
    {custom && <ul className={styles.hint}>{custom.columns.map(column => <li key={column.channel_id}>{column.channel}: {column.program}</li>)}</ul>}
    <p className={styles.hint}>{data.synthetic ? <>Synthetic template aliases: {aliases.map((alias,i) => `${alias} = ${data.slots[0]?.columns[i]?.channel || "unavailable"}`).join("; ")}. These are not real broadcaster results.</> : data.report_basis === "publication" ? <>Uploads grouped by publication date in PKT, not by broadcast episode. Values are current stored views of model-predicted types; clip-to-episode membership is not established.</> : <>Real source channels. Values are current stored views of unverified program/episode candidates, not confirmed report totals or historical seven-day counts.</>}</p>
  </div>;
}
