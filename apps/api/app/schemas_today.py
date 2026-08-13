from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas import StrictModel

TodayWindowKey = Literal["6h", "12h", "24h", "48h", "7d"]
TodayFreshnessFilter = Literal["all", "fresh", "attention"]


class TodayWindowV2(StrictModel):
    key: TodayWindowKey
    label: str
    start: datetime
    end: datetime
    timezone: str


class TodayChannelOptionV2(StrictModel):
    id: str
    name: str
    freshness_state: str
    selected: bool


class TodayScopeV2(StrictModel):
    window: TodayWindowV2
    channel_id: str | None
    freshness: TodayFreshnessFilter
    channel_options: list[TodayChannelOptionV2]


class TodaySummaryV2(StrictModel):
    channels_included: int = Field(ge=0)
    uploads_observed: int = Field(ge=0)
    current_views_total: int | None
    current_views_available_videos: int = Field(ge=0)
    views_added: int | None
    source_correction_change: int | None
    observation_coverage_percent: float | None = Field(default=None, ge=0, le=100)
    videos_with_comparable_observations: int = Field(ge=0)
    fresh_channels: int = Field(ge=0)
    attention_channels: int = Field(ge=0)
    exception_count: int = Field(ge=0)
    last_successful_stored_refresh: datetime | None


class TodayChartBucketV2(StrictModel):
    id: str
    start: datetime
    end: datetime
    label: str
    upload_count: int = Field(ge=0)
    view_movement: int | None
    views_added: int | None
    source_correction_change: int | None
    observation_pairs: int = Field(ge=0)


class TodayChartV2(StrictModel):
    bucket_minutes: int = Field(gt=0)
    primary_metric: Literal["view_movement"] = "view_movement"
    calculation_notice: str
    buckets: list[TodayChartBucketV2]


class TodayEvidenceRowV2(StrictModel):
    id: str
    youtube_video_id: str
    title: str
    channel_id: str
    channel_name: str
    thumbnail_url: str | None
    published_at: datetime
    source_url: str
    source: str
    views: int | None
    likes: int | None
    comments: int | None
    statistics_observed_at: datetime | None
    view_movement: int | None
    observation_count: int = Field(ge=0)
    freshness_state: str
    published_bucket_id: str
    movement_bucket_ids: list[str]


class TodayEvidenceSampleV2(StrictModel):
    rows: list[TodayEvidenceRowV2]
    sample_size: int = Field(ge=0)
    sample_limit: int = Field(gt=0)
    total_matching_count: int = Field(ge=0)
    truncated: bool
    selection_notice: str


class TodayStaleChannelV2(StrictModel):
    channel_id: str
    channel_name: str
    state: str
    reason: str
    last_success_at: datetime | None


class TodayExceptionV2(StrictModel):
    code: str
    title: str
    detail: str
    count: int = Field(ge=0)
    severity: Literal["info", "warning"]


class TodayDataQualityV2(StrictModel):
    total_videos: int = Field(ge=0)
    videos_with_observations: int = Field(ge=0)
    videos_with_comparable_observations: int = Field(ge=0)
    missing_observations: int = Field(ge=0)
    insufficient_observations: int = Field(ge=0)
    valid_observation_count: int = Field(ge=0)
    source_correction_pairs: int = Field(ge=0)
    stale_channels: list[TodayStaleChannelV2]
    exceptions: list[TodayExceptionV2]
    coverage_percent: float | None = Field(default=None, ge=0, le=100)
    last_refresh: datetime | None


class TodayDashboardV2(StrictModel):
    contract_version: Literal["today-raw-v2"] = "today-raw-v2"
    data_mode: Literal["live", "demo"]
    derived_analytics_enabled: Literal[False] = False
    generated_at: datetime
    scope: TodayScopeV2
    summary: TodaySummaryV2
    chart: TodayChartV2
    evidence: TodayEvidenceSampleV2
    data_quality: TodayDataQualityV2
    source_notice: str
