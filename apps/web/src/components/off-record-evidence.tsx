import type { ClassifierUpload } from "./beta-classifier-review";
import styles from "./beta-classifier-review.module.css";

export interface OffRecordEvidenceData {
  publisher_type: "clip" | "full_program" | null; exclude_reason: string | null;
  canonical_video_id: string | null; mirror_video_id: string | null;
  paired_clip_id: string | null; preferred_video_id: string | null;
  status: string; typo_hashtag: boolean;
}
export interface OffRecordStudyData {
  sample_date: string; sample_only: true; accuracy: null; api_requests: number;
  included_ids: string[]; clip_candidates: number; full_candidates: number;
  saved_view_total: number | null; scope: string; items: ClassifierUpload[];
}
const stamp = (value: string) => new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium", timeStyle: "medium", timeZone: "Asia/Karachi"
}).format(new Date(value));

export function OffRecordEvidence({ value }: { value: OffRecordEvidenceData }) {
  return <div aria-label="Off the Record matching evidence">
    <p>{value.exclude_reason ?? value.status}.</p>
    {value.typo_hashtag && <p>Observed spelling: #offthereport. This is not sufficient evidence on its own.</p>}
    {value.canonical_video_id && <p>
      <a href={`https://www.youtube.com/watch?v=${value.canonical_video_id}`} target="_blank" rel="noopener noreferrer">ARY source full programme</a>
      {value.mirror_video_id && <>{" · "}<a href={`https://www.youtube.com/watch?v=${value.mirror_video_id}`} target="_blank" rel="noopener noreferrer">Dedicated-channel full copy</a></>}
    </p>}
    {value.paired_clip_id && <p><a href={`https://www.youtube.com/watch?v=${value.paired_clip_id}`} target="_blank" rel="noopener noreferrer">Metadata-matched clip on the other channel</a></p>}
  </div>;
}

export function OffRecordStudy({ data }: { data: OffRecordStudyData }) {
  return <section id="off-record-validation" style={{ scrollMarginTop: "calc(var(--signal-header, 80px) + 24px)" }} className={`d-card d-card-border ${styles.notice}`} aria-label="Off the Record validation sample">
    <div className="d-card-body">
      <h2 className="d-card-title">Off the Record validation sample — {data.sample_date}</h2>
      <p>{data.items.length} sampled real uploads. {data.full_candidates} preferred full candidate and {data.clip_candidates} preferred clip candidates. {data.items.length - data.included_ids.length} uploads are excluded from the sample total.</p>
      <p>{data.scope} This independent sample does not follow the October result filters.</p>
      <p>Clips can be published while ARY&apos;s full programme is still premiering. The rule uses its publication/start time, not its finish time. A paired dated full, matching clip metadata and model agreement are required. Timing still does not prove clip content.</p>
      <details className="d-collapse d-collapse-arrow">
        <summary className="d-collapse-title">Inspect {data.items.length} sampled uploads and decisions</summary>
        <div className="d-collapse-content">{data.items.map(row => <article className={styles.upload} key={row.video_id}>
          <div><h3><a href={`https://www.youtube.com/watch?v=${row.video_id}`} target="_blank" rel="noopener noreferrer">{row.title}</a></h3>
            <p>Actual uploader: {row.source_channel_name}. Published {stamp(row.published_at)} PKT.</p>
            <p>{row.duration_seconds === null ? "Duration unavailable" : `${Math.floor(row.duration_seconds / 60)}m ${row.duration_seconds % 60}s`}. {row.view_count?.toLocaleString("en-US") ?? "Unavailable"} saved views. Observed {stamp(row.observed_at)} PKT.</p>
            <p>Sample decision: {data.included_ids.includes(row.video_id) ? `Include ${row.report_policy?.classification.replaceAll("_", " ")} candidate` : "Exclude"}. Proposed episode: {row.episode_date ?? "Unresolved"}.</p>
            {row.off_record_evidence && <OffRecordEvidence value={row.off_record_evidence} />}
          </div>
          <div><strong>Frozen model: {row.classification.prediction.replaceAll("_", " ")}</strong>
            <p>{(row.classification.confidence * 100).toFixed(1)}% top-class score. Synthetic-calibrated, not measured real-data accuracy. The model prediction has not been rewritten.</p>
          </div>
        </article>)}</div>
      </details>
    </div>
  </section>;
}
