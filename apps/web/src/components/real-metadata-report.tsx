import Link from "next/link";
import { ArrowUpRight, Download, FileCheck2 } from "lucide-react";
import styles from "./real-metadata-report.module.css";

export type RealMetadataReportData = {
  synthetic: false; mode: "real_api_metadata"; total: number; dataset_total: number; offset: number;
  report_date: string; channel_id: string; available_dates: string[];
  channels: { id: string; name: string; videos: number }[];
  items: { id: string; youtube_id: string; title: string; channel: string; published_at: string;
    duration_seconds: number | null; views: number | null; likes: number | null;
    comments: number | null; observed_at: string | null; classification: "unassigned" }[];
};
const num = (value: number | null) => value === null ? "Not available" : value.toLocaleString("en-US");
const stamp = (value: string) => new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Karachi", dateStyle: "medium", timeStyle: "short"
}).format(new Date(value));

export function RealMetadataReport({ data }: { data: RealMetadataReportData }) {
  const query = new URLSearchParams();
  if (data.channel_id) query.set("channel_id", data.channel_id);
  if (data.report_date) query.set("report_date", data.report_date);
  const page = (offset: number) => `/reports?${new URLSearchParams({ ...Object.fromEntries(query), offset: String(offset) })}`;
  return <div className={styles.workspace}>
    <section className={`${styles.notice} d-card`} aria-label="Data status">
      <div className={`d-card-body ${styles.cardBody}`}><strong>Real YouTube metadata. No synthetic videos in this workspace.</strong>
        <p>{num(data.dataset_total)} saved uploads across {data.channels.length} channels. This is a bounded collection, not a running live collector.</p>
        <p>Clip/full-program, program membership and broadcast episode date are <strong>not yet verified</strong>.
          No model predictions are being used as confirmed report entries. Publication dates below are not episode dates.</p>
      </div>
    </section>
    <form action="/reports" className={styles.controls}>
      <label>Channel<select name="channel_id" defaultValue={data.channel_id} className="d-select">
        <option value="">All collected channels</option>
        {data.channels.map(c => <option key={c.id} value={c.id}>{c.name} ({c.videos})</option>)}
      </select></label>
      <label>Publication date (PKT)<select name="report_date" defaultValue={data.report_date} className="d-select">
        <option value="">All collected dates</option>
        {data.available_dates.map(day => <option key={day}>{day}</option>)}
      </select></label>
      <button type="submit" className="d-btn">Apply filters</button>
      <a className="d-btn" href={`/api/metadata-demo/report.csv?${query}`} download>
        <Download size={17} aria-hidden="true" /> Download evidence CSV
      </a>
    </form>
    <div className={styles.layout}>
      <section className={`${styles.panel} d-card`} aria-labelledby="real-evidence-title">
        <header><p>Stored source evidence</p><h2 id="real-evidence-title">Collected uploads</h2>
          <span>{data.total ? data.offset + 1 : 0}–{Math.min(data.offset + data.items.length, data.total)} of {num(data.total)} matching videos</span></header>
        <div className={styles.uploads}>
          {data.items.map(item => <article key={item.id} className={styles.upload}>
            <p>{item.channel} · Published {stamp(item.published_at)} PKT</p>
            <h3><Link href={`/videos/${item.id}`}>{item.title}</Link></h3>
            <dl><div><dt>Duration</dt><dd>{item.duration_seconds === null ? "Not available" : `${Math.floor(item.duration_seconds / 60)}m ${item.duration_seconds % 60}s`}</dd></div>
              <div><dt>Views</dt><dd>{num(item.views)}</dd></div><div><dt>Likes</dt><dd>{num(item.likes)}</dd></div>
              <div><dt>Comments</dt><dd>{num(item.comments)}</dd></div></dl>
            <footer><span className="d-badge">Unassigned · not classified</span>
              <a href={`https://www.youtube.com/watch?v=${item.youtube_id}`} target="_blank" rel="noreferrer">View source <ArrowUpRight size={16} aria-hidden="true" /></a></footer>
            <small>Statistics observed {item.observed_at ? `${stamp(item.observed_at)} PKT` : "at an unavailable time"}. No historical movement is inferred from this single snapshot.</small>
          </article>)}
          {!data.items.length && <p className={styles.empty}>No unexpired uploads match these filters. Choose another publication date or clear the filters.</p>}
        </div>
        <nav aria-label="Evidence pagination" className={styles.pagination}>
          {data.offset > 0 && <Link className="d-btn" href={page(Math.max(0, data.offset - 50))}>Previous 50</Link>}
          {data.offset + data.items.length < data.total && <Link className="d-btn" href={page(data.offset + 50)}>Next 50</Link>}
        </nav>
      </section>
      <aside className={styles.sidebar}>
        <section className={`${styles.panel} d-card`}><div className={`d-card-body ${styles.cardBody}`}>
          <FileCheck2 size={24} aria-hidden="true" /><h2 className="d-card-title">How episode grouping should work</h2>
          <p>Channel → configured program → broadcast episode date → full upload and clips.</p>
          <p>Title/alias, official playlist, explicit episode date, duration and upload timing provide evidence together. Adjacency alone does not establish a relationship.</p>
          <p>A late clip can belong to yesterday’s episode. A clips-only group remains valid when no full upload exists. Conflicts stay unassigned.</p>
          <p>Current automated real-data classification remains approval-gated. This view does not bypass that gate.</p>
        </div></section>
        <section className={`${styles.panel} d-card`}><div className={`d-card-body ${styles.cardBody}`}>
          <h2 className="d-card-title">Preparing training labels</h2>
          <p>The CSV includes blank confirmed class, program and episode-date columns. Label source evidence independently; predictions must never label their own training set.</p>
          <p>The existing synthetic corpus is retained separately. It is not mixed into this report or presented as real performance.</p>
          <Link href="/programs" className="d-btn">Program registry <ArrowUpRight size={16} aria-hidden="true" /></Link>
        </div></section>
      </aside>
    </div>
  </div>;
}
