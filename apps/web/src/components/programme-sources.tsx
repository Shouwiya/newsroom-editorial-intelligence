import { apiGet } from "@/lib/api";
import styles from "./programme-sources.module.css";

export interface ProgrammeSourceStatus {
  status: string; enabled: boolean; message?: string; last_success_at?: string;
  last_attempt_at?: string; requests_used?: number; request_budget?: number;
  last_completed_scope?: string | null;
  programs: string[];
  sources: { playlist_id: string; title: string; program: string; year: number; month: number;
    kind?: "full" | "clips" | "long_form";
    state: string; reason: string; observed_at: string; member_count: number;
    samples: { video_id: string; title: string; show_matches: boolean; duration_seconds: number | null }[] }[];
}

export function ProgrammeSourcesPanel({ data }: { data: ProgrammeSourceStatus | null }) {
  return <details className={`d-collapse d-collapse-arrow ${styles.panel}`}>
    <summary className="d-collapse-title">Monthly playlist sources · Geo</summary>
    <div className={`d-collapse-content ${styles.content}`}>
      <p>Automatically checks current and previous month lists for full programmes, clips and Khanzada YouTube long-form/vlogs.
        Playlist month is not an episode date. Video classification and clip-to-episode grouping are unchanged.</p>
      <p>Source discovery does not collect new report videos or rebuild the saved demo. Video metadata and the date funnel still determine report eligibility.</p>
      {!data ? <p role="status">Source status unavailable. The report remains independent.</p> : <>
        <p role="status">{data.enabled ? "Daily checks enabled while the AI beta is running." : "Automatic checks paused."}
          {" "}Status: {data.status.replaceAll("_", " ")}.
          {data.last_success_at && <> Last completed: {new Date(data.last_success_at).toLocaleString("en-GB", { timeZone: "Asia/Karachi", dateStyle: "medium", timeStyle: "short" })} PKT.</>}
          {data.requests_used != null && <> Latest attempt: {data.requests_used}/{data.request_budget} API requests.</>}</p>
        {data.message && <p>{data.message}</p>}
        {data.last_completed_scope === "full_programme_playlists_only" && <p>The last completed scan covered full programmes only. Expanded format checks start on the next scheduled daily scan; today&apos;s API allowance is not reset.</p>}
        <div className={styles.programs}>{data.programs.map(program => {
          const sources = data.sources.filter(source => source.program === program);
          return <section key={program} aria-label={`${program} playlist sources`}>
            <h3>{program}</h3>
            {!sources.length && <p>No checked monthly playlist available. Videos are not excluded for this reason.</p>}
            {sources.map(source => <div key={source.playlist_id} className={styles.source}>
              <a className="d-link" href={`https://www.youtube.com/playlist?list=${encodeURIComponent(source.playlist_id)}`} target="_blank" rel="noopener noreferrer">{source.title}</a>
              <p><strong>{source.kind === "long_form" ? "YouTube long-form / vlogs" : source.kind === "clips" ? "Clips" : "Full programmes"}</strong>{" · "}
                {source.year}-{String(source.month).padStart(2, "0")} · {source.state === "supporting" ? "Show identity supported by sampled video metadata" : source.state.replaceAll("_", " ")}
                {" "}· {source.member_count} unique members · {source.samples.length} videos checked</p>
              <p>{source.reason}</p>
              {!!source.samples.length && <details><summary>Checked video examples</summary><ul>{source.samples.map(sample =>
                <li key={sample.video_id}><a className="d-link" href={`https://www.youtube.com/watch?v=${encodeURIComponent(sample.video_id)}`} target="_blank" rel="noopener noreferrer">{sample.title}</a>
                  {sample.duration_seconds != null && <> · {Math.floor(sample.duration_seconds / 60)}m {sample.duration_seconds % 60}s</>}
                  {!sample.show_matches && " · Show identity not supported"}</li>)}</ul></details>}
            </div>)}
          </section>;
        })}</div>
      </>}
    </div>
  </details>;
}

export async function ProgrammeSources() {
  // Server-side authenticated cache read only. Opening a page NEVER scans YouTube.
  const result = await apiGet<ProgrammeSourceStatus>("/ai-beta/programme-playlists");
  return <ProgrammeSourcesPanel data={result.ok ? result.data : null} />;
}
