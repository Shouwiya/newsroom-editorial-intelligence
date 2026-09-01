from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

from app.enums import (
    AvailabilityStatus,
    EventState,
    EventTypeSource,
    Provenance,
    VideoType,
)


@dataclass(frozen=True, slots=True)
class ChannelData:
    youtube_channel_id: str
    name: str
    uploads_playlist_id: str | None
    observed_at: datetime
    subscriber_count: int | None
    total_view_count: int | None
    total_video_count: int | None
    handle: str | None = None
    description: str | None = None
    thumbnail_url: str | None = None
    country: str | None = None
    default_language: str | None = None


@dataclass(frozen=True, slots=True)
class VideoData:
    youtube_video_id: str
    title: str
    description: str
    published_at: datetime
    observed_at: datetime
    view_count: int | None
    like_count: int | None
    comment_count: int | None
    duration_seconds: int | None
    concurrent_viewer_count: int | None = None
    tags: list[str] = field(default_factory=list)
    category_id: str | None = None
    category_label: str | None = None
    thumbnails: dict[str, Any] = field(default_factory=dict)
    video_type: VideoType = VideoType.STANDARD
    live_status: str | None = None
    event_state: EventState = EventState.NOT_APPLICABLE
    event_type_source: EventTypeSource = EventTypeSource.UNCONFIRMED
    event_type_review_required: bool = False
    language: str | None = None
    availability_status: AvailabilityStatus = AvailabilityStatus.AVAILABLE
    raw_audit: dict[str, Any] = field(default_factory=dict)
    derived_classification_applied: bool = True


@dataclass(frozen=True, slots=True)
class CollectionBatch:
    provider_name: str
    provenance: Provenance
    channel: ChannelData
    videos: list[VideoData]
    next_cursor: str | None
    collected_at: datetime | None = None
    uploads_discovered: bool = True
    channel_statistics_refreshed: bool = True
    endpoint_usage: dict[str, int] = field(default_factory=dict)
    quota_consumed: int = 0
    synthetic: bool = False
    collector_version: str = "1.0"


class Provider(Protocol):
    name: str
    provenance: Provenance

    async def collect(
        self,
        *,
        youtube_channel_id: str,
        uploads_playlist_id: str | None,
        cursor: str | None,
        refresh_video_ids: list[str] | None = None,
        discover_uploads: bool = True,
        refresh_channel_statistics: bool = True,
        channel_context: ChannelData | None = None,
        initial_lookback_hours: int | None = None,
        missing_boundary_published_at: datetime | None = None,
    ) -> CollectionBatch: ...
