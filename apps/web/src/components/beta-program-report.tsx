"use client";

import { useState } from "react";
import styles from "./beta-program-report.module.css";

export interface ProgramEvidence {
  id: string; title: string; synthetic: boolean; published_at: string;
  duration_seconds: number | null; views: number | null; observed_at: string;
  classification: string; included: boolean; reason: string; method: string; episode_date: string;
}
export interface ProgramReportColumn {
  channel: string; program: string; clips: ProgramEvidence[]; full: ProgramEvidence[];
  review: ProgramEvidence[]; clip_views: number | null; full_views: number | null;
  total_views: number | null; state: string;
}
export interface BetaProgramReportData {
  synthetic: boolean; report_date: string; timezone: string; observation_cutoff: string;
  slots: { label: string; columns: ProgramReportColumn[] }[];
}
const number = (value: number | null) => value === null ? "—" : value.toLocaleString("en-US");
const timestamp = (value: string) => new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Karachi", dateStyle: "medium", timeStyle: "short"
}).format(new Date(value));

export function BetaProgramReport({ data }: { data: BetaProgramReportData }) {
  const [slotIndex, setSlotIndex] = useState(0);
  const [selected, setSelected] = useState<ProgramEvidence | null>(null);
  const slot = data.slots[slotIndex];
  if (!data.synthetic || !slot) return <p role="alert">Synthetic report unavailable.</p>;
  const pending = slot.columns.flatMap(column => column.review);
  function evidenceCell(row: ProgramEvidence | undefined) {
    return row ? <button className={styles.value} onClick={() => setSelected(row)}
      aria-label={`Inspect ${row.title}: ${number(row.views)} views`}>{number(row.views)}</button> :
      <span aria-label="No included observation">—</span>;
  }
  return <div className={styles.report}>
    <div className={styles.banner}>
      <strong>SYNTHETIC REPORT · NOT YOUTUBE PERFORMANCE DATA</strong>
      <span>Reference channel/program names; all uploads, durations and counts below are invented.
        Separate from the transcript corpus and live records.</span>
    </div>
    <header className={styles.heading}>
      <div><p>Current affairs · Reference layout study</p><h2>Social Media Analytics</h2>
        <p>Thursday, 20 June 2024 · Episode date · PKT</p></div>
      <div><strong>Stored-view snapshot</strong><p>{timestamp(data.observation_cutoff)} PKT</p>
        <small>Not same-age performance or unique viewers</small></div>
    </header>
    <div className={styles.toolbar}>
      <div role="group" aria-label="Broadcast slot" className={styles.tabs}>
        {data.slots.map((item, index) => <button key={item.label} aria-pressed={index === slotIndex}
          onClick={() => { setSlotIndex(index); setSelected(null); }}>{item.label}</button>)}
      </div>
      <p>Chunks = separately uploaded clips. Select any value to inspect its evidence.</p>
    </div>
    <section aria-label={`${slot.label} upload matrix`}>
      <p className={styles.scrollHint}>On smaller screens, scroll the table sideways to compare channels.</p>
      <div className={styles.scroll} tabIndex={0} role="region" aria-label="Scrollable upload matrix">
        <table className={styles.matrix}>
          <caption>{slot.label} · Views by upload · — means no included observation, not zero views</caption>
          <thead><tr><th scope="col">{slot.label}<small>Upload</small></th>
            {slot.columns.map(column => <th scope="col" key={column.channel}>{column.channel.replace("SYNTHETIC ", "")}
              <small>{column.program}</small><small>Synthetic</small></th>)}</tr></thead>
          <tbody>{Array.from({ length: Math.max(10, ...slot.columns.map(column => column.clips.length)) }, (_, index) =>
            <tr key={index}><th scope="row">Chunk {index + 1}</th>
              {slot.columns.map(column => <td key={column.channel}>{evidenceCell(column.clips[index])}</td>)}</tr>)}
            <tr className={styles.full}><th scope="row">Full program</th>
              {slot.columns.map(column => <td key={column.channel}>{evidenceCell(column.full[0])}</td>)}</tr>
            <tr className={styles.total}><th scope="row">Sum<small>Included upload views</small></th>
              {slot.columns.map(column => <td key={column.channel}>{number(column.total_views)}</td>)}</tr>
          </tbody>
        </table>
      </div>
    </section>
    <section className={styles.summary} aria-label="Channel summary">
      <h3>Summary <small>{slot.label} · calculated from included uploads</small></h3>
      <div className={styles.summaryGrid}>{slot.columns.map(column => <article key={column.channel}>
        <h4>{column.channel.replace("SYNTHETIC ", "")} <small>Synthetic</small></h4>
        <dl><div><dt>Chunks · count</dt><dd>{column.clips.length}</dd></div>
          <div><dt>Chunks · views</dt><dd>{number(column.clip_views)}</dd></div>
          <div><dt>Full episode · views</dt><dd>{number(column.full_views)}</dd></div></dl>
        <p className={styles.state}>{column.state}</p>
        {column.review.length > 0 && <small>{column.review.length} excluded / needs review</small>}
      </article>)}</div>
    </section>
    {selected && <section className={styles.inspector} aria-label="Upload evidence" aria-live="polite">
      <div className={styles.inspectorTitle}><h3>Upload evidence · synthetic</h3>
        <button onClick={() => setSelected(null)}>Close evidence</button></div>
      <strong>{selected.title}</strong>
      <dl><div><dt>Published · PKT</dt><dd>{timestamp(selected.published_at)}</dd></div>
        <div><dt>Episode date from title</dt><dd>{selected.episode_date}</dd></div>
        <div><dt>Duration</dt><dd>{selected.duration_seconds === null ? "Unavailable" :
          `${Math.floor(selected.duration_seconds / 60)}m ${selected.duration_seconds % 60}s`}</dd></div>
        <div><dt>Views at observation</dt><dd>{number(selected.views)}</dd></div>
        <div><dt>Observed · PKT</dt><dd>{timestamp(selected.observed_at)}</dd></div>
        <div><dt>Rule decision</dt><dd>{selected.classification.replaceAll("_", " ")}</dd></div></dl>
      <p>{selected.included ? "Included" : "Excluded / review required"}: {selected.reason}</p>
      <small>Method: {selected.method.replaceAll("_", " ")}. No real YouTube video exists for this fixture.</small>
    </section>}
    <details className={styles.review}>
      <summary>Review queue · {pending.length} excluded uploads</summary>
      <p>These records do not contribute to the matrix or totals. Rule-based suggestions are not model confidence.</p>
      {pending.map(row => <button key={row.id} onClick={() => setSelected(row)}>
        <strong>{row.title}</strong><span>{row.reason}</span></button>)}
    </details>
    <details className={styles.review}>
      <summary>Methodology and public reference examples</summary>
      <p>Program identity, episode date and upload type are separate decisions. Existing channel-scoped
        program and upload rules run on disposable synthetic records. Dates come from explicit title dates;
        duration is only a consistency check. No trained episode classifier is enabled.</p>
      <p>“Full not observed” does not mean it was never uploaded. Clips can belong to a dated program
        without a stored parent video. Chunk numbering is publication order within each channel, not
        a shared scene or a matched segment across channels.</p>
      <p>The workbook has five populated ARY clip cells but a summary count of six. This report computes
        counts instead of carrying over that inconsistency. Its 8PM and 10PM blanks are filled here
        with invented test cases, not reconstructed historical results.</p>
      <ul><li><a href="https://www.youtube.com/watch?v=CWxnBOGJa6A" target="_blank" rel="noreferrer">GNN: Khabar Hai, 20 June 2024 — public metadata reference</a></li>
        <li><a href="https://www.geo.tv/shows/report-card/550219-report-card-geo-news-20th-june-2024" target="_blank" rel="noreferrer">Geo: Report Card, 20 June 2024 — official episode page</a></li>
        <li><a href="https://developers.google.com/youtube/v3/docs/videos" target="_blank" rel="noreferrer">YouTube publication timestamps and duration fields</a></li></ul>
      <p>Reference titles/dates were checked; exact playback lengths and clip-parent relationships
        have not been independently verified. No real durations or historical view counts are asserted here.</p>
    </details>
  </div>;
}
