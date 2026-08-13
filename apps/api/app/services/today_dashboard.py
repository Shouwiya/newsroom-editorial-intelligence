from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.metrics import ensure_utc
from app.models import Channel, Video, VideoStatisticSnapshot
from app.presentation import freshness
from app.schemas_today import TodayDashboardV2, TodayFreshnessFilter, TodayWindowKey
from app.services.collection_freshness import collection_freshness_summary
from app.services.scheduler import automatic_refresh_enabled

TODAY_EVIDENCE_SAMPLE_LIMIT = 50
WINDOW_HOURS: dict[TodayWindowKey, int] = {"6h": 6, "12h": 12, "24h": 24, "48h": 48, "7d": 168}
WINDOW_LABELS: dict[TodayWindowKey, str] = {
    "6h": "Last 6 hours",
    "12h": "Last 12 hours",
    "24h": "Last 24 hours",
    "48h": "Last 48 hours",
    "7d": "Last 7 days",
}
BUCKET_COUNTS: dict[TodayWindowKey, int] = {"6h": 12, "12h": 12, "24h": 12, "48h": 12, "7d": 14}


class TodayScopeNotFoundError(ValueError):
    pass


def current_reporting_timezone(settings: Settings) -> str:
    """Current configuration adapter; 5A can replace its source without changing the contract."""
    try:
        ZoneInfo(settings.timezone)
    except ZoneInfoNotFoundError:
        return "UTC"
    return settings.timezone


def _thumbnail(video: Video) -> str | None:
    for key in ("maxres", "standard", "high", "medium", "default"):
        candidate = video.thumbnails.get(key)
        if isinstance(candidate, dict) and candidate.get("url"):
            return str(candidate["url"])
    return None


def _as_datetime(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _selected_freshness_state(state: str, requested: TodayFreshnessFilter) -> bool:
    if requested == "all":
        return True
    if requested == "fresh":
        return state == "fresh"
    return state != "fresh"


def _bucket_index(
    observed_at: datetime, *, start: datetime, bucket_seconds: int, count: int
) -> int:
    elapsed = max(0, int((ensure_utc(observed_at) - start).total_seconds()))
    return min(count - 1, elapsed // bucket_seconds)


def _latest_refresh(freshness_summary: dict[str, Any]) -> datetime | None:
    candidates = [
        _as_datetime(freshness_summary.get("latest_successful_collection_at")),
        _as_datetime(freshness_summary.get("latest_video_statistics_at")),
        _as_datetime(freshness_summary.get("latest_successful_discovery_at")),
    ]
    return max((ensure_utc(value) for value in candidates if value is not None), default=None)


def build_today_dashboard_v2(
    session: Session,
    settings: Settings,
    *,
    organization_id: str,
    window_key: TodayWindowKey = "24h",
    channel_id: str | None = None,
    freshness_filter: TodayFreshnessFilter = "all",
    as_of: datetime | None = None,
) -> TodayDashboardV2:
    generated_at = ensure_utc(as_of or datetime.now(UTC))
    timezone_name = current_reporting_timezone(settings)
    local_timezone = ZoneInfo(timezone_name)
    hours = WINDOW_HOURS[window_key]
    window_start = generated_at - timedelta(hours=hours)
    bucket_count = BUCKET_COUNTS[window_key]
    bucket_seconds = int((generated_at - window_start).total_seconds()) // bucket_count

    freshness_summary = collection_freshness_summary(
        session,
        settings,
        organization_id=organization_id,
        automatic_refresh_enabled=automatic_refresh_enabled(
            session,
            organization_id=organization_id,
        ),
        as_of=generated_at,
    )
    freshness_by_channel = {str(row["channel_id"]): row for row in freshness_summary["channels"]}
    all_channels = list(
        session.scalars(
            select(Channel)
            .where(
                Channel.organization_id == organization_id,
                Channel.is_active.is_(True),
            )
            .order_by(Channel.priority, Channel.name, Channel.id)
        ).all()
    )
    if channel_id is not None and not any(channel.id == channel_id for channel in all_channels):
        raise TodayScopeNotFoundError("The selected monitored channel was not found.")

    selected_channels = [
        channel
        for channel in all_channels
        if (channel_id is None or channel.id == channel_id)
        and _selected_freshness_state(
            str(freshness_by_channel.get(channel.id, {}).get("state", "unknown")),
            freshness_filter,
        )
    ]
    selected_channel_ids = [channel.id for channel in selected_channels]

    video_rows: list[tuple[Video, Channel]] = []
    if selected_channel_ids:
        video_rows = list(
            session.execute(
                select(Video, Channel)
                .join(Channel, Channel.id == Video.channel_id)
                .where(
                    Video.channel_id.in_(selected_channel_ids),
                    Video.published_at >= window_start,
                    Video.published_at <= generated_at,
                )
                .order_by(Video.published_at.desc(), Video.id)
            )
            .tuples()
            .all()
        )

    video_ids = [video.id for video, _channel in video_rows]
    snapshots_by_video: dict[str, list[VideoStatisticSnapshot]] = defaultdict(list)
    if video_ids:
        snapshot_rows = list(
            session.scalars(
                select(VideoStatisticSnapshot)
                .join(Video, Video.id == VideoStatisticSnapshot.video_id)
                .where(
                    VideoStatisticSnapshot.video_id.in_(video_ids),
                    VideoStatisticSnapshot.observed_at >= window_start,
                    VideoStatisticSnapshot.observed_at <= generated_at,
                    VideoStatisticSnapshot.validity_status == "valid",
                    VideoStatisticSnapshot.source == Video.provenance,
                )
                .order_by(
                    VideoStatisticSnapshot.video_id,
                    VideoStatisticSnapshot.observed_at,
                    VideoStatisticSnapshot.id,
                )
            ).all()
        )
        for snapshot in snapshot_rows:
            snapshots_by_video[snapshot.video_id].append(snapshot)

    buckets: list[dict[str, Any]] = []
    for index in range(bucket_count):
        bucket_start = window_start + timedelta(seconds=bucket_seconds * index)
        bucket_end = (
            generated_at
            if index == bucket_count - 1
            else window_start + timedelta(seconds=bucket_seconds * (index + 1))
        )
        buckets.append(
            {
                "id": f"bucket-{index:02d}",
                "start": bucket_start,
                "end": bucket_end,
                "label": bucket_start.astimezone(local_timezone)
                .strftime("%d %b, %I %p" if window_key == "7d" else "%I:%M %p")
                .lstrip("0"),
                "upload_count": 0,
                "view_movement": None,
                "views_added": None,
                "source_correction_change": None,
                "observation_pairs": 0,
            }
        )

    missing_observations = 0
    insufficient_observations = 0
    comparable_videos = 0
    valid_observation_count = 0
    source_correction_pairs = 0
    current_views_total = 0
    current_views_available_videos = 0
    total_views_added = 0
    total_source_correction = 0
    total_pairs = 0
    evidence_rows: list[dict[str, Any]] = []

    for video, channel in video_rows:
        published_bucket_index = _bucket_index(
            video.published_at,
            start=window_start,
            bucket_seconds=bucket_seconds,
            count=bucket_count,
        )
        buckets[published_bucket_index]["upload_count"] += 1
        snapshots = snapshots_by_video.get(video.id, [])
        valid_observation_count += len(snapshots)
        usable_views = [snapshot for snapshot in snapshots if snapshot.view_count is not None]
        if not snapshots:
            missing_observations += 1
        elif len(usable_views) < 2:
            insufficient_observations += 1
        else:
            comparable_videos += 1

        latest = snapshots[-1] if snapshots else None
        if latest is not None and latest.view_count is not None:
            current_views_total += latest.view_count
            current_views_available_videos += 1

        video_movement = 0
        video_pair_count = 0
        movement_bucket_ids: set[str] = set()
        for previous, current in zip(usable_views, usable_views[1:], strict=False):
            assert previous.view_count is not None
            assert current.view_count is not None
            delta = current.view_count - previous.view_count
            index = _bucket_index(
                current.observed_at,
                start=window_start,
                bucket_seconds=bucket_seconds,
                count=bucket_count,
            )
            bucket = buckets[index]
            bucket["observation_pairs"] += 1
            bucket["view_movement"] = int(bucket["view_movement"] or 0) + delta
            bucket["views_added"] = int(bucket["views_added"] or 0) + max(0, delta)
            bucket["source_correction_change"] = int(bucket["source_correction_change"] or 0) + min(
                0, delta
            )
            movement_bucket_ids.add(str(bucket["id"]))
            total_pairs += 1
            video_pair_count += 1
            video_movement += delta
            if delta >= 0:
                total_views_added += delta
            else:
                total_source_correction += delta
                source_correction_pairs += 1

        if len(evidence_rows) < TODAY_EVIDENCE_SAMPLE_LIMIT:
            statistics_freshness = freshness(
                latest.observed_at if latest else None,
                channel.collection_frequency_minutes,
                as_of=generated_at,
                delayed_multiplier=settings.freshness_delayed_multiplier,
                stale_multiplier=settings.freshness_stale_multiplier,
            )
            evidence_rows.append(
                {
                    "id": video.id,
                    "youtube_video_id": video.youtube_video_id,
                    "title": video.title,
                    "channel_id": channel.id,
                    "channel_name": channel.name,
                    "thumbnail_url": _thumbnail(video),
                    "published_at": ensure_utc(video.published_at),
                    "source_url": f"https://www.youtube.com/watch?v={video.youtube_video_id}",
                    "source": video.provenance.value,
                    "views": latest.view_count if latest else None,
                    "likes": latest.like_count if latest else None,
                    "comments": latest.comment_count if latest else None,
                    "statistics_observed_at": (ensure_utc(latest.observed_at) if latest else None),
                    "view_movement": video_movement if video_pair_count else None,
                    "observation_count": len(snapshots),
                    "freshness_state": str(statistics_freshness["state"]),
                    "published_bucket_id": str(buckets[published_bucket_index]["id"]),
                    "movement_bucket_ids": sorted(movement_bucket_ids),
                }
            )

    total_videos = len(video_rows)
    videos_with_observations = total_videos - missing_observations
    coverage_percent = round(comparable_videos / total_videos * 100, 1) if total_videos else None
    stale_channel_rows = [
        freshness_by_channel.get(channel.id, {})
        for channel in selected_channels
        if str(freshness_by_channel.get(channel.id, {}).get("state", "unknown")) != "fresh"
    ]
    fresh_channels = len(selected_channels) - len(stale_channel_rows)
    truncated = total_videos > TODAY_EVIDENCE_SAMPLE_LIMIT
    exceptions: list[dict[str, Any]] = []
    if stale_channel_rows:
        exceptions.append(
            {
                "code": "channel_freshness_attention",
                "title": "Channel collection needs attention",
                "detail": "One or more selected channels are delayed, overdue, or paused.",
                "count": len(stale_channel_rows),
                "severity": "warning",
            }
        )
    if missing_observations:
        exceptions.append(
            {
                "code": "missing_observations",
                "title": "Statistics are missing",
                "detail": "No valid stored statistics observation exists in this window.",
                "count": missing_observations,
                "severity": "warning",
            }
        )
    if insufficient_observations:
        exceptions.append(
            {
                "code": "insufficient_observations",
                "title": "Movement is unavailable",
                "detail": "At least two stored view observations are required for movement.",
                "count": insufficient_observations,
                "severity": "info",
            }
        )
    if source_correction_pairs:
        exceptions.append(
            {
                "code": "source_corrections",
                "title": "Source corrections are present",
                "detail": "Negative changes are retained as source corrections, not audience loss.",
                "count": source_correction_pairs,
                "severity": "info",
            }
        )
    if truncated:
        exceptions.append(
            {
                "code": "evidence_sample_truncated",
                "title": "Evidence table is a bounded sample",
                "detail": (
                    "Complete aggregates include every match; the table shows "
                    "the newest bounded sample."
                ),
                "count": total_videos - TODAY_EVIDENCE_SAMPLE_LIMIT,
                "severity": "info",
            }
        )

    last_refresh = _latest_refresh(freshness_summary)
    return TodayDashboardV2.model_validate(
        {
            "data_mode": "demo" if settings.demo_mode else "live",
            "generated_at": generated_at,
            "scope": {
                "window": {
                    "key": window_key,
                    "label": WINDOW_LABELS[window_key],
                    "start": window_start,
                    "end": generated_at,
                    "timezone": timezone_name,
                },
                "channel_id": channel_id,
                "freshness": freshness_filter,
                "channel_options": [
                    {
                        "id": channel.id,
                        "name": channel.name,
                        "freshness_state": str(
                            freshness_by_channel.get(channel.id, {}).get("state", "unknown")
                        ),
                        "selected": channel in selected_channels,
                    }
                    for channel in all_channels
                ],
            },
            "summary": {
                "channels_included": len(selected_channels),
                "uploads_observed": total_videos,
                "current_views_total": (
                    current_views_total if current_views_available_videos else None
                ),
                "current_views_available_videos": current_views_available_videos,
                "views_added": total_views_added if total_pairs else None,
                "source_correction_change": total_source_correction if total_pairs else None,
                "observation_coverage_percent": coverage_percent,
                "videos_with_comparable_observations": comparable_videos,
                "fresh_channels": fresh_channels,
                "attention_channels": len(stale_channel_rows),
                "exception_count": sum(item["count"] for item in exceptions),
                "last_successful_stored_refresh": last_refresh,
            },
            "chart": {
                "bucket_minutes": bucket_seconds // 60,
                "calculation_notice": (
                    "View movement is independently calculated by subtracting consecutive "
                    "valid stored public observations and assigning each difference to the "
                    "later observation bucket. Empty movement buckets remain unavailable."
                ),
                "buckets": buckets,
            },
            "evidence": {
                "rows": evidence_rows,
                "sample_size": len(evidence_rows),
                "sample_limit": TODAY_EVIDENCE_SAMPLE_LIMIT,
                "total_matching_count": total_videos,
                "truncated": truncated,
                "selection_notice": (
                    "Chart selection filters this bounded evidence sample only; complete "
                    "summary and chart aggregates always retain the full selected scope."
                ),
            },
            "data_quality": {
                "total_videos": total_videos,
                "videos_with_observations": videos_with_observations,
                "videos_with_comparable_observations": comparable_videos,
                "missing_observations": missing_observations,
                "insufficient_observations": insufficient_observations,
                "valid_observation_count": valid_observation_count,
                "source_correction_pairs": source_correction_pairs,
                "stale_channels": [
                    {
                        "channel_id": str(row.get("channel_id")),
                        "channel_name": str(row.get("channel_name")),
                        "state": str(row.get("state", "unknown")),
                        "reason": str(row.get("reason", "Freshness evidence is unavailable.")),
                        "last_success_at": _as_datetime(row.get("last_success_at")),
                    }
                    for row in stale_channel_rows
                ],
                "exceptions": exceptions,
                "coverage_percent": coverage_percent,
                "last_refresh": last_refresh,
            },
            "source_notice": (
                "Synthetic demonstration records are used in this environment. Movement and "
                "coverage are calculated from stored observations. Dashboard generation makes "
                "zero additional provider requests."
                if settings.demo_mode
                else "Public channel and video metadata and statistics are sourced from stored "
                "YouTube API observations. Movement and coverage are independently calculated "
                "by Newsroom Editorial Intelligence and are not supplied by YouTube. Dashboard "
                "generation makes zero additional provider requests."
            ),
        }
    )
