from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.api.dependencies import DbSession, RequestSettings
from app.enums import AvailabilityStatus, EventState
from app.metrics import ensure_utc
from app.models import Channel, Video, VideoStatisticSnapshot
from app.security import CurrentUser
from app.services.scheduler import automatic_refresh_enabled

router = APIRouter(prefix="/system/video-observations", tags=["system"])


@router.get("")
def video_observations(
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
    channel_id: str | None = None,
    q: str = Query(default="", max_length=200),
    page: int = Query(default=1, ge=1, le=100_000),
) -> dict[str, Any]:
    now = datetime.now(UTC)
    channels = list(
        db.scalars(
            select(Channel)
            .where(Channel.organization_id == user.organization_id)
            .order_by(Channel.name)
        )
    )
    enabled = automatic_refresh_enabled(db, organization_id=user.organization_id)
    filters = [Channel.organization_id == user.organization_id]
    if channel_id:
        filters.append(Channel.id == channel_id)
    if q.strip():
        filters.append(Video.title.icontains(q.strip(), autoescape=True))
    total = db.scalar(select(func.count(Video.id)).join(Channel).where(*filters)) or 0
    videos = db.execute(
        select(Video, Channel)
        .join(Channel)
        .where(*filters)
        .order_by(Video.published_at.desc(), Video.id)
        .offset((page - 1) * 50)
        .limit(50)
    ).all()
    ids = [video.id for video, _channel in videos]
    # The scheduler uses the last valid, non-null view count as its watermark;
    # a later null observation must not delay a retry.
    watermarks = {
        video_id: timestamp
        for video_id, timestamp in db.execute(
            select(VideoStatisticSnapshot.video_id, func.max(VideoStatisticSnapshot.observed_at))
            .join(Video)
            .where(
                VideoStatisticSnapshot.video_id.in_(ids),
                VideoStatisticSnapshot.source == Video.provenance,
                VideoStatisticSnapshot.validity_status == "valid",
                VideoStatisticSnapshot.view_count.is_not(None),
            )
            .group_by(VideoStatisticSnapshot.video_id)
        ).all()
    }
    ranked = (
        select(
            VideoStatisticSnapshot,
            func.row_number()
            .over(
                partition_by=VideoStatisticSnapshot.video_id,
                order_by=(VideoStatisticSnapshot.observed_at.desc(), VideoStatisticSnapshot.id),
            )
            .label("position"),
        )
        .join(Video)
        .where(
            VideoStatisticSnapshot.video_id.in_(ids),
            VideoStatisticSnapshot.source == Video.provenance,
            VideoStatisticSnapshot.validity_status == "valid",
        )
        .subquery()
    )
    history: dict[str, list[Any]] = {}
    for row in db.execute(select(ranked).where(ranked.c.position <= 2).order_by(ranked.c.position)):
        history.setdefault(row.video_id, []).append(row)
    items = []
    for video, channel in videos:
        snapshots = history.get(video.id, [])
        latest = snapshots[0] if snapshots else None
        previous = snapshots[1] if len(snapshots) > 1 else None
        age = max(0, (now - ensure_utc(video.published_at)).total_seconds() / 3600)
        lifecycle = video.event_state in (EventState.UPCOMING, EventState.IN_PROGRESS)
        interval = (
            settings.new_video_refresh_minutes
            if lifecycle or age < 6
            else settings.video_refresh_6_24_minutes
            if age < 24
            else settings.video_refresh_1_3d_minutes
        )
        watermark = watermarks.get(video.id)
        due = ensure_utc(watermark) + timedelta(minutes=interval) if watermark else now
        status = (
            "Unavailable at source"
            if video.availability_status != AvailabilityStatus.AVAILABLE
            else "Synthetic fixture"
            if video.synthetic
            else "Channel paused"
            if not channel.is_active
            else "Automatic collection off"
            if not enabled
            else "Outside automatic horizon"
            if age > settings.active_video_observation_hours and not lifecycle
            else "Due for recheck"
            if due <= now
            else "Waiting for next check"
        )
        change = None
        if (
            latest
            and previous
            and latest.view_count is not None
            and previous.view_count is not None
        ):
            change = latest.view_count - previous.view_count
        items.append(
            {
                "id": video.id,
                "title": video.title,
                "channel": channel.name,
                "channel_id": channel.id,
                "published_at": ensure_utc(video.published_at),
                "last_observed_at": ensure_utc(latest.observed_at) if latest else None,
                "previous_observed_at": ensure_utc(previous.observed_at) if previous else None,
                "views": latest.view_count if latest else None,
                "view_change": change,
                "status": status,
                "next_due_at": due
                if status in ("Due for recheck", "Waiting for next check")
                else None,
            }
        )
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": 50,
        "observed_at": now,
        "can_refresh": user.role.value in ("administrator", "platform_admin", "editor"),
        "channels": [{"id": c.id, "name": c.name} for c in channels],
        "policy": {
            "active_hours": settings.active_video_observation_hours,
            "refresh_minutes": [
                settings.new_video_refresh_minutes,
                settings.video_refresh_6_24_minutes,
                settings.video_refresh_1_3d_minutes,
            ],
            "retention_days": settings.public_statistics_retention_days,
            "manual_cooldown_minutes": settings.manual_refresh_cooldown_minutes,
        },
    }
