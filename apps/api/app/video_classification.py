from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.enums import EventState, EventTypeSource, VideoFormat, VideoType

VIDEO_FORMAT_CLASSIFICATION_VERSION = "youtube-public-v3"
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
    event_state: EventState
    event_type_source: EventTypeSource
    event_type_review_required: bool
    public_format: VideoFormat
    signals: dict[str, Any]


def youtube_source_lifecycle(
    live_broadcast_content: str | None,
    live_streaming_details: Mapping[str, Any] | None,
) -> tuple[str | None, EventState]:
    """Map YouTube's own lifecycle fields without assigning a custom event type."""

    details = live_streaming_details or {}
    event_state = EventState.NOT_APPLICABLE
    if details.get("actualEndTime"):
        event_state = EventState.COMPLETED
    elif live_broadcast_content == "live":
        event_state = EventState.IN_PROGRESS
    elif live_broadcast_content == "upcoming":
        event_state = EventState.UPCOMING
    elif details.get("actualStartTime"):
        event_state = (
            EventState.COMPLETED if live_broadcast_content == "none" else EventState.IN_PROGRESS
        )
    elif details.get("scheduledStartTime"):
        event_state = EventState.UPCOMING
    return (
        {
            EventState.UPCOMING: "upcoming",
            EventState.IN_PROGRESS: "live",
            EventState.COMPLETED: "completed",
        }.get(event_state),
        event_state,
    )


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
        if live_status == "upcoming":
            return VideoFormat.UPCOMING_PREMIERE
        if live_status == "live":
            return VideoFormat.PREMIERING_NOW
        if live_status == "completed":
            return VideoFormat.PREMIERED
        return VideoFormat.PREMIERE
    if video_type == VideoType.LIVE_EVENT_UNCONFIRMED:
        if live_status == "upcoming":
            return VideoFormat.UPCOMING_LIVE_EVENT
        if live_status == "live":
            return VideoFormat.LIVE_EVENT_NOW
        if live_status == "completed":
            return VideoFormat.COMPLETED_LIVE_EVENT
        return VideoFormat.LIVE_EVENT_UNCONFIRMED
    return VideoFormat.STANDARD


def event_display_label(video_type: VideoType, event_state: EventState) -> str:
    if video_type == VideoType.LIVESTREAM:
        return {
            EventState.UPCOMING: "Upcoming livestream",
            EventState.IN_PROGRESS: "Live now",
            EventState.COMPLETED: "Completed livestream",
        }.get(event_state, "Livestream")
    if video_type == VideoType.PREMIERE:
        return {
            EventState.UPCOMING: "Upcoming premiere",
            EventState.IN_PROGRESS: "Premiering now",
            EventState.COMPLETED: "Premiered",
        }.get(event_state, "Premiere")
    if video_type == VideoType.LIVE_EVENT_UNCONFIRMED:
        return {
            EventState.UPCOMING: "Upcoming live event",
            EventState.IN_PROGRESS: "Live event now",
            EventState.COMPLETED: "Completed live event",
        }.get(event_state, "Live event — type unconfirmed")
    if video_type == VideoType.SHORT:
        return "Short"
    return "Standard"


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

    live_status, event_state = youtube_source_lifecycle(
        live_broadcast_content, live_streaming_details
    )

    marker = _short_marker(title, description, tags)
    portrait = _portrait_thumbnail(thumbnails)
    observed_publication = (
        published_at.replace(tzinfo=UTC)
        if published_at.tzinfo is None
        else published_at.astimezone(UTC)
    )
    duration_supports_short = (
        duration_seconds is not None and 0 < duration_seconds <= LEGACY_SHORT_MAX_DURATION_SECONDS
    ) or (
        duration_seconds is not None
        and 0 < duration_seconds <= SHORT_MAX_DURATION_SECONDS
        and observed_publication >= THREE_MINUTE_SHORTS_CUTOFF
    )
    short_detected = marker is not None or (duration_supports_short and portrait)

    if event_state != EventState.NOT_APPLICABLE:
        # Public lifecycle fields establish that this is a live event, but do
        # not reliably distinguish a true livestream from a prerecorded
        # Premiere. Preserve that ambiguity for administrator review.
        video_type = VideoType.LIVE_EVENT_UNCONFIRMED
        event_type_source = EventTypeSource.UNCONFIRMED
        review_required = True
    elif short_detected:
        video_type = VideoType.SHORT
        event_type_source = EventTypeSource.INFERRED
        review_required = False
    else:
        video_type = VideoType.STANDARD
        event_type_source = EventTypeSource.API_CONFIRMED
        review_required = False

    public_format = public_video_format(video_type, live_status)
    return VideoClassification(
        video_type=video_type,
        live_status=live_status,
        event_state=event_state,
        event_type_source=event_type_source,
        event_type_review_required=review_required,
        public_format=public_format,
        signals={
            "live_broadcast_content": live_broadcast_content,
            "scheduled_start_time": scheduled_start,
            "actual_start_time": actual_start,
            "actual_end_time": actual_end,
            "concurrent_viewers_reported": details.get("concurrentViewers") is not None,
            "event_state": event_state.value,
            "event_state_source": (
                EventTypeSource.API_CONFIRMED.value
                if event_state != EventState.NOT_APPLICABLE
                else EventTypeSource.UNCONFIRMED.value
            ),
            "event_type_source": event_type_source.value,
            "review_required": review_required,
            "limitation": (
                "YouTube public lifecycle fields do not reliably distinguish "
                "a livestream from a Premiere."
                if review_required
                else None
            ),
            "short_marker": marker,
            "duration_seconds": duration_seconds,
            "published_at": observed_publication.isoformat(),
            "duration_supports_short": duration_supports_short,
            "portrait_thumbnail": portrait,
        },
    )
