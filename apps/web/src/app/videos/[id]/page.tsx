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
  TrendPoint,
  Video,
  VideoDetail
} from "@/lib/types";
import {
  formatDuration,
  formatNumber,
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
  createEditorialNote,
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
  MutationForm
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
  const [
    videoResult,
    timelineResult,
    comparablesResult,
    explanationResult,
    userResult,
    settingsResult
  ] =
    await Promise.all([
      apiGet<VideoDetail>(`/videos/${encodedId}`),
      apiGet<TrendPoint[]>(`/videos/${encodedId}/timeline`),
      apiGet<ApiCollection<Video> | Video[]>(`/videos/${encodedId}/comparables`),
      apiGet<{ findings?: AnalysisFinding[] } | AnalysisFinding[]>(
        `/videos/${encodedId}/explanation`
      ),
      apiGet<AuthenticatedUser>("/auth/me"),
      apiGet<AppSettings>("/settings")
    ]);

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
          ["analyst", "editor", "administrator"].includes(
            userResult.data.role
          );
        const canConfirmEventType =
          userResult.ok && userResult.data.role === "administrator";
        const advancedAuthorized =
          settingsResult.ok &&
          settingsResult.data.compliance?.runtime_policy_authorized === true &&
          settingsResult.data.compliance?.advanced_derived_metrics_enabled === true;
        const interval = video.observation_interval;
        const sourceCorrections =
          video.public_observations?.source_corrections ?? {};
        const hasSourceCorrection = Object.values(sourceCorrections).some(Boolean);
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
                eyebrow={`${video.channel_name} · ${
                  video.event_type_label ?? sentenceCase(video.format)
                }`}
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

            {video.event_type_review_required ? (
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
                    label: "Calculation interval",
                    value: interval ? (
                      <>
                        <Timestamp value={interval.from} /> to{" "}
                        <Timestamp value={interval.to} /> (
                        {formatIntervalHours(interval.hours)})
                      </>
                    ) : (
                      "Not available until two valid observations exist"
                    )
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
  const intervalLabel = formatObservationWindow(video);
  const corrections = video.public_observations?.source_corrections ?? {};
  const provenance = {
    source: sourceName,
    observation_window: intervalLabel,
    last_updated:
      video.last_successfully_refreshed_at ??
      video.provenance?.last_updated ??
      video.freshness?.observed_at,
    limitation: observationCalculationNotice(video)
  };
  return [
    {
      label: "Views gained",
      value: formatRawChange(video.views_gained, corrections.views),
      provenance: {
        ...provenance,
        definition:
          "Difference between two stored public observations. This may include source corrections made by YouTube."
      }
    },
    {
      label: "Likes change",
      value: formatRawChange(video.likes_change, corrections.likes),
      provenance: {
        ...provenance,
        definition:
          "Raw like-count difference between the latest two valid stored public observations."
      }
    },
    {
      label: "Comments change",
      value: formatRawChange(video.comments_change, corrections.comments),
      provenance: {
        ...provenance,
        definition:
          "Raw comment-count difference between the latest two valid stored public observations."
      }
    },
    {
      label: "Average views/hour",
      value:
        video.average_views_per_hour === null ||
        video.average_views_per_hour === undefined
          ? "Not measurable"
          : `${formatSignedNumber(video.average_views_per_hour, 1)}/h${
              corrections.views ? " · source correction" : ""
            }`,
      provenance: {
        ...provenance,
        definition:
          "Average view-count change divided by the time between two observations."
      }
    }
  ];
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

function formatRawChange(
  value: number | null | undefined,
  sourceCorrection?: boolean
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "Not measurable";
  }
  return `${formatSignedNumber(value)}${
    sourceCorrection || value < 0 ? " · source correction" : ""
  }`;
}

function formatIntervalHours(hours: number | null | undefined): string {
  if (hours === null || hours === undefined || !Number.isFinite(hours)) {
    return "duration unavailable";
  }
  return `${new Intl.NumberFormat("en", {
    maximumFractionDigits: 2
  }).format(hours)} ${hours === 1 ? "hour" : "hours"}`;
}

function formatObservationWindow(video: VideoDetail): string {
  const interval = video.observation_interval;
  if (!interval?.from || !interval.to) {
    return "Two valid observations required";
  }
  return `${interval.from} to ${interval.to} (${formatIntervalHours(
    interval.hours
  )})`;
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
    owned: "GNN Authorized Analytics",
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
