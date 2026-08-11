from __future__ import annotations

from datetime import UTC, datetime
from statistics import median
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.enums import Provenance
from app.metrics import ensure_utc
from app.models import (
    Alert,
    Channel,
    ChannelStatisticSnapshot,
    DerivedVideoMetric,
    Recommendation,
    RecommendationOutcome,
    Report,
    Topic,
    Video,
    VideoStatisticSnapshot,
    VideoTopic,
)
from app.observation_metrics import Observation, calculate_observation_metrics
from app.services.collection import organization_live_derivation_allowed
from app.services.report_xlsx import report_xlsx_export_capability
from app.video_classification import event_display_label, public_video_format


def freshness(
    observed_at: datetime | None,
    expected_interval_minutes: int = 120,
    *,
    as_of: datetime | None = None,
    delayed_multiplier: float = 1.25,
    stale_multiplier: float = 2.0,
) -> dict[str, Any]:
    if observed_at is None:
        return {
            "state": "unknown",
            "observed_at": None,
            "age_seconds": None,
            "message": "No successful observation is available.",
        }
    age = max(
        0,
        int((ensure_utc(as_of or datetime.now(UTC)) - ensure_utc(observed_at)).total_seconds()),
    )
    expected_seconds = max(60, expected_interval_minutes * 60)
    fresh_until = int(expected_seconds * delayed_multiplier)
    stale_after = expected_seconds * stale_multiplier
    state = "fresh" if age <= fresh_until else "delayed" if age <= stale_after else "stale"
    return {
        "state": state,
        "observed_at": ensure_utc(observed_at).isoformat(),
        "age_seconds": age,
        "message": (
            None
            if state == "fresh"
            else "Collection is older than the preferred operational window."
        ),
    }


def latest_visible_metric(
    session: Session,
    video: Video,
    settings: Settings,
    *,
    organization_id: str,
    as_of: datetime | None = None,
) -> DerivedVideoMetric | None:
    statement = select(DerivedVideoMetric).where(DerivedVideoMetric.video_id == video.id)
    if as_of is not None:
        statement = statement.where(DerivedVideoMetric.calculated_at <= ensure_utc(as_of))
    metrics = session.scalars(
        statement.order_by(
            DerivedVideoMetric.calculated_at.desc(),
            DerivedVideoMetric.id.desc(),
        ).limit(20)
    ).all()
    for metric in metrics:
        source_value = metric.explanation.get("source")
        try:
            source = Provenance(source_value) if isinstance(source_value, str) else video.provenance
        except (TypeError, ValueError):
            source = video.provenance
        if source != video.provenance:
            continue
        if organization_live_derivation_allowed(
            session,
            organization_id=organization_id,
            provenance=source,
            settings=settings,
        ):
            return metric
    return None


def latest_snapshot(
    session: Session,
    video: Video,
    *,
    as_of: datetime | None = None,
) -> VideoStatisticSnapshot | None:
    statement = select(VideoStatisticSnapshot).where(
        VideoStatisticSnapshot.video_id == video.id,
        VideoStatisticSnapshot.source == video.provenance,
        VideoStatisticSnapshot.validity_status == "valid",
    )
    if as_of is not None:
        statement = statement.where(VideoStatisticSnapshot.observed_at <= ensure_utc(as_of))
    return session.scalar(
        statement.order_by(
            VideoStatisticSnapshot.observed_at.desc(),
            VideoStatisticSnapshot.id.desc(),
        )
    )


def public_observation_summary(
    session: Session,
    video: Video,
    *,
    as_of: datetime | None = None,
) -> tuple[VideoStatisticSnapshot | None, dict[str, Any]]:
    effective_as_of = ensure_utc(as_of or datetime.now(UTC))
    statement = select(VideoStatisticSnapshot).where(
        VideoStatisticSnapshot.video_id == video.id,
        VideoStatisticSnapshot.source == video.provenance,
        VideoStatisticSnapshot.validity_status == "valid",
        VideoStatisticSnapshot.observed_at <= effective_as_of,
    )
    snapshots = list(
        session.scalars(
            statement.order_by(
                VideoStatisticSnapshot.observed_at,
                VideoStatisticSnapshot.id,
            )
        )
    )
    latest = snapshots[-1] if snapshots else None

    observations = calculate_observation_metrics(
        [
            Observation(
                id=snapshot.id,
                observed_at=snapshot.observed_at,
                views=snapshot.view_count,
                likes=snapshot.like_count,
                comments=snapshot.comment_count,
            )
            for snapshot in snapshots
        ],
        published_at=video.published_at,
        as_of=effective_as_of,
    )
    observations.update(
        {
            # Compatibility aliases for raw latest-pair likes/comments changes.
            "changes": observations["latest_pair_changes"],
            "interval": observations["latest_pair_interval"],
            "source": latest.source.value if latest else video.provenance.value,
            "calculation_notice": {
                Provenance.YOUTUBE_PUBLIC: (
                    "Independently calculated from public YouTube API observations. "
                    "Not a YouTube-provided metric."
                ),
                Provenance.DEMO: (
                    "Independently calculated from synthetic demo observations. "
                    "Not a YouTube-provided metric."
                ),
                Provenance.MANUAL: (
                    "Independently calculated from manual observations. "
                    "Not a YouTube-provided metric."
                ),
                Provenance.GNN_AUTHORIZED: (
                    "Independently calculated from workspace-authorized YouTube Analytics "
                    "observations. Not a YouTube-provided metric."
                ),
            }.get(
                latest.source if latest else video.provenance,
                (
                    "Independently calculated from stored canonical observations. "
                    "Not a YouTube-provided metric."
                ),
            ),
        }
    )
    return latest, observations


def _thumbnail(video: Video) -> str | None:
    for key in ("maxres", "standard", "high", "medium", "default"):
        candidate = video.thumbnails.get(key)
        if isinstance(candidate, dict) and candidate.get("url"):
            return str(candidate["url"])
    return None


def present_video(
    session: Session,
    video: Video,
    settings: Settings,
    *,
    channel: Channel | None = None,
    as_of: datetime | None = None,
    freshness_as_of: datetime | None = None,
) -> dict[str, Any]:
    channel = channel or session.get(Channel, video.channel_id)
    snapshot, observations = public_observation_summary(
        session,
        video,
        as_of=as_of,
    )
    observation_metrics = observations["metrics"]
    checkpoints = observations["checkpoints"]
    organization_id = channel.organization_id if channel else ""
    metric = latest_visible_metric(
        session,
        video,
        settings,
        organization_id=organization_id,
        as_of=as_of,
    )
    statistics_observed_at = snapshot.observed_at if snapshot else None
    source_observed_at = statistics_observed_at or video.last_metadata_refresh_at
    policy_limited = not organization_live_derivation_allowed(
        session,
        organization_id=organization_id,
        provenance=video.provenance,
        settings=settings,
    )
    topic_row = (
        None
        if policy_limited
        else session.execute(
            select(Topic.id, Topic.canonical_label)
            .join(VideoTopic, VideoTopic.topic_id == Topic.id)
            .where(VideoTopic.video_id == video.id)
            .order_by(
                VideoTopic.confidence.desc(),
                Topic.canonical_label,
                Topic.id,
            )
            .limit(1)
        ).first()
    )
    visible_source = (
        metric.explanation.get("source")
        if metric and isinstance(metric.explanation.get("source"), str)
        else snapshot.source.value
        if snapshot
        else video.provenance.value
    )
    presented = {
        "id": video.id,
        "youtube_video_id": video.youtube_video_id,
        "title": video.title,
        "description": video.description,
        "channel_id": video.channel_id,
        "channel_name": channel.name if channel else "Unknown channel",
        "youtube_url": f"https://www.youtube.com/watch?v={video.youtube_video_id}",
        "thumbnail_url": _thumbnail(video),
        "published_at": ensure_utc(video.published_at).isoformat(),
        "age_seconds": observations["video_age_seconds"],
        "age_bucket": observations["video_age_bucket"],
        "views": snapshot.view_count if snapshot else None,
        "likes": snapshot.like_count if snapshot else None,
        "comments": snapshot.comment_count if snapshot else None,
        "views_gained": observations["changes"]["views"],
        "likes_change": observations["changes"]["likes"],
        "comments_change": observations["changes"]["comments"],
        "recent_pace_15m": observation_metrics["recent_pace_15m"]["value"],
        "sustained_pace_1h": observation_metrics["sustained_pace_1h"]["value"],
        "views_gained_6h": observation_metrics["views_gained_6h"]["value"],
        "views_gained_24h": observation_metrics["views_gained_24h"]["value"],
        "views_at_6h": checkpoints["6h"]["value"],
        "views_at_12h": checkpoints["12h"]["value"],
        "views_at_24h": checkpoints["24h"]["value"],
        "views_at_48h": checkpoints["48h"]["value"],
        "observation_metrics": observation_metrics,
        "view_checkpoints": checkpoints,
        "observation_window": observations["observation_window"],
        "observation_count": observations["observation_count"],
        "observation_interval": observations["interval"],
        "observation_state": observations["state"],
        "public_observations": observations,
        "first_collected_at": ensure_utc(video.first_discovered_at).isoformat(),
        "last_successfully_refreshed_at": (
            ensure_utc(snapshot.observed_at).isoformat() if snapshot else None
        ),
        "duration_seconds": video.duration_seconds,
        "live_status": video.live_status,
        "event_state": video.event_state.value,
        "youtube_lifecycle": (
            dict(video.source_audit.get("youtube_lifecycle", {}))
            if isinstance(video.source_audit.get("youtube_lifecycle"), dict)
            else {}
        ),
        "availability_status": video.availability_status.value,
        "freshness": freshness(
            statistics_observed_at,
            channel.collection_frequency_minutes if channel else 120,
            as_of=freshness_as_of,
            delayed_multiplier=settings.freshness_delayed_multiplier,
            stale_multiplier=settings.freshness_stale_multiplier,
        ),
        "provenance": {
            "source": visible_source,
            "observation_window": (
                (
                    f"{metric.explanation.get('observation_window', {}).get('from')} — "
                    f"{metric.explanation.get('observation_window', {}).get('to')}"
                )
                if metric
                else None
            ),
            "last_updated": (
                ensure_utc(source_observed_at).isoformat() if source_observed_at else None
            ),
            "sample_size": (
                metric.explanation.get("sample_size", {}).get("snapshots")
                if metric
                else 1
                if snapshot
                else 0
            ),
            **({"confidence": metric.confidence} if metric else {}),
            "limitation": (
                "Stored derived metrics are suppressed because current policy "
                "acceptance does not permit calculations over this YouTube API Data."
                if policy_limited
                else "Public metrics do not include competitor CTR or retention."
            ),
            "definition": ("Raw observed counts plus policy-permitted transparent calculations."),
            **({"model_version": metric.model_version} if metric else {}),
            "estimated": snapshot.estimated if snapshot else False,
        },
        "synthetic": video.synthetic,
        "raw_provenance": video.provenance.value,
    }
    if not policy_limited:
        presented.update(
            {
                "recent_velocity": metric.recent_view_velocity if metric else None,
                "acceleration": metric.view_acceleration if metric else None,
                "relative_performance": metric.actual_vs_expected_ratio if metric else None,
                "performance_percentile": metric.performance_percentile if metric else None,
                "momentum": metric.momentum_status.value if metric else "insufficient_data",
                "topic": topic_row[1] if topic_row else None,
                "topic_id": topic_row[0] if topic_row else None,
                "format": public_video_format(video.video_type, video.live_status).value,
                "event_type": video.video_type.value,
                "event_type_source": video.event_type_source.value,
                "event_type_review_required": video.event_type_review_required,
                "event_type_label": event_display_label(video.video_type, video.event_state),
                "event_type_established_at": (
                    ensure_utc(video.event_type_established_at).isoformat()
                    if video.event_type_established_at
                    else None
                ),
                "event_type_confirmed_by_id": video.event_type_confirmed_by_id,
                "event_type_confirmed_at": (
                    ensure_utc(video.event_type_confirmed_at).isoformat()
                    if video.event_type_confirmed_at
                    else None
                ),
                "event_type_confirmation_note": video.event_type_confirmation_note,
            }
        )
    return presented


def present_channel(session: Session, channel: Channel, settings: Settings) -> dict[str, Any]:
    videos = session.scalars(
        select(Video)
        .where(Video.channel_id == channel.id)
        .order_by(Video.published_at.desc())
        .limit(1000)
    ).all()
    presented_videos = [
        present_video(session, video, settings, channel=channel) for video in videos
    ]
    relative_values = [
        float(item["relative_performance"])
        for item in presented_videos
        if item.get("relative_performance") is not None
    ]
    accelerations = [
        float(item["acceleration"])
        for item in presented_videos
        if item.get("acceleration") is not None
    ]
    snapshot = session.scalar(
        select(ChannelStatisticSnapshot)
        .where(
            ChannelStatisticSnapshot.channel_id == channel.id,
            ChannelStatisticSnapshot.source == channel.provenance,
        )
        .order_by(ChannelStatisticSnapshot.observed_at.desc())
    )
    best = max(
        presented_videos,
        key=lambda item: item["views"] if item["views"] is not None else -1,
        default=None,
    )
    return {
        "id": channel.id,
        "youtube_channel_id": channel.youtube_channel_id,
        "name": channel.name,
        "handle": channel.handle,
        "thumbnail_url": channel.thumbnail_url,
        "description": channel.description,
        "youtube_url": (f"https://www.youtube.com/channel/{channel.youtube_channel_id}"),
        "is_owned": channel.kind.value == "owned",
        "priority_tier": channel.priority.value,
        "active": channel.is_active,
        "upload_count": len(videos),
        "report_period_views": sum(int(item["views"] or 0) for item in presented_videos),
        "median_relative_performance": (median(relative_values) if relative_values else None),
        "largest_acceleration": max(accelerations) if accelerations else None,
        "strongest_topic": next(
            (str(item["topic"]) for item in presented_videos if item.get("topic")), None
        ),
        "cadence": f"{channel.collection_frequency_minutes} minute collection interval",
        "period_change": None,
        "momentum": (
            str(best.get("momentum", "insufficient_data"))
            if best is not None
            else "insufficient_data"
        ),
        "freshness": freshness(
            channel.last_successfully_refreshed_at,
            channel.collection_frequency_minutes,
        ),
        "best_video": (
            {
                "id": best["id"],
                "title": best["title"],
                "thumbnail_url": best["thumbnail_url"],
            }
            if best
            else None
        ),
        "subscriber_count": snapshot.subscriber_count if snapshot else None,
        "total_view_count": snapshot.total_view_count if snapshot else None,
        "total_video_count": snapshot.total_video_count if snapshot else None,
        "first_seen": ensure_utc(channel.first_seen_at).isoformat(),
        "last_successfully_refreshed": (
            ensure_utc(channel.last_successfully_refreshed_at).isoformat()
            if channel.last_successfully_refreshed_at
            else None
        ),
        "synthetic": channel.synthetic,
        "provenance": channel.provenance.value,
    }


def present_topic(
    session: Session,
    topic: Topic,
    settings: Settings,
    *,
    window_start: datetime | None = None,
    window_end: datetime | None = None,
) -> dict[str, Any]:
    video_statement = (
        select(Video)
        .join(VideoTopic, VideoTopic.video_id == Video.id)
        .where(VideoTopic.topic_id == topic.id)
        .order_by(Video.published_at.desc())
    )
    if window_start is not None:
        video_statement = video_statement.where(Video.published_at >= window_start)
    if window_end is not None:
        video_statement = video_statement.where(Video.published_at <= window_end)
    all_videos = session.scalars(video_statement).all()
    source_permissions: dict[Provenance, bool] = {}
    videos: list[Video] = []
    for video in all_videos:
        if video.provenance not in source_permissions:
            source_permissions[video.provenance] = organization_live_derivation_allowed(
                session,
                organization_id=topic.organization_id,
                provenance=video.provenance,
                settings=settings,
            )
        if source_permissions[video.provenance]:
            videos.append(video)
    suppressed_video_count = len(all_videos) - len(videos)
    topic_policy_limited = suppressed_video_count > 0
    channel_count = len({video.channel_id for video in videos})
    presented = [present_video(session, video, settings) for video in videos]
    attention = sum(int(item["views"] or 0) for item in presented)
    relative = [
        float(item["relative_performance"])
        for item in presented
        if item["relative_performance"] is not None
    ]
    latest_seen = max((ensure_utc(video.published_at) for video in videos), default=None)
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
    elif videos:
        state = "emerging"
    else:
        state = "unknown"
    first_seen = min((video.published_at for video in videos), default=topic.active_from)
    channel_kinds: dict[str, Any] = {
        channel_id: kind
        for channel_id, kind in session.execute(
            select(Channel.id, Channel.kind).where(
                Channel.id.in_({video.channel_id for video in videos})
            )
        ).all()
    }
    owned_times = [
        ensure_utc(video.published_at)
        for video in videos
        if channel_kinds.get(video.channel_id) is not None
        and channel_kinds[video.channel_id].value == "owned"
    ]
    competitor_times = [
        ensure_utc(video.published_at)
        for video in videos
        if channel_kinds.get(video.channel_id) is not None
        and channel_kinds[video.channel_id].value == "competitor"
    ]
    if competitor_times and not owned_times:
        coverage_status = "missing"
    elif owned_times and not competitor_times:
        coverage_status = "early"
    elif owned_times and competitor_times:
        owned_first = min(owned_times)
        competitor_first = min(competitor_times)
        if owned_first <= competitor_first:
            coverage_status = "early"
        elif (owned_first - competitor_first).total_seconds() > 7200:
            coverage_status = "late"
        else:
            coverage_status = "covered"
    else:
        coverage_status = "unknown"
    redact_topic_identity = topic_policy_limited and not videos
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
            ensure_utc(topic.active_until).isoformat() if topic.active_until else None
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
            "observation_window": (
                f"{ensure_utc(window_start).isoformat()} — {ensure_utc(window_end).isoformat()}"
                if window_start is not None and window_end is not None
                else None
            ),
            "limitation": (
                f"{suppressed_video_count} source records are suppressed under the "
                "organization's current policy acceptance."
                if topic_policy_limited
                else "Configured monitored set; not all of YouTube."
            ),
        },
        "policy_limited": topic_policy_limited,
    }


def present_recommendation(
    session: Session,
    recommendation: Recommendation,
    settings: Settings,
) -> dict[str, Any]:
    topic = session.get(Topic, recommendation.topic_id) if recommendation.topic_id else None
    evidence = dict(recommendation.evidence)
    examples = list(evidence.get("examples", []))
    source_permissions: dict[Provenance, bool] = {}

    def example_is_visible(item: dict[str, Any]) -> bool:
        source_value = item.get("provenance")
        if not isinstance(source_value, str):
            return False
        try:
            source = Provenance(source_value)
        except ValueError:
            return False
        if source not in source_permissions:
            source_permissions[source] = organization_live_derivation_allowed(
                session,
                organization_id=recommendation.organization_id,
                provenance=source,
                settings=settings,
            )
        return source_permissions[source]

    visible_examples = [
        item for item in examples if isinstance(item, dict) and example_is_visible(item)
    ]
    policy_limited = len(visible_examples) != len(examples)
    if policy_limited:
        evidence["examples"] = visible_examples
        evidence.pop("sample", None)
        evidence["what_is_happening"] = (
            "Stored calculated evidence is unavailable under the organization's "
            "current policy acceptance."
        )
        evidence["why_it_matters"] = (
            "Review current source permissions before relying on this historical recommendation."
        )
    examples = visible_examples
    evidence_items = [
        {
            "label": str(item.get("title") or "Monitored example"),
            "value": item.get("recent_view_velocity"),
            "detail": (
                f"{item.get('channel_name', 'Unknown channel')} · {item.get('momentum', 'unknown')}"
            ),
            "source": item.get("provenance"),
            "href": (f"/videos/{item.get('video_id')}" if item.get("video_id") else None),
        }
        for item in examples
    ]
    label = topic.canonical_label if topic else recommendation.recommendation_type
    visible_evidence_ids = {
        str(item["video_id"]) for item in examples if item.get("video_id") is not None
    }
    policy_limitation = (
        "Calculated evidence from a source that is no longer policy-permitted has been suppressed."
    )
    limitations = list(evidence.get("risks_and_limitations", []))
    if policy_limited:
        limitations.append(policy_limitation)
    visible_action = (
        "Review and restore the required source-policy acceptance before using "
        "this historical recommendation."
        if policy_limited
        else recommendation.suggested_action
    )
    visible_format = (
        "Policy review required" if policy_limited else recommendation.format_recommendation
    )
    return {
        "id": recommendation.id,
        "type": "policy_limited" if policy_limited else recommendation.recommendation_type,
        "topic": None if policy_limited else topic.canonical_label if topic else None,
        "title": (
            "Recommendation evidence unavailable"
            if policy_limited
            else f"{label.replace('_', ' ').title()} recommendation"
        ),
        "what_is_happening": evidence.get("what_is_happening"),
        "why_it_matters": evidence.get("why_it_matters"),
        "suggested_action": visible_action,
        "suggested_execution": visible_format,
        "suggested_titles": []
        if policy_limited
        else [
            {
                "title": item.get("title"),
                "pattern": item.get("pattern"),
                "evidence": ", ".join(
                    identifier
                    for identifier in item.get("evidence_video_ids", [])
                    if identifier in visible_evidence_ids
                ),
                "risk": item.get("risk"),
            }
            for item in recommendation.suggested_titles
        ],
        "thumbnail_direction": (
            "Unavailable while calculated evidence is policy-suppressed."
            if policy_limited
            else recommendation.thumbnail_direction
        ),
        "format_recommendation": visible_format,
        "publication_window": (
            "No publication recommendation while evidence is suppressed."
            if policy_limited
            else recommendation.suggested_publication_window
        ),
        "generated_at": ensure_utc(recommendation.generated_at).isoformat(),
        "valid_until": ensure_utc(recommendation.valid_until).isoformat(),
        "confidence": ("insufficient_data" if policy_limited else recommendation.confidence),
        "expected_range": (
            "Unavailable while calculated evidence is policy-suppressed."
            if policy_limited
            else recommendation.expected_range
        ),
        "risks": limitations,
        "limitations": limitations,
        "evidence": evidence_items,
        "success_measurement": evidence.get("success_measurement"),
        "status": recommendation.status.value,
        "priority": {
            "high": "high",
            "medium": "standard",
            "low": "low",
        }.get(
            "insufficient_data" if policy_limited else recommendation.confidence,
            "low" if policy_limited else "standard",
        ),
        "assigned_user": recommendation.assigned_user_id,
        "assigned_user_id": recommendation.assigned_user_id,
        "deadline": ensure_utc(recommendation.valid_until).isoformat(),
        "linked_video_id": recommendation.linked_video_id,
        "raw_evidence": evidence,
        "model_version": recommendation.model_version,
        "policy_limited": policy_limited,
    }


def present_alert(
    session: Session,
    alert: Alert,
    settings: Settings,
) -> dict[str, Any]:
    evidence = dict(alert.evidence)
    source_value = evidence.get("provenance", evidence.get("source"))
    policy_limited = False
    source: Provenance | None = None
    if isinstance(source_value, str):
        try:
            source = Provenance(source_value)
        except ValueError:
            policy_limited = True
    elif alert.video_id:
        video = session.get(Video, alert.video_id)
        source = video.provenance if video is not None else None
    elif alert.channel_id:
        channel = session.get(Channel, alert.channel_id)
        source = channel.provenance if channel is not None else None
    if source is not None:
        policy_limited = not organization_live_derivation_allowed(
            session,
            organization_id=alert.organization_id,
            provenance=source,
            settings=settings,
        )
    visible_evidence = {} if policy_limited else evidence
    return {
        "id": alert.id,
        "alert_type": "policy_limited" if policy_limited else alert.alert_type,
        "title": (
            "Alert evidence unavailable"
            if policy_limited
            else alert.alert_type.replace("_", " ").title()
        ),
        "severity": alert.severity.value,
        "trigger": (
            "Calculated trigger suppressed by current source policy."
            if policy_limited
            else alert.trigger_value
        ),
        "trigger_value": (
            "Calculated trigger suppressed by current source policy."
            if policy_limited
            else alert.trigger_value
        ),
        "evidence": (
            "Calculated alert evidence is unavailable under the organization's "
            "current policy acceptance."
            if policy_limited
            else "; ".join(f"{key}: {value}" for key, value in evidence.items())
        ),
        "raw_evidence": visible_evidence,
        "comparison": visible_evidence.get("comparison"),
        "recommended_action": (
            "Review source-policy acceptance before acting on this alert."
            if policy_limited
            else alert.recommended_action
        ),
        "created_at": ensure_utc(alert.created_at).isoformat(),
        "acknowledged_at": (
            ensure_utc(alert.acknowledged_at).isoformat() if alert.acknowledged_at else None
        ),
        "assigned_user": alert.assigned_user_id,
        "assigned_user_id": alert.assigned_user_id,
        "resolved_at": (ensure_utc(alert.resolved_at).isoformat() if alert.resolved_at else None),
        "status": (
            "resolved"
            if alert.resolved_at
            else "acknowledged"
            if alert.acknowledged_at
            else "active"
        ),
        "channel_id": alert.channel_id,
        "video_id": alert.video_id,
        "policy_limited": policy_limited,
    }


def present_recommendation_outcome(
    session: Session,
    outcome: RecommendationOutcome,
    recommendation: Recommendation,
    settings: Settings,
) -> dict[str, Any]:
    visible_windows: dict[str, Any] = {}
    policy_limited = False
    for label, value in outcome.outcomes_by_window.items():
        if not isinstance(value, dict):
            policy_limited = True
            continue
        source_value = value.get("source")
        if not isinstance(source_value, str):
            policy_limited = True
            continue
        try:
            source = Provenance(source_value)
        except ValueError:
            policy_limited = True
            continue
        if organization_live_derivation_allowed(
            session,
            organization_id=recommendation.organization_id,
            provenance=source,
            settings=settings,
        ):
            visible_windows[label] = value
        else:
            policy_limited = True
    for item in recommendation.evidence.get("examples", []):
        source_value = item.get("provenance") if isinstance(item, dict) else None
        if not isinstance(source_value, str):
            continue
        try:
            source = Provenance(source_value)
        except ValueError:
            policy_limited = True
            continue
        if not organization_live_derivation_allowed(
            session,
            organization_id=recommendation.organization_id,
            provenance=source,
            settings=settings,
        ):
            policy_limited = True
    return {
        "recommendation_id": recommendation.id,
        "status": recommendation.status.value,
        "published_video_id": outcome.published_video_id,
        "adopted_elements": outcome.adopted_elements,
        "outcomes_by_window": visible_windows,
        "expected_vs_actual": (
            {
                "limitation": (
                    "Expected-versus-actual calculations are suppressed under the "
                    "organization's current policy acceptance."
                )
            }
            if policy_limited
            else outcome.expected_vs_actual
        ),
        "human_assessment": outcome.human_assessment,
        "learning_notes": outcome.learning_notes,
        "policy_limited": policy_limited,
    }


def present_report_summary(report: Report) -> dict[str, Any]:
    stored_state = report.data_freshness.get("state")
    observed_at = report.data_freshness.get(
        "latest_successful_channel_refresh",
        report.data_freshness.get("oldest_channel_refresh"),
    )
    legacy_state = (
        "unknown" if report.data_freshness.get("oldest_channel_refresh") is None else "fresh"
    )
    return {
        "id": report.id,
        "report_type": report.report_type,
        "coverage_start": ensure_utc(report.coverage_start).isoformat(),
        "coverage_end": ensure_utc(report.coverage_end).isoformat(),
        "generated_at": ensure_utc(report.generated_at).isoformat(),
        "freshness": {
            "state": stored_state or legacy_state,
            "observed_at": observed_at,
            "message": report.data_freshness.get("message")
            or (
                f"{report.data_freshness.get('channels_never_refreshed', 0)} "
                "channels have never refreshed."
            ),
        },
        "status": report.status.value,
        "delivery_status": report.delivery_status.value,
        "version": report.version,
        "snapshot_schema_version": report.snapshot_schema_version,
        "source_report_id": report.source_report_id,
        "approval_status": report.approval_status,
        "approved_at": (ensure_utc(report.approved_at).isoformat() if report.approved_at else None),
        "approved_by_id": report.approved_by_id,
        "html_url": f"/api/reports/{report.id}/print",
        "pdf_url": report.pdf_location,
        "csv_url": f"/api/reports/{report.id}/export.csv",
        "xlsx_export": report_xlsx_export_capability(report),
    }


def present_report_detail(report: Report) -> dict[str, Any]:
    content = report.content
    summary = present_report_summary(report)
    briefing_text = str(content.get("executive_briefing") or "")
    if content.get("report_mode") == "pre_approval_raw_only":
        return {
            **summary,
            "title": f"Newsroom {report.report_type.replace('_', ' ').title()} Raw Report",
            "report_mode": "pre_approval_raw_only",
            "basic_reporting": True,
            "raw_only_reporting": True,
            "data_cutoff": content.get("data_cutoff"),
            "configuration": report.configuration or content.get("configuration", {}),
            "data_freshness": report.data_freshness,
            "synthetic_data": content.get("synthetic_data"),
            "raw_report": content.get("presentation", {}),
            "raw_methodology": content.get("methodology", {}),
            "executive_briefing": [
                {
                    "id": f"{report.id}-briefing",
                    "title": "Raw-data briefing",
                    "summary": briefing_text,
                    "why_it_matters": "Summarizes the configured raw observation window.",
                    "status": "stable",
                    "evidence": [],
                }
            ],
            "video_table": content.get("video_table", []),
            "methodology": [
                {
                    "source": f"Newsroom Raw YouTube Data {report.version}",
                    "observation_window": (
                        f"{summary['coverage_start']} — {summary['coverage_end']}"
                    ),
                    "sample_size": len(content.get("video_table", [])),
                    "limitation": limitation,
                    "definition": content.get("methodology", {}).get("views_definition"),
                }
                for limitation in content.get("methodology", {}).get("limitations", [])
            ],
            "recipients": report.recipients,
        }
    return {
        **summary,
        "title": (f"Newsroom {report.report_type.replace('_', ' ').title()} Intelligence Report"),
        "report_mode": content.get("report_mode"),
        "basic_reporting": content.get("report_mode") == "basic_stored_data",
        "data_cutoff": content.get("data_cutoff"),
        "configuration": report.configuration or content.get("configuration", {}),
        "data_freshness": report.data_freshness,
        "synthetic_data": content.get("synthetic_data"),
        "executive_briefing": [
            {
                "id": f"{report.id}-briefing",
                "title": "Executive briefing",
                "summary": briefing_text,
                "why_it_matters": "Summarizes the configured report window.",
                "status": "stable",
                "evidence": [],
            }
        ],
        "competitor_scoreboard": [
            {
                "id": item.get("channel_id"),
                "name": item.get("channel_name"),
                "upload_count": item.get("upload_count"),
                "report_period_views": item.get("observed_views"),
                "freshness": summary["freshness"],
            }
            for item in content.get("competitor_scoreboard", [])
        ],
        "top_videos": [
            {
                "id": item.get("video_id"),
                "youtube_video_id": item.get("youtube_video_id"),
                "title": item.get("title"),
                "channel_id": item.get("channel_id"),
                "channel_name": item.get("channel_name"),
                "published_at": item.get("published_at"),
                "views": item.get("current_views", item.get("views")),
                "views_gained_6h": item.get("views_gained_6h"),
                "views_gained_24h": item.get("views_gained_24h"),
                "last_refreshed_at": item.get("last_refreshed_at"),
                "program_name": item.get("program_name"),
                "upload_classification": item.get("upload_classification"),
                "youtube_url": item.get("youtube_url"),
                "momentum": "insufficient_data",
                "provenance": {"source": item.get("provenance")},
            }
            for item in content.get("top_videos", [])
        ],
        "winner_findings": [],
        "owned_metrics": [],
        "missed_opportunities": content.get("missed_opportunities", []),
        "saturated_topics": content.get("saturated_topics", []),
        "recommended_actions": [
            {
                "id": item.get("recommendation_id"),
                "title": "Editorial action",
                "suggested_action": item.get("action"),
                "confidence": item.get("confidence"),
                "deadline": item.get("deadline"),
                "status": item.get("status"),
                "evidence": [],
            }
            for item in content.get("recommended_actions", [])
        ],
        "program_groups": content.get("program_groups", []),
        "period_comparison": content.get("period_comparison"),
        "video_table": content.get("video_table", []),
        "unassigned_uploads": content.get("unassigned_uploads", []),
        "advanced_intelligence": content.get("advanced_intelligence"),
        "methodology": [
            {
                "source": f"Newsroom Editorial Intelligence {report.version}",
                "observation_window": (f"{summary['coverage_start']} — {summary['coverage_end']}"),
                "sample_size": len(content.get("top_videos", [])),
                "limitation": limitation,
                "definition": content.get("methodology", {}).get("views_definition"),
                "model_version": content.get("methodology", {}).get("version"),
            }
            for limitation in content.get("methodology", {}).get("limitations", [])
        ],
        "recipients": report.recipients,
        "raw_content": content,
    }
