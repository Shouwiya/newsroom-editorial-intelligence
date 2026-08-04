from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.enums import JobStatus
from app.metrics import ensure_utc
from app.models import (
    Channel,
    ChannelStatisticSnapshot,
    CollectionJob,
    Video,
    VideoStatisticSnapshot,
)
from app.presentation import freshness

FAILED_JOB_STATES = {JobStatus.FAILED, JobStatus.DEAD_LETTER}


def _iso(value: datetime | None) -> str | None:
    return ensure_utc(value).isoformat() if value is not None else None


def _latest_job_rows(
    session: Session,
    *,
    organization_id: str,
    as_of: datetime,
) -> tuple[dict[str, dict[str, Any]], datetime | None]:
    activity_at = func.coalesce(
        CollectionJob.finished_at,
        CollectionJob.updated_at,
        CollectionJob.created_at,
    )
    ranked = (
        select(
            CollectionJob.channel_id.label("channel_id"),
            CollectionJob.status.label("status"),
            CollectionJob.error_summary.label("error_summary"),
            activity_at.label("activity_at"),
            func.row_number()
            .over(
                partition_by=CollectionJob.channel_id,
                order_by=(activity_at.desc(), CollectionJob.id.desc()),
            )
            .label("row_number"),
        )
        .where(
            CollectionJob.organization_id == organization_id,
            CollectionJob.job_type == "collect_channel",
            CollectionJob.created_at <= as_of,
            activity_at <= as_of,
        )
        .subquery()
    )
    latest_by_channel: dict[str, dict[str, Any]] = {}
    for channel_id, status, error_summary, observed_at in session.execute(
        select(
            ranked.c.channel_id,
            ranked.c.status,
            ranked.c.error_summary,
            ranked.c.activity_at,
        ).where(ranked.c.row_number == 1)
    ).all():
        if channel_id is None:
            continue
        latest_by_channel[channel_id] = {
            "state": status.value if isinstance(status, JobStatus) else str(status),
            "observed_at": _iso(observed_at),
            "error": error_summary,
        }

    latest_activity = session.scalar(
        select(func.max(activity_at)).where(
            CollectionJob.organization_id == organization_id,
            CollectionJob.job_type == "collect_channel",
            CollectionJob.created_at <= as_of,
            activity_at <= as_of,
        )
    )
    return latest_by_channel, ensure_utc(latest_activity) if latest_activity else None


def collection_freshness_summary(
    session: Session,
    settings: Settings,
    *,
    organization_id: str,
    automatic_refresh_enabled: bool,
    as_of: datetime | None = None,
) -> dict[str, Any]:
    """Describe collection freshness without conflating activity and success."""
    observed_at = ensure_utc(as_of or datetime.now(UTC))
    channels = list(
        session.scalars(
            select(Channel)
            .where(
                Channel.organization_id == organization_id,
                Channel.created_at <= observed_at,
            )
            .order_by(Channel.is_active.desc(), Channel.priority, Channel.name)
        ).all()
    )
    channel_ids = [channel.id for channel in channels]

    channel_statistics: dict[str, datetime] = {}
    video_statistics: dict[str, datetime] = {}
    successful_jobs: dict[str, datetime] = {}
    if channel_ids:
        channel_statistics = {
            channel_id: ensure_utc(value)
            for channel_id, value in session.execute(
                select(
                    ChannelStatisticSnapshot.channel_id,
                    func.max(ChannelStatisticSnapshot.observed_at),
                )
                .where(
                    ChannelStatisticSnapshot.channel_id.in_(channel_ids),
                    ChannelStatisticSnapshot.observed_at <= observed_at,
                )
                .group_by(ChannelStatisticSnapshot.channel_id)
            ).all()
            if value is not None
        }
        video_statistics = {
            channel_id: ensure_utc(value)
            for channel_id, value in session.execute(
                select(Video.channel_id, func.max(VideoStatisticSnapshot.observed_at))
                .join(Video, Video.id == VideoStatisticSnapshot.video_id)
                .where(
                    Video.channel_id.in_(channel_ids),
                    VideoStatisticSnapshot.observed_at <= observed_at,
                    VideoStatisticSnapshot.validity_status == "valid",
                )
                .group_by(Video.channel_id)
            ).all()
            if value is not None
        }
        successful_jobs = {
            channel_id: ensure_utc(value)
            for channel_id, value in session.execute(
                select(CollectionJob.channel_id, func.max(CollectionJob.finished_at))
                .where(
                    CollectionJob.organization_id == organization_id,
                    CollectionJob.channel_id.in_(channel_ids),
                    CollectionJob.job_type == "collect_channel",
                    CollectionJob.status == JobStatus.SUCCEEDED,
                    CollectionJob.finished_at.is_not(None),
                    CollectionJob.finished_at <= observed_at,
                )
                .group_by(CollectionJob.channel_id)
            ).all()
            if channel_id is not None and value is not None
        }

    latest_jobs, latest_system_activity = _latest_job_rows(
        session,
        organization_id=organization_id,
        as_of=observed_at,
    )

    rows: list[dict[str, Any]] = []
    for channel in channels:
        stored_success = (
            ensure_utc(channel.last_successfully_refreshed_at)
            if channel.last_successfully_refreshed_at is not None
            and ensure_utc(channel.last_successfully_refreshed_at) <= observed_at
            else None
        )
        success_candidates = [
            value
            for value in (
                stored_success,
                channel_statistics.get(channel.id),
            )
            if value is not None
        ]
        last_success = max(success_candidates, default=None)
        cadence_minutes = max(1, channel.collection_frequency_minutes)
        preferred_due_at = (
            last_success
            + timedelta(minutes=cadence_minutes * settings.freshness_delayed_multiplier)
            if last_success is not None
            else None
        )
        overdue_at = (
            last_success + timedelta(minutes=cadence_minutes * settings.freshness_stale_multiplier)
            if last_success is not None
            else None
        )

        if not channel.is_active:
            state = "inactive"
            reason = "This channel is inactive and is not collected automatically."
        elif not automatic_refresh_enabled:
            state = "paused"
            reason = "Automatic collection is paused for this organization."
        else:
            calculated = freshness(
                last_success,
                cadence_minutes,
                as_of=observed_at,
                delayed_multiplier=settings.freshness_delayed_multiplier,
                stale_multiplier=settings.freshness_stale_multiplier,
            )
            state = (
                "overdue"
                if calculated["state"] in {"stale", "unknown"}
                else str(calculated["state"])
            )
            reason = {
                "fresh": "Updated within the configured collection schedule.",
                "delayed": "Past the preferred interval but still inside the grace window.",
                "overdue": (
                    "No successful collection has been recorded."
                    if last_success is None
                    else "Past the cadence-based grace window."
                ),
            }[state]

        latest_attempt = latest_jobs.get(channel.id)
        rows.append(
            {
                "channel_id": channel.id,
                "channel_name": channel.name,
                "is_active": channel.is_active,
                "state": state,
                "reason": reason,
                "expected_cadence_minutes": cadence_minutes,
                "preferred_due_at": _iso(preferred_due_at),
                "overdue_at": _iso(overdue_at),
                "last_success_at": _iso(last_success),
                "last_discovery_at": (
                    _iso(channel.last_uploads_discovered_at)
                    if channel.last_uploads_discovered_at is not None
                    and ensure_utc(channel.last_uploads_discovered_at) <= observed_at
                    else None
                ),
                "last_channel_statistics_at": _iso(channel_statistics.get(channel.id)),
                "last_video_statistics_at": _iso(video_statistics.get(channel.id)),
                "latest_attempt": latest_attempt,
            }
        )

    active_rows = [row for row in rows if row["is_active"]]
    fresh_count = sum(row["state"] == "fresh" for row in active_rows)
    delayed_count = sum(row["state"] == "delayed" for row in active_rows)
    overdue_count = sum(row["state"] == "overdue" for row in active_rows)
    paused_count = sum(row["state"] == "paused" for row in active_rows)
    failed_attempt_count = sum(
        row["latest_attempt"] is not None
        and row["latest_attempt"]["state"] in {state.value for state in FAILED_JOB_STATES}
        for row in active_rows
    )

    latest_successful_collection = max(
        (ensure_utc(value) for value in successful_jobs.values() if value is not None),
        default=None,
    )
    latest_successful_discovery = max(
        (
            ensure_utc(channel.last_uploads_discovered_at)
            for channel in channels
            if channel.last_uploads_discovered_at is not None
            and ensure_utc(channel.last_uploads_discovered_at) <= observed_at
        ),
        default=None,
    )
    latest_video_statistics = max(video_statistics.values(), default=None)

    if not active_rows:
        state = "unavailable"
        label = "No active monitored channels"
        message = "No active monitored channel is configured for collection."
    elif paused_count == len(active_rows):
        state = "paused"
        label = "Automatic refresh paused"
        message = (
            f"All {len(active_rows)} active channels are paused; paused channels are not overdue."
        )
    elif overdue_count:
        state = "stale"
        label = "Collection partially overdue"
        message = (
            f"{fresh_count} of {len(active_rows)} active channels are fresh; "
            f"{overdue_count} are overdue."
        )
    elif delayed_count:
        state = "delayed"
        label = "Collection nearing its grace limit"
        message = (
            f"{fresh_count} of {len(active_rows)} active channels are fresh; "
            f"{delayed_count} are inside the grace window."
        )
    else:
        state = "fresh"
        label = "Collection current"
        message = f"{fresh_count} of {len(active_rows)} active channels updated within schedule."

    return {
        "observed_at": observed_at.isoformat(),
        "state": state,
        "label": label,
        "message": message,
        "latest_system_activity_at": _iso(latest_system_activity),
        "latest_successful_collection_at": _iso(latest_successful_collection),
        "latest_successful_discovery_at": _iso(latest_successful_discovery),
        "latest_video_statistics_at": _iso(latest_video_statistics),
        "active_channel_count": len(active_rows),
        "fresh_channel_count": fresh_count,
        "delayed_channel_count": delayed_count,
        "overdue_channel_count": overdue_count,
        "paused_channel_count": paused_count,
        "inactive_channel_count": len(rows) - len(active_rows),
        "failed_attempt_channel_count": failed_attempt_count,
        "channels": rows,
        "schedule_basis": {
            "source": "channel.collection_frequency_minutes",
            "configured_intervals_minutes": sorted(
                {channel.collection_frequency_minutes for channel in channels if channel.is_active}
            ),
            "active_channel_count": len(active_rows),
            "fresh_channel_count": fresh_count,
            "delayed_channel_count": delayed_count,
            "overdue_channel_count": overdue_count,
            "paused_channel_count": paused_count,
            "failed_channel_count": failed_attempt_count,
            "delayed_multiplier": settings.freshness_delayed_multiplier,
            "stale_multiplier": settings.freshness_stale_multiplier,
            "uses_hardcoded_age_thresholds": False,
        },
    }
