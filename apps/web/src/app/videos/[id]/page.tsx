import type { Metadata } from "next";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { apiGet, collectionFromPayload } from "@/lib/api";
import type {
  AnalysisFinding,
  ApiCollection,
  AppSettings,
  AuthenticatedUser,
  EditorialNote,
  MetricValue,
  ObservationWindowMetric,
  Program,
  TrendPoint,
  Video,
  VideoDetail,
  VideoProgramMatch,
  VideoUploadClassification
} from "@/lib/types";
import { youtubeDerivedAnalyticsApproved } from "@/lib/youtube-policy";
import {
  formatDuration,
  formatNumber,
  formatPercent,
  sentenceCase
} from "@/lib/format";
import {
  ADVANCED_METRIC_LOCK_MESSAGE,
  arithmeticObservationAverage,
  INSUFFICIENT_OBSERVATIONS_MESSAGE,
  PUBLIC_OBSERVATION_NOTICE,
  rawMetricTimeline,
  safeVideoExplorerReturnPath
} from "@/lib/video-observations";
import {
  correctProgramMatch,
  correctUploadClassification,
  createEditorialNote,
  evaluateProgramMatch,
  evaluateUploadClassification,
  updateEventClassification,
  updateEditorialNote
} from "@/app/_mutations";
import { TimelineChart } from "@/components/charts";
import {
  AnalysisList,
  ExternalSourceLink,
  RecommendationList,
  VideoTable
} from "@/components/data-views";
import {
  EditorialNoteForm,
  EventClassificationForm,
  MutationForm,
  ProgramMatchReviewForm,
  UploadClassificationReviewForm
} from "@/components/forms";
import {
  DataScope,
  Deadline,
  DefinitionList,
  FreshnessIndicator,
  MetricReadout,
  Notice,
  PageHeader,
  ResourceBoundary,
  Section,
  StateTag,
  Thumbnail,
  Timestamp
} from "@/components/ui";

export const metadata: Metadata = { title: "Video detail" };

export default async function VideoDetailPage({
  params,
  searchParams
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const [{ id }, query] = await Promise.all([params, searchParams]);
  const returnTo = safeVideoExplorerReturnPath(
    Array.isArray(query.return_to) ? query.return_to[0] : query.return_to
  );
  const encodedId = encodeURIComponent(id);
  const settingsResult = await apiGet<AppSettings>("/settings");
  const advancedAuthorized =
    settingsResult.ok && youtubeDerivedAnalyticsApproved(settingsResult.data);
  const [
    videoResult,
    timelineResult,
    comparablesResult,
    explanationResult,
    userResult
  ] =
    await Promise.all([
      apiGet<VideoDetail>(`/videos/${encodedId}`),
      apiGet<TrendPoint[]>(`/videos/${encodedId}/timeline`),
      advancedAuthorized
        ? apiGet<ApiCollection<Video> | Video[]>(`/videos/${encodedId}/comparables`)
        : Promise.resolve({ ok: true as const, data: { items: [] } }),
      advancedAuthorized
        ? apiGet<{ findings?: AnalysisFinding[] } | AnalysisFinding[]>(
            `/videos/${encodedId}/explanation`
          )
        : Promise.resolve({ ok: true as const, data: [] }),
      apiGet<AuthenticatedUser>("/auth/me")
    ]);
  const programContext = advancedAuthorized && videoResult.ok
    ? await Promise.all([
        apiGet<VideoProgramMatch>(`/videos/${encodedId}/program-match`),
        apiGet<ApiCollection<Program> | Program[]>("/programs", {
          channel_id: String(videoResult.data.channel_id),
          active: true,
          limit: 200
        }),
        apiGet<VideoUploadClassification>(
          `/videos/${encodedId}/upload-classification`
        )
      ])
    : null;

  return (
    <ResourceBoundary result={videoResult}>
      {(video) => {
        const sourceScope = videoDataScope(video);
        const sourceName = videoSourceName(video);
        const timeline = video.timeline ?? (timelineResult.ok ? timelineResult.data : []);
        const comparables =
          video.comparables ??
          (comparablesResult.ok ? collectionFromPayload(comparablesResult.data).items : []);
        const explanation =
          video.performance_explanation ??
          (explanationResult.ok
            ? Array.isArray(explanationResult.data)
              ? explanationResult.data
              : explanationResult.data.findings ?? []
            : []);
        const canManageEditorialNotes =
          userResult.ok &&
          ["analyst", "editor", "administrator", "platform_admin"].includes(
            userResult.data.role
          );
        const canConfirmEventType =
          userResult.ok &&
          ["administrator", "platform_admin"].includes(userResult.data.role);
        const canEvaluateProgramMatch =
          userResult.ok &&
          ["editor", "administrator", "platform_admin"].includes(
            userResult.data.role
          );
        const canCorrectProgramMatch =
          userResult.ok &&
          ["administrator", "platform_admin"].includes(userResult.data.role);
        const programMatchResult = programContext?.[0];
        const programMatch =
          programMatchResult?.ok === true ? programMatchResult.data : null;
        const channelProgramsResult = programContext?.[1];
        const channelPrograms =
          channelProgramsResult?.ok === true
            ? collectionFromPayload(channelProgramsResult.data).items
            : [];
        const uploadClassificationResult = programContext?.[2];
        const uploadClassification =
          uploadClassificationResult?.ok === true
            ? uploadClassificationResult.data
            : null;
        const observationWindow = video.observation_window;
        const sourceCorrections =
          video.public_observations?.source_corrections ?? {};
        const hasSourceCorrection =
          Object.values(sourceCorrections).some(Boolean) ||
          Object.values(video.observation_metrics ?? {}).some(
            (metric) => metric.source_correction === true
          );
        const observationAverages = {
          views: arithmeticObservationAverage(timeline, "views"),
          likes: arithmeticObservationAverage(timeline, "likes"),
          comments: arithmeticObservationAverage(timeline, "comments")
        };
        return (
          <>
            <nav className="video-detail-breadcrumb" aria-label="Breadcrumb">
              <Link href={returnTo}>Video explorer</Link>
              <span aria-hidden="true">/</span>
              <span aria-current="page">Video detail</span>
            </nav>
            <Link className="back-link" href={returnTo}>
              <ArrowLeft aria-hidden="true" />
              Back to Video Explorer results
            </Link>
            <div className="video-hero">
              <Thumbnail src={video.thumbnail_url} title={video.title} className="video-hero__thumbnail" />
              <PageHeader
                eyebrow={
                  advancedAuthorized
                    ? `${video.channel_name} · ${video.event_type_label ?? sentenceCase(video.format)}`
                    : `${video.channel_name} · Public video`
                }
                title={video.title}
                description={video.description ?? "No public description is available."}
                meta={
                  <>
                    <DataScope scope={sourceScope} />
                    <FreshnessIndicator freshness={video.freshness} />
                    <span>Published <Timestamp value={video.published_at} /></span>
                  </>
                }
                actions={<ExternalSourceLink href={video.youtube_url} label="Open source video" />}
              />
            </div>

            {video.availability_status && video.availability_status !== "available" ? (
              <Notice tone="warning" title={`Video is ${sentenceCase(video.availability_status)}`}>
                Previously valid snapshots remain auditable, but current metadata may no longer be available.
              </Notice>
            ) : null}

            {advancedAuthorized && video.event_type_review_required ? (
              <Notice tone="warning" title="Live-event type requires review">
                YouTube confirms the event lifecycle but does not reliably
                distinguish a livestream from a prerecorded Premiere. This
                record remains unconfirmed until an administrator reviews the
                stored evidence.
              </Notice>
            ) : null}

            {video.observation_state !== "available" ? (
              <Notice tone="neutral" title="Change cannot be measured yet">
                {video.public_observations?.message ??
                  INSUFFICIENT_OBSERVATIONS_MESSAGE}
              </Notice>
            ) : null}

            {hasSourceCorrection ? (
              <Notice tone="warning" title="YouTube reported a lower source count">
                Decreases are preserved as source corrections and are not interpreted
                as negative audience activity.
              </Notice>
            ) : null}

            <div className="metric-grid">
              {currentVideoMetrics(video).map((metric) => (
                <MetricReadout key={metric.label} metric={metric} />
              ))}
            </div>
            <div className="metric-grid video-detail-change-metrics">
              {changeVideoMetrics(video).map((metric) => (
                <MetricReadout key={metric.label} metric={metric} />
              ))}
            </div>
            <div className="metric-grid video-detail-checkpoint-metrics">
              {checkpointVideoMetrics(video).map((metric) => (
                <MetricReadout key={metric.label} metric={metric} />
              ))}
            </div>

            <p className="video-detail-calculation-notice">
              {observationCalculationNotice(video)}
            </p>

            <Section
              title="Observation details"
              description="Published time, statistics snapshots, and database collection timestamps describe different events. This database is not real-time."
            >
              <DefinitionList
                items={[
                  {
                    label: "Video published",
                    value: <Timestamp value={video.published_at} />
                  },
                  {
                    label: "First collected",
                    value: (
                      <Timestamp
                        value={video.first_collected_at}
                        fallback="Collection time unavailable"
                      />
                    )
                  },
                  {
                    label: "Last successfully refreshed",
                    value: (
                      <Timestamp
                        value={video.last_successfully_refreshed_at}
                        fallback="No successful statistics refresh"
                      />
                    )
                  },
                  {
                    label: "Report generation",
                    value: "Not applicable — this detail page is not a generated report"
                  },
                  {
                    label: "Valid observations",
                    value: formatNumber(video.observation_count)
                  },
                  {
                    label: "Stored observation span",
                    value: observationWindow ? (
                      <>
                        <Timestamp value={observationWindow.from} /> to{" "}
                        <Timestamp value={observationWindow.to} /> (
                        {formatIntervalHours(observationWindow.hours)})
                      </>
                    ) : (
                      "No valid observation span is available"
                    )
                  },
                  {
                    label: "Video age bucket",
                    value: sentenceCase(video.age_bucket)
                  },
                  {
                    label: "Arithmetic average — views",
                    value: formatAvailableNumber(observationAverages.views)
                  },
                  {
                    label: "Arithmetic average — likes",
                    value: formatAvailableNumber(observationAverages.likes)
                  },
                  {
                    label: "Arithmetic average — comments",
                    value: formatAvailableNumber(observationAverages.comments)
                  }
                ]}
              />
              <p className="muted video-detail-average-note">
                Arithmetic averages use only the available values in valid stored
                observations; missing values are not replaced with zero.
              </p>
            </Section>

            <Section
              title="Raw observation charts"
              description="Valid source-matching observations only. Missing counts remain missing and no point is fabricated."
            >
              <div className="raw-metric-charts">
                <TimelineChart
                  points={rawMetricTimeline(timeline, "views")}
                  title={`${sourceName} lifetime views`}
                  valueLabel="Lifetime views"
                />
                <TimelineChart
                  points={rawMetricTimeline(timeline, "likes")}
                  title={`${sourceName} lifetime likes`}
                  valueLabel="Lifetime likes"
                />
                <TimelineChart
                  points={rawMetricTimeline(timeline, "comments")}
                  title={`${sourceName} lifetime comments`}
                  valueLabel="Lifetime comments"
                />
              </div>
            </Section>

            {advancedAuthorized ? <>
            <div className="dashboard-grid">
              <Section title="Why performance moved" description="Advanced derived findings remain policy-gated.">
                <DataScope scope="derived" />
                {advancedAuthorized && explanation.length ? (
                  <AnalysisList findings={explanation} />
                ) : (
                  <Notice
                    tone="neutral"
                    title="Advanced metric unavailable because policy authorization has not been recorded."
                  >
                    Recent velocity, relative performance, momentum, and causal
                    explanations are {ADVANCED_METRIC_LOCK_MESSAGE.toLocaleLowerCase()}
                  </Notice>
                )}
              </Section>
              <Section title="Video context" description="Attributed public source metadata.">
                <DefinitionList
                  items={[
                    { label: "Channel", value: video.channel_name },
                    { label: "Duration", value: formatDuration(video.duration_seconds) },
                    {
                      label: "Event type",
                      value:
                        video.event_type_label ?? sentenceCase(video.event_type)
                    },
                    {
                      label: "Event state",
                      value: sentenceCase(video.event_state)
                    },
                    {
                      label: "Type confidence/source",
                      value: sentenceCase(video.event_type_source)
                    },
                    {
                      label: "Type established",
                      value: (
                        <Timestamp
                          value={video.event_type_established_at}
                          fallback="Establishment time unavailable"
                        />
                      )
                    },
                    { label: "Availability", value: sentenceCase(video.availability_status) },
                    {
                      label: "Topic classification",
                      value: advancedAuthorized
                        ? video.topic ?? "Unclassified"
                        : ADVANCED_METRIC_LOCK_MESSAGE
                    }
                  ]}
                />
              </Section>
            </div>

            <Section
              title="Program match"
              description="Deterministic registry matching uses official playlists, exact approved aliases, approved rules, then explicit schedule-window evidence. Fuzzy and semantic matching are not used."
            >
              {programMatch ? (
                <DefinitionList
                  items={[
                    {
                      label: "Matched program",
                      value: programMatch.program_name ?? "Unresolved"
                    },
                    {
                      label: "Match method",
                      value: sentenceCase(programMatch.method)
                    },
                    {
                      label: "Confidence",
                      value: formatPercent(programMatch.confidence)
                    },
                    {
                      label: "Review status",
                      value: sentenceCase(programMatch.review_status)
                    },
                    {
                      label: "Last evaluated",
                      value: <Timestamp value={programMatch.matched_at} />
                    },
                    {
                      label: "Stored evidence",
                      value: JSON.stringify(programMatch.evidence)
                    },
                    {
                      label: "History records",
                      value: formatNumber(programMatch.history.length)
                    },
                    {
                      label: "Reviewer note",
                      value: programMatch.reviewer_note ?? "No manual review note"
                    }
                  ]}
                />
              ) : (
                <Notice tone="neutral" title="Program match not evaluated">
                  This video has no stored deterministic match result yet.
                </Notice>
              )}
              {canEvaluateProgramMatch ? (
                <MutationForm
                  action={evaluateProgramMatch}
                  fields={{ video_id: String(video.id) }}
                  label={programMatch ? "Re-evaluate deterministic match" : "Evaluate deterministic match"}
                />
              ) : null}
              {canCorrectProgramMatch ? (
                <ProgramMatchReviewForm
                  action={correctProgramMatch}
                  videoId={String(video.id)}
                  programs={channelPrograms}
                  currentProgramId={programMatch?.program_id}
                />
              ) : null}
            </Section>

            <Section
              title="Clip or full-program classification"
              description="Only approved playlist and title rules auto-classify. Alias structure, upload timing, and duration are supporting evidence; duration is never used alone."
            >
              {uploadClassification ? (
                <DefinitionList
                  items={[
                    {
                      label: "Classification",
                      value:
                        uploadClassification.classification === "full_program"
                          ? "Full program"
                          : uploadClassification.classification === "clip"
                            ? "Clip / chunk"
                            : sentenceCase(uploadClassification.classification)
                    },
                    {
                      label: "Method",
                      value: sentenceCase(uploadClassification.method)
                    },
                    {
                      label: "Confidence",
                      value: formatPercent(uploadClassification.confidence)
                    },
                    {
                      label: "Review status",
                      value: sentenceCase(uploadClassification.review_status)
                    },
                    {
                      label: "Stored evidence",
                      value: JSON.stringify(uploadClassification.evidence)
                    },
                    {
                      label: "History records",
                      value: formatNumber(uploadClassification.history.length)
                    }
                  ]}
                />
              ) : (
                <Notice tone="neutral" title="Upload classification not evaluated">
                  No stored clip, full-program, unknown, or excluded result exists yet.
                </Notice>
              )}
              {canEvaluateProgramMatch ? (
                <MutationForm
                  action={evaluateUploadClassification}
                  fields={{ video_id: String(video.id) }}
                  label={uploadClassification ? "Re-evaluate upload classification" : "Evaluate upload classification"}
                />
              ) : null}
              {canCorrectProgramMatch ? (
                <UploadClassificationReviewForm
                  action={correctUploadClassification}
                  videoId={String(video.id)}
                  currentClassification={uploadClassification?.classification}
                />
              ) : null}
            </Section>

            {canConfirmEventType &&
            ["livestream", "premiere", "live_event_unconfirmed"].includes(
              video.event_type ?? ""
            ) ? (
              <Section
                title="Administrator event review"
                description="Confirm only from documented editorial evidence; title words and emojis are not definitive proof."
              >
                <EventClassificationForm
                  action={updateEventClassification}
                  videoId={String(video.id)}
                  currentType={video.event_type}
                  currentNote={video.event_type_confirmation_note}
                />
              </Section>
            ) : null}

            <div className="dashboard-grid">
              <Section title="Title analysis" description="Observed structure and similarity; not a causal CTR claim.">
                {advancedAuthorized && (video.title_analysis ?? []).length ? (
                  <AnalysisList findings={video.title_analysis ?? []} />
                ) : (
                  <Notice tone="neutral" title="Advanced analysis locked">
                    {ADVANCED_METRIC_LOCK_MESSAGE}
                  </Notice>
                )}
              </Section>
              <Section title="Thumbnail analysis" description="Internal feature analysis of the attributed source thumbnail.">
                {advancedAuthorized && (video.thumbnail_analysis ?? []).length ? (
                  <AnalysisList findings={video.thumbnail_analysis ?? []} />
                ) : (
                  <Notice tone="neutral" title="Advanced analysis locked">
                    {ADVANCED_METRIC_LOCK_MESSAGE}
                  </Notice>
                )}
              </Section>
            </div>

            <Section
              title="Comparable videos"
              description="Same-channel and topic comparisons matched at similar ages where possible."
            >
              <VideoTable videos={comparables} emptyTitle="No defensible comparable set" />
            </Section>

            <Section
              title="Recommendation opportunities"
              description="Directions constrained by monitored evidence and verified facts."
            >
              {advancedAuthorized &&
              (video.recommendation_opportunities ?? []).length ? (
                <RecommendationList recommendations={video.recommendation_opportunities ?? []} />
              ) : (
                <Notice tone="neutral" title="Advanced recommendations locked">
                  {ADVANCED_METRIC_LOCK_MESSAGE}
                </Notice>
              )}
            </Section>
            </> : (
              <Section title="Video context" description="Raw public source metadata and lifecycle state.">
                <DefinitionList
                  items={[
                    { label: "Channel", value: video.channel_name },
                    { label: "Duration", value: formatDuration(video.duration_seconds) },
                    { label: "Event state", value: sentenceCase(video.event_state) },
                    { label: "Availability", value: sentenceCase(video.availability_status) }
                  ]}
                />
              </Section>
            )}

            <Section title="Editorial notes" description="Human context remains separate from collected and derived data.">
              <DataScope scope="manual" />
              <div className="editorial-notes-workspace">
                {canManageEditorialNotes ? (
                  <EditorialNoteForm
                    action={createEditorialNote}
                    videoId={String(video.id)}
                  />
                ) : (
                  <Notice tone="neutral" title="Editorial notes are read-only">
                    This session can review recorded notes. An analyst, editor,
                    or administrator can add notes and update their completion.
                  </Notice>
                )}
                <EditorialNotes
                  notes={video.editorial_notes ?? []}
                  canManage={canManageEditorialNotes}
                  videoId={String(video.id)}
                />
              </div>
            </Section>

            {video.limitations?.length ? (
              <Notice tone="neutral" title="Limitations">
                <ul>{video.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}</ul>
              </Notice>
            ) : null}
          </>
        );
      }}
    </ResourceBoundary>
  );
}

function currentVideoMetrics(video: VideoDetail): MetricValue[] {
  const sourceName = videoSourceName(video);
  const scope = videoDataScope(video);
  const countLimitation =
    scope === "public"
      ? "Public counts do not expose competitor impressions, CTR, retention, or watch time."
      : scope === "synthetic"
        ? "Synthetic counts are demonstrations and must not inform live editorial decisions."
        : scope === "manual"
          ? "Manual observations depend on the accuracy and timing of the imported record."
          : "Authorized first-party counts remain separate from competitor public data.";
  const observedProvenance = {
    source: sourceName,
    observation_window: "Latest valid snapshot",
    last_updated:
      video.last_successfully_refreshed_at ??
      video.provenance?.last_updated ??
      video.freshness?.observed_at,
    limitation: countLimitation
  };
  const publicSource = scope === "public";
  return [
    {
      label: "Current lifetime views",
      value: formatAvailableNumber(video.views),
      provenance: {
        ...observedProvenance,
        definition: publicSource
          ? "Latest publicly available lifetime view count reported by YouTube."
          : "Latest valid lifetime view count in this source's stored observations."
      }
    },
    {
      label: "Current lifetime likes",
      value: formatAvailableNumber(video.likes),
      provenance: {
        ...observedProvenance,
        definition: publicSource
          ? "Latest publicly available lifetime like count reported by YouTube."
          : "Latest valid lifetime like count in this source's stored observations."
      }
    },
    {
      label: "Current lifetime comments",
      value: formatAvailableNumber(video.comments),
      provenance: {
        ...observedProvenance,
        definition: publicSource
          ? "Latest publicly available lifetime comment count reported by YouTube."
          : "Latest valid lifetime comment count in this source's stored observations."
      }
    },
    {
      label: "Valid observations",
      value: formatAvailableNumber(video.observation_count),
      provenance: {
        source: sourceName,
        observation_window: "Stored history through the latest valid snapshot",
        last_updated: observedProvenance.last_updated,
        definition:
          "Number of valid canonical public snapshots stored for this video.",
        limitation: "Invalid observations are excluded."
      }
    }
  ];
}

function changeVideoMetrics(video: VideoDetail): MetricValue[] {
  const sourceName = videoSourceName(video);
  const definitions = [
    {
      key: "recent_pace_15m",
      label: "Recent pace — 15m",
      definition:
        "Short-term launch signal calculated from stored observations nearest a 15-minute window.",
      rate: true
    },
    {
      key: "sustained_pace_1h",
      label: "Sustained pace — rolling 1h",
      definition:
        "View-count change per hour from stored observations nearest a one-hour window; intervals under 30 minutes are not extrapolated.",
      rate: true
    },
    {
      key: "views_gained_6h",
      label: "Views gained — rolling 6h",
      definition:
        "Raw view-count change from stored observations nearest a six-hour window.",
      rate: false
    },
    {
      key: "views_gained_24h",
      label: "Views gained — rolling 24h",
      definition:
        "Raw view-count change from stored observations nearest a 24-hour window.",
      rate: false
    }
  ] as const;
  return definitions.map(({ key, label, definition, rate }) => {
    const metric = video.observation_metrics?.[key];
    return {
      label,
      value: formatObservationMetric(metric?.value, metric, rate),
      provenance: {
        source: sourceName,
        observation_window: metricWindowLabel(metric),
        last_updated:
          video.last_successfully_refreshed_at ??
          video.provenance?.last_updated ??
          video.freshness?.observed_at,
        definition,
        limitation: `${observationCalculationNotice(video)} ${metricStatusExplanation(metric)}`
      }
    };
  });
}

function checkpointVideoMetrics(video: VideoDetail): MetricValue[] {
  const sourceName = videoSourceName(video);
  return (["6h", "12h", "24h", "48h"] as const).map((key) => {
    const checkpoint = video.view_checkpoints?.[key];
    return {
      label: `Views at approximately ${key}`,
      value:
        checkpoint?.value === null || checkpoint?.value === undefined
          ? "Not observed"
          : `${formatNumber(checkpoint.value)}${
              checkpoint.provisional ? " · provisional" : ""
            }`,
      provenance: {
        source: sourceName,
        observation_window: checkpoint?.observed_at
          ? `Observed ${checkpoint.observed_at}`
          : `No observation within the ${formatIntervalHours(
              (checkpoint?.tolerance_seconds ?? 0) / 3600
            )} tolerance`,
        last_updated: checkpoint?.observed_at ?? video.last_successfully_refreshed_at,
        definition: `Stored lifetime view count nearest the ${key} publication-age checkpoint. No value is interpolated.`,
        limitation: observationCalculationNotice(video)
      }
    };
  });
}

function formatAvailableNumber(value: number | null | undefined): string {
  return value === null || value === undefined || !Number.isFinite(value)
    ? "Not reported"
    : formatNumber(value);
}

function formatSignedNumber(value: number, maximumFractionDigits = 0): string {
  return new Intl.NumberFormat("en", {
    signDisplay: "exceptZero",
    maximumFractionDigits
  }).format(value);
}

function formatObservationMetric(
  value: number | null | undefined,
  metric: ObservationWindowMetric | undefined,
  rate: boolean
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return metric?.status === "provisional" ? "Not measurable · provisional" : "Not measured";
  }
  return `${formatSignedNumber(value, rate ? 1 : 0)}${rate ? "/h" : ""}${
    metric?.source_correction || value < 0 ? " · source correction" : ""
  }${metric?.provisional ? " · provisional" : ""}`;
}

function metricWindowLabel(metric: ObservationWindowMetric | undefined): string {
  if (!metric?.from || !metric.to) return "Required observation window unavailable";
  return `${metric.from} to ${metric.to} (${formatIntervalHours(
    (metric.actual_seconds ?? 0) / 3600
  )})`;
}

function metricStatusExplanation(metric: ObservationWindowMetric | undefined): string {
  if (!metric) return "No stored observations are available for this window.";
  if (metric.reason) return metric.reason;
  if (metric.source_correction) {
    return "The raw count decreased and is labelled as a source correction.";
  }
  if (metric.provisional) {
    return "The closest stored interval is outside the preferred target tolerance.";
  }
  return "The stored interval is within the preferred target tolerance.";
}

function formatIntervalHours(hours: number | null | undefined): string {
  if (hours === null || hours === undefined || !Number.isFinite(hours)) {
    return "duration unavailable";
  }
  return `${new Intl.NumberFormat("en", {
    maximumFractionDigits: 2
  }).format(hours)} ${hours === 1 ? "hour" : "hours"}`;
}

function observationCalculationNotice(video: VideoDetail): string {
  if (video.public_observations?.calculation_notice) {
    return video.public_observations.calculation_notice;
  }
  switch (videoDataScope(video)) {
    case "synthetic":
      return "Calculated from stored synthetic demo observations. Not a YouTube-provided metric.";
    case "manual":
      return "Calculated from stored manual observations. Not a YouTube-provided metric.";
    case "owned":
      return "Calculated from stored authorized analytics observations. Not a YouTube-provided metric.";
    default:
      return PUBLIC_OBSERVATION_NOTICE;
  }
}

function videoDataScope(
  video: VideoDetail
): "public" | "owned" | "manual" | "synthetic" {
  const source = (video.provenance?.source ?? "").toLowerCase();
  if (source.includes("demo") || source.includes("synthetic")) return "synthetic";
  if (source.includes("manual")) return "manual";
  if (source.includes("authorized") || source.includes("gnn_owned")) return "owned";
  return "public";
}

function videoSourceName(video: VideoDetail): string {
  const labels = {
    public: "YouTube Public Data API",
    owned: "Workspace authorized YouTube Analytics",
    manual: "Manual Import",
    synthetic: "Synthetic Demo Data"
  };
  return labels[videoDataScope(video)];
}

function EditorialNotes({
  notes,
  canManage,
  videoId
}: {
  notes: EditorialNote[];
  canManage: boolean;
  videoId: string;
}) {
  if (!notes.length) {
    return (
      <p className="muted">
        {canManage
          ? "No notes have been recorded yet. Add the first editorial note above."
          : "No analyst or editor notes have been recorded. There is nothing to review yet."}
      </p>
    );
  }
  return (
    <ol className="note-list">
      {notes.map((note) => (
        <li key={note.id}>
          <div className="note-list__heading">
            <strong>{note.author.name}</strong>
            <StateTag state={note.completion_state}>
              {note.completion_state === "completed" ? "Completed" : "Open"}
            </StateTag>
          </div>
          <p>{note.note}</p>
          <div className="note-list__meta">
            <span>
              Added <Timestamp value={note.created_at} />
            </span>
            {note.action_owner ? (
              <span>Owner {note.action_owner.name}</span>
            ) : (
              <span>No action owner</span>
            )}
            <Deadline value={note.deadline} />
          </div>
          {canManage ? (
            <MutationForm
              action={updateEditorialNote}
              fields={{
                video_id: videoId,
                note_id: String(note.id),
                completed:
                  note.completion_state === "completed" ? "false" : "true"
              }}
              label={
                note.completion_state === "completed"
                  ? "Reopen note"
                  : "Mark complete"
              }
              tone="quiet"
              icon={note.completion_state === "completed" ? undefined : "check"}
            />
          ) : null}
        </li>
      ))}
    </ol>
  );
}
