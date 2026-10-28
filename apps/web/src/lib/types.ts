export type Identifier = string | number;
export type DataMode = "live" | "demo" | "synthetic";
export type FreshnessState = "fresh" | "delayed" | "stale" | "unknown";
export type MomentumState =
  | "emerging"
  | "accelerating"
  | "breakout"
  | "stable"
  | "slowing"
  | "underperforming"
  | "insufficient_data";

export interface Provenance {
  source: string;
  observation_window?: string | null;
  last_updated?: string | null;
  sample_size?: number | null;
  confidence?: string | number | null;
  limitation?: string | null;
  definition?: string | null;
  model_version?: string | null;
  estimated?: boolean;
}

export interface Freshness {
  state: FreshnessState;
  observed_at?: string | null;
  age_seconds?: number | null;
  coverage_percent?: number | null;
  message?: string | null;
}

export interface TrendPoint {
  timestamp: string;
  value: number | null;
  views?: number | null;
  likes?: number | null;
  comments?: number | null;
  baseline?: number | null;
  lower_bound?: number | null;
  upper_bound?: number | null;
  estimated?: boolean;
}

export interface EvidenceItem {
  label: string;
  value?: string | number | null;
  detail?: string | null;
  source?: string | null;
  href?: string | null;
}

export interface MetricValue {
  label: string;
  value: number | string | null;
  unit?: string | null;
  change?: number | null;
  direction?: "up" | "down" | "flat" | null;
  provenance: Provenance;
}

export interface Development {
  id: Identifier;
  title: string;
  summary?: string | null;
  why_it_matters?: string | null;
  action?: string | null;
  useful_until?: string | null;
  confidence?: string | number | null;
  limitation?: string | null;
  evidence?: EvidenceItem[];
  status?: MomentumState | string | null;
  topic_id?: Identifier | null;
}

export interface Opportunity {
  id: Identifier;
  topic_id?: Identifier | null;
  topic: string;
  state?: MomentumState | string | null;
  gap?: string | null;
  evidence?: string | null;
  action?: string | null;
  useful_until?: string | null;
  covering_channels?: number | null;
  relative_performance?: number | null;
  confidence?: string | number | null;
}

export interface OutcomeSummary {
  id: Identifier;
  recommendation_id?: Identifier | null;
  title: string;
  status?: string | null;
  expected_range?: string | null;
  actual?: string | null;
  assessment?: string | null;
}

export interface TodayDashboard {
  data_mode?: DataMode;
  fixture_version?: string | null;
  generated_at?: string | null;
  report_window?: {
    start?: string | null;
    end?: string | null;
    label?: string | null;
    timezone?: string | null;
  };
  freshness?: Freshness | null;
  quota_state?: "normal" | "warning" | "critical" | "degraded" | null;
  top_developments?: Development[];
  opportunities?: Opportunity[];
  recommended_actions?: Recommendation[];
  owned_metrics?: MetricValue[];
  competitor_momentum?: ChannelSummary[];
  topic_saturation?: Topic[];
  alerts?: Alert[];
  recent_outcomes?: OutcomeSummary[];
  derived_analytics_enabled?: boolean;
  recent_uploads?: Video[];
}

export type TodayWindowKey = "6h" | "12h" | "24h" | "48h" | "7d";
export type TodayFreshnessFilter = "all" | "fresh" | "attention";

export interface TodayChannelOptionV2 {
  id: string;
  name: string;
  freshness_state: string;
  selected: boolean;
}

export interface TodayChartBucketV2 {
  id: string;
  start: string;
  end: string;
  label: string;
  upload_count: number;
  view_movement: number | null;
  views_added: number | null;
  source_correction_change: number | null;
  observation_pairs: number;
}

export interface TodayEvidenceRowV2 {
  id: string;
  youtube_video_id: string;
  title: string;
  channel_id: string;
  channel_name: string;
  thumbnail_url: string | null;
  published_at: string;
  source_url: string;
  source: string;
  views: number | null;
  likes: number | null;
  comments: number | null;
  statistics_observed_at: string | null;
  view_movement: number | null;
  observation_count: number;
  freshness_state: string;
  published_bucket_id: string;
  movement_bucket_ids: string[];
}

export interface TodayExceptionV2 {
  code: string;
  title: string;
  detail: string;
  count: number;
  severity: "info" | "warning";
}

export interface TodayDashboardV2 {
  contract_version: "today-raw-v2";
  data_mode: "live" | "demo";
  derived_analytics_enabled: false;
  generated_at: string;
  scope: {
    window: {
      key: TodayWindowKey;
      label: string;
      start: string;
      end: string;
      timezone: string;
    };
    channel_id: string | null;
    freshness: TodayFreshnessFilter;
    channel_options: TodayChannelOptionV2[];
  };
  summary: {
    channels_included: number;
    uploads_observed: number;
    current_views_total: number | null;
    current_views_available_videos: number;
    views_added: number | null;
    source_correction_change: number | null;
    observation_coverage_percent: number | null;
    videos_with_comparable_observations: number;
    fresh_channels: number;
    attention_channels: number;
    exception_count: number;
    last_successful_stored_refresh: string | null;
  };
  chart: {
    bucket_minutes: number;
    primary_metric: "view_movement";
    calculation_notice: string;
    buckets: TodayChartBucketV2[];
  };
  evidence: {
    rows: TodayEvidenceRowV2[];
    sample_size: number;
    sample_limit: number;
    total_matching_count: number;
    truncated: boolean;
    selection_notice: string;
  };
  data_quality: {
    total_videos: number;
    videos_with_observations: number;
    videos_with_comparable_observations: number;
    missing_observations: number;
    insufficient_observations: number;
    valid_observation_count: number;
    source_correction_pairs: number;
    stale_channels: Array<{
      channel_id: string;
      channel_name: string;
      state: string;
      reason: string;
      last_success_at: string | null;
    }>;
    exceptions: TodayExceptionV2[];
    coverage_percent: number | null;
    last_refresh: string | null;
  };
  source_notice: string;
}

export interface ChannelSummary {
  id: Identifier;
  youtube_channel_id?: string | null;
  name: string;
  handle?: string | null;
  thumbnail_url?: string | null;
  is_owned?: boolean;
  priority_tier?: string | null;
  active?: boolean;
  upload_count?: number | null;
  latest_sampled_views?: number | null;
  report_period_views?: number | null;
  median_relative_performance?: number | null;
  largest_acceleration?: number | null;
  strongest_topic?: string | null;
  cadence?: string | null;
  period_change?: number | null;
  momentum?: MomentumState | string | null;
  freshness?: Freshness | null;
  best_video?: Pick<Video, "id" | "title" | "thumbnail_url"> | null;
  subscriber_count?: number | null;
  total_view_count?: number | null;
  total_video_count?: number | null;
  derived_analytics_enabled?: boolean;
}

export interface ChannelDetail extends ChannelSummary {
  description?: string | null;
  youtube_url?: string | null;
  subscriber_count?: number | null;
  total_view_count?: number | null;
  total_video_count?: number | null;
  first_seen?: string | null;
  last_successfully_refreshed?: string | null;
  upload_cadence?: MetricValue[];
  performance_timeline?: TrendPoint[];
  recurring_topics?: Topic[];
  title_patterns?: PatternSummary[];
  thumbnail_patterns?: PatternSummary[];
  strong_publication_windows?: PatternSummary[];
  recent_winners?: Video[];
  recent_losers?: Video[];
  gnn_comparison?: MetricValue[];
  limitations?: string[];
}

export interface ProgramAlias {
  id: string;
  alias: string;
  language?: "en" | "ur" | "mixed" | "other" | null;
}

export interface ProgramHost {
  id: string;
  name: string;
}

export interface ProgramSchedule {
  id: string;
  broadcast_time: string;
  broadcast_days: string[];
  effective_start?: string | null;
  effective_end?: string | null;
  expected_upload_start?: string | null;
  expected_upload_end?: string | null;
  timezone: string;
  notes?: string | null;
}

export interface Program {
  id: string;
  organization_id: string;
  channel_id: string;
  channel_name: string;
  canonical_name: string;
  aliases: ProgramAlias[];
  hosts: ProgramHost[];
  schedules: ProgramSchedule[];
  official_youtube_playlist_id?: string | null;
  official_youtube_playlist_url?: string | null;
  typical_duration_min_minutes?: number | null;
  typical_duration_max_minutes?: number | null;
  is_active: boolean;
  notes?: string | null;
  created_by_id?: string | null;
  updated_by_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProgramCandidateSample {
  video_id: string;
  youtube_video_id: string;
  title: string;
  published_at: string;
  source_url: string;
}

export interface ProgramCandidate {
  id: string;
  channel_id: string;
  channel_name: string;
  likely_name: string;
  likely_slot?: string | null;
  occurrence_count: number;
  distinct_days: number;
  first_seen_at: string;
  last_seen_at: string;
  method: "repeated_exact_title_segment_v1";
  sample_videos: ProgramCandidateSample[];
}

export interface ProgramMatchRule {
  id: string;
  program_id: string;
  rule_type: "contains" | "regex";
  pattern: string;
  is_active: boolean;
  created_by_id?: string | null;
  created_at: string;
}

export interface VideoProgramMatch {
  id: string;
  video_id: string;
  program_id?: string | null;
  program_name?: string | null;
  method: string;
  confidence: number;
  evidence: Record<string, unknown>;
  review_status: string;
  matched_at: string;
  reviewed_by_id?: string | null;
  reviewed_at?: string | null;
  reviewer_note?: string | null;
  history: Array<{
    id: string;
    from_program_id?: string | null;
    to_program_id?: string | null;
    method: string;
    confidence: number;
    action: string;
    actor_user_id?: string | null;
    note?: string | null;
    created_at: string;
  }>;
}

export interface ReviewItem {
  id: string;
  item_type: string;
  source: string;
  channel_id?: string | null;
  channel_name?: string | null;
  video_id?: string | null;
  video_title?: string | null;
  program_id?: string | null;
  program_name?: string | null;
  evidence: Record<string, unknown>;
  confidence?: number | null;
  suggested_action: string;
  proposed_changes: Record<string, unknown>;
  status: string;
  reviewed_at?: string | null;
  reviewer_id?: string | null;
  reviewer_note?: string | null;
  created_at: string;
  updated_at: string;
  history: Array<{
    id: string;
    from_status?: string | null;
    to_status: string;
    action: string;
    actor_user_id?: string | null;
    note?: string | null;
    edited_proposal: Record<string, unknown>;
    created_at: string;
  }>;
}

export interface UploadClassificationRule {
  id: string;
  program_id: string;
  classification: "clip" | "full_program" | "excluded";
  evidence_type: "title_contains" | "title_regex" | "playlist";
  pattern: string;
  is_active: boolean;
  created_by_id?: string | null;
  created_at: string;
}

export interface VideoUploadClassification {
  id: string;
  video_id: string;
  program_id?: string | null;
  program_name?: string | null;
  classification: "clip" | "full_program" | "unknown" | "excluded";
  method: string;
  confidence: number;
  evidence: Record<string, unknown>;
  review_status: string;
  classified_at: string;
  reviewed_by_id?: string | null;
  reviewed_at?: string | null;
  reviewer_note?: string | null;
  history: Array<{
    id: string;
    from_classification?: string | null;
    to_classification: string;
    method: string;
    confidence: number;
    action: string;
    actor_user_id?: string | null;
    note?: string | null;
    created_at: string;
  }>;
}

export interface PatternSummary {
  label: string;
  detail?: string | null;
  performance?: number | null;
  sample_size?: number | null;
}

export interface ObservationWindowMetric {
  value?: number | null;
  status?:
    "available" | "provisional" | "unavailable" | "source_correction" | string;
  provisional?: boolean;
  source_correction?: boolean;
  target_seconds?: number | null;
  actual_seconds?: number | null;
  from?: string | null;
  to?: string | null;
  raw_change?: number | null;
  reason?: string | null;
}

export interface ViewCheckpoint {
  value?: number | null;
  status?: "available" | "provisional" | "unavailable" | string;
  provisional?: boolean;
  observed_at?: string | null;
  target_at?: string | null;
  target_age_seconds?: number | null;
  actual_age_seconds?: number | null;
  deviation_seconds?: number | null;
  tolerance_seconds?: number | null;
  reason?: string | null;
}

export interface Video {
  id: Identifier;
  youtube_video_id?: string | null;
  title: string;
  description?: string | null;
  channel_id?: Identifier | null;
  channel_name: string;
  youtube_url?: string | null;
  thumbnail_url?: string | null;
  published_at?: string | null;
  age_seconds?: number | null;
  age_bucket?: string | null;
  views?: number | null;
  likes?: number | null;
  comments?: number | null;
  views_gained?: number | null;
  likes_change?: number | null;
  comments_change?: number | null;
  recent_pace_15m?: number | null;
  sustained_pace_1h?: number | null;
  views_gained_6h?: number | null;
  views_gained_24h?: number | null;
  views_at_6h?: number | null;
  views_at_12h?: number | null;
  views_at_24h?: number | null;
  views_at_48h?: number | null;
  observation_metrics?: Record<string, ObservationWindowMetric> | null;
  view_checkpoints?: Record<string, ViewCheckpoint> | null;
  observation_window?: {
    from?: string | null;
    to?: string | null;
    seconds?: number | null;
    hours?: number | null;
  } | null;
  observation_count?: number | null;
  observation_interval?: {
    from?: string | null;
    to?: string | null;
    hours?: number | null;
  } | null;
  observation_state?:
    | "available"
    | "insufficient_observations"
    | "insufficient_interval"
    | string
    | null;
  first_collected_at?: string | null;
  last_successfully_refreshed_at?: string | null;
  public_observations?: {
    state?: string | null;
    message?: string | null;
    observation_count?: number | null;
    observations_used?: number | null;
    current?: {
      views?: number | null;
      likes?: number | null;
      comments?: number | null;
    } | null;
    changes?: {
      views?: number | null;
      likes?: number | null;
      comments?: number | null;
    } | null;
    metrics?: Record<string, ObservationWindowMetric> | null;
    checkpoints?: Record<string, ViewCheckpoint> | null;
    video_age_seconds?: number | null;
    video_age_bucket?: string | null;
    observation_window?: {
      from?: string | null;
      to?: string | null;
      seconds?: number | null;
      hours?: number | null;
    } | null;
    interval?: {
      from?: string | null;
      to?: string | null;
      hours?: number | null;
    } | null;
    classifications?: Record<string, string | boolean | null> | null;
    change_classification?: Record<string, string | null> | null;
    source?: string | null;
    decrease_semantics?: string | null;
    calculation_notice?: string | null;
    source_corrections?: {
      views?: boolean;
      likes?: boolean;
      comments?: boolean;
    } | null;
  } | null;
  recent_velocity?: number | null;
  acceleration?: number | null;
  relative_performance?: number | null;
  performance_percentile?: number | null;
  momentum?: MomentumState | string | null;
  topic?: string | null;
  topic_id?: Identifier | null;
  duration_seconds?: number | null;
  format?: string | null;
  live_status?: string | null;
  event_type?:
    | "standard"
    | "short"
    | "livestream"
    | "premiere"
    | "live_event_unconfirmed"
    | string
    | null;
  event_state?:
    "not_applicable" | "upcoming" | "in_progress" | "completed" | string | null;
  event_type_source?:
    | "api_confirmed"
    | "admin_confirmed"
    | "inferred"
    | "unconfirmed"
    | string
    | null;
  event_type_label?: string | null;
  event_type_review_required?: boolean | null;
  event_type_established_at?: string | null;
  event_type_confirmed_by_id?: Identifier | null;
  event_type_confirmed_at?: string | null;
  event_type_confirmation_note?: string | null;
  availability_status?: string | null;
  freshness?: Freshness | null;
  provenance?: Provenance | null;
}

export interface VideoDetail extends Video {
  timeline?: TrendPoint[];
  comparables?: Video[];
  topic_context?: Topic | null;
  title_analysis?: AnalysisFinding[];
  thumbnail_analysis?: AnalysisFinding[];
  performance_explanation?: AnalysisFinding[];
  model_explanation?: AnalysisFinding[];
  editorial_notes?: EditorialNote[];
  recommendation_opportunities?: Recommendation[];
  limitations?: string[];
}

export type UserRole =
  | "viewer"
  | "analyst"
  | "editor"
  | "executive"
  | "administrator"
  | "platform_admin";

export interface AuthenticatedUser {
  id: Identifier;
  organization_id: Identifier;
  name: string;
  email: string;
  role: UserRole | (string & {});
  is_active: boolean;
}

export interface TeamMember {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface TeamMemberPage {
  items: TeamMember[];
  next_cursor: string | null;
  limit: number;
  total: number;
}

export interface UserInvitation {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  status: "pending" | "expired" | "revoked" | "accepted";
  expires_at: string;
  created_at: string;
}

export interface InvitationPage {
  items: UserInvitation[];
  total: number;
}

export interface EditorialNoteUser {
  id: Identifier;
  name: string;
}

export interface AnalysisFinding {
  label: string;
  finding: string;
  contribution?: number | null;
  confidence?: string | number | null;
  limitation?: string | null;
  evidence?: EvidenceItem[];
}

export interface EditorialNote {
  id: Identifier;
  video_id?: Identifier | null;
  author: EditorialNoteUser;
  note: string;
  mentioned_user_ids?: Identifier[];
  action_owner?: EditorialNoteUser | null;
  created_at?: string | null;
  updated_at?: string | null;
  deadline?: string | null;
  completed_at?: string | null;
  completion_state?: "open" | "completed" | string | null;
}

export interface Topic {
  id: Identifier;
  label: string;
  state?: "emerging" | "accelerating" | "saturated" | "fading" | string | null;
  first_seen?: string | null;
  covering_channels?: number | null;
  monitored_attention?: number | null;
  saturation?: number | null;
  top_angle?: string | null;
  gnn_coverage_status?: string | null;
  available_gap?: string | null;
  useful_until?: string | null;
  relative_performance?: number | null;
  timeline?: TrendPoint[];
  provenance?: Provenance | null;
}

export interface Recommendation {
  id: Identifier;
  type?: string | null;
  topic?: string | null;
  title: string;
  what_is_happening?: string | null;
  why_it_matters?: string | null;
  suggested_action?: string | null;
  suggested_execution?: string | null;
  suggested_titles?: SuggestedTitle[];
  thumbnail_direction?: string | null;
  format_recommendation?: string | null;
  publication_window?: string | null;
  generated_at?: string | null;
  valid_until?: string | null;
  confidence?: string | number | null;
  expected_range?: string | null;
  risks?: string[];
  limitations?: string[];
  evidence?: EvidenceItem[];
  success_measurement?: string | null;
  status?: string | null;
  priority?: string | null;
  assigned_user?: string | null;
  deadline?: string | null;
  linked_video_id?: Identifier | null;
  outcome?: OutcomeSummary | null;
}

export interface SuggestedTitle {
  title: string;
  pattern?: string | null;
  evidence?: string | null;
  risk?: string | null;
}

export interface ReportSummary {
  id: Identifier;
  report_type: string;
  coverage_start?: string | null;
  coverage_end?: string | null;
  generated_at?: string | null;
  freshness?: Freshness | null;
  status?: string | null;
  delivery_status?: string | null;
  version?: string | null;
  snapshot_schema_version?: string | null;
  source_report_id?: Identifier | null;
  approval_status?: string | null;
  approved_at?: string | null;
  approved_by_id?: Identifier | null;
  html_url?: string | null;
  pdf_url?: string | null;
  csv_url?: string | null;
  xlsx_export?: {
    available: boolean;
    url: string;
    filename: string;
    source?: string;
    provider_requests_during_export?: number;
    reason?: string | null;
  } | null;
}

export interface StoredReportVideo {
  video_id: Identifier;
  youtube_video_id: string;
  youtube_url: string;
  title: string;
  description?: string | null;
  thumbnail_url?: string | null;
  channel_id: Identifier;
  youtube_channel_id?: string | null;
  youtube_channel_url?: string | null;
  channel_name: string;
  program_id?: Identifier | null;
  program_name?: string | null;
  published_at: string;
  current_views?: number | null;
  current_likes?: number | null;
  current_comments?: number | null;
  selected_checkpoint?: string;
  selected_views?: number | null;
  selected_checkpoint_status?: string;
  views_gained_6h?: number | null;
  views_gained_6h_status?: string | null;
  views_gained_24h?: number | null;
  views_gained_24h_status?: string | null;
  last_refreshed_at?: string | null;
  freshness_status: string;
  upload_classification?: string;
  video_type?: string;
  event_state: string;
  availability_status: string;
  mapping_method?: string | null;
  mapping_confidence?: number | null;
  mapping_review_status?: string;
  duration_seconds?: number | null;
  observation_count?: number | null;
  live_broadcast_content?: string | null;
  live_status?: string | null;
  scheduled_start_time?: string | null;
  actual_start_time?: string | null;
  actual_end_time?: string | null;
  provenance?: string | null;
}

export interface StoredReportProgramGroup {
  channel_id: Identifier;
  channel_name: string;
  program_id: Identifier;
  program_name: string;
  clips: StoredReportVideo[];
  full_programs: StoredReportVideo[];
  other_uploads: StoredReportVideo[];
  clip_count: number;
  clip_views: number;
  full_program_views: number;
  combined_upload_views: number;
  missing_selected_views: number;
  ranking?: number | null;
}

export interface RawReportPresentation {
  version?: string;
  executive_summary?: {
    upload_count: number;
    monitored_channel_count: number;
    channels_with_uploads: number;
    current_views_available: number;
    recent_movement_available: number;
    attention_channel_count: number;
  };
  key_upload_ids?: Identifier[];
  key_upload_order?: "published_at_desc" | string;
  recent_activity?: Array<{
    date: string;
    upload_count: number;
    channel_count: number;
    channel_names: string[];
  }>;
  channel_sections?: Array<{
    channel_id: Identifier;
    youtube_channel_id?: string | null;
    youtube_channel_url?: string | null;
    channel_name: string;
    upload_count: number;
    freshness_status: string;
    last_success?: string | null;
    recent_video_ids: Identifier[];
  }>;
  exceptions?: Array<{
    code: string;
    title: string;
    detail?: string | null;
    channel_id?: Identifier | null;
  }>;
}

export interface ReportDetail extends ReportSummary {
  title?: string | null;
  synthetic_data?: {
    present: boolean;
    label?: string | null;
    mixed_with_live?: boolean;
    warning?: string | null;
  } | null;
  executive_briefing?: Development[];
  competitor_scoreboard?: ChannelSummary[];
  top_videos?: Video[];
  winner_findings?: AnalysisFinding[];
  owned_metrics?: MetricValue[];
  missed_opportunities?: Opportunity[];
  saturated_topics?: Topic[];
  recommended_actions?: Recommendation[];
  methodology?: Provenance[];
  recipients?: string[];
  report_mode?: string | null;
  basic_reporting?: boolean;
  raw_only_reporting?: boolean;
  raw_report?: RawReportPresentation | null;
  raw_methodology?: {
    version?: string | null;
    mode?: string | null;
    provider_requests_during_generation?: number | null;
    requires_live_youtube_policy?: boolean | null;
    views_definition?: string | null;
    limitations?: string[];
  } | null;
  data_cutoff?: string | null;
  configuration?: {
    report_type?: string;
    coverage_start?: string;
    coverage_end?: string;
    report_date?: string | null;
    broadcast_slot?: string | null;
    channel_ids?: string[];
    checkpoint?: string;
    timezone?: string;
  };
  data_freshness?: Record<string, unknown>;
  period_comparison?: {
    recent_24h: {
      start: string;
      end: string;
      upload_count: number;
      stored_current_views: number;
      missing_current_views: number;
    };
    prior_24h: {
      start: string;
      end: string;
      upload_count: number;
      stored_current_views: number;
      missing_current_views: number;
    };
    changes: {
      upload_count: number;
      stored_current_views: number;
    };
    limitation: string;
  } | null;
  program_groups?: StoredReportProgramGroup[];
  video_table?: StoredReportVideo[];
  unassigned_uploads?: StoredReportVideo[];
  advanced_intelligence?: {
    available: boolean;
    message: string;
  } | null;
}

export interface Alert {
  id: Identifier;
  alert_type?: string | null;
  title: string;
  severity?: "info" | "warning" | "critical" | string | null;
  trigger?: string | null;
  evidence?: string | null;
  comparison?: string | null;
  recommended_action?: string | null;
  created_at?: string | null;
  acknowledged_at?: string | null;
  assigned_user?: string | null;
  resolved_at?: string | null;
  status?: string | null;
  channel_id?: Identifier | null;
  video_id?: Identifier | null;
}

export interface ServiceHealth {
  name: string;
  status: "healthy" | "degraded" | "down" | "unknown" | string;
  last_success?: string | null;
  heartbeat_at?: string | null;
  latency_ms?: number | null;
  detail?: string | null;
}

export interface ManualRefreshCapability {
  permitted: boolean;
  state: string;
  message: string;
  available_at?: string | null;
  active_job_id?: Identifier | null;
}

export interface CollectionChannelStatus {
  channel_id: Identifier;
  channel_name: string;
  is_active: boolean;
  state: string;
  reason: string;
  expected_cadence_minutes: number;
  preferred_due_at?: string | null;
  overdue_at?: string | null;
  last_success_at?: string | null;
  last_discovery_at?: string | null;
  last_channel_statistics_at?: string | null;
  last_video_statistics_at?: string | null;
  latest_attempt?: {
    state?: string | null;
    observed_at?: string | null;
    error?: string | null;
  } | null;
}

export interface CollectionStatus {
  observed_at: string;
  data_last_refreshed_at: string | null;
  next_planned_refresh_at: string | null;
  state: string;
  label: string;
  message: string;
  automatic_refresh_enabled: boolean;
  automatic_refresh_interval_minutes: number;
  automatic_refresh_timezone: string;
  manual_refresh: ManualRefreshCapability;
  latest_system_activity_at?: string | null;
  latest_successful_collection_at?: string | null;
  latest_successful_discovery_at?: string | null;
  latest_video_statistics_at?: string | null;
  active_channel_count?: number | null;
  fresh_channel_count?: number | null;
  delayed_channel_count?: number | null;
  overdue_channel_count?: number | null;
  paused_channel_count?: number | null;
  inactive_channel_count?: number | null;
  failed_attempt_channel_count?: number | null;
  operation_state?: string | null;
  operation_message?: string | null;
  channels?: CollectionChannelStatus[];
}

export interface SystemCollectionStatus extends Partial<
  Omit<CollectionStatus, "manual_refresh">
> {
  manual_refresh?: ManualRefreshCapability | null;
  scheduler_state?: string | null;
  scheduler_heartbeat_at?: string | null;
  worker_state?: string | null;
  worker_heartbeat_at?: string | null;
  current_job?:
    | {
        id?: Identifier | null;
        state?: string | null;
        channel_id?: Identifier | null;
        started_at?: string | null;
        updated_at?: string | null;
      }
    | string
    | null;
  queue_length?: number | null;
  failed_job_count?: number | null;
  due_channels?: number | null;
  due_videos?: number | null;
  quota_protection_active?: boolean | null;
  leases?: Array<{
    lock_key: string;
    state: string;
    heartbeat_at?: string | null;
    expires_at?: string | null;
  }>;
}

export interface SystemStatus {
  generated_at?: string | null;
  overall_status?: string | null;
  services?: ServiceHealth[];
  collector_last_success?: string | null;
  report_last_success?: string | null;
  queue_depth?: number | null;
  error_rate?: number | null;
  failed_jobs?: number | null;
  stale_channels?: number | null;
  backup_status?: ServiceHealth | null;
  model_status?: ServiceHealth | null;
  collection?: SystemCollectionStatus | null;
}

export interface CircuitBreakerStatus {
  key?: string | null;
  active?: boolean | null;
  state?: string | null;
  reason?: string | null;
  retry_at?: string | null;
  consecutive_failures?: number | null;
  items?: CircuitBreakerStatus[] | null;
}

export interface QuotaStatus {
  date?: string | null;
  used?: number | null;
  limit?: number | null;
  remaining?: number | null;
  usable_remaining?: number | null;
  reserve_percent?: number | null;
  percent_used?: number | null;
  status?: "normal" | "warning" | "critical" | "degraded" | string | null;
  projected_exhaustion_at?: string | null;
  reset_at?: string | null;
  warning_thresholds?: number[] | Record<string, number> | null;
  emergency_stop_percent?: number | null;
  protection_active?: boolean | null;
  circuit_breaker?:
    CircuitBreakerStatus | CircuitBreakerStatus[] | boolean | string | null;
  deferred_jobs?: number | null;
  hourly_usage?: Array<{
    hour_start: string;
    endpoint: string;
    requests: number;
    units: number;
  }>;
  endpoint_usage?: Array<{
    endpoint: string;
    units: number;
    requests?: number | null;
  }>;
}

export interface CostItem {
  category: string;
  current_usage?: number | null;
  unit?: string | null;
  estimated_cost?: number | null;
  budget?: number | null;
  status?: string | null;
}

export interface CostSummary {
  currency?: string | null;
  period?: string | null;
  estimated_monthly_total?: number | null;
  monthly_budget?: number | null;
  items?: CostItem[];
  generated_at?: string | null;
}

export interface ComplianceSettings {
  accepted?: boolean;
  accepted_at?: string | null;
  accepted_by?: string | null;
  review_reference?: string | null;
  review_recorded_at?: string | null;
  runtime_policy_authorized?: boolean;
  advanced_derived_metrics_enabled?: boolean;
  retention_days?: number | null;
  metadata_refresh_days?: number | null;
  checklist?: Array<{
    label: string;
    complete: boolean;
    detail?: string | null;
  }>;
}

export interface AppSettings {
  organization_name?: string | null;
  timezone?: string | null;
  reporting_time?: string | null;
  automatic_channel_refresh_enabled?: boolean | null;
  automatic_channel_refresh_interval_minutes?: number | null;
  automatic_channel_refresh_timezone?: string | null;
  report_frequency?: string | null;
  alert_sensitivity?: string | null;
  owned_channel_connected?: boolean;
  ml_provider?: string | null;
  email_configured?: boolean;
  branding_name?: string | null;
  default_appearance?: "light" | "dark" | null;
  branding_accent?: string | null;
  branding_logo_data_url?: string | null;
  user_role?: string | null;
  credential_status?: {
    youtube_api_key?: boolean;
    youtube_oauth?: boolean;
    youtube_oauth_connected?: boolean;
    smtp?: boolean;
  } | null;
  compliance?: ComplianceSettings | null;
}

export interface YouTubeOAuthStatus {
  provider?: string | null;
  configured: boolean;
  connected: boolean;
  usable: boolean;
  status: string;
  scopes: string[];
  data_scope?: string | null;
  separate_from_public_metrics?: boolean;
  credential_lifecycle_status?: string | null;
  analytics_collection_status: string;
  expires_at?: string | null;
  last_refreshed_at?: string | null;
  refresh_available?: boolean;
  requires_reauthorization?: boolean;
  missing_scopes?: string[];
  authorization_review_due?: boolean;
  authorization_review_due_at?: string | null;
}

export interface OwnedAnalyticsCollectionResult {
  status: string;
  data_scope?: string | null;
  provenance?: string | null;
  separate_from_public_metrics?: boolean;
  metric_scope?: string | null;
  requested_start_date?: string | null;
  requested_end_date?: string | null;
  activity_timezone?: string | null;
  videos_requested?: number;
  rows_received?: number;
  snapshots_created?: number;
  snapshots_updated?: number;
  snapshots_unchanged?: number;
  limitations?: {
    locally_known_videos_only?: boolean;
    maximum_recent_videos_per_channel?: number;
    maximum_lookback_days?: number;
    thumbnail_impressions_collected?: boolean;
    thumbnail_impression_ctr_collected?: boolean;
    reason?: string | null;
  } | null;
}

export interface ApiCollection<T> {
  items: T[];
  next_cursor?: string | null;
  previous_cursor?: string | null;
  total?: number | null;
  limit?: number | null;
  page?: number | null;
  page_size?: number | null;
  total_pages?: number | null;
  result_start?: number | null;
  result_end?: number | null;
  sort_capabilities?: Record<
    string,
    {
      available?: boolean;
      reason?: string | null;
    }
  > | null;
  collection_status?: {
    state?: "fresh" | "delayed" | "stale" | "collection_failed" | string | null;
    label?: string | null;
    database_collected_at?: string | null;
    database_collected_at_local?: string | null;
    latest_statistics_observed_at?: string | null;
    latest_system_activity_at?: string | null;
    latest_successful_collection_at?: string | null;
    latest_successful_discovery_at?: string | null;
    latest_video_statistics_at?: string | null;
    active_channel_count?: number | null;
    fresh_channel_count?: number | null;
    delayed_channel_count?: number | null;
    overdue_channel_count?: number | null;
    paused_channel_count?: number | null;
    inactive_channel_count?: number | null;
    failed_attempt_channel_count?: number | null;
    channels?: CollectionChannelStatus[];
    age_seconds?: number | null;
    timezone?: string | null;
    message?: string | null;
    status_tooltip?: string | null;
    schedule_basis?: {
      source?: string | null;
      configured_intervals_minutes?: number[];
      active_channel_count?: number | null;
      failed_channel_count?: number | null;
      uses_hardcoded_age_thresholds?: boolean;
    } | null;
    health_path?: string | null;
    is_real_time?: boolean;
  } | null;
  data_last_collected?: string | null;
  freshness?: Freshness | null;
  data_mode?: DataMode;
}
