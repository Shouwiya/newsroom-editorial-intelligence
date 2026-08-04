from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.enums import JobStatus, Provenance, Role
from app.errors import AppError
from app.metrics import ensure_utc
from app.models import AuditLog, Channel, CollectionJob, User
from app.providers.youtube import playlist_page_budget
from app.security import ORGANIZATION_ADMIN_ROLES
from app.services.collection import due_public_video_refresh_ids
from app.services.job_queue import enqueue_collection_job
from app.services.quota import QuotaClass, QuotaService

ACTIVE_MANUAL_STATES = {
    JobStatus.PENDING,
    JobStatus.RUNNING,
    JobStatus.DEFERRED,
}


@dataclass(frozen=True, slots=True)
class ManualRefreshDecision:
    job: CollectionJob
    outcome: str
    message: str
    available_at: datetime | None = None


def manual_refresh_capability(
    session: Session,
    *,
    settings: Settings,
    actor: User,
    now: datetime | None = None,
) -> dict[str, object]:
    """Return a safe, read-only manual-refresh capability summary."""
    observed_at = ensure_utc(now or datetime.now(UTC))
    if actor.role not in {Role.EDITOR, *ORGANIZATION_ADMIN_ROLES}:
        return {
            "permitted": False,
            "state": "unavailable",
            "message": "Your role cannot request a YouTube refresh.",
            "available_at": None,
            "active_job_id": None,
        }
    active_job = session.scalar(
        select(CollectionJob)
        .where(
            CollectionJob.organization_id == actor.organization_id,
            CollectionJob.request_origin == "manual",
            CollectionJob.status.in_(ACTIVE_MANUAL_STATES),
        )
        .order_by(CollectionJob.created_at.desc(), CollectionJob.id)
        .limit(1)
    )
    if active_job is not None:
        return {
            "permitted": False,
            "state": (
                "running"
                if active_job.status == JobStatus.RUNNING
                else "delayed"
                if active_job.status == JobStatus.DEFERRED
                else "queued"
            ),
            "message": "Refresh already in progress.",
            "available_at": None,
            "active_job_id": active_job.id,
        }
    latest_manual_job = session.scalar(
        select(CollectionJob)
        .where(
            CollectionJob.organization_id == actor.organization_id,
            CollectionJob.request_origin == "manual",
        )
        .order_by(CollectionJob.created_at.desc(), CollectionJob.id)
        .limit(1)
    )
    if latest_manual_job is not None:
        cooldown_basis = ensure_utc(latest_manual_job.finished_at or latest_manual_job.created_at)
        available_at = cooldown_basis + timedelta(minutes=settings.manual_refresh_cooldown_minutes)
        if observed_at < available_at:
            remaining_minutes = max(
                1,
                math.ceil((available_at - observed_at).total_seconds() / 60),
            )
            return {
                "permitted": False,
                "state": "cooldown",
                "message": (
                    "The next organization-wide manual refresh is available "
                    f"in {remaining_minutes} minutes."
                ),
                "available_at": available_at.isoformat(),
                "active_job_id": None,
            }
    hourly_count, daily_count = _manual_request_counts(
        session,
        settings=settings,
        actor=actor,
        now=observed_at,
    )
    if hourly_count >= settings.manual_refresh_hourly_limit:
        return {
            "permitted": False,
            "state": "rate_limited",
            "message": "Hourly manual-refresh limit reached.",
            "available_at": (observed_at + timedelta(hours=1)).isoformat(),
            "active_job_id": None,
        }
    if daily_count >= settings.manual_refresh_daily_limit:
        quota_service = QuotaService(session, settings)
        reset_at = quota_service.reset_at(quota_service.quota_date(observed_at))
        return {
            "permitted": False,
            "state": "rate_limited",
            "message": "Daily manual-refresh limit reached.",
            "available_at": reset_at.isoformat(),
            "active_job_id": None,
        }

    quota = QuotaService(session, settings).status(observed_at)
    if quota.emergency_stop_active or any(breaker.active for breaker in quota.circuit_breakers):
        reason = next(
            (
                breaker.reason
                for breaker in quota.circuit_breakers
                if breaker.active and breaker.reason
            ),
            None,
        )
        return {
            "permitted": False,
            "state": "unavailable",
            "message": (
                "YouTube quota protection is active until the next reset."
                if reason is None
                else f"YouTube collection is unavailable: {reason}."
            ),
            "available_at": quota.reset_at.isoformat(),
            "active_job_id": None,
        }
    if quota.usable_remaining_units <= 0:
        return {
            "permitted": False,
            "state": "delayed",
            "message": "Refresh postponed to preserve the API quota reserve.",
            "available_at": quota.reset_at.isoformat(),
            "active_job_id": None,
        }
    return {
        "permitted": True,
        "state": "available",
        "message": "A quota-aware refresh request can be queued.",
        "available_at": None,
        "active_job_id": None,
    }


def _manual_request_counts(
    session: Session,
    *,
    settings: Settings,
    actor: User,
    now: datetime,
) -> tuple[int, int]:
    """Count accepted manual jobs for the current user and quota day."""
    observed_at = ensure_utc(now)
    hour_started_at = observed_at - timedelta(hours=1)
    quota = QuotaService(session, settings)
    day_started_at = quota.period_started_at(quota.quota_date(observed_at))
    common_filters = (
        CollectionJob.organization_id == actor.organization_id,
        CollectionJob.request_origin == "manual",
        CollectionJob.requested_by_user_id == actor.id,
    )
    hourly_count = int(
        session.scalar(
            select(func.count(CollectionJob.id)).where(
                *common_filters,
                CollectionJob.created_at >= hour_started_at,
            )
        )
        or 0
    )
    daily_count = int(
        session.scalar(
            select(func.count(CollectionJob.id)).where(
                *common_filters,
                CollectionJob.created_at >= day_started_at,
            )
        )
        or 0
    )
    return hourly_count, daily_count


def _audit(
    session: Session,
    *,
    actor: User,
    correlation_id: str,
    channel: Channel,
    outcome: str,
    estimated_quota_cost: int,
    job_id: str | None,
    requested_priority: str,
    effective_priority: str,
    reason: str | None = None,
) -> None:
    session.add(
        AuditLog(
            organization_id=actor.organization_id,
            actor_user_id=actor.id,
            action="youtube.manual_refresh",
            object_type="channel",
            object_id=channel.id,
            correlation_id=correlation_id,
            details={
                "user_role": actor.role.value,
                "requested_scope": {
                    "channel_id": channel.id,
                    "youtube_channel_reference": channel.youtube_channel_id,
                    "discover_uploads": True,
                    "refresh_channel_statistics": True,
                },
                "outcome": outcome,
                "associated_job_id": job_id,
                "estimated_quota_cost": estimated_quota_cost,
                "actual_quota_cost": 0,
                "requested_priority": requested_priority,
                "effective_priority": effective_priority,
                **({"reason": reason} if reason else {}),
            },
        )
    )


def _reject(
    session: Session,
    *,
    actor: User,
    correlation_id: str,
    channel: Channel,
    outcome: str,
    estimated_quota_cost: int,
    requested_priority: str,
    effective_priority: str,
    code: str,
    message: str,
    status_code: int,
    reason: str,
    details: dict[str, object] | None = None,
) -> None:
    _audit(
        session,
        actor=actor,
        correlation_id=correlation_id,
        channel=channel,
        outcome=outcome,
        estimated_quota_cost=estimated_quota_cost,
        job_id=None,
        requested_priority=requested_priority,
        effective_priority=effective_priority,
        reason=reason,
    )
    session.commit()
    raise AppError(
        code,
        message,
        status_code=status_code,
        details=details or {},
    )


def _estimated_cost(
    session: Session,
    *,
    settings: Settings,
    channel: Channel,
    provider_name: str,
    now: datetime,
    historical_lookback_hours: int | None = None,
) -> tuple[int, list[str]]:
    # Demo and manual providers never call the public YouTube Data API. Keeping
    # them outside the quota budget is important for onboarding and tests, and
    # prevents synthetic work from blocking real collection.
    if provider_name != "youtube_official" or channel.provenance != Provenance.YOUTUBE_PUBLIC:
        return 0, []

    refresh_video_ids = due_public_video_refresh_ids(
        session,
        settings=settings,
        channel=channel,
        now=now,
    )
    playlist_pages = playlist_page_budget(
        None if historical_lookback_hours is not None else channel.collector_cursor,
        initial_lookback_hours=(
            historical_lookback_hours
            if historical_lookback_hours is not None
            else settings.initial_collection_lookback_hours
        ),
    )
    # One channel lookup, one playlistItems call and at most one videos call per
    # playlist page, plus batches for separately due known videos.
    return (
        1 + (playlist_pages * 2) + math.ceil(len(refresh_video_ids) / 50),
        refresh_video_ids,
    )


def _slot_key(
    *,
    organization_id: str,
    now: datetime,
    cooldown_minutes: int,
) -> str:
    slot_seconds = cooldown_minutes * 60
    slot = int(ensure_utc(now).timestamp()) // slot_seconds
    return f"manual-refresh:{organization_id}:{slot}"


def request_manual_refresh(
    session: Session,
    *,
    settings: Settings,
    actor: User,
    channel: Channel,
    provider_name: str,
    requested_priority: str,
    correlation_id: str,
    now: datetime | None = None,
    historical_lookback_hours: int | None = None,
) -> ManualRefreshDecision:
    """Enforce all manual-refresh policy before creating one durable queued job."""
    observed_at = ensure_utc(now or datetime.now(UTC))
    if historical_lookback_hours is not None and actor.role not in ORGANIZATION_ADMIN_ROLES:
        raise AppError(
            "historical_collection_forbidden",
            "Only an administrator can request a longer historical import.",
            status_code=403,
        )
    if actor.role not in {Role.EDITOR, *ORGANIZATION_ADMIN_ROLES}:
        _reject(
            session,
            actor=actor,
            correlation_id=correlation_id,
            channel=channel,
            outcome="rejected",
            estimated_quota_cost=0,
            requested_priority=requested_priority,
            effective_priority="standard",
            code="manual_refresh_forbidden",
            message="Your role cannot request a YouTube refresh.",
            status_code=403,
            reason="role_not_permitted",
        )

    effective_priority = (
        "high"
        if actor.role in ORGANIZATION_ADMIN_ROLES and requested_priority == "high"
        else "standard"
    )
    quota_class: QuotaClass = "admin_emergency" if effective_priority == "high" else "standard"
    estimated_cost, refresh_video_ids = _estimated_cost(
        session,
        settings=settings,
        channel=channel,
        provider_name=provider_name,
        now=observed_at,
        historical_lookback_hours=historical_lookback_hours,
    )

    active_job = session.scalar(
        select(CollectionJob)
        .where(
            CollectionJob.organization_id == actor.organization_id,
            CollectionJob.request_origin == "manual",
            CollectionJob.status.in_(ACTIVE_MANUAL_STATES),
        )
        .order_by(CollectionJob.created_at.desc(), CollectionJob.id)
        .limit(1)
    )
    if active_job is not None:
        message = "Refresh already in progress."
        active_job.result = {
            **(active_job.result or {}),
            "manual_request": {
                "outcome": "joined",
                "message": message,
                "available_at": None,
            },
        }
        _audit(
            session,
            actor=actor,
            correlation_id=correlation_id,
            channel=channel,
            outcome="joined",
            estimated_quota_cost=active_job.estimated_quota_cost,
            job_id=active_job.id,
            requested_priority=requested_priority,
            effective_priority=str(active_job.result.get("priority") or effective_priority),
            reason="active_manual_job",
        )
        session.commit()
        session.refresh(active_job)
        return ManualRefreshDecision(
            job=active_job,
            outcome="joined",
            message=message,
        )

    latest_manual_job = session.scalar(
        select(CollectionJob)
        .where(
            CollectionJob.organization_id == actor.organization_id,
            CollectionJob.request_origin == "manual",
        )
        .order_by(CollectionJob.created_at.desc(), CollectionJob.id)
        .limit(1)
    )
    if latest_manual_job is not None:
        cooldown_basis = ensure_utc(latest_manual_job.finished_at or latest_manual_job.created_at)
        available_at = cooldown_basis + timedelta(minutes=settings.manual_refresh_cooldown_minutes)
        if observed_at < available_at:
            elapsed_minutes = max(
                0,
                int((observed_at - cooldown_basis).total_seconds() // 60),
            )
            remaining_minutes = max(
                1,
                math.ceil((available_at - observed_at).total_seconds() / 60),
            )
            message = (
                f"A collection completed {elapsed_minutes} minutes ago. "
                f"The next manual refresh is available in {remaining_minutes} minutes."
            )
            _reject(
                session,
                actor=actor,
                correlation_id=correlation_id,
                channel=channel,
                outcome="rate_limited",
                estimated_quota_cost=estimated_cost,
                requested_priority=requested_priority,
                effective_priority=effective_priority,
                code="manual_refresh_cooldown",
                message=message,
                status_code=429,
                reason="organization_cooldown",
                details={"available_at": available_at.isoformat()},
            )

    hourly_count, daily_count = _manual_request_counts(
        session,
        settings=settings,
        actor=actor,
        now=observed_at,
    )
    if hourly_count >= settings.manual_refresh_hourly_limit:
        _reject(
            session,
            actor=actor,
            correlation_id=correlation_id,
            channel=channel,
            outcome="rate_limited",
            estimated_quota_cost=estimated_cost,
            requested_priority=requested_priority,
            effective_priority=effective_priority,
            code="manual_refresh_hourly_limit",
            message="Hourly manual-refresh limit reached.",
            status_code=429,
            reason="per_user_hourly_limit",
        )

    quota = QuotaService(session, settings)
    if daily_count >= settings.manual_refresh_daily_limit:
        _reject(
            session,
            actor=actor,
            correlation_id=correlation_id,
            channel=channel,
            outcome="rate_limited",
            estimated_quota_cost=estimated_cost,
            requested_priority=requested_priority,
            effective_priority=effective_priority,
            code="manual_refresh_daily_limit",
            message="Daily manual-refresh limit reached.",
            status_code=429,
            reason="per_user_daily_limit",
        )

    if provider_name == "youtube_official":
        try:
            quota.ensure_job_allowed(
                estimated_cost,
                effective_priority,
                quota_class,
                now=observed_at,
            )
        except AppError as exc:
            outcome = "delayed" if exc.code == "job_deferred_for_quota" else "rejected"
            _reject(
                session,
                actor=actor,
                correlation_id=correlation_id,
                channel=channel,
                outcome=outcome,
                estimated_quota_cost=estimated_cost,
                requested_priority=requested_priority,
                effective_priority=effective_priority,
                code=exc.code,
                message=exc.message,
                status_code=exc.status_code,
                reason="quota_protection",
                details=dict(exc.details or {}),
            )

    request_token = uuid4().hex
    job = enqueue_collection_job(
        session,
        settings=settings,
        channel=channel,
        provider_name=provider_name,
        idempotency_key=_slot_key(
            organization_id=actor.organization_id,
            now=observed_at,
            cooldown_minutes=settings.manual_refresh_cooldown_minutes,
        ),
        correlation_id=correlation_id,
        priority=effective_priority,
        collection_scope={
            "discover_uploads": True,
            "refresh_channel_statistics": True,
            "refresh_video_ids": refresh_video_ids,
            "initial_lookback_hours": historical_lookback_hours,
            "quota_class": quota_class,
            "manual_request_token": request_token,
            "requested_at": observed_at.isoformat(),
        },
        request_origin="manual",
        requested_by_user_id=actor.id,
        estimated_quota_cost=estimated_cost,
    )
    stored_scope = job.result.get("collection_scope")
    accepted = (
        isinstance(stored_scope, dict) and stored_scope.get("manual_request_token") == request_token
    )
    outcome = "accepted" if accepted else "joined"
    message = "Refresh request accepted and queued." if accepted else "Refresh already in progress."
    job.result = {
        **(job.result or {}),
        "manual_request": {
            "outcome": outcome,
            "message": message,
            "available_at": None,
        },
    }
    _audit(
        session,
        actor=actor,
        correlation_id=correlation_id,
        channel=channel,
        outcome=outcome,
        estimated_quota_cost=estimated_cost,
        job_id=job.id,
        requested_priority=requested_priority,
        effective_priority=effective_priority,
        reason=None if accepted else "concurrent_duplicate_joined",
    )
    session.commit()
    session.refresh(job)
    return ManualRefreshDecision(
        job=job,
        outcome=outcome,
        message=message,
    )
