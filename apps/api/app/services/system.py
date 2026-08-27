from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, cast

from redis import Redis
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.enums import JobStatus, ReportStatus, Role
from app.metrics import ensure_utc
from app.models import (
    AppSetting,
    Channel,
    CollectionJob,
    OperationalLease,
    Report,
    ServiceHeartbeat,
    User,
)
from app.services.collection_freshness import collection_freshness_summary
from app.services.manual_refresh import manual_refresh_capability
from app.services.quota import QuotaService
from app.services.scheduler import (
    AUTOMATIC_REFRESH_INTERVAL_MINUTES,
    AUTOMATIC_REFRESH_TIMEZONE,
    automatic_refresh_enabled,
    due_collection_for_channel,
    next_scheduler_slot,
    scheduler_interval_seconds,
)


def database_ready(session: Session) -> bool:
    try:
        session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def redis_ready(redis_url: str) -> bool | None:
    """Return queue readiness, or None when Redis is intentionally disabled."""
    if not redis_url.strip():
        return None
    client = Redis.from_url(
        redis_url,
        socket_connect_timeout=1,
        socket_timeout=1,
        decode_responses=True,
    )
    try:
        return bool(client.ping())
    except Exception:
        return False
    finally:
        client.close()


def redis_queue_depth(redis_url: str) -> int | None:
    if not redis_url.strip():
        return None
    client = Redis.from_url(
        redis_url,
        socket_connect_timeout=1,
        socket_timeout=1,
        decode_responses=True,
    )
    try:
        return int(cast(int, client.llen("celery")))
    except Exception:
        return None
    finally:
        client.close()


def redis_queue_diagnostics(redis_url: str) -> tuple[bool | None, int | None]:
    """Return queue readiness and depth using one bounded Redis round trip.

    The system-status endpoint reports both values together, so opening two
    clients and waiting on two independent socket timeouts only adds latency
    without providing fresher evidence. Readiness probes continue to use
    :func:`redis_ready` because they do not need queue depth.
    """
    if not redis_url.strip():
        return None, None
    client = Redis.from_url(
        redis_url,
        socket_connect_timeout=1,
        socket_timeout=1,
        decode_responses=True,
    )
    try:
        pipeline = client.pipeline(transaction=False)
        pipeline.ping()
        pipeline.llen("celery")
        ready_result, depth_result = pipeline.execute(raise_on_error=False)
        ready = not isinstance(ready_result, Exception) and bool(ready_result)
        depth = None if isinstance(depth_result, Exception) else int(cast(int, depth_result))
        return ready, depth
    except Exception:
        return False, None
    finally:
        client.close()


def compliance_status(settings: Settings) -> dict[str, Any]:
    return {
        "official_youtube_api_only": True,
        "browser_scraping_enabled": False,
        "quota_sharding_enabled": False,
        "live_youtube_derived_metrics_enabled": (settings.live_youtube_derivation_permitted),
        "advanced_derived_metrics_requested": settings.advanced_derived_metrics,
        "policy_amendment_accepted_at": (
            settings.policy_amendment_accepted_at.isoformat()
            if settings.policy_amendment_accepted_at
            else None
        ),
        "demo_mode_does_not_grant_live_policy_permission": True,
        "public_statistics_retention_days": (settings.public_statistics_retention_days),
        "owned_statistics_retention_days": settings.owned_statistics_retention_days,
        "metadata_refresh_days": settings.metadata_refresh_days,
        "deletion_request_sla_days": settings.deletion_request_sla_days,
        "oauth_authorization_recheck_days": (settings.oauth_authorization_recheck_days),
        "owned_analytics_scope_separate": True,
        "thumbnail_face_recognition_enabled": False,
    }


def collection_status(
    session: Session,
    settings: Settings,
    *,
    actor: User,
    include_admin_details: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Build collection visibility exclusively from stored operational data."""
    observed_at = ensure_utc(now or datetime.now(UTC))
    channels = list(
        session.scalars(
            select(Channel)
            .where(
                Channel.organization_id == actor.organization_id,
                Channel.is_active.is_(True),
            )
            .order_by(Channel.id)
        ).all()
    )
    scheduled_refresh_enabled = automatic_refresh_enabled(
        session,
        organization_id=actor.organization_id,
    )
    due_items = (
        [
            due
            for channel in channels
            if (
                due := due_collection_for_channel(
                    session,
                    settings=settings,
                    channel=channel,
                    now=observed_at,
                )
            )
            is not None
        ]
        if scheduled_refresh_enabled
        else []
    )
    due_videos = sum(len(item.refresh_video_ids) for item in due_items)
    active_job = session.scalar(
        select(CollectionJob)
        .where(
            CollectionJob.organization_id == actor.organization_id,
            CollectionJob.job_type == "collect_channel",
            CollectionJob.status.in_(
                {
                    JobStatus.PENDING,
                    JobStatus.RUNNING,
                    JobStatus.DEFERRED,
                }
            ),
        )
        .order_by(CollectionJob.created_at.desc(), CollectionJob.id)
        .limit(1)
    )
    freshness_summary = collection_freshness_summary(
        session,
        settings,
        organization_id=actor.organization_id,
        automatic_refresh_enabled=scheduled_refresh_enabled,
        as_of=observed_at,
    )

    next_planned = (
        next_scheduler_slot(observed_at, settings)
        if channels and scheduled_refresh_enabled
        else None
    )

    scheduler_heartbeat = session.get(ServiceHeartbeat, "scheduler")
    scheduler_heartbeat_at = (
        ensure_utc(scheduler_heartbeat.observed_at) if scheduler_heartbeat is not None else None
    )
    scheduler_active = (
        scheduler_heartbeat_at is not None
        and observed_at - scheduler_heartbeat_at
        <= timedelta(seconds=max(180, scheduler_interval_seconds(settings) + 180))
        and scheduler_heartbeat is not None
        and scheduler_heartbeat.status == "healthy"
    )
    quota = QuotaService(session, settings).status(observed_at)
    active_breaker = next(
        (breaker for breaker in quota.circuit_breakers if breaker.active),
        None,
    )
    if not scheduled_refresh_enabled and active_job is None:
        operation_state = "paused"
        operation_message = "Scheduled channel collection is turned off in Settings."
    elif quota.emergency_stop_active or active_breaker is not None:
        operation_state = "unavailable"
        operation_message = (
            f"Automated YouTube collection is paused: {active_breaker.reason}."
            if active_breaker is not None and active_breaker.reason
            else "YouTube quota protection is active until the next reset."
        )
    elif active_job is not None and active_job.status == JobStatus.RUNNING:
        operation_state = "running"
        operation_message = "A centralized collection worker is refreshing stored data."
    elif active_job is not None and active_job.status == JobStatus.DEFERRED:
        operation_state = "delayed"
        operation_message = (
            active_job.error_summary or "Queued collection is delayed by retry or quota protection."
        )
    elif active_job is not None:
        operation_state = "queued"
        operation_message = "A centralized collection job is waiting for a worker."
    elif due_items and not scheduler_active:
        operation_state = "scheduler_inactive"
        operation_message = (
            "Stored data is due for refresh, but no current scheduler heartbeat has been recorded."
        )
    elif due_items:
        operation_state = "scheduled"
        operation_message = "Eligible stored records will be handled by the centralized worker."
    elif not channels:
        operation_state = "unavailable"
        operation_message = "No active monitored channel is configured for collection."
    else:
        operation_state = "waiting"
        operation_message = "No collection work is currently due."

    result: dict[str, Any] = {
        **freshness_summary,
        "data_last_refreshed_at": freshness_summary["latest_successful_collection_at"],
        "next_planned_refresh_at": (next_planned.isoformat() if next_planned is not None else None),
        "operation_state": operation_state,
        "operation_message": operation_message,
        "automatic_refresh_enabled": scheduled_refresh_enabled,
        "automatic_refresh_interval_minutes": AUTOMATIC_REFRESH_INTERVAL_MINUTES,
        "automatic_refresh_timezone": AUTOMATIC_REFRESH_TIMEZONE,
        "manual_refresh": manual_refresh_capability(
            session,
            settings=settings,
            actor=actor,
            now=observed_at,
        ),
    }
    if include_admin_details and actor.role in {Role.ADMINISTRATOR, Role.PLATFORM_ADMIN}:
        queue_length = int(
            session.scalar(
                select(func.count(CollectionJob.id)).where(
                    CollectionJob.organization_id == actor.organization_id,
                    CollectionJob.job_type == "collect_channel",
                    CollectionJob.status.in_(
                        {
                            JobStatus.PENDING,
                            JobStatus.DEFERRED,
                        }
                    ),
                )
            )
            or 0
        )
        failed_job_count = int(
            session.scalar(
                select(func.count(CollectionJob.id)).where(
                    CollectionJob.organization_id == actor.organization_id,
                    CollectionJob.job_type == "collect_channel",
                    CollectionJob.status.in_({JobStatus.FAILED, JobStatus.DEAD_LETTER}),
                )
            )
            or 0
        )
        worker_heartbeat = session.get(ServiceHeartbeat, "worker")
        worker_heartbeat_at = (
            ensure_utc(worker_heartbeat.observed_at) if worker_heartbeat is not None else None
        )
        worker_active = (
            worker_heartbeat_at is not None
            and observed_at - worker_heartbeat_at <= timedelta(seconds=180)
            and worker_heartbeat is not None
            and worker_heartbeat.status == "healthy"
        )
        leases = [
            lease
            for lease in session.scalars(select(OperationalLease)).all()
            if lease.lock_key.startswith("scheduler:")
            or lease.details.get("organization_id") == actor.organization_id
        ]
        result.update(
            {
                "scheduler_state": ("active" if scheduler_active else "inactive"),
                "scheduler_heartbeat_at": (
                    scheduler_heartbeat_at.isoformat()
                    if scheduler_heartbeat_at is not None
                    else None
                ),
                "current_job": (
                    {
                        "id": active_job.id,
                        "state": active_job.status.value,
                        "channel_id": active_job.channel_id,
                        "started_at": (
                            ensure_utc(active_job.started_at).isoformat()
                            if active_job.started_at is not None
                            else None
                        ),
                        "updated_at": ensure_utc(active_job.updated_at).isoformat(),
                    }
                    if active_job is not None
                    else None
                ),
                "queue_length": queue_length,
                "failed_job_count": failed_job_count,
                "due_channels": len(due_items),
                "due_videos": due_videos,
                "quota_protection_active": quota.protection_active,
                "quota_reserve": {
                    "usable_remaining_units": quota.usable_remaining_units,
                    "reserve_percent": round(quota.reserve_ratio * 100, 2),
                },
                "circuit_breaker": [
                    {
                        "key": breaker.key,
                        "state": breaker.state,
                        "active": breaker.active,
                        "reason": breaker.reason,
                        "retry_at": (
                            breaker.retry_at.isoformat() if breaker.retry_at is not None else None
                        ),
                    }
                    for breaker in quota.circuit_breakers
                ],
                "worker_state": ("active" if worker_active else "inactive"),
                "worker_heartbeat_at": (
                    worker_heartbeat_at.isoformat() if worker_heartbeat_at is not None else None
                ),
                "leases": [
                    {
                        "lock_key": lease.lock_key,
                        "state": "active"
                        if ensure_utc(lease.expires_at) > observed_at
                        else "expired",
                        "heartbeat_at": ensure_utc(lease.heartbeat_at).isoformat(),
                        "expires_at": ensure_utc(lease.expires_at).isoformat(),
                    }
                    for lease in leases
                ],
            }
        )
    return result


def system_status(
    session: Session,
    settings: Settings,
    *,
    organization_id: str,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    quota = QuotaService(session, settings).status(now)
    last_collection = session.scalar(
        select(CollectionJob)
        .where(
            CollectionJob.organization_id == organization_id,
            CollectionJob.job_type == "collect_channel",
            CollectionJob.status == JobStatus.SUCCEEDED,
        )
        .order_by(CollectionJob.finished_at.desc())
        .limit(1)
    )
    last_report = session.scalar(
        select(Report)
        .where(
            Report.organization_id == organization_id,
            Report.status == ReportStatus.READY,
        )
        .order_by(Report.generated_at.desc())
        .limit(1)
    )
    freshness_summary = collection_freshness_summary(
        session,
        settings,
        organization_id=organization_id,
        automatic_refresh_enabled=automatic_refresh_enabled(
            session,
            organization_id=organization_id,
        ),
        as_of=now,
    )
    stale_channels = int(freshness_summary["overdue_channel_count"])
    heartbeats = session.scalars(select(ServiceHeartbeat)).all()
    heartbeat_limits = {
        "api": 120,
        "worker": 180,
        "scheduler": scheduler_interval_seconds(settings) + 180,
    }
    heartbeat_map: dict[str, dict[str, Any]] = {}
    for row in heartbeats:
        age_seconds = max(0, int((now - ensure_utc(row.observed_at)).total_seconds()))
        stale = age_seconds > heartbeat_limits.get(row.service_name, 300)
        heartbeat_map[row.service_name] = {
            "status": "stale" if stale else row.status,
            "reported_status": row.status,
            "observed_at": ensure_utc(row.observed_at).isoformat(),
            "age_seconds": age_seconds,
            "details": row.details,
        }
    for required_service in ("api", "worker", "scheduler"):
        heartbeat_map.setdefault(
            required_service,
            {
                "status": "unknown",
                "reported_status": None,
                "observed_at": None,
                "age_seconds": None,
                "details": {"note": f"No {required_service} heartbeat has been recorded."},
            },
        )
    # Serving this authenticated status request is itself current API liveness
    # evidence and avoids turning a read probe into a database write.
    heartbeat_map["api"] = {
        "status": "healthy",
        "reported_status": "healthy",
        "observed_at": now.isoformat(),
        "age_seconds": 0,
        "details": {"note": "Confirmed by the current status request."},
    }
    failed_jobs = int(
        session.scalar(
            select(func.count(CollectionJob.id)).where(
                CollectionJob.organization_id == organization_id,
                CollectionJob.status == JobStatus.FAILED,
            )
        )
        or 0
    )
    error_window = now - timedelta(hours=24)
    recent_job_count = int(
        session.scalar(
            select(func.count(CollectionJob.id)).where(
                CollectionJob.organization_id == organization_id,
                CollectionJob.created_at >= error_window,
            )
        )
        or 0
    )
    recent_failed_count = int(
        session.scalar(
            select(func.count(CollectionJob.id)).where(
                CollectionJob.created_at >= error_window,
                CollectionJob.organization_id == organization_id,
                CollectionJob.status.in_([JobStatus.FAILED, JobStatus.DEAD_LETTER]),
            )
        )
        or 0
    )
    queue_ready, queue_depth = redis_queue_diagnostics(settings.redis_url)
    heartbeat_degraded = any(
        heartbeat_map[name]["status"] != "healthy" for name in ("api", "worker", "scheduler")
    )
    overall = (
        "unknown"
        if last_collection is None and last_report is None
        else "degraded"
        if stale_channels or quota.degraded or heartbeat_degraded or failed_jobs
        else "operational"
    )
    services = [
        {
            "name": name,
            "status": (
                "healthy"
                if details["status"] == "healthy"
                else "unknown"
                if details["status"] == "unknown"
                else "degraded"
            ),
            "last_success": details["observed_at"],
            "heartbeat_at": details["observed_at"],
            "detail": details["details"].get("note"),
        }
        for name, details in heartbeat_map.items()
    ]
    organization_acceptance = session.scalar(
        select(AppSetting).where(
            AppSetting.organization_id == organization_id,
            AppSetting.key == "policy_amendment_accepted_at",
        )
    )
    compliance = compliance_status(settings)
    compliance["organization_gate_satisfied"] = bool(
        settings.live_youtube_derivation_permitted
        and organization_acceptance
        and organization_acceptance.value
    )
    return {
        "observed_at": now.isoformat(),
        "database": {"status": "ready" if database_ready(session) else "unavailable"},
        "redis": {
            "status": (
                "not_configured"
                if queue_ready is None
                else "healthy"
                if queue_ready
                else "unavailable"
            ),
            "note": (
                "Worker consumption is reported separately by its heartbeat."
                if queue_ready
                else "The queue could not be reached."
                if queue_ready is False
                else "Redis is intentionally disabled."
            ),
        },
        "collector": {
            "status": (
                "never_run" if last_collection is None else "stale" if stale_channels else "healthy"
            ),
            "last_success": (
                ensure_utc(last_collection.finished_at).isoformat()
                if last_collection and last_collection.finished_at
                else None
            ),
            "stale_channels": stale_channels,
            "fresh_channels": freshness_summary["fresh_channel_count"],
            "delayed_channels": freshness_summary["delayed_channel_count"],
            "active_channels": freshness_summary["active_channel_count"],
            "latest_system_activity_at": freshness_summary["latest_system_activity_at"],
            "latest_successful_discovery_at": freshness_summary["latest_successful_discovery_at"],
            "latest_video_statistics_at": freshness_summary["latest_video_statistics_at"],
        },
        "reports": {
            "status": "never_generated" if last_report is None else "available",
            "last_success": (
                ensure_utc(last_report.generated_at).isoformat() if last_report else None
            ),
        },
        "quota": {
            "level": quota.level,
            "used_units": quota.used_units,
            "remaining_units": quota.remaining_units,
            "reset_at": quota.reset_at.isoformat(),
            "degraded": quota.degraded,
            "search_calls_remaining": quota.search_calls_remaining,
        },
        "heartbeats": heartbeat_map,
        "compliance": compliance,
        "overall": overall,
        "generated_at": now.isoformat(),
        "overall_status": overall,
        "services": services,
        "collector_last_success": (
            ensure_utc(last_collection.finished_at).isoformat()
            if last_collection and last_collection.finished_at
            else None
        ),
        "report_last_success": (
            ensure_utc(last_report.generated_at).isoformat() if last_report else None
        ),
        "queue_depth": queue_depth,
        "error_rate": {
            "window": "24h",
            "failed_jobs": recent_failed_count,
            "total_jobs": recent_job_count,
            "ratio": (
                round(recent_failed_count / recent_job_count, 6) if recent_job_count else None
            ),
        },
        "failed_jobs": failed_jobs,
        "stale_channels": stale_channels,
        "backup_status": {
            "name": "backup",
            "status": "unknown",
            "detail": "No backup heartbeat has been recorded.",
        },
        "model_status": {
            "name": "predictive_model",
            "status": "unknown",
            "detail": "Only the deterministic baseline is active.",
        },
    }
