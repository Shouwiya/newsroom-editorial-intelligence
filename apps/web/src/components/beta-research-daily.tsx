"use client";

import { useState } from "react";
import Form from "next/form";
import Link from "next/link";
import type { BetaProgramReportData, ProgramEvidence } from "./beta-program-report";
import { ReferenceProgramSheet } from "./reference-program-sheet";
import { ResearchTypeChecks } from "./research-type-checks";
import styles from "./beta-classifier-review.module.css";
import { ReportersEvidence, type ReportersResearchData } from "./reporters-evidence";

export interface ResearchDailyData extends BetaProgramReportData {
  off_record_sample_date?: string | null;
  reporters_research?: ReportersResearchData | null;
  synthetic: false; research_only: true; published_on_date: number; unresolved_on_date: number;
  dataset_total: number;
  sequence_proposals?: number;
  description_proposals?: number;
  unassigned_program_on_date?: number;
}
export function BetaResearchDaily({ data }: { data: ResearchDailyData }) {
  const [slot, setSlot] = useState(0);
  const [selected, setSelected] = useState<ProgramEvidence | null>(null);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState("");
  if (data.synthetic !== false || data.research_only !== true) return <p role="alert">Real research report unavailable.</p>;
  const basis = data.report_basis ?? "episode";
  const publication = basis === "publication";
  const basisHref = (value: "episode" | "publication") => `/reports?demo=classifier&view=${value === "publication" ? "published" : "daily"}&report_date=${data.report_date}&basis=${value}`;
  const linked = data.slots.flatMap(s => s.columns.flatMap(c => [...c.clips, ...c.full]));
  const youtubeFormats = linked.filter(row => row.content_format);
  const rejected = data.slots.flatMap(s => s.columns.flatMap(c => c.review));
  const overflow = data.slots.flatMap(s => s.columns.filter(c => c.clips.length > 10));
  const evidenceOptions = data.slots[slot]?.columns.flatMap(column => [...column.full, ...column.clips].map(row => ({
    row, label: `${column.channel} / ${column.program} · ${row.classification === "full_program" ? "Full program" : "Clip"} · ${row.title}`
  }))) ?? [];
  const endedPrograms = data.slots[slot]?.columns.filter(column => column.program_status?.state === "ended") ?? [];
  async function download(week: boolean) {
    setDownloading(true); setError("");
    try {
      const response = await fetch(week ? `/api/ai-beta/classifier-review/week.zip?basis=${basis}` :
        `/api/ai-beta/classifier-review/daily-report.xlsx?report_date=${data.report_date}&basis=${basis}`);
      if (!response.ok) {
        const payload = await response.json().catch(() => null);
        throw new Error(typeof payload?.detail === "string" ? payload.detail : "Research export failed. No partial file was substituted.");
      }
      const url = URL.createObjectURL(await response.blob());
      const anchor = document.createElement("a"); anchor.href = url;
      anchor.download = publication ? (week ? "research-published-uploads.zip" : `research-published-uploads-${data.report_date}.xlsx`) :
        (week ? "research-daily-program-reports.zip" : `research-program-report-${data.report_date}.xlsx`);
      anchor.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Export failed"); }
    finally { setDownloading(false); }
  }
  return <section className={styles.workspace} aria-label="Real daily report preview">
    <div className={styles.notice}><div><strong>{publication ? "UPLOAD-DAY EVIDENCE · NOT A PROGRAMME-DATE REPORT" : "DAILY RESEARCH REPORT · REAL METADATA, UNVERIFIED LINKS"}</strong>
      <p>{publication ? "Upload date" : "Episode date"} {data.report_date} · {data.dataset_total.toLocaleString("en-US")} saved uploads in this research dataset.
        Views are the latest saved counts from collection, not counts measured seven days after upload.</p>
      <p>{linked.length} linked clip/full candidates enter this preview. {rejected.length} linked candidates are excluded.{" "}
        {publication ? "Uploads are grouped by their publication date in PKT. This does not establish which dated episode a clip belongs to." :
          `Of ${data.published_on_date} uploads published on this date, ${data.unresolved_on_date} lack a program or episode date.`}{" "}
        Missing matches stay blank, not zero.</p></div></div>
    {data.off_record_sample_date && <p>Off the Record has a separate {data.off_record_sample_date} validation sample, not October report entries. <Link href="/reports?demo=classifier&view=uploads&channel=ARY&program=Off%20the%20Record#off-record-validation">Inspect Off the Record sample</Link>.</p>}
    <nav className={`d-tabs d-tabs-box ${styles.basisTabs}`} aria-label="Report date basis">
      <Link className={`d-tab ${!publication ? "d-tab-active" : ""}`} scroll={false} href={basisHref("episode")} aria-current={!publication ? "page" : undefined}>Episode-date report</Link>
      <Link className={`d-tab ${publication ? "d-tab-active" : ""}`} scroll={false} href={basisHref("publication")} aria-current={publication ? "page" : undefined}>Uploads published on this date</Link>
    </nav>
    {publication && <div className={`d-card d-card-border ${styles.notice}`} role="note"><div className="d-card-body">
      <strong>This is upload-day evidence, not the programme report.</strong>
      <p>A video uploaded after midnight can belong to the previous day&apos;s programme. Use programme dates for full programmes and chunks.</p>
      <Link href={basisHref("episode")} scroll={false}>Open programme-date report for {data.report_date}</Link>
    </div></div>}
    {!publication && <div className={`d-alert d-alert-soft ${styles.basisNotice}`} role="note">
      <div><strong>Blank does not mean no videos were collected.</strong><p>Uploads without an episode date stay outside this worksheet.
        {" "}<Link href={basisHref("publication")} scroll={false}>Show the uploads actually published on {data.report_date}</Link>.</p></div>
    </div>}
    {publication && linked.some(row => row.method === "publisher_playlist_rule") && <p>Approved full-programme playlist rules are used where labelled. Programme reporting dates use the PKT upload date; they do not establish the broadcast date or which clips belong to that episode. Original ML predictions remain available in the evidence.</p>}
    {!publication && !!data.sequence_proposals && <p>{data.sequence_proposals} included episode links are tentative publication-sequence proposals, not verified broadcast membership. Inspect source evidence before treating totals as confirmed.</p>}
    {!publication && !!data.description_proposals && <p>{data.description_proposals} included episode links are tentative exact-synopsis matches from descriptions, not verified content membership. Reused or incorrect descriptions can still mislead; these are research proposals.</p>}
    {!!youtubeFormats.length && <section className={`d-card d-card-border ${styles.notice}`} aria-label="YouTube format reporting scope"><div className="d-card-body">
      <strong>Chunks include {youtubeFormats.length} YouTube-exclusive / long-form uploads</strong>
      <p>These are show/date reporting associations, not confirmed TV programme excerpts. They use the approved Khanzada collections and explicit show dates; undated uploads are not attached to the previous programme. Their saved views contribute once to Chunks and totals.</p>
    </div></section>}
    {data.reporters_research && <section className={`d-card d-card-border ${styles.notice}`} aria-label="Reporters source scope"><div className="d-card-body">
      <strong>ARY / The Reporters combines two uploaders</strong>
      <p>Full programmes prefer ARY News. Clips come from The Reporters channel. Delayed full copies are excluded from totals. These are programme-group totals, not ARY-main-only channel performance.</p>
      <p>{data.reporters_research.supplemental_uploads} supplemental uploads were saved, including a one-day late-upload margin. Each video retains its actual observation time. Undated clips need a unique closed ARY-to-Reporters publication window; these links remain provisional.</p>
    </div></section>}
    {!!overflow.length && <section className={styles.notice} aria-label="Reference row capacity"><div>
      <strong>Extra chunk rows included</strong>
      <p>Programme blocks expand beyond ten chunk rows in the preview and Excel export. Every included candidate remains visible and contributes to its total. Reference cell sizes and styling are preserved.</p>
      <details><summary>Show all candidates for overflowing programs</summary>{overflow.map(column =>
        <div key={`${column.channel}/${column.program}`}><h3>{column.channel} / {column.program} · {column.clips.length} clips</h3>
          {column.clips.map(row => <p key={row.id}><a href={`https://www.youtube.com/watch?v=${row.id}`} target="_blank" rel="noopener noreferrer">{row.title}</a></p>)}</div>)}</details>
    </div></section>}
    <div className={styles.toolbar}>
      <Link className="d-btn" href="/reports?demo=classifier" scroll={false}>Back to classifier evidence</Link>
      <Form action="/reports" scroll={false} className={styles.dayControls}>
        <input type="hidden" name="demo" value="classifier" /><input type="hidden" name="view" value={publication ? "published" : "daily"} />
        <input type="hidden" name="basis" value={basis} />
        <label>{publication ? "Upload date" : "Episode date"}<select className="d-select" name="report_date" defaultValue={data.report_date}>
          {data.available_dates?.map(day => <option key={day}>{day}</option>)}
        </select></label><button className="d-btn" type="submit">Load daily report</button>
      </Form>
      <button className="d-btn" disabled={downloading} onClick={() => void download(false)}>Download daily Excel (.xlsx)</button>
      <button className="d-btn" disabled={downloading} onClick={() => void download(true)}>{downloading ? "Preparing export…" : "Download all 7 daily files (.zip)"}</button>
    </div>
    {error && <p role="alert">{error}</p>}
    <p>Each daily workbook keeps the original <strong>M - Th</strong> report sheet and a separate <strong>Upload evidence</strong> sheet.
      The time buttons select sections, not separate worksheets.</p>
    <nav className={styles.dayControls} aria-label="Real report time slots">{data.slots.map((s, i) =>
      <button className="d-btn" key={s.label} type="button" aria-pressed={i === slot}
        onClick={() => { setSlot(i); setSelected(null); }}>{s.label}</button>)}</nav>
    {!!endedPrograms.length && <p><strong>{endedPrograms.map(column => `${column.channel} / ${column.program}`).join(", ")} — Ended.</strong>{" "}
      Current status supplied by the workspace owner; end date not provided. Historical uploads remain available.</p>}
    <ReferenceProgramSheet data={data} slotIndex={slot} onInspect={setSelected} />
    {data.slots[slot]?.columns.some(column => column.coverage) && <section aria-label="Report collection coverage" className={styles.coverage}>
      <h2>What is available for {data.slots[slot]?.label}</h2>
      <div className={styles.coverageGrid}>{data.slots[slot]?.columns.map(column => {
        const coverage = column.coverage;
        if (!coverage) return null;
        const params = new URLSearchParams({ demo: "classifier", view: "uploads", channel: column.channel, program: column.program, report_date: data.report_date });
        return <article className="d-card d-card-border" key={column.channel}>
          <div className="d-card-body"><h3 className="d-card-title">{column.channel} / {column.program}</h3>
            <strong>{column.program_status?.state === "ended" ? "Ended" : `${column.clips.length + column.full.length} included in this view`}</strong>
            {column.program_status?.state === "ended" && <p>Current programme status, not a missing-data alert. Historical uploads are retained; no end date was supplied.</p>}
            <p>{coverage.published_on_date} saved uploads published on {data.report_date}.
              {coverage.missing_episode_date > 0 && ` ${coverage.missing_episode_date} have no episode date.`}</p>
            {coverage.saved_for_program > 0 ? <Link href={`/reports?${params}`} scroll={false}>Inspect all {coverage.saved_for_program} saved show uploads</Link> :
              <p>{column.program_status?.state === "ended" ? "No historical uploads are linked in this intake." : "No saved uploads are linked to this show. This is not a confirmed zero."}</p>}
          </div>
        </article>;
      })}</div>
    </section>}
    {!!evidenceOptions.length && <details className={`d-collapse d-collapse-arrow ${styles.evidenceTools}`}>
      <summary className="d-collapse-title">Inspect upload evidence · {data.slots[slot]?.label}</summary>
      <div className={`d-collapse-content ${styles.evidenceControls}`}>
        <p>Worksheet links open YouTube. Choose a video here for its matching notes and unverified classification details.</p>
        <label>Video evidence<select className="d-select" value={selected?.id ?? ""}
          onChange={event => setSelected(evidenceOptions.find(option => option.row.id === event.target.value)?.row ?? null)}>
          <option value="">Choose an included video</option>
          {evidenceOptions.map(option => <option key={option.row.id} value={option.row.id}>{option.label}</option>)}
        </select></label>
      </div>
    </details>}
    {selected && <section className={styles.notice} aria-label="Real upload evidence"><div>
      <div className={styles.toolbar}><h3>Real upload evidence</h3><button className="d-btn" onClick={() => setSelected(null)}>Close evidence</button></div>
      <strong>{selected.title}</strong><p>{selected.reason}</p>
      {selected.reporters_evidence && <ReportersEvidence evidence={selected.reporters_evidence} uploader={selected.source_channel_name} />}
      {selected.content_format && <p><strong>{selected.content_format === "youtube_exclusive" ? "YouTube-exclusive vlog" : "YouTube long-form upload"}</strong> — counted in Chunks, not a confirmed TV programme excerpt.</p>}
      <p>Proposed type: {selected.classification.replaceAll("_", " ")} · Episode: {selected.episode_date ?? "Not established"} ·
        {" "}{selected.views?.toLocaleString("en-US") ?? "Unavailable"} observed views.</p>
      {selected.report_policy && <p>Report type source: publisher playlist rule, not an ML probability. Reporting date: {selected.report_policy.report_date} ({selected.report_policy.date_method === "upload_date_pkt" ? "PKT upload date" : "metadata episode-date proposal"}). Original ML prediction: {selected.model_prediction?.replaceAll("_", " ")}.</p>}
      {selected.type_checks && <ResearchTypeChecks value={selected.type_checks} />}
      {(selected.episode_method === "nuqta_upload_sequence" || selected.episode_method === "dunya_upload_sequence") && selected.anchor_video_id && selected.next_anchor_video_id && <p>
        Provisional publication interval · Synopsis cross-check: {selected.episode_check ?? "unavailable"}.{" "}
        <a href={`https://www.youtube.com/watch?v=${selected.anchor_video_id}`} target="_blank" rel="noopener noreferrer">Previous full programme</a>{" · "}
        <a href={`https://www.youtube.com/watch?v=${selected.next_anchor_video_id}`} target="_blank" rel="noopener noreferrer">Next full programme</a>
      </p>}
      <a href={`https://www.youtube.com/watch?v=${selected.id}`} target="_blank" rel="noopener noreferrer">View original YouTube upload</a>
    </div></section>}
    {!!rejected.length && <details><summary>{rejected.length} excluded linked candidates</summary>
      {rejected.map(row => <p key={row.id}>{row.title} — {row.reason}</p>)}</details>}
  </section>;
}
