import type {
  Alert,
  AnalysisFinding,
  ChannelDetail,
  CollectionStatus,
  Development,
  EditorialNote,
  Freshness,
  Opportunity,
  Provenance,
  Recommendation,
  ReportDetail,
  ServiceHealth,
  SystemStatus,
  TodayDashboard,
  TodayDashboardV2,
  Topic,
  TrendPoint,
  VideoDetail
} from "@/lib/types";

type RecordValue = Record<string, unknown>;

function record(value: unknown): RecordValue {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as RecordValue)
    : {};
}

function text(value: unknown): string | undefined {
  return typeof value === "string" && value.length > 0 ? value : undefined;
}

function publicThumbnail(source: RecordValue, value: string | null): string | null {
  const synthetic =
    boolean(source.synthetic) === true ||
    text(source.source) === "Synthetic Demo Data" ||
    text(source.raw_provenance) === "Synthetic Demo Data";
  return synthetic ? "/demo-thumbnail.svg" : value;
}

function number(value: unknown): number | undefined {
  return typeof value === "number" && Number.isFinite(value) ? value : undefined;
}

function boolean(value: unknown): boolean | undefined {
  return typeof value === "boolean" ? value : undefined;
}

function list(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}

function display(value: unknown): string {
  const source = text(value) ?? "unknown";
  return source.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function observationMetric(value: unknown) {
  const source = record(value);
  return {
    value: number(source.value) ?? null,
    status: text(source.status) ?? "unavailable",
    provisional: boolean(source.provisional) ?? false,
    source_correction: boolean(source.source_correction) ?? false,
    target_seconds: number(source.target_seconds) ?? null,
    actual_seconds: number(source.actual_seconds) ?? null,
    from: text(source.from) ?? null,
    to: text(source.to) ?? null,
    raw_change: number(source.raw_change) ?? null,
    reason: text(source.reason) ?? null
  };
}

function viewCheckpoint(value: unknown) {
  const source = record(value);
  return {
    value: number(source.value) ?? null,
    status: text(source.status) ?? "unavailable",
    provisional: boolean(source.provisional) ?? false,
    observed_at: text(source.observed_at) ?? null,
    target_at: text(source.target_at) ?? null,
    target_age_seconds: number(source.target_age_seconds) ?? null,
    actual_age_seconds: number(source.actual_age_seconds) ?? null,
    deviation_seconds: number(source.deviation_seconds) ?? null,
    tolerance_seconds: number(source.tolerance_seconds) ?? null,
    reason: text(source.reason) ?? null
  };
}

function detail(value: unknown): string | undefined {
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  if (Array.isArray(value)) return value.map(detail).filter(Boolean).join(", ") || undefined;
  if (value && typeof value === "object") {
    return Object.entries(value)
      .map(([key, item]) => `${display(key)}: ${detail(item) ?? "not supplied"}`)
      .join("; ");
  }
  return undefined;
}

function freshness(value: unknown, fallback?: RecordValue): Freshness {
  const source = record(value);
  const rawState =
    text(source.state) ??
    text(source.status) ??
    text(fallback?.freshness_status) ??
    "unknown";
  const states: Record<string, Freshness["state"]> = {
    fresh: "fresh",
    delayed: "delayed",
    degraded: "delayed",
    stale: "stale",
    never_collected: "unknown",
    unknown: "unknown"
  };
  return {
    state: states[rawState] ?? "unknown",
    observed_at:
      text(source.observed_at) ??
      text(source.last_updated) ??
      text(fallback?.last_successfully_refreshed_at) ??
      text(fallback?.last_successfully_refreshed) ??
      null,
    age_seconds: number(source.age_seconds) ?? null,
    coverage_percent: number(source.coverage_percent) ?? null,
    message: text(source.message) ?? null
  };
}

function provenance(value: unknown, fallback?: RecordValue): Provenance {
  const source = record(value);
  return {
    source:
      text(source.source) ??
      text(fallback?.provenance) ??
      "Source metadata unavailable",
    observation_window: text(source.observation_window) ?? null,
    last_updated:
      text(source.last_updated) ??
      text(fallback?.last_metadata_refresh_at) ??
      text(fallback?.updated_at) ??
      null,
    sample_size: number(source.sample_size) ?? null,
    confidence: text(source.confidence) ?? number(source.confidence) ?? null,
    limitation: text(source.limitation) ?? null,
    definition: text(source.definition) ?? null,
    model_version: text(source.model_version) ?? null,
    estimated: boolean(source.estimated)
  };
}

function thumbnail(value: unknown): string | undefined {
  if (typeof value === "string") return value;
  const source = record(value);
  for (const key of ["maxres", "standard", "high", "medium", "default"]) {
    const candidate = source[key];
    if (typeof candidate === "string") return candidate;
    const url = text(record(candidate).url);
    if (url) return url;
  }
  return text(source.url);
}

function adaptCollection(
  payload: unknown,
  adaptItem: (item: unknown) => unknown
): unknown {
  if (Array.isArray(payload)) return payload.map(adaptItem);
  const source = record(payload);
  if (Array.isArray(source.items)) {
    return { ...source, items: source.items.map(adaptItem) };
  }
  return payload;
}

function adaptChannel(value: unknown): ChannelDetail {
  const source = record(value);
  const rawBestVideo = record(source.best_video);
  const adaptedBestVideo = Object.keys(rawBestVideo).length
    ? adaptVideo({
        ...rawBestVideo,
        synthetic: boolean(rawBestVideo.synthetic) ?? boolean(source.synthetic)
      })
    : null;
  const rawFreshness = source.freshness ?? {
    state: source.freshness_status,
    observed_at: source.last_successfully_refreshed_at
  };
  return {
    ...source,
    id: (text(source.id) ?? number(source.id) ?? text(source.channel_id) ?? "unknown") as string,
    youtube_channel_id: text(source.youtube_channel_id) ?? null,
    name: text(source.name) ?? text(source.channel_name) ?? "Unnamed monitored channel",
    handle: text(source.handle) ?? null,
    thumbnail_url: text(source.thumbnail_url) ?? null,
    is_owned: boolean(source.is_owned) ?? text(source.kind) === "owned",
    priority_tier: text(source.priority_tier) ?? text(source.priority) ?? null,
    active: boolean(source.active) ?? boolean(source.is_active),
    upload_count: number(source.upload_count) ?? number(source.video_count) ?? null,
    latest_sampled_views: number(source.latest_sampled_views) ?? null,
    report_period_views:
      number(source.report_period_views) ?? number(source.observed_views) ?? null,
    median_relative_performance: number(source.median_relative_performance) ?? null,
    largest_acceleration: number(source.largest_acceleration) ?? null,
    strongest_topic: text(source.strongest_topic) ?? null,
    cadence: text(source.cadence) ?? null,
    period_change: number(source.period_change) ?? null,
    momentum: text(source.momentum) ?? null,
    freshness: freshness(rawFreshness, source),
    best_video: adaptedBestVideo
      ? {
          id: adaptedBestVideo.id,
          title: adaptedBestVideo.title,
          thumbnail_url: adaptedBestVideo.thumbnail_url
        }
      : null,
    description: text(source.description) ?? null,
    youtube_url: text(source.youtube_url) ?? null,
    subscriber_count: number(source.subscriber_count) ?? null,
    total_view_count: number(source.total_view_count) ?? null,
    total_video_count: number(source.total_video_count) ?? number(source.video_count) ?? null,
    first_seen: text(source.first_seen) ?? text(source.created_at) ?? null,
    last_successfully_refreshed:
      text(source.last_successfully_refreshed) ??
      text(source.last_successfully_refreshed_at) ??
      null,
    performance_timeline: list(source.performance_timeline).map(adaptTrend),
    recurring_topics: list(source.recurring_topics).map(adaptTopic),
    title_patterns: list(source.title_patterns) as ChannelDetail["title_patterns"],
    thumbnail_patterns: list(source.thumbnail_patterns) as ChannelDetail["thumbnail_patterns"],
    strong_publication_windows: list(
      source.strong_publication_windows
    ) as ChannelDetail["strong_publication_windows"],
    recent_winners: list(source.recent_winners).map(adaptVideo),
    recent_losers: list(source.recent_losers).map(adaptVideo),
    limitations: list(source.limitations).flatMap((item) => (text(item) ? [text(item)!] : []))
  };
}

function adaptTrend(value: unknown): TrendPoint {
  const source = record(value);
  return {
    timestamp:
      text(source.timestamp) ?? text(source.observed_at) ?? text(source.calculated_at) ?? "",
    value:
      number(source.value) ??
      number(source.view_count) ??
      number(source.views) ??
      null,
    ...("views" in source || "view_count" in source
      ? { views: number(source.views) ?? number(source.view_count) ?? null }
      : {}),
    ...("likes" in source || "like_count" in source
      ? { likes: number(source.likes) ?? number(source.like_count) ?? null }
      : {}),
    ...("comments" in source || "comment_count" in source
      ? {
          comments:
            number(source.comments) ?? number(source.comment_count) ?? null
        }
      : {}),
    baseline: number(source.baseline) ?? number(source.expected_views) ?? null,
    lower_bound: number(source.lower_bound) ?? null,
    upper_bound: number(source.upper_bound) ?? null,
    estimated: boolean(source.estimated)
  };
}

function adaptVideo(value: unknown): VideoDetail {
  const outer = record(value);
  const source = Object.keys(record(outer.video)).length ? { ...record(outer.video), metric: outer.metric } : outer;
  const metric = record(source.metric);
  const publicObservations = record(source.public_observations);
  const observationCurrent = record(publicObservations.current);
  const observationChanges = record(publicObservations.changes);
  const observationInterval = record(
    publicObservations.interval ?? source.observation_interval
  );
  const observationWindow = record(
    publicObservations.observation_window ?? source.observation_window
  );
  const observationMetricsSource = record(
    publicObservations.metrics ?? source.observation_metrics
  );
  const checkpointsSource = record(
    publicObservations.checkpoints ?? source.view_checkpoints
  );
  const observationMetrics = Object.fromEntries(
    Object.entries(observationMetricsSource).map(([key, value]) => [
      key,
      observationMetric(value)
    ])
  );
  const viewCheckpoints = Object.fromEntries(
    Object.entries(checkpointsSource).map(([key, value]) => [
      key,
      viewCheckpoint(value)
    ])
  );
  const sourceCorrections = record(publicObservations.source_corrections);
  const ageHours = number(metric.video_age_hours);
  return {
    ...source,
    id: (text(source.id) ?? number(source.id) ?? text(source.video_id) ?? "unknown") as string,
    youtube_video_id: text(source.youtube_video_id) ?? null,
    title: text(source.title) ?? "Untitled monitored video",
    description: text(source.description) ?? null,
    channel_id: (text(source.channel_id) ?? number(source.channel_id) ?? null) as string | null,
    channel_name:
      text(source.channel_name) ?? text(record(source.channel).name) ?? "Monitored channel",
    youtube_url: text(source.youtube_url) ?? null,
    thumbnail_url: publicThumbnail(
      source,
      text(source.thumbnail_url) ?? thumbnail(source.thumbnails) ?? null
    ),
    published_at: text(source.published_at) ?? null,
    age_seconds:
      number(source.age_seconds) ?? (ageHours === undefined ? null : ageHours * 3600),
    age_bucket:
      text(source.age_bucket) ?? text(publicObservations.video_age_bucket) ?? null,
    views: number(source.views) ?? number(source.view_count) ?? null,
    likes: number(source.likes) ?? number(source.like_count) ?? null,
    comments: number(source.comments) ?? number(source.comment_count) ?? null,
    views_gained:
      number(source.views_gained) ?? number(observationChanges.views) ?? null,
    likes_change:
      number(source.likes_change) ?? number(observationChanges.likes) ?? null,
    comments_change:
      number(source.comments_change) ?? number(observationChanges.comments) ?? null,
    recent_pace_15m:
      number(source.recent_pace_15m) ?? observationMetrics.recent_pace_15m?.value ?? null,
    sustained_pace_1h:
      number(source.sustained_pace_1h) ?? observationMetrics.sustained_pace_1h?.value ?? null,
    views_gained_6h:
      number(source.views_gained_6h) ?? observationMetrics.views_gained_6h?.value ?? null,
    views_gained_24h:
      number(source.views_gained_24h) ?? observationMetrics.views_gained_24h?.value ?? null,
    views_at_6h: number(source.views_at_6h) ?? viewCheckpoints["6h"]?.value ?? null,
    views_at_12h: number(source.views_at_12h) ?? viewCheckpoints["12h"]?.value ?? null,
    views_at_24h: number(source.views_at_24h) ?? viewCheckpoints["24h"]?.value ?? null,
    views_at_48h: number(source.views_at_48h) ?? viewCheckpoints["48h"]?.value ?? null,
    observation_metrics: observationMetrics,
    view_checkpoints: viewCheckpoints,
    observation_window: Object.keys(observationWindow).length
      ? {
          from: text(observationWindow.from) ?? null,
          to: text(observationWindow.to) ?? null,
          seconds: number(observationWindow.seconds) ?? null,
          hours: number(observationWindow.hours) ?? null
        }
      : null,
    observation_count:
      number(source.observation_count) ??
      number(publicObservations.observation_count) ??
      null,
    observation_state:
      text(source.observation_state) ?? text(publicObservations.state) ?? null,
    first_collected_at: text(source.first_collected_at) ?? null,
    last_successfully_refreshed_at:
      text(source.last_successfully_refreshed_at) ?? null,
    observation_interval: Object.keys(observationInterval).length
      ? {
          from: text(observationInterval.from) ?? null,
          to: text(observationInterval.to) ?? null,
          hours: number(observationInterval.hours) ?? null
        }
      : null,
    public_observations: Object.keys(publicObservations).length
      ? {
          state: text(publicObservations.state) ?? null,
          message: text(publicObservations.message) ?? null,
          observation_count: number(publicObservations.observation_count) ?? null,
          observations_used: number(publicObservations.observations_used) ?? null,
          current: {
            views: number(observationCurrent.views) ?? null,
            likes: number(observationCurrent.likes) ?? null,
            comments: number(observationCurrent.comments) ?? null
          },
          changes: {
            views: number(observationChanges.views) ?? null,
            likes: number(observationChanges.likes) ?? null,
            comments: number(observationChanges.comments) ?? null
          },
          metrics: observationMetrics,
          checkpoints: viewCheckpoints,
          video_age_seconds: number(publicObservations.video_age_seconds) ?? null,
          video_age_bucket: text(publicObservations.video_age_bucket) ?? null,
          observation_window: Object.keys(observationWindow).length
            ? {
                from: text(observationWindow.from) ?? null,
                to: text(observationWindow.to) ?? null,
                seconds: number(observationWindow.seconds) ?? null,
                hours: number(observationWindow.hours) ?? null
              }
            : null,
          interval: {
            from: text(observationInterval.from) ?? null,
            to: text(observationInterval.to) ?? null,
            hours: number(observationInterval.hours) ?? null
          },
          classifications: record(publicObservations.classifications) as Record<
            string,
            string | boolean | null
          >,
          change_classification: record(
            publicObservations.change_classification
          ) as Record<string, string | null>,
          source: text(publicObservations.source) ?? null,
          decrease_semantics: text(publicObservations.decrease_semantics) ?? null,
          calculation_notice: text(publicObservations.calculation_notice) ?? null,
          source_corrections: {
            views: boolean(sourceCorrections.views),
            likes: boolean(sourceCorrections.likes),
            comments: boolean(sourceCorrections.comments)
          }
        }
      : null,
    recent_velocity:
      number(source.recent_velocity) ?? number(metric.recent_view_velocity) ?? null,
    acceleration:
      number(source.acceleration) ?? number(metric.view_acceleration) ?? null,
    relative_performance:
      number(source.relative_performance) ??
      number(metric.actual_vs_expected_ratio) ??
      null,
    performance_percentile:
      number(source.performance_percentile) ??
      number(metric.performance_percentile) ??
      null,
    momentum:
      text(source.momentum) ?? text(metric.momentum_status) ?? "insufficient_data",
    topic: text(source.topic) ?? null,
    topic_id: (text(source.topic_id) ?? number(source.topic_id) ?? null) as string | null,
    duration_seconds: number(source.duration_seconds) ?? null,
    format: text(source.format) ?? text(source.video_type) ?? null,
    live_status: text(source.live_status) ?? null,
    event_type: text(source.event_type) ?? text(source.video_type) ?? null,
    event_state: text(source.event_state) ?? "not_applicable",
    event_type_source: text(source.event_type_source) ?? "unconfirmed",
    event_type_label: text(source.event_type_label) ?? null,
    event_type_review_required:
      boolean(source.event_type_review_required) ?? false,
    event_type_established_at: text(source.event_type_established_at) ?? null,
    event_type_confirmed_by_id: (text(source.event_type_confirmed_by_id) ??
      null) as string | null,
    event_type_confirmed_at: text(source.event_type_confirmed_at) ?? null,
    event_type_confirmation_note:
      text(source.event_type_confirmation_note) ?? null,
    availability_status: text(source.availability_status) ?? null,
    freshness: freshness(source.freshness, {
      last_successfully_refreshed_at:
        source.last_metadata_refresh_at ?? source.updated_at,
      freshness_status: source.freshness_status
    }),
    provenance: provenance(
      Object.keys(record(source.provenance_detail)).length
        ? source.provenance_detail
        : source.provenance,
      { ...source, provenance: source.raw_provenance }
    ),
    timeline: list(source.timeline).map(adaptTrend),
    comparables: list(source.comparables).map(adaptVideo),
    title_analysis: list(source.title_analysis).map(adaptFinding),
    thumbnail_analysis: list(source.thumbnail_analysis).map(adaptFinding),
    performance_explanation: list(source.performance_explanation).map(adaptFinding),
    model_explanation: list(source.model_explanation).map(adaptFinding),
    editorial_notes: list(source.editorial_notes).map(adaptEditorialNote),
    recommendation_opportunities: list(source.recommendation_opportunities).map(
      adaptRecommendation
    ),
    limitations: list(source.limitations).flatMap((item) => (text(item) ? [text(item)!] : []))
  };
}

function adaptEditorialNote(value: unknown): EditorialNote {
  const source = record(value);
  const authorSource = record(source.author);
  const ownerSource = record(source.action_owner);
  const authorName =
    text(authorSource.name) ??
    text(source.author_name) ??
    (typeof source.author === "string" ? source.author : null) ??
    "Unknown user";
  const completedAt = text(source.completed_at) ?? null;
  return {
    id: (text(source.id) ?? number(source.id) ?? "unknown") as string,
    video_id: (text(source.video_id) ?? text(source.object_id) ?? null) as string | null,
    author: {
      id: (text(authorSource.id) ?? text(source.author_user_id) ?? "unknown") as string,
      name: authorName
    },
    note: text(source.note) ?? "",
    mentioned_user_ids: list(source.mentioned_user_ids).flatMap((item) => {
      const identifier = text(item) ?? number(item);
      return identifier === undefined ? [] : [identifier];
    }),
    action_owner: Object.keys(ownerSource).length
      ? {
          id: (text(ownerSource.id) ?? "unknown") as string,
          name: text(ownerSource.name) ?? "Unknown user"
        }
      : null,
    created_at: text(source.created_at) ?? null,
    updated_at: text(source.updated_at) ?? null,
    deadline: text(source.deadline) ?? null,
    completed_at: completedAt,
    completion_state:
      text(source.completion_state) ?? (completedAt ? "completed" : "open")
  };
}

function adaptFinding(value: unknown): AnalysisFinding {
  const source = record(value);
  return {
    label: text(source.label) ?? text(source.name) ?? "Analytical finding",
    finding:
      text(source.finding) ??
      text(source.detail) ??
      text(source.reason) ??
      detail(source.explanation) ??
      "No explanatory text supplied.",
    contribution: number(source.contribution) ?? null,
    confidence: text(source.confidence) ?? number(source.confidence) ?? null,
    limitation: text(source.limitation) ?? null
  };
}

function adaptTopic(value: unknown): Topic {
  const source = record(value);
  return {
    ...source,
    id: (text(source.id) ?? number(source.id) ?? text(source.topic_id) ?? "unknown") as string,
    label:
      text(source.label) ??
      text(source.canonical_label) ??
      text(source.topic) ??
      "Unlabelled topic",
    state: text(source.state) ?? null,
    first_seen: text(source.first_seen) ?? text(source.active_from) ?? null,
    covering_channels: number(source.covering_channels) ?? null,
    monitored_attention: number(source.monitored_attention) ?? null,
    saturation: number(source.saturation) ?? null,
    top_angle: text(source.top_angle) ?? null,
    gnn_coverage_status: text(source.gnn_coverage_status) ?? null,
    available_gap: text(source.available_gap) ?? null,
    useful_until: text(source.useful_until) ?? text(source.active_until) ?? null,
    relative_performance: number(source.relative_performance) ?? null,
    timeline: list(source.timeline).map(adaptTrend),
    provenance: source.provenance ? provenance(source.provenance, source) : null
  };
}

function evidenceItems(value: unknown): Recommendation["evidence"] {
  if (Array.isArray(value)) {
    return value.map((item, index) => {
      const source = record(item);
      return {
        label: text(source.label) ?? `Evidence ${index + 1}`,
        value: text(source.value) ?? number(source.value) ?? null,
        detail: text(source.detail) ?? detail(item) ?? null,
        source: text(source.source) ?? null
      };
    });
  }
  return Object.entries(record(value)).map(([key, item]) => ({
    label: display(key),
    detail: detail(item) ?? null,
    source: "Recommendation evidence payload"
  }));
}

function adaptRecommendation(value: unknown): Recommendation {
  const source = record(value);
  const action = text(source.suggested_action) ?? text(source.action);
  return {
    ...source,
    id: (text(source.id) ?? number(source.id) ?? text(source.recommendation_id) ?? "unknown") as string,
    type: text(source.type) ?? text(source.recommendation_type) ?? null,
    topic: text(source.topic) ?? text(source.topic_id) ?? null,
    title: text(source.title) ?? action ?? "Recommendation awaiting detail",
    what_is_happening: text(source.what_is_happening) ?? null,
    why_it_matters: text(source.why_it_matters) ?? null,
    suggested_action: action ?? null,
    suggested_execution: text(source.suggested_execution) ?? null,
    suggested_titles: list(source.suggested_titles) as Recommendation["suggested_titles"],
    thumbnail_direction: text(source.thumbnail_direction) ?? null,
    format_recommendation: text(source.format_recommendation) ?? null,
    publication_window:
      text(source.publication_window) ??
      text(source.suggested_publication_window) ??
      null,
    generated_at: text(source.generated_at) ?? null,
    valid_until: text(source.valid_until) ?? text(source.deadline) ?? null,
    confidence: text(source.confidence) ?? number(source.confidence) ?? null,
    expected_range: text(source.expected_range) ?? null,
    risks: list(source.risks).flatMap((item) => (text(item) ? [text(item)!] : [])),
    limitations: list(source.limitations).flatMap((item) => (text(item) ? [text(item)!] : [])),
    evidence: evidenceItems(source.evidence ?? source.evidence_sample),
    success_measurement: text(source.success_measurement) ?? null,
    status: text(source.status) ?? null,
    priority: text(source.priority) ?? null,
    assigned_user:
      text(source.assigned_user) ?? text(source.assigned_user_id) ?? null,
    deadline: text(source.deadline) ?? text(source.valid_until) ?? null,
    linked_video_id:
      (text(source.linked_video_id) ?? number(source.linked_video_id) ?? null) as string | null
  };
}

function adaptAlert(value: unknown): Alert {
  const source = record(value);
  const resolved = text(source.resolved_at);
  const acknowledged = text(source.acknowledged_at);
  return {
    ...source,
    id: (text(source.id) ?? number(source.id) ?? text(source.alert_id) ?? "unknown") as string,
    alert_type: text(source.alert_type) ?? text(source.type) ?? null,
    title: text(source.title) ?? display(source.alert_type ?? source.type ?? "Alert"),
    severity: text(source.severity) ?? null,
    trigger: text(source.trigger) ?? text(source.trigger_value) ?? null,
    evidence: detail(source.evidence) ?? null,
    comparison: text(record(source.evidence).comparison) ?? null,
    recommended_action: text(source.recommended_action) ?? null,
    created_at: text(source.created_at) ?? null,
    acknowledged_at: acknowledged ?? null,
    assigned_user:
      text(source.assigned_user) ?? text(source.assigned_user_id) ?? null,
    resolved_at: resolved ?? null,
    status: resolved ? "resolved" : acknowledged ? "acknowledged" : "active",
    channel_id: (text(source.channel_id) ?? number(source.channel_id) ?? null) as string | null,
    video_id: (text(source.video_id) ?? number(source.video_id) ?? null) as string | null
  };
}

function adaptReport(value: unknown): ReportDetail {
  const source = record(value);
  const content = {
    ...source,
    ...record(source.raw_content),
    ...record(source.content)
  };
  const methodology = record(content.methodology);
  const briefing = content.executive_briefing;
  const synthetic = record(content.synthetic_data);
  const presentedFreshness = record(source.freshness);
  const normalizedPresentedFreshness = freshness(presentedFreshness);
  const dataFreshness = record(source.data_freshness);
  const neverRefreshed = number(dataFreshness.channels_never_refreshed) ?? 0;
  return {
    ...source,
    id: (text(source.id) ?? number(source.id) ?? "unknown") as string,
    report_type: text(source.report_type) ?? "report",
    coverage_start:
      text(source.coverage_start) ?? text(record(content.coverage_window).start) ?? null,
    coverage_end:
      text(source.coverage_end) ?? text(record(content.coverage_window).end) ?? null,
    generated_at: text(source.generated_at) ?? null,
    freshness: {
      state:
        normalizedPresentedFreshness.state !== "unknown"
          ? normalizedPresentedFreshness.state
          : neverRefreshed > 0
          ? "stale"
          : text(dataFreshness.oldest_channel_refresh)
            ? "fresh"
            : "unknown",
      observed_at:
        normalizedPresentedFreshness.observed_at ??
        text(dataFreshness.oldest_channel_refresh) ??
        null,
      message:
        normalizedPresentedFreshness.message ??
        (neverRefreshed > 0
          ? `${neverRefreshed} active channels had never refreshed when this report was generated.`
          : null)
    },
    status: text(source.status) ?? null,
    delivery_status: text(source.delivery_status) ?? null,
    version: text(source.version) ?? null,
    html_url: text(source.html_url) ?? text(source.html_location) ?? null,
    pdf_url: text(source.pdf_url) ?? text(source.pdf_location) ?? null,
    csv_url: text(source.csv_url) ?? null,
    title: text(source.title) ?? `${display(source.report_type)} editorial intelligence`,
    executive_briefing:
      typeof briefing === "string"
        ? [{ id: "coverage-summary", title: "Coverage summary", summary: briefing }]
        : list(briefing).map(adaptDevelopment),
    competitor_scoreboard: list(content.competitor_scoreboard).map(adaptChannel),
    top_videos: list(content.top_videos).map(adaptVideo),
    winner_findings: list(content.winner_findings).map(adaptFinding),
    owned_metrics: list(content.owned_metrics) as ReportDetail["owned_metrics"],
    missed_opportunities: list(content.missed_opportunities).map(adaptOpportunity),
    saturated_topics: list(content.saturated_topics).map(adaptTopic),
    recommended_actions: list(content.recommended_actions).map(adaptRecommendation),
    synthetic_data: {
      present: boolean(synthetic.present) ?? false,
      label: text(synthetic.label) ?? null,
      mixed_with_live: boolean(synthetic.mixed_with_live),
      warning: text(synthetic.warning) ?? null
    },
    methodology: Object.keys(methodology).length
      ? [
          {
            source: "Newsroom Editorial Intelligence report methodology",
            definition: text(methodology.views_definition) ?? null,
            observation_window: "Report coverage window",
            model_version: text(methodology.version) ?? null,
            limitation: list(methodology.limitations).map(detail).filter(Boolean).join(" ") || null,
            confidence: text(synthetic.label) ?? null
          }
        ]
      : [],
    recipients: list(source.recipients).flatMap((item) => (text(item) ? [text(item)!] : []))
  };
}

function adaptDevelopment(value: unknown): Development {
  const source = record(value);
  const velocity = number(source.recent_view_velocity);
  return {
    id: (text(source.id) ?? number(source.id) ?? text(source.video_id) ?? "unknown") as string,
    title: text(source.title) ?? "Development awaiting detail",
    summary:
      text(source.summary) ??
      ([
        text(source.channel_name),
        text(source.momentum) ? `Momentum: ${display(source.momentum)}` : undefined,
        velocity === undefined ? undefined : `Recent velocity: ${velocity.toLocaleString("en")}/h`
      ]
        .filter(Boolean)
        .join(" · ") || null),
    why_it_matters: text(source.why_it_matters) ?? null,
    action: text(source.action) ?? null,
    useful_until: text(source.useful_until) ?? null,
    confidence: text(source.confidence) ?? number(source.confidence) ?? null,
    limitation: text(source.limitation) ?? null,
    status: text(source.status) ?? text(source.momentum) ?? null,
    topic_id: (text(source.topic_id) ?? number(source.topic_id) ?? null) as string | null
  };
}

function adaptOpportunity(value: unknown): Opportunity {
  const source = record(value);
  return {
    id: (text(source.id) ?? number(source.id) ?? text(source.topic_id) ?? "unknown") as string,
    topic_id: (text(source.topic_id) ?? number(source.topic_id) ?? null) as string | null,
    topic: text(source.topic) ?? text(source.label) ?? "Unlabelled topic",
    state: text(source.state) ?? null,
    gap: text(source.gap) ?? text(source.available_gap) ?? null,
    evidence: detail(source.evidence) ?? null,
    action: text(source.action) ?? text(source.recommended_action) ?? null,
    useful_until: text(source.useful_until) ?? null,
    covering_channels: number(source.covering_channels) ?? null,
    relative_performance: number(source.relative_performance) ?? null,
    confidence: text(source.confidence) ?? number(source.confidence) ?? null
  };
}

function adaptToday(value: unknown): TodayDashboard {
  const source = record(value);
  const window = record(source.report_window ?? source.window);
  const freshnessSource = record(source.freshness ?? source.data_freshness);
  const staleChannels = number(freshnessSource.stale_channel_count);
  return {
    data_mode: text(source.data_mode) as TodayDashboard["data_mode"],
    derived_analytics_enabled: boolean(source.derived_analytics_enabled) ?? false,
    fixture_version: text(source.fixture_version) ?? null,
    generated_at: text(source.generated_at) ?? text(window.end) ?? null,
    report_window: {
      start: text(window.start) ?? null,
      end: text(window.end) ?? null,
      label: text(window.label) ?? null,
      timezone: text(window.timezone) ?? null
    },
    freshness: {
      state:
        text(freshnessSource.state) === "stale" || (staleChannels ?? 0) > 0
          ? "stale"
          : text(window.end)
            ? "fresh"
            : "unknown",
      observed_at: text(freshnessSource.observed_at) ?? text(window.end) ?? null,
      message:
        staleChannels === undefined
          ? text(freshnessSource.message) ?? null
          : `${staleChannels} monitored channels are stale.`
    },
    quota_state: text(source.quota_state) as TodayDashboard["quota_state"],
    recent_uploads: list(source.recent_uploads).map(adaptVideo),
    top_developments: list(source.top_developments).map(adaptDevelopment),
    opportunities: list(source.opportunities).map(adaptOpportunity),
    recommended_actions: list(source.recommended_actions).map(adaptRecommendation),
    owned_metrics: list(source.owned_metrics) as TodayDashboard["owned_metrics"],
    competitor_momentum: list(source.competitor_momentum).map(adaptChannel),
    topic_saturation: list(source.topic_saturation).map(adaptTopic),
    alerts: list(source.alerts ?? source.active_alerts).map(adaptAlert),
    recent_outcomes: list(source.recent_outcomes) as TodayDashboard["recent_outcomes"]
  };
}

function adaptSystem(value: unknown): SystemStatus {
  const source = record(value);
  const services: ServiceHealth[] = [];
  for (const name of ["database", "redis", "collector", "reports"]) {
    const item = record(source[name]);
    if (Object.keys(item).length) {
      services.push({
        name: display(name),
        status:
          text(item.status) === "ready" || text(item.status) === "available"
            ? "healthy"
            : text(item.status) ?? "unknown",
        last_success: text(item.last_success) ?? null,
        heartbeat_at: text(item.observed_at) ?? null,
        detail: text(item.note) ?? detail(item.details) ?? null
      });
    }
  }
  for (const [name, rawHeartbeat] of Object.entries(record(source.heartbeats))) {
    const item = record(rawHeartbeat);
    services.push({
      name: display(name),
      status: text(item.status) ?? "unknown",
      heartbeat_at: text(item.observed_at) ?? null,
      detail: detail(item.details) ?? null
    });
  }
  const collector = record(source.collector);
  const reports = record(source.reports);
  const collection = record(source.collection);
  const collectionJob =
    collection.current_job ?? collection.current_job_state ?? collection.job_state;
  const collectionDue = record(collection.due);
  const errorRate = record(source.error_rate);
  return {
    generated_at: text(source.generated_at) ?? text(source.observed_at) ?? null,
    overall_status:
      text(source.overall_status) ??
      (text(source.overall) === "operational" ? "healthy" : text(source.overall)) ??
      "unknown",
    services,
    collector_last_success:
      text(source.collector_last_success) ?? text(collector.last_success) ?? null,
    report_last_success:
      text(source.report_last_success) ?? text(reports.last_success) ?? null,
    queue_depth: number(source.queue_depth) ?? null,
    error_rate: number(source.error_rate) ?? number(errorRate.ratio) ?? null,
    failed_jobs: number(source.failed_jobs) ?? null,
    stale_channels:
      number(source.stale_channels) ?? number(collector.stale_channels) ?? null,
    backup_status: source.backup_status as SystemStatus["backup_status"],
    model_status: source.model_status as SystemStatus["model_status"],
    collection: Object.keys(collection).length
      ? {
          observed_at: text(collection.observed_at),
          data_last_refreshed_at: text(collection.data_last_refreshed_at) ?? null,
          next_planned_refresh_at: text(collection.next_planned_refresh_at) ?? null,
          automatic_refresh_enabled:
            boolean(collection.automatic_refresh_enabled) ?? true,
          automatic_refresh_interval_minutes:
            number(collection.automatic_refresh_interval_minutes) ?? 15,
          automatic_refresh_timezone:
            text(collection.automatic_refresh_timezone) ?? "Asia/Karachi",
          state: text(collection.state) ?? "unknown",
          label: text(collection.label) ?? "Collection status unknown",
          message:
            text(collection.message) ??
            "No current collection scheduling evidence is available.",
          latest_system_activity_at:
            text(collection.latest_system_activity_at) ?? null,
          latest_successful_collection_at:
            text(collection.latest_successful_collection_at) ?? null,
          latest_successful_discovery_at:
            text(collection.latest_successful_discovery_at) ?? null,
          latest_video_statistics_at:
            text(collection.latest_video_statistics_at) ?? null,
          active_channel_count: number(collection.active_channel_count) ?? null,
          fresh_channel_count: number(collection.fresh_channel_count) ?? null,
          delayed_channel_count: number(collection.delayed_channel_count) ?? null,
          overdue_channel_count: number(collection.overdue_channel_count) ?? null,
          paused_channel_count: number(collection.paused_channel_count) ?? null,
          inactive_channel_count: number(collection.inactive_channel_count) ?? null,
          failed_attempt_channel_count:
            number(collection.failed_attempt_channel_count) ?? null,
          operation_state: text(collection.operation_state) ?? null,
          operation_message: text(collection.operation_message) ?? null,
          channels: adaptCollectionChannels(collection.channels),
          manual_refresh: Object.keys(record(collection.manual_refresh)).length
            ? adaptManualRefresh(collection.manual_refresh)
            : null,
          scheduler_state: text(collection.scheduler_state) ?? null,
          scheduler_heartbeat_at: text(collection.scheduler_heartbeat_at) ?? null,
          worker_state: text(collection.worker_state) ?? null,
          worker_heartbeat_at: text(collection.worker_heartbeat_at) ?? null,
          current_job:
            typeof collectionJob === "string"
              ? collectionJob
              : Object.keys(record(collectionJob)).length
                ? {
                    id: text(record(collectionJob).id) ?? null,
                    state: text(record(collectionJob).state) ?? null,
                    channel_id: text(record(collectionJob).channel_id) ?? null,
                    started_at: text(record(collectionJob).started_at) ?? null,
                    updated_at: text(record(collectionJob).updated_at) ?? null
                  }
                : null,
          queue_length:
            number(collection.queue_length) ?? number(collection.queue_depth) ?? null,
          failed_job_count: number(collection.failed_job_count) ?? null,
          due_channels:
            number(collection.due_channels) ??
            number(collection.channels_due) ??
            number(collectionDue.channels) ??
            null,
          due_videos:
            number(collection.due_videos) ??
            number(collection.videos_due) ??
            number(collectionDue.videos) ??
            null,
          quota_protection_active:
            boolean(collection.quota_protection_active) ?? null,
          leases: list(collection.leases).map((item) => {
            const lease = record(item);
            return {
              lock_key: text(lease.lock_key) ?? "unknown",
              state: text(lease.state) ?? "unknown",
              heartbeat_at: text(lease.heartbeat_at) ?? null,
              expires_at: text(lease.expires_at) ?? null
            };
          })
        }
      : null
  };
}

function adaptManualRefresh(value: unknown): CollectionStatus["manual_refresh"] {
  const source = record(value);
  return {
    permitted: boolean(source.permitted) ?? false,
    state: text(source.state) ?? "unknown",
    message:
      text(source.message) ??
      "Manual refresh availability could not be established.",
    available_at: text(source.available_at) ?? null,
    active_job_id: text(source.active_job_id) ?? null
  };
}

function adaptTodayV2(value: unknown): TodayDashboardV2 {
  const source = record(value);
  const scope = record(source.scope);
  const window = record(scope.window);
  const summary = record(source.summary);
  const chart = record(source.chart);
  const evidence = record(source.evidence);
  const quality = record(source.data_quality);
  return {
    contract_version: "today-raw-v2",
    data_mode: text(source.data_mode) === "demo" ? "demo" : "live",
    derived_analytics_enabled: false,
    generated_at: text(source.generated_at) ?? "",
    scope: {
      window: {
        key: (text(window.key) ?? "24h") as TodayDashboardV2["scope"]["window"]["key"],
        label: text(window.label) ?? "Current reporting window",
        start: text(window.start) ?? "",
        end: text(window.end) ?? "",
        timezone: text(window.timezone) ?? "UTC"
      },
      channel_id: text(scope.channel_id) ?? null,
      freshness: (text(scope.freshness) ?? "all") as TodayDashboardV2["scope"]["freshness"],
      channel_options: list(scope.channel_options).map((item) => {
        const channel = record(item);
        return {
          id: text(channel.id) ?? "",
          name: text(channel.name) ?? "Unnamed channel",
          freshness_state: text(channel.freshness_state) ?? "unknown",
          selected: boolean(channel.selected) ?? false
        };
      })
    },
    summary: {
      channels_included: number(summary.channels_included) ?? 0,
      uploads_observed: number(summary.uploads_observed) ?? 0,
      current_views_total: number(summary.current_views_total) ?? null,
      current_views_available_videos: number(summary.current_views_available_videos) ?? 0,
      views_added: number(summary.views_added) ?? null,
      source_correction_change: number(summary.source_correction_change) ?? null,
      observation_coverage_percent: number(summary.observation_coverage_percent) ?? null,
      videos_with_comparable_observations:
        number(summary.videos_with_comparable_observations) ?? 0,
      fresh_channels: number(summary.fresh_channels) ?? 0,
      attention_channels: number(summary.attention_channels) ?? 0,
      exception_count: number(summary.exception_count) ?? 0,
      last_successful_stored_refresh: text(summary.last_successful_stored_refresh) ?? null
    },
    chart: {
      bucket_minutes: number(chart.bucket_minutes) ?? 60,
      primary_metric: "view_movement",
      calculation_notice: text(chart.calculation_notice) ?? "",
      buckets: list(chart.buckets).map((item) => {
        const bucket = record(item);
        return {
          id: text(bucket.id) ?? "",
          start: text(bucket.start) ?? "",
          end: text(bucket.end) ?? "",
          label: text(bucket.label) ?? "",
          upload_count: number(bucket.upload_count) ?? 0,
          view_movement: number(bucket.view_movement) ?? null,
          views_added: number(bucket.views_added) ?? null,
          source_correction_change: number(bucket.source_correction_change) ?? null,
          observation_pairs: number(bucket.observation_pairs) ?? 0
        };
      })
    },
    evidence: {
      rows: list(evidence.rows).map((item) => {
        const row = record(item);
        return {
          id: text(row.id) ?? "",
          youtube_video_id: text(row.youtube_video_id) ?? "",
          title: text(row.title) ?? "Untitled video",
          channel_id: text(row.channel_id) ?? "",
          channel_name: text(row.channel_name) ?? "Unknown channel",
          thumbnail_url: publicThumbnail(row, text(row.thumbnail_url) ?? null),
          published_at: text(row.published_at) ?? "",
          source_url: text(row.source_url) ?? "",
          source: text(row.source) ?? "Stored public observation",
          views: number(row.views) ?? null,
          likes: number(row.likes) ?? null,
          comments: number(row.comments) ?? null,
          statistics_observed_at: text(row.statistics_observed_at) ?? null,
          view_movement: number(row.view_movement) ?? null,
          observation_count: number(row.observation_count) ?? 0,
          freshness_state: text(row.freshness_state) ?? "unknown",
          published_bucket_id: text(row.published_bucket_id) ?? "",
          movement_bucket_ids: list(row.movement_bucket_ids).flatMap((id) => {
            const value = text(id);
            return value ? [value] : [];
          })
        };
      }),
      sample_size: number(evidence.sample_size) ?? 0,
      sample_limit: number(evidence.sample_limit) ?? 0,
      total_matching_count: number(evidence.total_matching_count) ?? 0,
      truncated: boolean(evidence.truncated) ?? false,
      selection_notice: text(evidence.selection_notice) ?? ""
    },
    data_quality: {
      total_videos: number(quality.total_videos) ?? 0,
      videos_with_observations: number(quality.videos_with_observations) ?? 0,
      videos_with_comparable_observations:
        number(quality.videos_with_comparable_observations) ?? 0,
      missing_observations: number(quality.missing_observations) ?? 0,
      insufficient_observations: number(quality.insufficient_observations) ?? 0,
      valid_observation_count: number(quality.valid_observation_count) ?? 0,
      source_correction_pairs: number(quality.source_correction_pairs) ?? 0,
      stale_channels: list(quality.stale_channels).map((item) => {
        const channel = record(item);
        return {
          channel_id: text(channel.channel_id) ?? "",
          channel_name: text(channel.channel_name) ?? "Unknown channel",
          state: text(channel.state) ?? "unknown",
          reason: text(channel.reason) ?? "Freshness evidence is unavailable.",
          last_success_at: text(channel.last_success_at) ?? null
        };
      }),
      exceptions: list(quality.exceptions).map((item) => {
        const exception = record(item);
        return {
          code: text(exception.code) ?? "unknown",
          title: text(exception.title) ?? "Data quality condition",
          detail: text(exception.detail) ?? "No additional detail is available.",
          count: number(exception.count) ?? 0,
          severity: text(exception.severity) === "warning" ? "warning" : "info"
        };
      }),
      coverage_percent: number(quality.coverage_percent) ?? null,
      last_refresh: text(quality.last_refresh) ?? null
    },
    source_notice: text(source.source_notice) ?? ""
  };
}

function adaptCollectionChannels(value: unknown): CollectionStatus["channels"] {
  return list(value).map((item) => {
    const source = record(item);
    const latestAttempt = record(source.latest_attempt);
    return {
      channel_id:
        (text(source.channel_id) ?? number(source.channel_id) ?? "unknown") as string,
      channel_name: text(source.channel_name) ?? "Unnamed monitored channel",
      is_active: boolean(source.is_active) ?? false,
      state: text(source.state) ?? "unknown",
      reason: text(source.reason) ?? "No freshness reason is available.",
      expected_cadence_minutes:
        number(source.expected_cadence_minutes) ?? 0,
      preferred_due_at: text(source.preferred_due_at) ?? null,
      overdue_at: text(source.overdue_at) ?? null,
      last_success_at: text(source.last_success_at) ?? null,
      last_discovery_at: text(source.last_discovery_at) ?? null,
      last_channel_statistics_at:
        text(source.last_channel_statistics_at) ?? null,
      last_video_statistics_at: text(source.last_video_statistics_at) ?? null,
      latest_attempt: Object.keys(latestAttempt).length
        ? {
            state: text(latestAttempt.state) ?? null,
            observed_at: text(latestAttempt.observed_at) ?? null,
            error: text(latestAttempt.error) ?? null
          }
        : null
    };
  });
}

function adaptCollectionStatus(value: unknown): CollectionStatus {
  const source = record(value);
  return {
    observed_at: text(source.observed_at) ?? "",
    data_last_refreshed_at: text(source.data_last_refreshed_at) ?? null,
    next_planned_refresh_at: text(source.next_planned_refresh_at) ?? null,
    state: text(source.state) ?? "unknown",
    label: text(source.label) ?? "Collection status unknown",
    message:
      text(source.message) ??
      "No current collection scheduling evidence is available.",
    automatic_refresh_enabled:
      boolean(source.automatic_refresh_enabled) ?? true,
    automatic_refresh_interval_minutes:
      number(source.automatic_refresh_interval_minutes) ?? 15,
    automatic_refresh_timezone:
      text(source.automatic_refresh_timezone) ?? "Asia/Karachi",
    manual_refresh: adaptManualRefresh(source.manual_refresh),
    latest_system_activity_at: text(source.latest_system_activity_at) ?? null,
    latest_successful_collection_at:
      text(source.latest_successful_collection_at) ?? null,
    latest_successful_discovery_at:
      text(source.latest_successful_discovery_at) ?? null,
    latest_video_statistics_at:
      text(source.latest_video_statistics_at) ?? null,
    active_channel_count: number(source.active_channel_count) ?? null,
    fresh_channel_count: number(source.fresh_channel_count) ?? null,
    delayed_channel_count: number(source.delayed_channel_count) ?? null,
    overdue_channel_count: number(source.overdue_channel_count) ?? null,
    paused_channel_count: number(source.paused_channel_count) ?? null,
    inactive_channel_count: number(source.inactive_channel_count) ?? null,
    failed_attempt_channel_count:
      number(source.failed_attempt_channel_count) ?? null,
    operation_state: text(source.operation_state) ?? null,
    operation_message: text(source.operation_message) ?? null,
    channels: adaptCollectionChannels(source.channels)
  };
}

function adaptExplanation(value: unknown): { findings: AnalysisFinding[] } {
  const source = record(value);
  if (Array.isArray(value)) return { findings: value.map(adaptFinding) };
  if (Array.isArray(source.findings)) return { findings: source.findings.map(adaptFinding) };
  if (source.metric) {
    const metric = record(source.metric);
    return {
      findings: [
        {
          label: "Transparent performance baseline",
          finding:
            detail(metric.explanation) ??
            `Momentum: ${display(metric.momentum_status)}. Stored values are available in the raw metric record.`,
          confidence: text(metric.confidence) ?? null,
          limitation:
            "This explanation uses public snapshots and does not include competitor CTR, retention, or watch time."
        }
      ]
    };
  }
  if (source.reason) {
    return {
      findings: [
        {
          label: "Calculation status",
          finding: text(source.reason) ?? "No calculation is available.",
          limitation: text(source.provenance)
            ? `Source scope: ${text(source.provenance)}.`
            : null
        }
      ]
    };
  }
  return { findings: [] };
}

export function adaptApiPayload(path: string, payload: unknown): unknown {
  const normalizedPath = `/${path.replace(/^\/+/, "").split("?")[0]}`;
  if (normalizedPath === "/dashboard/today-v2") return adaptTodayV2(payload);
  if (normalizedPath === "/dashboard/today") return adaptToday(payload);
  if (/^\/videos\/[^/]+\/timeline$/.test(normalizedPath)) {
    return list(payload).map(adaptTrend);
  }
  if (/^\/videos\/[^/]+\/comparables$/.test(normalizedPath)) {
    const source = record(payload);
    return { ...source, items: list(source.items).map(adaptVideo) };
  }
  if (/^\/videos\/[^/]+\/explanation$/.test(normalizedPath)) {
    return adaptExplanation(payload);
  }
  if (/^\/videos\/[^/]+\/notes$/.test(normalizedPath)) {
    return Array.isArray(payload)
      ? payload.map(adaptEditorialNote)
      : adaptEditorialNote(payload);
  }
  if (/^\/videos\/[^/]+\/notes\/[^/]+$/.test(normalizedPath)) {
    return adaptEditorialNote(payload);
  }
  if (/^\/channels\/[^/]+\/videos$/.test(normalizedPath)) {
    return adaptCollection(payload, adaptVideo);
  }
  if (normalizedPath === "/channels") return adaptCollection(payload, adaptChannel);
  if (/^\/channels\/[^/]+$/.test(normalizedPath)) return adaptChannel(payload);
  if (normalizedPath === "/videos") return adaptCollection(payload, adaptVideo);
  if (/^\/videos\/[^/]+$/.test(normalizedPath)) return adaptVideo(payload);
  if (normalizedPath === "/topics") return adaptCollection(payload, adaptTopic);
  if (/^\/topics\/[^/]+$/.test(normalizedPath)) return adaptTopic(payload);
  if (normalizedPath === "/recommendations") {
    return adaptCollection(payload, adaptRecommendation);
  }
  if (normalizedPath === "/reports") return adaptCollection(payload, adaptReport);
  if (/^\/reports\/[^/]+$/.test(normalizedPath)) return adaptReport(payload);
  if (normalizedPath === "/alerts") return adaptCollection(payload, adaptAlert);
  if (normalizedPath === "/system/collection-status") {
    return adaptCollectionStatus(payload);
  }
  if (normalizedPath === "/system/status") return adaptSystem(payload);
  return payload;
}
