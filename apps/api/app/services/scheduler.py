from __future__ import annotations

import math
import socket
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import Database
from app.enums import JobStatus, Provenance
from app.metrics import ensure_utc
from app.models import AppSetting, Channel, CollectionJob, ServiceHeartbeat
from app.providers.youtube import playlist_page_budget
from app.services.collection import due_public_video_refresh_ids
from app.services.job_queue import enqueue_collection_job
from app.services.leases import acquire_lease, release_lease

SCHEDULER_LEASE_KEY = "scheduler:youtube-public-collection"
AUTOMATIC_REFRESH_SETTING_KEY = "automatic_channel_refresh_enabled"
AUTOMATIC_REFRESH_INTERVAL_MINUTES = 15
AUTOMATIC_REFRESH_TIMEZONE = "Asia/Karachi"
ACTIVE_JOB_STATUSES = {
    JobStatus.PENDING,
    JobStatus.RUNNING,
    JobStatus.DEFERRED,
}


@dataclass(frozen=True, slots=True)
class DueCollection:
    channel: Channel
    discover_uploads: bool
    refresh_channel_statistics: bool
    refresh_video_ids: list[str]
    estimated_quota_cost: int


@dataclass(frozen=True, slots=True)
class SchedulerCycleResult:
    lease_acquired: bool
    owner_token: str
    slot: str
    candidates: int = 0
    due: int = 0
    enqueued: int = 0
    joined: int = 0
    failed: int = 0

    def as_dict(self) -> dict[str, bool | int | str]:
        return asdict(self)


def scheduler_owner_token(prefix: str = "scheduler") -> str:
    return f"{prefix}:{socket.gethostname()}:{uuid4().hex}"[:160]


def scheduler_interval_seconds(settings: Settings) -> int:
    del settings
    return AUTOMATIC_REFRESH_INTERVAL_MINUTES * 60


def scheduler_slot(now: datetime, settings: Settings) -> datetime:
    del settings
    observed_at = ensure_utc(now)
    local_now = observed_at.astimezone(ZoneInfo(AUTOMATIC_REFRESH_TIMEZONE))
    slot_minute = (
        local_now.minute // AUTOMATIC_REFRESH_INTERVAL_MINUTES
    ) * AUTOMATIC_REFRESH_INTERVAL_MINUTES
    local_slot = local_now.replace(
        minute=slot_minute,
        second=0,
        microsecond=0,
    )
    return local_slot.astimezone(UTC)


def next_scheduler_slot(now: datetime, settings: Settings) -> datetime:
    current_slot = scheduler_slot(now, settings)
    return current_slot + timedelta(minutes=AUTOMATIC_REFRESH_INTERVAL_MINUTES)


def seconds_until_next_scheduler_slot(now: datetime, settings: Settings) -> float:
    observed_at = ensure_utc(now)
    return max(0.0, (next_scheduler_slot(observed_at, settings) - observed_at).total_seconds())


def record_scheduler_waiting_heartbeat(
    database: Database,
    *,
    settings: Settings,
    owner_token: str,
    now: datetime | None = None,
) -> None:
    """Record scheduler ownership without planning before the next aligned slot."""
    observed_at = ensure_utc(now or datetime.now(UTC))
    with database.session() as session:
        heartbeat = session.get(ServiceHeartbeat, "scheduler")
        if heartbeat is None:
            heartbeat = ServiceHeartbeat(
                service_name="scheduler",
                observed_at=observed_at,
                status="healthy",
                details={},
            )
            session.add(heartbeat)
        heartbeat.observed_at = observed_at
        heartbeat.status = "healthy"
        heartbeat.details = {
            "schedule": "karachi-quarter-hour-planner",
            "interval_minutes": AUTOMATIC_REFRESH_INTERVAL_MINUTES,
            "timezone": AUTOMATIC_REFRESH_TIMEZONE,
            "owner_token": owner_token[:160],
            "state": "waiting",
            "next_slot": next_scheduler_slot(observed_at, settings).isoformat(),
        }
        session.commit()


def automatic_refresh_enabled(
    session: Session,
    *,
    organization_id: str,
) -> bool:
    row = session.scalar(
        select(AppSetting).where(
            AppSetting.organization_id == organization_id,
            AppSetting.key == AUTOMATIC_REFRESH_SETTING_KEY,
        )
    )
    return row is None or row.value is not False


def scheduled_idempotency_key(*, channel_id: str, slot: datetime) -> str:
    return f"scheduled:youtube:{channel_id}:{ensure_utc(slot).strftime('%Y%m%dT%H%M%SZ')}"


def _due_for_slot(
    last_completed_at: datetime | None,
    *,
    slot: datetime,
) -> bool:
    return last_completed_at is None or ensure_utc(last_completed_at) < ensure_utc(slot)


def _estimated_quota_cost(
    channel: Channel,
    *,
    settings: Settings,
    discover_uploads: bool,
    refresh_channel_statistics: bool,
    refresh_video_ids: list[str],
) -> int:
    playlist_pages = (
        playlist_page_budget(
            channel.collector_cursor,
            initial_lookback_hours=settings.initial_collection_lookback_hours,
        )
        if discover_uploads
        else 0
    )
    channel_lookup_cost = int(
        refresh_channel_statistics or (discover_uploads and not channel.uploads_playlist_id)
    )
    refresh_batches = math.ceil(len(refresh_video_ids) / 50)
    # Each discovery page uses playlistItems.list and a videos.list detail batch.
    return channel_lookup_cost + (playlist_pages * 2) + refresh_batches


def due_collection_for_channel(
    session: Session,
    *,
    settings: Settings,
    channel: Channel,
    now: datetime,
) -> DueCollection | None:
    observed_at = ensure_utc(now)
    slot = scheduler_slot(observed_at, settings)
    discovery_basis = channel.last_uploads_discovered_at
    channel_statistics_basis = channel.last_channel_statistics_refreshed_at
    # New timestamp columns intentionally fall back to the last successful
    # collection so a migration does not create an avoidable quota stampede.
    if discovery_basis is None:
        discovery_basis = channel.last_successfully_refreshed_at
    if channel_statistics_basis is None:
        channel_statistics_basis = channel.last_successfully_refreshed_at

    discover_uploads = _due_for_slot(discovery_basis, slot=slot)
    refresh_channel_statistics = _due_for_slot(
        channel_statistics_basis,
        slot=slot,
    )
    refresh_video_ids = (
        due_public_video_refresh_ids(
            session,
            settings=settings,
            channel=channel,
            now=observed_at,
        )
        if channel.provenance == Provenance.YOUTUBE_PUBLIC
        else []
    )
    if not (discover_uploads or refresh_channel_statistics or refresh_video_ids):
        return None
    estimated_cost = (
        _estimated_quota_cost(
            channel,
            settings=settings,
            discover_uploads=discover_uploads,
            refresh_channel_statistics=refresh_channel_statistics,
            refresh_video_ids=refresh_video_ids,
        )
        if channel.provenance == Provenance.YOUTUBE_PUBLIC
        else 0
    )
    return DueCollection(
        channel=channel,
        discover_uploads=discover_uploads,
        refresh_channel_statistics=refresh_channel_statistics,
        refresh_video_ids=refresh_video_ids,
        estimated_quota_cost=estimated_cost,
    )


def _collection_scope(due: DueCollection, *, now: datetime, slot: datetime) -> dict[str, object]:
    return {
        "discover_uploads": due.discover_uploads,
        "refresh_channel_statistics": due.refresh_channel_statistics,
        "refresh_video_ids": due.refresh_video_ids,
        "planned_at": ensure_utc(now).isoformat(),
        "schedule_slot": ensure_utc(slot).isoformat(),
    }


def _priority_rank(due: DueCollection) -> tuple[int, int, str]:
    priority_order = {"high": 0, "standard": 1, "low": 2}
    return (
        0 if due.discover_uploads else 1,
        priority_order.get(due.channel.priority.value, 1),
        due.channel.id,
    )


def plan_due_collection_jobs(
    session: Session,
    *,
    settings: Settings,
    now: datetime,
    slot: datetime,
) -> tuple[int, int, int, int, int]:
    """Persist due work only; this planner never constructs or calls a provider."""
    configured_channels = list(
        session.scalars(
            select(Channel)
            .where(
                Channel.is_active.is_(True),
                (
                    Channel.provenance == Provenance.YOUTUBE_PUBLIC
                    if not settings.demo_mode
                    else Channel.provenance.in_((Provenance.YOUTUBE_PUBLIC, Provenance.DEMO))
                ),
            )
            .order_by(Channel.id)
        ).all()
    )
    organization_ids = {channel.organization_id for channel in configured_channels}
    refresh_rows = (
        session.scalars(
            select(AppSetting).where(
                AppSetting.key == AUTOMATIC_REFRESH_SETTING_KEY,
                AppSetting.organization_id.in_(organization_ids),
            )
        ).all()
        if organization_ids
        else []
    )
    disabled_organizations = {row.organization_id for row in refresh_rows if row.value is False}
    candidates = [
        channel
        for channel in configured_channels
        if channel.organization_id not in disabled_organizations
    ]
    due_items = [
        due
        for channel in candidates
        if (
            due := due_collection_for_channel(
                session,
                settings=settings,
                channel=channel,
                now=now,
            )
        )
        is not None
    ]
    due_items.sort(key=_priority_rank)

    active_jobs = session.scalars(
        select(CollectionJob)
        .where(
            CollectionJob.job_type == "collect_channel",
            CollectionJob.status.in_(ACTIVE_JOB_STATUSES),
            CollectionJob.channel_id.in_([item.channel.id for item in due_items]),
        )
        .order_by(CollectionJob.created_at.desc())
    ).all()
    active_by_channel = {job.channel_id: job for job in active_jobs if job.channel_id is not None}

    enqueued = 0
    joined = 0
    failed = 0
    for due in due_items:
        key = scheduled_idempotency_key(channel_id=due.channel.id, slot=slot)
        exact_existing = session.scalar(
            select(CollectionJob).where(
                CollectionJob.organization_id == due.channel.organization_id,
                CollectionJob.idempotency_key == key,
            )
        )
        if exact_existing is not None or due.channel.id in active_by_channel:
            joined += 1
            continue
        try:
            provider_name = "demo" if due.channel.synthetic else "youtube_official"
            enqueue_collection_job(
                session,
                settings=settings,
                channel=due.channel,
                provider_name=provider_name,
                idempotency_key=key,
                correlation_id=(
                    f"scheduler-{ensure_utc(slot).strftime('%Y%m%d%H%M')}-{due.channel.id[:24]}"
                )[:64],
                priority=("high" if due.discover_uploads else due.channel.priority.value),
                collection_scope=_collection_scope(due, now=now, slot=slot),
                request_origin="scheduled",
                requested_by_user_id=None,
                estimated_quota_cost=due.estimated_quota_cost,
            )
            enqueued += 1
        except Exception:
            # Planning and dispatch are channel-isolated. A later scheduler cycle
            # can retry this deterministic slot or plan the next due slot.
            session.rollback()
            failed += 1
    return len(candidates), len(due_items), enqueued, joined, failed


def run_scheduler_cycle(
    database: Database,
    *,
    settings: Settings,
    owner_token: str | None = None,
    now: datetime | None = None,
) -> SchedulerCycleResult:
    """Run one explicitly owned planning cycle under a short database lease."""
    observed_at = ensure_utc(now or datetime.now(UTC))
    owner = (owner_token or scheduler_owner_token())[:160]
    slot = scheduler_slot(observed_at, settings)
    lease_seconds = int(getattr(settings, "scheduler_lease_ttl_seconds", 120))
    lease_ttl = timedelta(seconds=max(30, lease_seconds))
    with database.session() as session:
        acquired = acquire_lease(
            session,
            lock_key=SCHEDULER_LEASE_KEY,
            owner_token=owner,
            ttl=lease_ttl,
            now=observed_at,
            details={"slot": slot.isoformat(), "kind": "youtube_collection_scheduler"},
        )
        session.commit()
        if not acquired:
            return SchedulerCycleResult(
                lease_acquired=False,
                owner_token=owner,
                slot=slot.isoformat(),
            )
        try:
            candidates, due, enqueued, joined, failed = plan_due_collection_jobs(
                session,
                settings=settings,
                now=observed_at,
                slot=slot,
            )
            result = SchedulerCycleResult(
                lease_acquired=True,
                owner_token=owner,
                slot=slot.isoformat(),
                candidates=candidates,
                due=due,
                enqueued=enqueued,
                joined=joined,
                failed=failed,
            )
            heartbeat = session.get(ServiceHeartbeat, "scheduler")
            if heartbeat is None:
                heartbeat = ServiceHeartbeat(
                    service_name="scheduler",
                    observed_at=observed_at,
                    status="healthy" if failed == 0 else "degraded",
                    details={},
                )
                session.add(heartbeat)
            heartbeat.observed_at = observed_at
            heartbeat.status = "healthy" if failed == 0 else "degraded"
            heartbeat.details = {
                "schedule": "karachi-quarter-hour-planner",
                "interval_minutes": AUTOMATIC_REFRESH_INTERVAL_MINUTES,
                "timezone": AUTOMATIC_REFRESH_TIMEZONE,
                "owner_token": owner,
                "slot": slot.isoformat(),
                "due": due,
                "enqueued": enqueued,
                "joined": joined,
                "failed": failed,
            }
            session.commit()
            return result
        finally:
            session.rollback()
            release_lease(
                session,
                lock_key=SCHEDULER_LEASE_KEY,
                owner_token=owner,
            )
            session.commit()
