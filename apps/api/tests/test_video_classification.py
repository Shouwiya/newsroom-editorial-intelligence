from __future__ import annotations

from datetime import UTC, datetime

from app.enums import EventState, EventTypeSource, VideoFormat, VideoType
from app.video_classification import (
    classify_youtube_video,
    event_display_label,
    public_video_format,
)


def classify(**overrides: object):
    values: dict[str, object] = {
        "title": "Ordinary upload",
        "description": "",
        "tags": [],
        "duration_seconds": 120,
        "published_at": datetime(2026, 7, 31, tzinfo=UTC),
        "thumbnails": {"default": {"width": 480, "height": 360}},
        "live_broadcast_content": "none",
        "live_streaming_details": {},
    }
    values.update(overrides)
    return classify_youtube_video(**values)  # type: ignore[arg-type]


def test_completed_livestream_uses_actual_end_time() -> None:
    result = classify(
        title="Evening bulletin",
        live_streaming_details={
            "scheduledStartTime": "2026-07-30T14:00:00Z",
            "actualStartTime": "2026-07-30T14:02:00Z",
            "actualEndTime": "2026-07-30T15:01:00Z",
        },
    )

    assert result.video_type == VideoType.LIVE_EVENT_UNCONFIRMED
    assert result.live_status == "completed"
    assert result.event_state == EventState.COMPLETED
    assert result.event_type_source == EventTypeSource.UNCONFIRMED
    assert result.event_type_review_required is True
    assert result.public_format == VideoFormat.COMPLETED_LIVE_EVENT


def test_current_and_upcoming_livestream_states_are_distinct() -> None:
    current = classify(
        live_broadcast_content="live",
        live_streaming_details={"actualStartTime": "2026-07-31T07:00:00Z"},
    )
    upcoming = classify(
        live_broadcast_content="upcoming",
        live_streaming_details={"scheduledStartTime": "2026-07-31T15:00:00Z"},
    )

    assert current.live_status == "live"
    assert current.public_format == VideoFormat.LIVE_EVENT_NOW
    assert upcoming.live_status == "upcoming"
    assert upcoming.public_format == VideoFormat.UPCOMING_LIVE_EVENT


def test_explicit_shorts_marker_is_classified_as_short() -> None:
    result = classify(title="Top story #YouTubeShorts")

    assert result.video_type == VideoType.SHORT
    assert result.event_type_source == EventTypeSource.INFERRED
    assert result.public_format == VideoFormat.SHORT
    assert result.signals["short_marker"] == "title:#youtubeshorts"


def test_short_duration_alone_does_not_reclassify_regular_upload() -> None:
    result = classify(title="Two-minute regular upload", duration_seconds=120)

    assert result.video_type == VideoType.STANDARD
    assert result.public_format == VideoFormat.STANDARD


def test_portrait_short_duration_combination_is_a_conservative_short_signal() -> None:
    result = classify(
        duration_seconds=180,
        thumbnails={"high": {"width": 720, "height": 1280}},
    )

    assert result.video_type == VideoType.SHORT
    assert result.signals["portrait_thumbnail"] is True


def test_pre_cutoff_portrait_two_minute_upload_is_not_assumed_to_be_short() -> None:
    result = classify(
        duration_seconds=120,
        published_at=datetime(2024, 10, 1, tzinfo=UTC),
        thumbnails={"high": {"width": 720, "height": 1280}},
    )

    assert result.video_type == VideoType.STANDARD


def test_livestream_signal_takes_priority_over_shorts_marker() -> None:
    result = classify(
        title="Live update #shorts",
        live_broadcast_content="live",
        live_streaming_details={"actualStartTime": "2026-07-31T07:00:00Z"},
    )

    assert result.video_type == VideoType.LIVE_EVENT_UNCONFIRMED
    assert result.public_format == VideoFormat.LIVE_EVENT_NOW


def test_public_format_falls_back_to_broad_livestream_for_legacy_rows() -> None:
    assert public_video_format(VideoType.LIVESTREAM, None) == VideoFormat.LIVESTREAM


def test_admin_confirmed_event_labels_cover_livestream_and_premiere_states() -> None:
    assert event_display_label(VideoType.LIVESTREAM, EventState.UPCOMING) == "Upcoming livestream"
    assert event_display_label(VideoType.PREMIERE, EventState.IN_PROGRESS) == "Premiering now"
    assert (
        event_display_label(
            VideoType.LIVE_EVENT_UNCONFIRMED,
            EventState.NOT_APPLICABLE,
        )
        == "Live event — type unconfirmed"
    )
