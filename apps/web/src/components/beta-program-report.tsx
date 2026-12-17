"use client";

import { useState } from "react";
import Link from "next/link";
import styles from "./beta-program-report.module.css";
import { ReferenceProgramSheet } from "./reference-program-sheet";
import type { ResearchTypeCheckData } from "./research-type-checks";
import type { ReportersEvidenceData } from "./reporters-evidence";

export interface ProgramEvidence {
  source_channel_id?: string | null; source_channel_name?: string | null;
  reporters_evidence?: ReportersEvidenceData | null;
  id: string; title: string; synthetic: boolean; published_at: string;
  duration_seconds: number | null; views: number | null; observed_at: string | null;
  classification: string; included: boolean; reason: string; method: string; episode_date: string | null;
  report_basis?: "episode" | "publication"; report_date?: string;
  episode_method?: string; episode_check?: string | null;
  content_format?: "youtube_exclusive" | "youtube_long_form" | null;
  anchor_video_id?: string | null; next_anchor_video_id?: string | null;
  type_checks?: ResearchTypeCheckData;
  history?: { observed_at: string; views: number | null }[]; curve?: string;
  confidence?: number | null;
  model_prediction?: string;
  report_policy?: { classification: string; method: string; report_date: string; date_method: string; reason: string; playlist_id?: string } | null;
  prediction_details?: { decision_type: string; model_version: string; feature_version: string; feature_hash: string; predicted_at: string; probabilities: Record<string, number> } | null;
}
export interface ProgramReportColumn {
  channel: string; channel_id?: string; program: string; clips: ProgramEvidence[]; full: ProgramEvidence[];
  program_status?: { state: "ended"; source: "user_reported"; reported_on: string; ended_on: string | null } | null;
  review: ProgramEvidence[]; clip_views: number | null; full_views: number | null;
  total_views: number | null; state: string;
  coverage?: { saved_for_program: number; published_on_date: number; missing_episode_date: number; episode_dates: string[] };
}
export interface BetaProgramReportData {
  synthetic: boolean; report_date: string; timezone: string; observation_cutoff: string;
  available_dates?: string[];
  can_manage_slots?: boolean;
  classification_source?: string;
  report_basis?: "episode" | "publication";
  slots: { label: string; columns: ProgramReportColumn[]; custom?: boolean }[];
}
const number = (value: number | null) => value === null ? "—" : value.toLocaleString("en-US");
const timestamp = (value: string) => new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Karachi", dateStyle: "medium", timeStyle: "short"
}).format(new Date(value));

export function BetaProgramReport({ data: initial }: { data: BetaProgramReportData }) {
  const [data, setData] = useState(initial);
  const [addingSlot, setAddingSlot] = useState(false);
  const [savingSlot, setSavingSlot] = useState(false);
  const [slotError, setSlotError] = useState("");
  const [slotIndex, setSlotIndex] = useState(0);
  const [selected, setSelected] = useState<ProgramEvidence | null>(null);
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState("");
  const slot = data.slots[slotIndex];
  if (!data.synthetic || !slot) return <p role="alert">Synthetic report unavailable.</p>;
  const pending = slot.columns.flatMap(column => column.review);
  async function addSlot(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setSavingSlot(true); setSlotError("");
    try {
      const cookie = document.cookie.split("; ").find(value => value.startsWith("gnn_csrf_token="));
      const response = await fetch(`/api/ai-beta/program-report/slots?report_date=${encodeURIComponent(data.report_date)}`, {
        method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": decodeURIComponent(cookie?.split("=").slice(1).join("=") || "") },
        body: JSON.stringify({ broadcast_time: form.get("broadcast_time"), columns: data.slots[0]!.columns.map((column, i) => ({
          channel_id: column.channel_id, program: String(form.get(`program_${i}`) || "").trim().replace(/\s+/g, " ")
        })) })
      });
      const result = await response.json();
      if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Could not save. Check the time and all five show titles.");
      setData(result); setSlotIndex(result.slots.length - 1); setSelected(null); setAddingSlot(false);
    } catch (error) { setSlotError(error instanceof Error ? error.message : "Could not save time slot."); }
    finally { setSavingSlot(false); }
  }
  async function download() {
    setDownloading(true); setDownloadError("");
    try {
      const response = await fetch(`/api/ai-beta/program-report/export.xlsx?report_date=${encodeURIComponent(data.report_date)}`);
      if (!response.ok) throw new Error("Excel export failed. Please retry; the local spreadsheet runtime must be installed.");
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url; anchor.download = `synthetic-program-report-${data.report_date}.xlsx`;
      anchor.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) { setDownloadError(error instanceof Error ? error.message : "Download failed"); }
    finally { setDownloading(false); }
  }
  return <div className={styles.report}>
    <div className={styles.banner}>
      <strong>SYNTHETIC REPORT · NOT YOUTUBE PERFORMANCE DATA</strong>
      <span>Reads stored synthetic videos and observations from this beta workspace.
        Simulated uploads and growth curves, not real broadcaster results. No live collection.</span>
    </div>
    <header className={styles.heading}>
      <div><p>Current affairs · Reference layout study</p><h2>Social Media Analytics</h2>
        <p>{data.report_date} · Episode date · PKT</p></div>
      <div><strong>Stored-view snapshot</strong><p>{timestamp(data.observation_cutoff)} PKT</p>
        <small>Not same-age performance or unique viewers</small></div>
    </header>
    <div className={styles.toolbar}>
      <form action="/reports"><label>Episode date <select name="report_date" defaultValue={data.report_date} key={data.report_date}>
        {(data.available_dates || [data.report_date]).map(day => <option key={day} value={day}>{day}</option>)}
      </select></label> <button type="submit">Load report</button></form>
      <button type="button" onClick={download} disabled={downloading}>{downloading ? "Preparing Excel…" : "Download Excel (.xlsx)"}</button>
      {downloadError && <p role="alert">{downloadError}</p>}
      <div role="group" aria-label="Broadcast slot" className={styles.tabs}>
        {data.slots.map((item, index) => <button key={item.label} aria-pressed={index === slotIndex}
          onClick={() => { setSlotIndex(index); setSelected(null); }}>{item.label}</button>)}
        {data.can_manage_slots && <button type="button" aria-label="Add time slot" aria-expanded={addingSlot}
          onClick={() => { setAddingSlot(!addingSlot); setSlotError(""); }}>+ <span>Add time</span></button>}
      </div>
      <p>Chunks = separately uploaded clips. Select any value to inspect its evidence.</p>
      {data.can_manage_slots && <p><Link href="/programs#new-program">+ Add program / identification setup</Link>
        {" · "}Save channel, aliases, schedule, typical duration and playlist in the Program Registry.
        Add time above changes report grouping only.</p>}
      {data.classification_source === "calibrated_ml" && <p role="status">ML-classified synthetic evidence · calibrated predictions, not generator labels. Unknowns and ambiguous program mappings stay outside totals. Title dates or publication-day fallback group uploads; they do not prove episode identity.</p>}
    </div>
    {addingSlot && <form onSubmit={addSlot} className={styles.slotForm} aria-label="New report time slot">
      <h3>Add a broadcast time</h3>
      <p>Time is in PKT. Enter the show title for each channel. This saves a report grouping, not an upload-classification rule. Unmapped shows stay empty.</p>
      <label>Broadcast time (PKT)<input name="broadcast_time" type="time" required disabled={savingSlot} /></label>
      <div className={styles.slotFields}>{data.slots[0]!.columns.map((column, i) => <label key={column.channel_id || i}>
        {column.channel} — show title<input name={`program_${i}`} required maxLength={120} disabled={savingSlot} />
      </label>)}</div>
      {slotError && <p role="alert">{slotError}</p>}
      <div className={styles.tabs}><button disabled={savingSlot} type="submit">{savingSlot ? "Saving…" : "Save time slot"}</button>
        <button disabled={savingSlot} type="button" onClick={() => setAddingSlot(false)}>Cancel</button></div>
    </form>}
    <ReferenceProgramSheet data={data} slotIndex={slotIndex} onInspect={setSelected} />
    <p className={styles.scrollHint}>Blank cells mean no included observation, not zero.
      {slot.columns.map(column => ` ${column.channel}: ${column.state}.`).join("")}</p>
    {selected && <section className={styles.inspector} aria-label="Upload evidence" aria-live="polite">
      <div className={styles.inspectorTitle}><h3>Upload evidence · synthetic</h3>
        <button onClick={() => setSelected(null)}>Close evidence</button></div>
      <strong>{selected.title}</strong>
      <dl><div><dt>Published · PKT</dt><dd>{timestamp(selected.published_at)}</dd></div>
        <div><dt>Report grouping date</dt><dd>{selected.episode_date}</dd></div>
        <div><dt>Duration</dt><dd>{selected.duration_seconds === null ? "Unavailable" :
          `${Math.floor(selected.duration_seconds / 60)}m ${selected.duration_seconds % 60}s`}</dd></div>
        <div><dt>Views at observation</dt><dd>{number(selected.views)}</dd></div>
        <div><dt>Observed · PKT</dt><dd>{selected.observed_at ? timestamp(selected.observed_at) : "Not observed"}</dd></div>
        <div><dt>{selected.prediction_details ? "ML prediction" : "Rule decision"}</dt><dd>{selected.classification.replaceAll("_", " ")}</dd></div></dl>
      {selected.prediction_details && <section aria-label="Classifier evidence">
        <p>{selected.prediction_details.decision_type === "abstained" ? "Abstained: insufficient confidence" : "Model prediction"} · maximum class probability {((selected.confidence ?? 0) * 100).toFixed(1)}%</p>
        <p>{Object.entries(selected.prediction_details.probabilities).map(([label, probability]) => `${label.replaceAll("_", " ")}: ${(probability * 100).toFixed(1)}%`).join(" · ")}</p>
        <p>Model {selected.prediction_details.model_version} · {selected.prediction_details.feature_version} · predicted {timestamp(selected.prediction_details.predicted_at)}</p>
        <small>Feature snapshot: {selected.prediction_details.feature_hash}</small>
      </section>}
      <p>{selected.included ? "Included" : "Excluded / review required"}: {selected.reason}</p>
      <small>Method: {selected.method.replaceAll("_", " ")}. No real YouTube video exists for this fixture.</small>
      {selected.history && <>
        <p><Link href={`/videos/${selected.id}`}>Open this stored synthetic video</Link> · Simulated pattern: {selected.curve?.replaceAll("_", " ")}</p>
        <h4>Stored observation history</h4>
        {selected.history.length ? <ul>{selected.history.map(point => <li key={point.observed_at}>
          {timestamp(point.observed_at)} PKT — {number(point.views)} views
        </li>)}</ul> : <p>No stored observations. Missing values are not zero.</p>}
      </>}
    </section>}
    <details className={styles.review}>
      <summary>Review queue · {pending.length} excluded uploads</summary>
      <p>These records do not contribute to the matrix or totals. Inspect each row for its classification and separate exclusion reason.</p>
      {pending.map(row => <button key={row.id} onClick={() => setSelected(row)}>
        <strong>{row.title}</strong><span>{row.reason}</span></button>)}
    </details>
    <details className={styles.review}>
      <summary>Methodology and public reference examples</summary>
      {data.classification_source === "calibrated_ml" ? <p>Program identity, grouping date and upload type are separate decisions. A frozen metadata classifier supplies calibrated clip/full-program/unknown predictions. Low-confidence decisions abstain. Program/date ambiguity and duplicate full candidates are separate report exclusions. These synthetic results are not validated accuracy on real news videos.</p> : <p>Program identity, episode date and upload type are separate decisions. Existing channel-scoped
        program and upload rules run on stored synthetic records. Dates come from explicit title dates;
        duration is only a consistency check. No trained episode classifier is enabled.</p>}
      <p>“Full not observed” does not mean it was never uploaded. Clips can belong to a dated program
        without a stored parent video. Chunk numbering is publication order within each channel, not
        a shared scene or a matched segment across channels.</p>
      <p>The workbook has five populated ARY clip cells but a summary count of six. This report computes
        counts instead of carrying over that inconsistency. Its 8PM and 10PM blanks are filled here
        with invented test cases, not reconstructed historical results. This view uses the selected beta episode date,
        not the original workbook date. Views are the latest valid stored observations before the displayed cutoff.</p>
      <ul><li><a href="https://www.youtube.com/watch?v=CWxnBOGJa6A" target="_blank" rel="noreferrer">GNN: Khabar Hai, 20 June 2024 — public metadata reference</a></li>
        <li><a href="https://www.geo.tv/shows/report-card/550219-report-card-geo-news-20th-june-2024" target="_blank" rel="noreferrer">Geo: Report Card, 20 June 2024 — official episode page</a></li>
        <li><a href="https://developers.google.com/youtube/v3/docs/videos" target="_blank" rel="noreferrer">YouTube publication timestamps and duration fields</a></li></ul>
      <p>Reference titles/dates were checked; exact playback lengths and clip-parent relationships
        have not been independently verified. No real durations or historical view counts are asserted here.</p>
    </details>
  </div>;
}
