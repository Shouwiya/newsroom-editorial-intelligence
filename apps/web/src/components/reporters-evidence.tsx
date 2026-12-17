export interface ReportersEvidenceData {
  publisher_type: "clip" | "full_program" | null;
  exclude_reason: string | null;
  canonical_video_id: string | null;
  mirror_video_id: string | null;
  status: string;
  date_conflict: boolean;
  metadata_title?: string; metadata_observed_at?: string;
}
export interface ReportersResearchData {
  scope: string; api_requests: number; supplemental_uploads: number; sequence_proposals: number;
}
export function ReportersEvidence({ evidence, uploader }: {
  evidence: ReportersEvidenceData; uploader?: string | null;
}) {
  return <div aria-label="Reporters cross-channel evidence">
    <p>Actual uploader: {uploader ?? "Unavailable"}. Report column: ARY / The Reporters.</p>
    <p>{evidence.exclude_reason ?? evidence.status}.</p>
    {evidence.metadata_title && <p>Source title at cross-check: {evidence.metadata_title}. Observed {evidence.metadata_observed_at}.</p>}
    {evidence.canonical_video_id && <p>
      <a href={`https://www.youtube.com/watch?v=${evidence.canonical_video_id}`} target="_blank" rel="noopener noreferrer">ARY preferred full programme</a>
      {evidence.mirror_video_id && <>{" · "}<a href={`https://www.youtube.com/watch?v=${evidence.mirror_video_id}`} target="_blank" rel="noopener noreferrer">The Reporters delayed full copy</a></>}
    </p>}
    <p>Timing and matching metadata do not verify the clip&apos;s content. Generic channel descriptions are not episode evidence.</p>
  </div>;
}
