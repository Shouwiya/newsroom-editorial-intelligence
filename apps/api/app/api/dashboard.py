from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter
from sqlalchemy import func, select

from app.api.dependencies import DbSession, RequestSettings
from app.enums import RecommendationStatus
from app.metrics import ensure_utc
from app.models import (
    Alert,
    Channel,
    Recommendation,
    RecommendationOutcome,
    Topic,
    Video,
)
from app.presentation import (
    freshness,
    present_alert,
    present_recommendation,
    present_recommendation_outcome,
    present_video,
)
from app.security import CurrentUser
from app.services.bounded_presentation import (
    TOPIC_VIDEO_SAMPLE_LIMIT,
    present_channels_bounded,
    present_topic_bounded,
)
from app.services.quota import QuotaService

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/today")
def dashboard_today(db: DbSession, settings: RequestSettings, user: CurrentUser) -> dict[str, Any]:
    now = datetime.now(UTC)
    start = now - timedelta(hours=24)
    video_rows = db.execute(
        select(Video, Channel)
        .join(Channel, Channel.id == Video.channel_id)
        .where(
            Channel.organization_id == user.organization_id,
            Video.published_at >= start,
        )
        .order_by(Video.published_at.desc())
        .limit(100)
    ).all()
    presented_videos = [
        present_video(db, video, settings, channel=channel) for video, channel in video_rows
    ]
    presented_videos.sort(
        key=lambda item: (
            item["recent_velocity"] if item["recent_velocity"] is not None else -1,
            item["published_at"] or "",
        ),
        reverse=True,
    )
    developments: list[dict[str, Any]] = []
    for item in presented_videos[:3]:
        developments.append(
            {
                "id": item["id"],
                "title": item["title"],
                "summary": (
                    f"{item['channel_name']} published this item in the current "
                    "24-hour report window."
                ),
                "why_it_matters": (
                    "Momentum is based only on policy-permitted snapshots and is "
                    "suppressed when current policy settings do not allow it."
                ),
                "action": "Open the evidence before making an editorial decision.",
                "confidence": item["provenance"]["confidence"],
                "limitation": item["provenance"]["limitation"],
                "status": item["momentum"],
                "topic_id": item["topic_id"],
                "evidence": [
                    {
                        "label": "Observed views",
                        "value": item["views"],
                        "source": item["provenance"]["source"],
                        "href": f"/videos/{item['id']}",
                    }
                ],
            }
        )
    recommendations = db.scalars(
        select(Recommendation)
        .where(
            Recommendation.organization_id == user.organization_id,
            Recommendation.status.in_(
                [
                    RecommendationStatus.RECOMMENDED,
                    RecommendationStatus.ACCEPTED,
                    RecommendationStatus.IN_PRODUCTION,
                ]
            ),
        )
        .order_by(Recommendation.valid_until)
        .limit(10)
    ).all()
    alerts = db.scalars(
        select(Alert)
        .where(
            Alert.organization_id == user.organization_id,
            Alert.resolved_at.is_(None),
        )
        .order_by(Alert.created_at.desc())
        .limit(10)
    ).all()
    channels = db.scalars(
        select(Channel)
        .where(
            Channel.organization_id == user.organization_id,
            Channel.is_active.is_(True),
        )
        .order_by(Channel.priority, Channel.name)
        .limit(20)
    ).all()
    topics = db.scalars(
        select(Topic)
        .where(Topic.organization_id == user.organization_id)
        .order_by(Topic.updated_at.desc())
        .limit(10)
    ).all()
    outcomes = db.execute(
        select(RecommendationOutcome, Recommendation)
        .join(
            Recommendation,
            Recommendation.id == RecommendationOutcome.recommendation_id,
        )
        .where(Recommendation.organization_id == user.organization_id)
        .order_by(RecommendationOutcome.updated_at.desc())
        .limit(5)
    ).all()
    channel_freshness = [
        freshness(
            channel.last_successfully_refreshed_at,
            channel.collection_frequency_minutes,
        )
        for channel in channels
    ]
    stale_channels = sum(item["state"] in {"stale", "unknown"} for item in channel_freshness)
    oldest_refresh = min(
        (
            channel.last_successfully_refreshed_at
            for channel in channels
            if channel.last_successfully_refreshed_at is not None
        ),
        default=None,
    )
    quota = QuotaService(db, settings).status()
    presented_recommendations = [
        present_recommendation(db, item, settings) for item in recommendations
    ]
    presented_outcomes = [
        (
            outcome,
            recommendation,
            present_recommendation_outcome(
                db,
                outcome,
                recommendation,
                settings,
            ),
        )
        for outcome, recommendation in outcomes
    ]
    presented_channels = present_channels_bounded(db, list(channels), settings)
    worst_freshness = max(
        channel_freshness,
        key=lambda item: {
            "fresh": 0,
            "delayed": 1,
            "stale": 2,
            "unknown": 3,
        }.get(str(item["state"]), 3),
        default=freshness(None),
    )
    return {
        "data_mode": "demo" if settings.demo_mode else "live",
        "fixture_version": "demo-v1" if settings.demo_mode else None,
        "generated_at": now.isoformat(),
        "report_window": {
            "start": start.isoformat(),
            "end": now.isoformat(),
            "label": "Last 24 hours",
            "timezone": settings.timezone,
        },
        "freshness": {
            **worst_freshness,
            "observed_at": (ensure_utc(oldest_refresh).isoformat() if oldest_refresh else None),
            "message": f"{stale_channels} active channels are stale or uncollected.",
        },
        "quota_state": "degraded" if quota.degraded else quota.level,
        "top_developments": developments,
        "opportunities": [
            {
                "id": item["id"],
                "topic_id": None,
                "topic": item["topic"] or item["title"],
                "state": item["status"],
                "gap": item["what_is_happening"],
                "evidence": item["why_it_matters"],
                "action": item["suggested_action"],
                "useful_until": item["valid_until"],
                "confidence": item["confidence"],
            }
            for item in presented_recommendations[:5]
        ],
        "recommended_actions": presented_recommendations,
        "owned_metrics": [],
        "competitor_momentum": [
            presented_channels[channel.id]
            for channel in channels
            if channel.id in presented_channels
        ],
        "topic_saturation": [
            present_topic_bounded(
                db,
                topic,
                settings,
                window_start=start,
                window_end=now,
                video_limit=TOPIC_VIDEO_SAMPLE_LIMIT,
            )
            for topic in topics
        ],
        "alerts": [present_alert(db, item, settings) for item in alerts],
        "recent_outcomes": [
            {
                "id": outcome.id,
                "recommendation_id": recommendation.id,
                "title": (
                    "Outcome evidence unavailable"
                    if presented["policy_limited"]
                    else (f"{recommendation.recommendation_type.replace('_', ' ').title()} outcome")
                ),
                "status": recommendation.status.value,
                "expected_range": (
                    "Unavailable while calculated evidence is policy-suppressed."
                    if presented["policy_limited"]
                    else recommendation.expected_range
                ),
                "actual": str(presented["expected_vs_actual"] or "Measurement pending"),
                "assessment": outcome.human_assessment,
                "policy_limited": presented["policy_limited"],
            }
            for outcome, recommendation, presented in presented_outcomes
        ],
        "empty_state": (
            "Add channels and run an initial import to establish the first baseline."
            if not developments
            else None
        ),
    }


@router.get("/competitors")
def dashboard_competitors(db: DbSession, user: CurrentUser) -> dict[str, Any]:
    rows = db.execute(
        select(
            Channel.id,
            Channel.name,
            Channel.freshness_status,
            Channel.last_successfully_refreshed_at,
            func.count(Video.id),
        )
        .outerjoin(Video, Video.channel_id == Channel.id)
        .where(
            Channel.organization_id == user.organization_id,
            Channel.kind == "competitor",
        )
        .group_by(
            Channel.id,
            Channel.name,
            Channel.freshness_status,
            Channel.last_successfully_refreshed_at,
        )
        .order_by(Channel.name)
    ).all()
    return {
        "items": [
            {
                "channel_id": channel_id,
                "name": name,
                "freshness_status": freshness.value,
                "last_refreshed_at": (refreshed.isoformat() if refreshed else None),
                "video_count": video_count,
            }
            for channel_id, name, freshness, refreshed, video_count in rows
        ],
        "scope_note": "Configured monitored competitor set; not all of YouTube.",
    }
