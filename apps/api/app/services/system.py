from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, cast

from redis import Redis
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.enums import JobStatus, ReportStatus
from app.metrics import ensure_utc
from app.models import AppSetting, Channel, CollectionJob, Report, ServiceHeartbeat
from app.presentation import freshness
from app.services.quota import QuotaService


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
    active_channels = session.scalars(
        select(Channel).where(
            Channel.organization_id == organization_id,
            Channel.is_active.is_(True),
        )
    ).all()
    stale_channels = sum(
        freshness(
            channel.last_successfully_refreshed_at,
            channel.collection_frequency_minutes,
        )["state"]
        in {"stale", "unknown"}
        for channel in active_channels
    )
    heartbeats = session.scalars(select(ServiceHeartbeat)).all()
    heartbeat_limits = {"api": 120, "worker": 180, "scheduler": 180}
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
    queue_depth = redis_queue_depth(settings.redis_url)
    queue_ready = redis_ready(settings.redis_url)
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
