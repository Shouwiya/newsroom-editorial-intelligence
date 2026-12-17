import Form from "next/form";
import Link from "next/link";
import { OperationalStrip } from "./ui";
import { ResearchTypeChecks, type ResearchTypeCheckData } from "./research-type-checks";
import styles from "./beta-classifier-review.module.css";
import { ReportersEvidence, type ReportersEvidenceData, type ReportersResearchData } from "./reporters-evidence";
import { OffRecordEvidence, OffRecordStudy, type OffRecordEvidenceData, type OffRecordStudyData } from "./off-record-evidence";

type UploadClass = "clip" | "full_program" | "unknown";
type ReviewView = "groups" | "uploads" | "unassigned";
export interface ClassifierUpload {
  source_channel_id?: string | null; source_channel_name?: string | null;
  reporters_evidence?: ReportersEvidenceData | null;
  off_record_evidence?: OffRecordEvidenceData | null;
  video_id: string; channel: string; title: string; duration_seconds: number | null;
  published_at: string; observed_at: string; source: "youtube_api"; view_count: number | null;
  classification: { prediction: UploadClass; confidence: number; probabilities: Record<UploadClass, number>;
    decision_type: "predicted" | "abstained"; model_version: string };
  program: string | null; program_basis: string; episode_date: string | null; date_basis: string;
  episode_method?: "explicit_title" | "upload_sequence" | "nuqta_upload_sequence" | "dunya_upload_sequence" | "explicit_description" | "description_match" | "geo_description_header" | "geo_publication_fallback" | "geo_upload_sequence" | "reporters_description_header" | "reporters_crosschannel_window" | "off_record_description_header" | "off_record_crosschannel_window" | "unresolved" | null;
  episode_check?: "supported" | "unavailable" | "different" | "ambiguous" | "conflict" | null;
  description_scope_exclusion?: "short_form" | "non_programme" | null;
  geo_evidence?: { headers: string[]; playlist_check: string; date_conflict: boolean;
    own_show_supported: boolean; description_dates: string[]; publisher_type: UploadClass | null;
    content_format?: "youtube_exclusive" | "youtube_long_form" | null;
    sequence_status?: string };
  description_show_conflict?: boolean;
  type_checks?: ResearchTypeCheckData;
  dated_anchor_candidate?: boolean;
  playlist_kinds?: ("full" | "clips" | "mixed" | "shorts")[];
  playlist_type_conflict?: boolean;
  report_policy?: { classification: string; method: string; report_date: string; date_method: string; reason: string; playlist_id?: string; playlist_ids?: string[] };
  anchor_video_id?: string | null; next_anchor_video_id?: string | null;
}
interface PlaylistResearchData {
  playlist_id: string; channel?: string; program?: string; title: string; item_count: number; api_requests: number;
  observed_at: string; matched_uploads: number; new_program_matches: number; sequence_proposals: number;
  max_interval_hours: number; classifications_changed: number; anchor_type_disagreements?: number;
  sequence_enabled?: boolean;
  playlist_type_conflicts?: number;
  publisher_rule_uploads?: number;
  publisher_rule_conflicts?: number;
  publisher_full_program_rule_uploads?: number; publisher_clip_rule_uploads?: number;
  description_show_matches?: number; description_dates?: number;
  description_episode_proposals?: number; description_unresolved?: number;
  geo_metadata_enabled?: boolean; geo_header_dates?: number;
  geo_missing_playlist?: number; geo_excluded_formats?: number;
  geo_sequence_enabled?: boolean; geo_sequence_proposals?: number; geo_sequence_pending?: number;
  nuqta_sequence_enabled?: boolean; nuqta_sequence_proposals?: number;
  nuqta_sequence_supported?: number; nuqta_sequence_conflicts?: number;
  dunya_sequence_enabled?: boolean; dunya_sequence_proposals?: number;
  dunya_sequence_supported?: number; dunya_sequence_conflicts?: number;
  playlists?: { playlist_id: string; title: string; item_count: number; api_requests: number }[];
}
export interface ClassifierReviewData {
  off_record_research?: OffRecordStudyData | null;
  reporters_research?: ReportersResearchData | null;
  synthetic: false; research_only: true; accuracy: null; generated_at: string; expires_at: string;
  model: { family: string; model_sha256: string; threshold: number };
  totals: { videos: number; counts: Partial<Record<UploadClass, number>>; episode_candidates: number; program_inboxes: number };
  channels: string[]; programs: string[]; view: ReviewView; total: number; offset: number; limit: number;
  items: ClassifierUpload[];
  playlist_research?: PlaylistResearchData | null;
  playlist_programs?: PlaylistResearchData[];
  groups: { channel: string; program: string; episode_date: string | null; videos: string[];
    matching_uploads: number; counts: Partial<Record<UploadClass, number>> }[];
}
export interface ReviewFilters { channel: string; program: string; prediction: string; q: string; report_date?: string }
const typeName = (value: UploadClass) => ({ clip: "Clip", full_program: "Full program", unknown: "Unknown" })[value];
const timestamp = (value: string) => new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Karachi"
}).format(new Date(value));
const count = (n: number) => n.toLocaleString("en-US");
function query(filters: ReviewFilters, view?: ReviewView, offset = 0) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) if (value && key !== "report_date") params.set(key, value);
  if (view) params.set("view", view);
  if (offset) params.set("offset", String(offset));
  return params;
}
function href(filters: ReviewFilters, view: ReviewView, offset = 0) {
  const params = query(filters, view, offset); params.set("demo", "classifier");
  if (filters.report_date) params.set("report_date", filters.report_date);
  return `/reports?${params}`;
}
function Upload({ row }: { row: ClassifierUpload }) {
  const isDunyaSequence = row.episode_method === "nuqta_upload_sequence" || row.episode_method === "dunya_upload_sequence";
  return <article className={styles.upload}>
    <div><p className={styles.muted}>{row.source_channel_name ?? row.channel} · Published {timestamp(row.published_at)} PKT</p>
      <h3><a href={`https://www.youtube.com/watch?v=${row.video_id}`} target="_blank" rel="noopener noreferrer">{row.title}</a></h3>
      <p className={styles.muted}>{row.duration_seconds === null ? "Duration unavailable" : `${Math.floor(row.duration_seconds / 60)}m ${row.duration_seconds % 60}s`}
        {" · "}{row.view_count === null ? "Views unavailable" : `${count(row.view_count)} observed views`}</p>
      <p className={styles.muted}>Program: {row.program ?? "Unassigned"} · Episode: {row.episode_date ?? "Unresolved"}</p>
      {row.episode_method === "upload_sequence" && <p>Tentative episode link from publication sequence—not verified broadcast membership.</p>}
      {isDunyaSequence && <p>Provisional {row.episode_method === "nuqta_upload_sequence" ? "Nuqta" : "On the Front"} episode link: this show-identified clip was published between two full-programme uploads. Late uploads can break this rule; this is not verified content membership.</p>}
      {isDunyaSequence && <p>Synopsis cross-check: {row.episode_check === "supported" ? "supports the publication interval" : row.episode_check === "different" ? "different summary text; not required for this provisional link" : row.episode_check === "ambiguous" ? "reused summary; no unique corroboration" : "not available; not required for this provisional link"}.</p>}
      {row.episode_check === "conflict" && <p>Publication order conflicts with explicit date or synopsis evidence. Episode left unresolved; review required.</p>}
      {row.episode_method === "description_match" && <p>Tentative episode link from an exact shared synopsis—not verified video-content membership. Copied descriptions can be wrong.</p>}
      {row.episode_method === "explicit_description" && <p>Episode date proposed from the dated show heading in the description, not the headline or upload order.</p>}
      {row.episode_method === "geo_upload_sequence" && <p>Provisional {row.program} episode link: this official clip-playlist member was uploaded between two full programmes of the same show. It receives the report date of the previous full. Late uploads can break this convention; content membership is unverified.</p>}
      {row.description_scope_exclusion && <p>{row.description_scope_exclusion === "non_programme" ? "Explicit vlog / non-TV format; a copied show description does not make it a programme clip." : "Explicit short-form upload; excluded from normal programme clip/full worksheet totals."}</p>}
      {row.geo_evidence && <p>Geo playlist cross-check: {row.geo_evidence.playlist_check}. {row.geo_evidence.date_conflict ? "Title date takes priority; conflicting description date retained for review." : row.episode_method === "geo_description_header" ? "Episode date comes from the show's dated description header, not upload order." : row.episode_method === "geo_publication_fallback" ? "Publication-date fallback only; not an episode link." : "Clip/full type remains separate from show/date matching."}</p>}
      {row.geo_evidence?.content_format && <p><strong>{row.geo_evidence.content_format === "youtube_exclusive" ? "YouTube-exclusive vlog" : "YouTube long-form upload"}</strong>{" "}
        — included in Chunks when a show date is explicit. This is a show/date reporting association, not a confirmed TV programme excerpt. Undated uploads stay unresolved.</p>}
      {row.description_show_conflict && <p>Conflicting show evidence; excluded from report totals pending review.</p>}
      {row.dated_anchor_candidate && row.classification.prediction !== "full_program" && <p>Dated/named anchor pattern disagrees with the model type. Check the source; neither is confirmed ground truth.</p>}
      {row.report_policy && <p>Upload-date report: {row.report_policy.classification === "clip" ? "Clip" : "Full programme"} by the approved publisher-playlist rule. Reporting date: {row.report_policy.report_date} (PKT upload date). Original ML prediction: {typeName(row.classification.prediction)}. Broadcast episode and clip membership are not established.</p>}
      {row.playlist_type_conflict && !row.report_policy && <p>Publisher playlist type conflicts with the model or another playlist. Review required; excluded from daily worksheet totals. The prediction has not been changed.</p>}
      <details><summary>Evidence & model details</summary><p>{row.program_basis}. {row.date_basis}.</p>
        {row.reporters_evidence && <ReportersEvidence evidence={row.reporters_evidence} uploader={row.source_channel_name} />}
        {row.off_record_evidence && <OffRecordEvidence value={row.off_record_evidence} />}
        {!!row.geo_evidence?.headers.length && <div aria-label="Geo description header evidence">{row.geo_evidence.headers.map((header, index) => <p key={index}>{header}</p>)}</div>}
        {row.geo_evidence?.sequence_status && <p>{row.program} sequence check: {row.geo_evidence.sequence_status}.</p>}
        {row.episode_method === "geo_upload_sequence" && row.anchor_video_id && row.next_anchor_video_id && <p>
          <a href={`https://www.youtube.com/watch?v=${row.anchor_video_id}`} target="_blank" rel="noopener noreferrer">Previous {row.program} full programme</a>
          {" · "}<a href={`https://www.youtube.com/watch?v=${row.next_anchor_video_id}`} target="_blank" rel="noopener noreferrer">Next {row.program} full programme</a>
        </p>}
        {row.type_checks && <ResearchTypeChecks value={row.type_checks} />}
        {row.episode_method === "upload_sequence" && row.anchor_video_id && row.next_anchor_video_id && <p>
          <a href={`https://www.youtube.com/watch?v=${row.anchor_video_id}`} target="_blank" rel="noopener noreferrer">Previous dated upload</a>
          {" · "}<a href={`https://www.youtube.com/watch?v=${row.next_anchor_video_id}`} target="_blank" rel="noopener noreferrer">Next dated upload</a>
        </p>}
        {isDunyaSequence && row.anchor_video_id && row.next_anchor_video_id && <p>
          <a href={`https://www.youtube.com/watch?v=${row.anchor_video_id}`} target="_blank" rel="noopener noreferrer">Previous full-programme upload</a>
          {" · "}<a href={`https://www.youtube.com/watch?v=${row.next_anchor_video_id}`} target="_blank" rel="noopener noreferrer">Next full-programme upload</a>
        </p>}
        {row.episode_method === "description_match" && row.anchor_video_id && <p><a href={`https://www.youtube.com/watch?v=${row.anchor_video_id}`} target="_blank" rel="noopener noreferrer">Full-programme synopsis source</a></p>}
        <p>Observed {timestamp(row.observed_at)} PKT. One snapshot, not view growth.</p>
        <p>{(["clip", "full_program", "unknown"] as const).map(type => `${typeName(type)}: ${(row.classification.probabilities[type] * 100).toFixed(1)}%`).join(" · ")}</p>
        <p>{row.classification.decision_type === "abstained" ? "Abstained: insufficient model confidence." : "Model prediction, not verified ground truth."}</p></details>
    </div>
    <div className={styles.score}><strong>Proposed {typeName(row.classification.prediction).toLowerCase()}</strong>
      <span>{(row.classification.confidence * 100).toFixed(1)}% top-class score</span>
      <small>Synthetic-calibrated score, not verified real-data confidence.</small></div>
  </article>;
}

export function BetaClassifierReview({ data, filters }: { data: ClassifierReviewData; filters: ReviewFilters }) {
  if (data.synthetic !== false || data.research_only !== true) return <p role="alert">Real-data research results unavailable.</p>;
  const byId = new Map(data.items.map(row => [row.video_id, row]));
  const playlistPrograms = data.playlist_programs ?? (data.playlist_research ? [data.playlist_research] : []);
  return <div className={styles.workspace}>
    <section className={`d-card d-card-border ${styles.notice}`} aria-label="Real-data research scope">
      <div className="d-card-body"><strong>REAL SAVED UPLOADS · EXPERIMENTAL AI PREDICTIONS</strong>
        <p>This tab uses real YouTube API metadata. The Excel report demo in the other tab remains synthetic.
          Predictions are not verified labels and do not update its worksheet or the official site.</p>
        <details><summary>What is—and is not—being tested</summary>
          <p>BGE title embeddings + frozen {data.model.family}. Model trained and calibrated on synthetic metadata.
            Real-data accuracy has not been measured. Program/date relationships are conservative metadata proposals, not a trained grouping model.</p>
          <p>No footage or transcripts are analyzed. {playlistPrograms.length ? "Official show-playlist membership was collected. GNN publication-sequence links are provisional. Dunya Nuqta and On the Front have explicitly scoped show-first, upload-order rules with description cross-checks; these are not automatically applied to other shows/channels." : "Playlist membership was not collected."} Current schedules and historical upload patterns are not invented.
            Short/generic names and missing dates remain unresolved.</p>
          <p>Model {data.model.model_sha256.slice(0, 16)} · unchanged threshold {data.model.threshold.toFixed(4)}.
            Generated {timestamp(data.generated_at)} PKT · source observations expire {timestamp(data.expires_at)} PKT.</p>
        </details>
      </div>
    </section>
    {data.reporters_research && <section className={`d-card d-card-border ${styles.notice}`} aria-label="Reporters source scope"><div className="d-card-body">
      <h2 className="d-card-title">ARY / The Reporters cross-channel evidence</h2>
      <p>{data.reporters_research.supplemental_uploads} uploads from The Reporters supplement ARY&apos;s preferred full programmes. Delayed full copies are excluded from report totals.</p>
      <p>{data.reporters_research.sequence_proposals} provisional episode links use clips published after ARY&apos;s programme availability and before its uniquely matching dedicated-channel copy. Matching dates, titles and durations support the boundary; they do not verify clip content. Missing or conflicting boundaries stay unresolved.</p>
      <p>Report totals combine two uploaders, not ARY-main-only channel performance. Original frozen ML predictions remain separate.</p>
    </div></section>}
    {data.off_record_research && <OffRecordStudy data={data.off_record_research} />}
    {playlistPrograms.map(research => {
      const sequence = research.nuqta_sequence_enabled || research.dunya_sequence_enabled;
      const proposals = (research.nuqta_sequence_enabled ? research.nuqta_sequence_proposals : research.dunya_sequence_proposals) ?? 0;
      const supported = research.nuqta_sequence_enabled ? research.nuqta_sequence_supported : research.dunya_sequence_supported;
      const conflicts = research.nuqta_sequence_enabled ? research.nuqta_sequence_conflicts : research.dunya_sequence_conflicts;
      const label = research.program === "On the Front" ? "On the Front" : "Nuqta";
      return <section key={`${research.channel ?? "GNN"}/${research.program ?? research.playlist_id}`} className={`d-card d-card-border ${styles.notice}`} aria-label="Playlist grouping experiment">
      <div className="d-card-body"><h2 className="d-card-title">Playlist-assisted grouping · {research.channel ?? "GNN"} {research.program ?? "Khabar Hai"}</h2>
        <p>{count(research.matched_uploads)} collected uploads match the official playlists; {count(research.new_program_matches)} gained a proposed show association.
          {" "}{research.geo_sequence_enabled ? `${count(research.geo_header_dates ?? 0)} uploads have explicit show-description dates. ${count(research.geo_sequence_proposals ?? 0)} provisional ${research.program} episode links use official clip playlists and full-to-next-full publication order. Explicit dates take priority. ${count(research.geo_sequence_pending ?? 0)} clips remain pending.` : research.geo_metadata_enabled ? `${count(research.geo_header_dates ?? 0)} uploads have a show-specific description date. Title dates take priority; playlists cross-check show/type, not episode date. Undated clips stay unresolved.` : sequence ? `${count(proposals)} provisional episode links use show identity first, then publication order between full-programme uploads. Description matching is secondary.` : research.sequence_enabled === false ? "Undated uploads stay in the program inbox. Show playlists alone do not identify a specific episode." : `${count(research.sequence_proposals)} tentative episode links use video publication order between dated/named uploads, not playlist order.`}</p>
        <details><summary>Collection cost, source playlists & limitations</summary>
        <p>Cached scan: {count(research.item_count)} unique videos · {research.api_requests} API requests across saved scans · observed {timestamp(research.observed_at)} PKT.
          Refreshing this page makes no YouTube API calls.</p>
        <p>{research.geo_sequence_enabled ? `${research.program} only: a monthly official Clips member may identify this show without a dated description. Use actual video upload times, never playlist order. Undated clips in a unique closed full-to-next-full interval of at most 36h receive the previous full's report date as a provisional link. Each Geo show's boundaries are separate. Missing/duplicate/conflicting boundaries stay unresolved. Late uploads can still be wrong. Approved Khanzada YouTube long-form uploads need explicit show dates; they never use TV upload-order linking. Other vlogs, reels and non-TV collections remain excluded.` : sequence ? `${label} only: sort verified full-playlist uploads by actual publication time, not playlist position. A show-identified clip inside a unique closed interval of at most 36h receives the previous full's PKT upload date as a provisional episode date. Missing boundaries, duplicates, wider gaps and positive date/synopsis conflicts are not forced. Late uploads can still be assigned incorrectly.` : research.sequence_enabled === false ? "Publication-order episode linking is disabled for this channel. A playlist month, host name or nearby upload cannot supply a missing episode date." : `The ${research.max_interval_hours}h interval limit is an experimental safety bound, not a learned rule. Open boundaries, duplicate anchors and wider gaps remain unresolved.`}{" "}
          Clip/full predictions are unchanged; this is not a real-trained classifier or measured accuracy.</p>
        {!!research.anchor_type_disagreements && <p>{research.anchor_type_disagreements} dated/named anchor candidates disagree with the model type. These are review cases, not automatic corrections.</p>}
        {!!research.publisher_rule_uploads && <p>{research.program === "On the Front" || research.geo_metadata_enabled ? `${research.publisher_full_program_rule_uploads ?? 0} full uploads and ${research.publisher_clip_rule_uploads ?? 0} clips use the separately approved publisher playlists` : `${research.publisher_rule_uploads} full uploads use the user-approved ${research.program ?? "Straight Talk"} playlist rule`} in the upload-date report. Their PKT upload date is the reporting date, not a verified broadcast date. Original ML predictions remain visible.</p>}
        {research.geo_metadata_enabled && <p>{research.geo_missing_playlist ?? 0} show-identified uploads have no saved playlist membership; they are not discarded for that alone. {research.geo_excluded_formats ?? 0} unsupported vlogs/reels/non-TV formats are excluded from worksheet totals. Approved Khanzada long-form formats are separately labelled where included. Copied headers are metadata evidence, not verified content or real-data accuracy.</p>}
        {research.program === "On the Front" && <p>Playlist membership is one validator, not a requirement for existence. Show-specific title or description/hashtag evidence can identify uploads outside these lists. A show title plus 25 minutes or more suggests a possible full programme; duration alone never decides. Shared channel-footer text is ignored.</p>}
        {!!research.description_show_matches && <p>{research.description_show_matches} uploads have {label}-specific description evidence before channel boilerplate. {research.description_dates ?? 0} full uploads have explicit show-header dates; {research.description_episode_proposals ?? 0} clips have tentative exact-synopsis {sequence ? "fallback links" : "episode links"}. {research.description_unresolved ?? 0} other uploads remain without an automatic episode link.{" "}{sequence ? `${supported ?? 0} publication-order proposals are also supported by the shared synopsis. ${conflicts ?? 0} positive evidence conflicts remain unresolved.` : "Upload order alone is not used."}{" "}Copied descriptions can be wrong; matching text is supporting metadata, not content verification.</p>}
        {(research.playlist_type_conflicts ?? 0) > (research.publisher_rule_conflicts ?? 0) && <p>{(research.playlist_type_conflicts ?? 0) - (research.publisher_rule_conflicts ?? 0)} publisher playlist/model type conflicts require review and are excluded from daily worksheet totals. Playlist labels are evidence, not verified ground truth.</p>}
        {research.playlists?.length ? research.playlists.map(p => <p key={p.playlist_id}><a href={`https://www.youtube.com/playlist?list=${p.playlist_id}`} target="_blank" rel="noopener noreferrer">{p.title}</a> · {count(p.item_count)} entries · {p.api_requests} scan requests</p>) :
          <a href={`https://www.youtube.com/playlist?list=${research.playlist_id}`} target="_blank" rel="noopener noreferrer">View source playlist</a>}
        </details>
      </div>
    </section>;
    })}
    <OperationalStrip label="Real-data classifier research summary" items={[
      { label: "Real saved uploads", value: count(data.totals.videos), note: "No synthetic videos in this tab" },
      { label: "Proposed clips", value: count(data.totals.counts.clip ?? 0), note: "Model predictions, not confirmations" },
      { label: "Proposed full programs", value: count(data.totals.counts.full_program ?? 0), note: `${data.totals.counts.unknown ?? 0} unknown` },
      { label: "Measured accuracy", value: "Not measured", note: "Requires independent checked labels" }
    ]} />
    <Form action="/reports" scroll={false} className={styles.filters} aria-label="Filter real-data predictions">
      <input type="hidden" name="demo" value="classifier" /><input type="hidden" name="view" value={data.view} />
      {filters.report_date && <input type="hidden" name="report_date" value={filters.report_date} />}
      <label>Channel<select className="d-select" name="channel" defaultValue={filters.channel}><option value="">All collected channels</option>{data.channels.map(value => <option key={value}>{value}</option>)}</select></label>
      <label>Program<select className="d-select" name="program" defaultValue={filters.program}><option value="">All matched programs</option>{data.programs.map(value => <option key={value}>{value}</option>)}</select></label>
      <label>Model prediction<select className="d-select" name="prediction" defaultValue={filters.prediction}><option value="">All classes</option>{(["clip", "full_program", "unknown"] as const).map(type => <option key={type} value={type}>{typeName(type)}</option>)}</select></label>
      <label>Search titles<input className="d-input" name="q" type="search" maxLength={200} defaultValue={filters.q} placeholder="Program, topic, or phrase" /></label>
      <button className="d-btn" type="submit">Apply filters</button>
    </Form>
    <div className={styles.toolbar}><nav className="d-tabs d-tabs-box" aria-label="Classifier result views">
      {([['groups', 'Episode groups'], ['uploads', 'All uploads'], ['unassigned', 'Unassigned']] as const).map(([view, label]) =>
        <Link scroll={false} className={`d-tab ${data.view === view ? "d-tab-active" : ""}`} key={view}
          href={href(filters, view)} aria-current={data.view === view ? "page" : undefined}>{label}</Link>)}
    </nav><Link className="d-btn" scroll={false} href="/reports?demo=classifier&view=daily">Daily report & Excel</Link>
      <a className="d-btn" href={`/api/ai-beta/classifier-review/export.csv?${query(filters)}`}>Download prediction / review CSV</a></div>
    <header className={styles.resultsHeading}><h2>{data.view === "groups" ? "Episode candidates & program inboxes" : data.view === "unassigned" ? "Unassigned / unresolved uploads" : "All model predictions"}</h2>
      <p role="status">{count(data.total)} matching {data.view === "groups" ? "groups" : "uploads"}
        {" · "}{data.totals.episode_candidates} episode candidates · {data.totals.program_inboxes} undated program inboxes</p>
      {data.view === "groups" && <p>{data.playlist_research ? "Playlist-assisted show associations and tentative publication-sequence episode links are labeled separately from explicit title dates." : "Explicit name + date evidence only. Undated clips are not attached to a full upload."} Multiple full candidates remain visible.</p>}
    </header>
    {data.view === "groups" ? data.groups.map(group => {
      const full = group.counts.full_program ?? 0;
      const state = !group.episode_date ? "Program inbox · episode unresolved" : full > 1 ? "Multiple full candidates · review duplicates" : !full ? "Clips only · full upload not identified" : "Proposed full candidate";
      return <section className={`d-card d-card-border ${styles.panel}`} key={`${group.channel}/${group.program}/${group.episode_date}`}>
        <header><h3>{group.channel} / {group.program}</h3><p>{group.episode_date ? `Proposed episode ${group.episode_date}` : "Episode unresolved · not assigned to a full upload"}</p>
          <strong>{state}</strong><p>{full} full candidates · {group.counts.clip ?? 0} clip candidates · {group.counts.unknown ?? 0} unknown in complete group</p></header>
        {group.videos.map(id => byId.has(id) && <Upload key={id} row={byId.get(id)!} />)}
        <footer><Link scroll={false} href={href({ ...filters, channel: group.channel, program: group.program }, "uploads")}>Browse all matching uploads for this program</Link>
          {group.matching_uploads > group.videos.length && <span>Showing {group.videos.length} of {group.matching_uploads} matching uploads in this group.</span>}</footer>
      </section>;
    }) : <section className={`d-card d-card-border ${styles.panel}`} aria-label="Predicted upload list">{data.items.map(row => <Upload key={row.video_id} row={row} />)}</section>}
    {!data.total && <p className={styles.empty}>No results in this view. Try All uploads or clear the filters. No fallback data was substituted.</p>}
    <nav className={styles.pagination} aria-label="Classifier results pagination">
      {data.offset > 0 && <Link className="d-btn" scroll={false} href={href(filters, data.view, Math.max(0, data.offset - data.limit))}>Previous</Link>}
      <span>Page {Math.floor(data.offset / data.limit) + 1} of {Math.max(1, Math.ceil(data.total / data.limit))}</span>
      {data.offset + data.limit < data.total && <Link className="d-btn" scroll={false} href={href(filters, data.view, data.offset + data.limit)}>Next</Link>}
    </nav>
  </div>;
}
