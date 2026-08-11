from __future__ import annotations

from datetime import datetime
from functools import partial
from statistics import median
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.enums import ChannelKind, Provenance
from app.metrics import ensure_utc
from app.models import (
    Channel,
    ChannelStatisticSnapshot,
    DerivedVideoMetric,
    Topic,
    Video,
    VideoStatisticSnapshot,
    VideoTopic,
)
from app.presentation import freshness, present_video
from app.services.collection import organization_live_derivation_allowed

TOPIC_VIDEO_SAMPLE_LIMIT = 100
CHANNEL_LIST_VIDEO_SAMPLE_LIMIT = 20


def policy_permitted_provenances(
    session: Session,
    *,
    organization_id: str,
    settings: Settings,
) -> tuple[Provenance, ...]:
    return tuple(
        provenance
        for provenance in Provenance
        if organization_live_derivation_allowed(
            session,
            organization_id=organization_id,
            provenance=provenance,
            settings=settings,
        )
    )


def _thumbnail_url(thumbnails: dict[str, Any]) -> str | None:
    for key in ("maxres", "standard", "high", "medium", "default"):
        candidate = thumbnails.get(key)
        if isinstance(candidate, dict) and candidate.get("url"):
            return str(candidate["url"])
    return None


def _sampled_view_sort(row: Any, *, views: dict[str, int | None]) -> int:
    value = views[str(row.video_id)]
    return value if value is not None else -1


def present_channels_bounded(
    session: Session,
    channels: list[Channel],
    settings: Settings,
    *,
    video_limit: int = CHANNEL_LIST_VIDEO_SAMPLE_LIMIT,
) -> dict[str, dict[str, Any]]:
    """Build list summaries with a fixed number of batched SQL reads."""
    if not channels:
        return {}
    channel_ids = [channel.id for channel in channels]
    channel_by_id = {channel.id: channel for channel in channels}
    upload_counts = {
        channel_id: int(count)
        for channel_id, count in session.execute(
            select(Video.channel_id, func.count(Video.id))
            .where(Video.channel_id.in_(channel_ids))
            .group_by(Video.channel_id)
        ).all()
    }
    derived_enabled = organization_live_derivation_allowed(
        session,
        organization_id=channels[0].organization_id,
        provenance=Provenance.YOUTUBE_PUBLIC,
        settings=settings,
    )
    if not derived_enabled:
        channel_snapshot_rank = (
            select(
                ChannelStatisticSnapshot.channel_id.label("channel_id"),
                ChannelStatisticSnapshot.subscriber_count.label("subscriber_count"),
                ChannelStatisticSnapshot.total_view_count.label("total_view_count"),
                ChannelStatisticSnapshot.total_video_count.label("total_video_count"),
                func.row_number()
                .over(
                    partition_by=ChannelStatisticSnapshot.channel_id,
                    order_by=(
                        ChannelStatisticSnapshot.observed_at.desc(),
                        ChannelStatisticSnapshot.id.desc(),
                    ),
                )
                .label("row_number"),
            )
            .join(Channel, Channel.id == ChannelStatisticSnapshot.channel_id)
            .where(
                ChannelStatisticSnapshot.channel_id.in_(channel_ids),
                ChannelStatisticSnapshot.source == Channel.provenance,
            )
            .subquery()
        )
        raw_snapshots = {
            str(row.channel_id): row
            for row in session.execute(
                select(channel_snapshot_rank).where(channel_snapshot_rank.c.row_number == 1)
            ).all()
        }
        return {
            channel.id: {
                "id": channel.id,
                "youtube_channel_id": channel.youtube_channel_id,
                "name": channel.name,
                "handle": channel.handle,
                "thumbnail_url": channel.thumbnail_url,
                "description": channel.description,
                "youtube_url": f"https://www.youtube.com/channel/{channel.youtube_channel_id}",
                "is_owned": channel.kind == ChannelKind.OWNED,
                "priority_tier": channel.priority.value,
                "active": channel.is_active,
                "upload_count": upload_counts.get(channel.id, 0),
                "cadence": f"{channel.collection_frequency_minutes} minute collection interval",
                "freshness": freshness(
                    channel.last_successfully_refreshed_at,
                    channel.collection_frequency_minutes,
                ),
                "subscriber_count": (
                    raw_snapshots[channel.id].subscriber_count
                    if channel.id in raw_snapshots
                    else None
                ),
                "total_view_count": (
                    raw_snapshots[channel.id].total_view_count
                    if channel.id in raw_snapshots
                    else None
                ),
                "total_video_count": (
                    raw_snapshots[channel.id].total_video_count
                    if channel.id in raw_snapshots
                    else None
                ),
                "first_seen": ensure_utc(channel.first_seen_at).isoformat(),
                "last_successfully_refreshed": (
                    ensure_utc(channel.last_successfully_refreshed_at).isoformat()
                    if channel.last_successfully_refreshed_at
                    else None
                ),
                "synthetic": channel.synthetic,
                "provenance": channel.provenance.value,
                "derived_analytics_enabled": False,
            }
            for channel in channels
        }

    video_rank = (
        select(
            Video.id.label("video_id"),
            Video.channel_id.label("channel_id"),
            Video.title.label("title"),
            Video.thumbnails.label("thumbnails"),
            Video.provenance.label("provenance"),
            Video.published_at.label("published_at"),
            func.row_number()
            .over(
                partition_by=Video.channel_id,
                order_by=(Video.published_at.desc(), Video.id.desc()),
            )
            .label("row_number"),
        )
        .where(Video.channel_id.in_(channel_ids))
        .subquery()
    )
    sampled_videos = session.execute(
        select(video_rank)
        .where(video_rank.c.row_number <= video_limit)
        .order_by(
            video_rank.c.channel_id,
            video_rank.c.published_at.desc(),
            video_rank.c.video_id.desc(),
        )
    ).all()
    sampled_by_channel: dict[str, list[Any]] = {channel_id: [] for channel_id in channel_ids}
    video_provenance: dict[str, Provenance] = {}
    for row in sampled_videos:
        sampled_by_channel[str(row.channel_id)].append(row)
        video_provenance[str(row.video_id)] = row.provenance
    video_ids = list(video_provenance)

    snapshots: dict[str, Any] = {}
    metrics: dict[str, Any] = {}
    topics: dict[str, str] = {}
    if video_ids:
        snapshot_rank = (
            select(
                VideoStatisticSnapshot.video_id.label("video_id"),
                VideoStatisticSnapshot.view_count.label("view_count"),
                func.row_number()
                .over(
                    partition_by=VideoStatisticSnapshot.video_id,
                    order_by=(
                        VideoStatisticSnapshot.observed_at.desc(),
                        VideoStatisticSnapshot.id.desc(),
                    ),
                )
                .label("row_number"),
            )
            .join(Video, Video.id == VideoStatisticSnapshot.video_id)
            .where(
                VideoStatisticSnapshot.video_id.in_(video_ids),
                VideoStatisticSnapshot.source == Video.provenance,
            )
            .subquery()
        )
        snapshots = {
            str(row.video_id): row
            for row in session.execute(
                select(snapshot_rank).where(snapshot_rank.c.row_number == 1)
            ).all()
        }

        metric_rank = (
            select(
                DerivedVideoMetric.video_id.label("video_id"),
                DerivedVideoMetric.view_acceleration.label("view_acceleration"),
                DerivedVideoMetric.actual_vs_expected_ratio.label("actual_vs_expected_ratio"),
                DerivedVideoMetric.momentum_status.label("momentum_status"),
                DerivedVideoMetric.explanation.label("explanation"),
                func.row_number()
                .over(
                    partition_by=DerivedVideoMetric.video_id,
                    order_by=(
                        DerivedVideoMetric.calculated_at.desc(),
                        DerivedVideoMetric.id.desc(),
                    ),
                )
                .label("row_number"),
            )
            .where(DerivedVideoMetric.video_id.in_(video_ids))
            .subquery()
        )
        candidate_metrics = {
            str(row.video_id): row
            for row in session.execute(
                select(metric_rank).where(metric_rank.c.row_number == 1)
            ).all()
        }
        permitted = policy_permitted_provenances(
            session,
            organization_id=channels[0].organization_id,
            settings=settings,
        )
        permitted_video_ids = [
            video_id for video_id, provenance in video_provenance.items() if provenance in permitted
        ]
        for video_id, metric in candidate_metrics.items():
            explanation = metric.explanation if isinstance(metric.explanation, dict) else {}
            source_value = explanation.get("source")
            try:
                source = (
                    Provenance(source_value)
                    if isinstance(source_value, str)
                    else video_provenance[video_id]
                )
            except (KeyError, ValueError):
                source = video_provenance[video_id]
            if source in permitted:
                metrics[video_id] = metric

        topic_rank = (
            select(
                VideoTopic.video_id.label("video_id"),
                Topic.canonical_label.label("canonical_label"),
                func.row_number()
                .over(
                    partition_by=VideoTopic.video_id,
                    order_by=(
                        VideoTopic.confidence.desc(),
                        Topic.canonical_label.asc(),
                        Topic.id.asc(),
                    ),
                )
                .label("row_number"),
            )
            .join(Topic, Topic.id == VideoTopic.topic_id)
            .where(
                VideoTopic.video_id.in_(permitted_video_ids),
                Topic.organization_id == channels[0].organization_id,
            )
            .subquery()
        )
        topics = {
            str(row.video_id): str(row.canonical_label)
            for row in session.execute(select(topic_rank).where(topic_rank.c.row_number == 1)).all()
        }

    channel_snapshot_rank = (
        select(
            ChannelStatisticSnapshot.channel_id.label("channel_id"),
            ChannelStatisticSnapshot.subscriber_count.label("subscriber_count"),
            ChannelStatisticSnapshot.total_view_count.label("total_view_count"),
            ChannelStatisticSnapshot.total_video_count.label("total_video_count"),
            func.row_number()
            .over(
                partition_by=ChannelStatisticSnapshot.channel_id,
                order_by=(
                    ChannelStatisticSnapshot.observed_at.desc(),
                    ChannelStatisticSnapshot.id.desc(),
                ),
            )
            .label("row_number"),
        )
        .join(Channel, Channel.id == ChannelStatisticSnapshot.channel_id)
        .where(
            ChannelStatisticSnapshot.channel_id.in_(channel_ids),
            ChannelStatisticSnapshot.source == Channel.provenance,
        )
        .subquery()
    )
    channel_snapshots = {
        str(row.channel_id): row
        for row in session.execute(
            select(channel_snapshot_rank).where(channel_snapshot_rank.c.row_number == 1)
        ).all()
    }

    results: dict[str, dict[str, Any]] = {}
    for channel_id in channel_ids:
        channel = channel_by_id[channel_id]
        samples = sampled_by_channel[channel_id]
        sample_views: dict[str, int | None] = {}
        for row in samples:
            snapshot = snapshots.get(str(row.video_id))
            raw_view_count = snapshot.view_count if snapshot is not None else None
            sample_views[str(row.video_id)] = (
                int(raw_view_count) if raw_view_count is not None else None
            )
        relative_values = [
            float(metrics[str(row.video_id)].actual_vs_expected_ratio)
            for row in samples
            if str(row.video_id) in metrics
            and metrics[str(row.video_id)].actual_vs_expected_ratio is not None
        ]
        accelerations = [
            float(metrics[str(row.video_id)].view_acceleration)
            for row in samples
            if str(row.video_id) in metrics
            and metrics[str(row.video_id)].view_acceleration is not None
        ]

        best = max(
            samples,
            key=partial(_sampled_view_sort, views=sample_views),
            default=None,
        )
        best_metric = metrics.get(str(best.video_id)) if best is not None else None
        channel_snapshot = channel_snapshots.get(channel_id)
        upload_count = upload_counts.get(channel_id, 0)
        results[channel_id] = {
            "id": channel.id,
            "youtube_channel_id": channel.youtube_channel_id,
            "name": channel.name,
            "handle": channel.handle,
            "thumbnail_url": channel.thumbnail_url,
            "description": channel.description,
            "youtube_url": f"https://www.youtube.com/channel/{channel.youtube_channel_id}",
            "is_owned": channel.kind == ChannelKind.OWNED,
            "priority_tier": channel.priority.value,
            "active": channel.is_active,
            "upload_count": upload_count,
            "latest_sampled_views": sum(
                int(view_count or 0) for view_count in sample_views.values()
            ),
            "median_relative_performance": (median(relative_values) if relative_values else None),
            "largest_acceleration": max(accelerations) if accelerations else None,
            "strongest_topic": next(
                (topics[str(row.video_id)] for row in samples if str(row.video_id) in topics),
                None,
            ),
            "cadence": f"{channel.collection_frequency_minutes} minute collection interval",
            "period_change": None,
            "momentum": (
                best_metric.momentum_status.value
                if best_metric is not None
                else "insufficient_data"
            ),
            "freshness": freshness(
                channel.last_successfully_refreshed_at,
                channel.collection_frequency_minutes,
            ),
            "best_video": (
                {
                    "id": str(best.video_id),
                    "title": str(best.title),
                    "thumbnail_url": _thumbnail_url(best.thumbnails),
                }
                if best is not None
                else None
            ),
            "subscriber_count": (
                channel_snapshot.subscriber_count if channel_snapshot is not None else None
            ),
            "total_view_count": (
                channel_snapshot.total_view_count if channel_snapshot is not None else None
            ),
            "total_video_count": (
                channel_snapshot.total_video_count if channel_snapshot is not None else None
            ),
            "first_seen": ensure_utc(channel.first_seen_at).isoformat(),
            "last_successfully_refreshed": (
                ensure_utc(channel.last_successfully_refreshed_at).isoformat()
                if channel.last_successfully_refreshed_at
                else None
            ),
            "synthetic": channel.synthetic,
            "provenance": channel.provenance.value,
            "analysis_scope": {
                "video_sample_limit": video_limit,
                "video_sample_size": len(samples),
                "video_population_size": upload_count,
                "sample_truncated": upload_count > len(samples),
                "latest_sampled_views_definition": (
                    "Sum of each sampled video's latest canonical stored view count."
                ),
                "limitation": (
                    f"Derived list summary fields use only the {video_limit} most recent "
                    "stored videos per channel; upload_count is the complete stored count."
                ),
            },
        }
    return results


def present_topic_bounded(
    session: Session,
    topic: Topic,
    settings: Settings,
    *,
    window_start: datetime | None = None,
    window_end: datetime | None = None,
    video_limit: int = TOPIC_VIDEO_SAMPLE_LIMIT,
) -> dict[str, Any]:
    """Present a topic without materializing its complete linked-video history."""
    source_conditions = [
        VideoTopic.topic_id == topic.id,
        Channel.organization_id == topic.organization_id,
    ]
    if window_start is not None:
        source_conditions.append(Video.published_at >= window_start)
    if window_end is not None:
        source_conditions.append(Video.published_at <= window_end)
    permitted_provenances = policy_permitted_provenances(
        session,
        organization_id=topic.organization_id,
        settings=settings,
    )
    source_counts = session.execute(
        select(Video.provenance, func.count(Video.id))
        .select_from(VideoTopic)
        .join(Video, Video.id == VideoTopic.video_id)
        .join(Channel, Channel.id == Video.channel_id)
        .where(*source_conditions)
        .group_by(Video.provenance)
    ).all()
    raw_population_size = sum(int(count) for _, count in source_counts)
    population_size = sum(
        int(count) for provenance, count in source_counts if provenance in permitted_provenances
    )
    suppressed_video_count = raw_population_size - population_size
    topic_policy_limited = suppressed_video_count > 0
    visible_conditions = [
        *source_conditions,
        Video.provenance.in_(permitted_provenances),
    ]

    aggregate = session.execute(
        select(
            func.count(Video.id),
            func.count(func.distinct(Video.channel_id)),
            func.min(Video.published_at),
            func.max(Video.published_at),
            func.min(
                case(
                    (Channel.kind == ChannelKind.OWNED, Video.published_at),
                    else_=None,
                )
            ),
            func.min(
                case(
                    (Channel.kind == ChannelKind.COMPETITOR, Video.published_at),
                    else_=None,
                )
            ),
        )
        .select_from(VideoTopic)
        .join(Video, Video.id == VideoTopic.video_id)
        .join(Channel, Channel.id == Video.channel_id)
        .where(*visible_conditions)
    ).one()
    assert int(aggregate[0] or 0) == population_size
    channel_count = int(aggregate[1] or 0)
    first_published = aggregate[2]
    latest_published = aggregate[3]
    owned_first = aggregate[4]
    competitor_first = aggregate[5]

    videos = list(
        session.scalars(
            select(Video)
            .join(VideoTopic, VideoTopic.video_id == Video.id)
            .join(Channel, Channel.id == Video.channel_id)
            .where(*visible_conditions)
            .order_by(Video.published_at.desc(), Video.id.desc())
            .limit(video_limit)
        ).all()
    )
    presented = [present_video(session, video, settings) for video in videos]
    attention = sum(int(item["views"] or 0) for item in presented)
    relative = [
        float(item["relative_performance"])
        for item in presented
        if item["relative_performance"] is not None
    ]
    latest_seen = ensure_utc(latest_published) if latest_published is not None else None
    fading_cutoff = (
        ensure_utc(window_start) + (ensure_utc(window_end) - ensure_utc(window_start)) / 2
        if window_start is not None and window_end is not None
        else None
    )
    if latest_seen is not None and fading_cutoff is not None and latest_seen < fading_cutoff:
        state = "fading"
    elif channel_count >= 5:
        state = "saturated"
    elif any(item["momentum"] in {"accelerating", "breakout"} for item in presented):
        state = "accelerating"
    elif population_size:
        state = "emerging"
    else:
        state = "unknown"

    if competitor_first is not None and owned_first is None:
        coverage_status = "missing"
    elif owned_first is not None and competitor_first is None:
        coverage_status = "early"
    elif owned_first is not None and competitor_first is not None:
        normalized_owned_first = ensure_utc(owned_first)
        normalized_competitor_first = ensure_utc(competitor_first)
        if normalized_owned_first <= normalized_competitor_first:
            coverage_status = "early"
        elif (normalized_owned_first - normalized_competitor_first).total_seconds() > 7200:
            coverage_status = "late"
        else:
            coverage_status = "covered"
    else:
        coverage_status = "unknown"

    sample_truncated = population_size > len(videos)
    limitation = "Configured monitored set; not all of YouTube."
    if topic_policy_limited:
        limitation = (
            f"{suppressed_video_count} source records are suppressed under the "
            "organization's current policy acceptance. "
        ) + limitation
    if sample_truncated:
        limitation += (
            f" Attention, momentum, relative performance, top angle, and timeline use only "
            f"the {video_limit} most recent linked videos; population counts and coverage "
            "dates use the complete stored set."
        )
    redact_topic_identity = topic_policy_limited and population_size == 0
    first_seen = first_published or (None if redact_topic_identity else topic.active_from)
    return {
        "id": topic.id,
        "label": "Policy-limited topic" if redact_topic_identity else topic.canonical_label,
        "canonical_label": (
            "Policy-limited topic" if redact_topic_identity else topic.canonical_label
        ),
        "state": state,
        "first_seen": ensure_utc(first_seen).isoformat() if first_seen else None,
        "latest_seen": latest_seen.isoformat() if latest_seen else None,
        "covering_channels": channel_count,
        "monitored_attention": attention,
        "saturation": min(1.0, channel_count / 5),
        "top_angle": presented[0]["title"] if presented else None,
        "gnn_coverage_status": coverage_status,
        "available_gap": (
            "Differentiate from existing coverage."
            if state == "saturated"
            else "Review for a verified explanatory angle."
        ),
        "useful_until": (
            ensure_utc(topic.active_until).isoformat()
            if topic.active_until and not redact_topic_identity
            else None
        ),
        "relative_performance": median(relative) if relative else None,
        "timeline": [
            {
                "timestamp": item["published_at"],
                "value": item["views"],
                "estimated": False,
            }
            for item in reversed(presented[:30])
        ],
        "provenance": {
            "source": (
                "Policy-gated stored intelligence"
                if topic_policy_limited
                else "Newsroom Editorial Intelligence derived metric"
            ),
            "sample_size": len(videos),
            "population_size": population_size,
            "suppressed_video_count": suppressed_video_count,
            "sample_limit": video_limit,
            "sample_truncated": sample_truncated,
            "observation_window": (
                f"{ensure_utc(window_start).isoformat()} to {ensure_utc(window_end).isoformat()}"
                if window_start is not None and window_end is not None
                else None
            ),
            "limitation": limitation,
        },
        "policy_limited": topic_policy_limited,
    }
