from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from app.api.dependencies import DbSession, RequestSettings
from app.enums import Provenance, RecommendationStatus
from app.models import (
    Alert,
    Channel,
    Recommendation,
    RecommendationOutcome,
    Topic,
    Video,
)
from app.presentation import (
    present_alert,
    present_recommendation,
    present_recommendation_outcome,
    present_video,
)
from app.schemas_today import TodayDashboardV2, TodayFreshnessFilter, TodayWindowKey
from app.security import CurrentUser
from app.services.bounded_presentation import (
    TOPIC_VIDEO_SAMPLE_LIMIT,
    present_channels_bounded,
    present_topic_bounded,
)
from app.services.collection_freshness import collection_freshness_summary
from app.services.quota import QuotaService
from app.services.scheduler import automatic_refresh_enabled
from app.services.today_dashboard import TodayScopeNotFoundError, build_today_dashboard_v2
from app.youtube_policy import organization_youtube_derivation_allowed

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/today-v2", response_model=TodayDashboardV2)
def dashboard_today_v2(
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
    window: TodayWindowKey = Query(default="24h"),
    channel_id: str | None = Query(default=None, min_length=1, max_length=36),
    freshness: TodayFreshnessFilter = Query(default="all"),
) -> TodayDashboardV2:
    try:
        return build_today_dashboard_v2(
            db,
            settings,
            organization_id=user.organization_id,
            window_key=window,
            channel_id=channel_id,
            freshness_filter=freshness,
        )
    except TodayScopeNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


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
    derived_enabled = organization_youtube_derivation_allowed(
        db,
        organization_id=user.organization_id,
        provenance=Provenance.YOUTUBE_PUBLIC,
        settings=settings,
    )
    if not derived_enabled:
        collection_freshness = collection_freshness_summary(
            db,
            settings,
            organization_id=user.organization_id,
            automatic_refresh_enabled=automatic_refresh_enabled(
                db,
                organization_id=user.organization_id,
            ),
            as_of=now,
        )
        quota = QuotaService(db, settings).status()
        return {
            "data_mode": "demo" if settings.demo_mode else "live",
            "derived_analytics_enabled": False,
            "generated_at": now.isoformat(),
            "report_window": {
                "start": start.isoformat(),
                "end": now.isoformat(),
                "label": "Last 24 hours",
                "timezone": settings.timezone,
            },
            "freshness": {
                "state": collection_freshness["state"],
                "observed_at": collection_freshness["observed_at"],
                "message": collection_freshness["message"],
            },
            "quota_state": "degraded" if quota.degraded else quota.level,
            "recent_uploads": presented_videos,
            "empty_state": (
                "Add channels and run an initial import to establish the first baseline."
                if not presented_videos
                else None
            ),
        }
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
    collection_freshness = collection_freshness_summary(
        db,
        settings,
        organization_id=user.organization_id,
        automatic_refresh_enabled=automatic_refresh_enabled(
            db,
            organization_id=user.organization_id,
        ),
        as_of=now,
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
    return {
        "data_mode": "demo" if settings.demo_mode else "live",
        "derived_analytics_enabled": True,
        "fixture_version": "demo-v1" if settings.demo_mode else None,
        "generated_at": now.isoformat(),
        "report_window": {
            "start": start.isoformat(),
            "end": now.isoformat(),
            "label": "Last 24 hours",
            "timezone": settings.timezone,
        },
        "freshness": {
            "state": collection_freshness["state"],
            "observed_at": collection_freshness["observed_at"],
            "message": collection_freshness["message"],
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
