from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Mapping, Sequence

from app.enums import VideoFormat, VideoType

VIDEO_FORMAT_CLASSIFICATION_VERSION = "youtube-public-v2"
SHORT_MAX_DURATION_SECONDS = 180
LEGACY_SHORT_MAX_DURATION_SECONDS = 60
THREE_MINUTE_SHORTS_CUTOFF = datetime(2024, 10, 15, tzinfo=UTC)
_SHORT_HASHTAG = re.compile(r"(?<![\w])#(?:shorts|youtubeshorts|ytshorts)\b", re.IGNORECASE)
_SHORT_TAGS = frozenset(
    {
        "short",
        "shorts",
        "youtube short",
        "youtube shorts",
        "youtubeshorts",
        "ytshorts",
    }
)


@dataclass(frozen=True, slots=True)
class VideoClassification:
    video_type: VideoType
    live_status: str | None
    public_format: VideoFormat
    signals: dict[str, Any]


def public_video_format(video_type: VideoType, live_status: str | None) -> VideoFormat:
    if video_type == VideoType.LIVESTREAM:
        if live_status == "upcoming":
            return VideoFormat.UPCOMING_LIVESTREAM
        if live_status == "live":
            return VideoFormat.LIVE_NOW
        if live_status == "completed":
            return VideoFormat.COMPLETED_LIVESTREAM
        return VideoFormat.LIVESTREAM
    if video_type == VideoType.SHORT:
        return VideoFormat.SHORT
    if video_type == VideoType.PREMIERE:
        return VideoFormat.PREMIERE
    return VideoFormat.STANDARD


def classification_version(source_audit: Mapping[str, Any] | None) -> str | None:
    if not source_audit:
        return None
    classification = source_audit.get("format_classification")
    if not isinstance(classification, Mapping):
        return None
    version = classification.get("version")
    return str(version) if isinstance(version, str) and version else None


def _short_marker(title: str, description: str, tags: Sequence[str]) -> str | None:
    for source_name, value in (("title", title), ("description", description)):
        match = _SHORT_HASHTAG.search(value)
        if match:
            return f"{source_name}:{match.group(0).lower()}"
    for tag in tags:
        normalized = re.sub(r"\s+", " ", tag.strip().lstrip("#").lower())
        if normalized in _SHORT_TAGS:
            return f"tag:{tag}"
    return None


def _portrait_thumbnail(thumbnails: Mapping[str, Any]) -> bool:
    for candidate in thumbnails.values():
        if not isinstance(candidate, Mapping):
            continue
        width = candidate.get("width")
        height = candidate.get("height")
        if isinstance(width, int | float) and isinstance(height, int | float):
            if width > 0 and height > width * 1.1:
                return True
    return False


def classify_youtube_video(
    *,
    title: str,
    description: str,
    tags: Sequence[str],
    duration_seconds: int | None,
    published_at: datetime,
    thumbnails: Mapping[str, Any],
    live_broadcast_content: str | None,
    live_streaming_details: Mapping[str, Any] | None,
) -> VideoClassification:
    details = live_streaming_details or {}
    scheduled_start = details.get("scheduledStartTime")
    actual_start = details.get("actualStartTime")
    actual_end = details.get("actualEndTime")

    live_status: str | None = None
    if actual_end:
        live_status = "completed"
    elif live_broadcast_content == "live":
        live_status = "live"
    elif live_broadcast_content == "upcoming":
        live_status = "upcoming"
    elif actual_start:
        live_status = "completed" if live_broadcast_content == "none" else "live"
    elif scheduled_start:
        live_status = "upcoming"

    marker = _short_marker(title, description, tags)
    portrait = _portrait_thumbnail(thumbnails)
    observed_publication = (
        published_at.replace(tzinfo=UTC)
        if published_at.tzinfo is None
        else published_at.astimezone(UTC)
    )
    duration_supports_short = (
        duration_seconds is not None
        and 0 < duration_seconds <= LEGACY_SHORT_MAX_DURATION_SECONDS
    ) or (
        duration_seconds is not None
        and 0 < duration_seconds <= SHORT_MAX_DURATION_SECONDS
        and observed_publication >= THREE_MINUTE_SHORTS_CUTOFF
    )
    short_detected = marker is not None or (duration_supports_short and portrait)

    if live_status is not None:
        video_type = VideoType.LIVESTREAM
    elif short_detected:
        video_type = VideoType.SHORT
    else:
        video_type = VideoType.STANDARD

    public_format = public_video_format(video_type, live_status)
    return VideoClassification(
        video_type=video_type,
        live_status=live_status,
        public_format=public_format,
        signals={
            "live_broadcast_content": live_broadcast_content,
            "scheduled_start_time": scheduled_start,
            "actual_start_time": actual_start,
            "actual_end_time": actual_end,
            "concurrent_viewers_reported": details.get("concurrentViewers") is not None,
            "short_marker": marker,
            "duration_seconds": duration_seconds,
            "published_at": observed_publication.isoformat(),
            "duration_supports_short": duration_supports_short,
            "portrait_thumbnail": portrait,
        },
    )
