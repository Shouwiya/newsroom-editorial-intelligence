from __future__ import annotations

import asyncio
import hashlib
import socket
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from celery import Celery
from celery.schedules import crontab
from sqlalchemy import delete, func, or_, select

from app.config import get_settings
from app.db import Database
from app.enums import (
    AlertSeverity,
    FreshnessStatus,
    JobStatus,
    Provenance,
    RecommendationStatus,
)
from app.metrics import age_window_matches, ensure_utc
from app.models import (
    Alert,
    AppSetting,
    Channel,
    ChannelStatisticSnapshot,
    CollectionJob,
    DerivedVideoMetric,
    Organization,
    OwnedAnalyticsSnapshot,
    Recommendation,
    RecommendationOutcome,
    Report,
    ServiceHeartbeat,
    Video,
    VideoStatisticSnapshot,
)
from app.providers.demo import DemoProvider
from app.providers.youtube import YouTubeOfficialProvider
from app.services.alert_cooldown import lock_alert_fingerprint
from app.services.collection import collect_channel, due_public_video_refresh_ids
from app.services.quota import QuotaService
from app.services.reports import generate_report
from app.services.retention import resolve_retention_policy

settings = get_settings()
celery_app = Celery("gnn_editorial_intelligence", broker=settings.redis_url)
celery_app.conf.update(
    result_backend=settings.redis_url,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone=settings.timezone,
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "discover-and-refresh-active-channels": {
            "task": "gnn.collect_active_channels",
            "schedule": min(
                settings.discovery_interval_minutes,
                settings.new_video_refresh_minutes,
            )
            * 60,
        },
        "generate-daily-intelligence-report": {
            "task": "gnn.generate_daily_reports",
            "schedule": 900,
        },
        "enforce-public-retention": {
            "task": "gnn.enforce_retention",
            "schedule": crontab(hour=2, minute=15),
        },
        "worker-heartbeat": {
            "task": "gnn.worker_heartbeat",
            "schedule": 60,
        },
        "scheduler-heartbeat": {
            "task": "gnn.scheduler_heartbeat",
            "schedule": 60,
        },
        "workflow-evaluation": {
            "task": "gnn.evaluate_workflows",
            "schedule": 600,
        },
        "stale-job-recovery": {
            "task": "gnn.reap_stale_jobs",
            "schedule": 900,
        },
    },
)


def _database() -> Database:
    return Database(settings.database_url)


@celery_app.task(name="gnn.worker_heartbeat")
def worker_heartbeat() -> dict[str, str]:
    database = _database()
    with database.session() as session:
        heartbeat = session.get(ServiceHeartbeat, "worker")
        if heartbeat is None:
            heartbeat = ServiceHeartbeat(
                service_name="worker",
                status="healthy",
                details={"hostname": socket.gethostname()},
            )
            session.add(heartbeat)
        heartbeat.observed_at = datetime.now(UTC)
        heartbeat.status = "healthy"
        heartbeat.details = {"hostname": socket.gethostname()}
        session.commit()
    return {"status": "healthy"}


@celery_app.task(name="gnn.scheduler_heartbeat")
def scheduler_heartbeat() -> dict[str, str]:
    """A received task proves both beat dispatch and worker consumption."""
    database = _database()
    with database.session() as session:
        heartbeat = session.get(ServiceHeartbeat, "scheduler")
        if heartbeat is None:
            heartbeat = ServiceHeartbeat(
                service_name="scheduler",
                status="healthy",
                details={"schedule": "celery-beat"},
            )
            session.add(heartbeat)
        heartbeat.observed_at = datetime.now(UTC)
        heartbeat.status = "healthy"
        heartbeat.details = {"schedule": "celery-beat"}
        session.commit()
    return {"status": "healthy"}


@celery_app.task(name="gnn.reap_stale_jobs")
def reap_stale_jobs() -> dict[str, int]:
    """Fail abandoned RUNNING records so operators can retry the same key safely."""
    database = _database()
    now = datetime.now(UTC)
    cutoff = now - timedelta(minutes=settings.stale_job_minutes)
    recovered = 0
    with database.session() as session:
        jobs = session.scalars(
            select(CollectionJob).where(
                CollectionJob.status == JobStatus.RUNNING,
                CollectionJob.started_at.is_not(None),
                CollectionJob.started_at < cutoff,
            )
        ).all()
        for job in jobs:
            raw_heartbeat = job.result.get("heartbeat_at")
            if isinstance(raw_heartbeat, str):
                try:
                    heartbeat_at = ensure_utc(datetime.fromisoformat(raw_heartbeat))
                except ValueError:
                    heartbeat_at = None
                if (
                    heartbeat_at is not None
                    and heartbeat_at >= cutoff
                    and heartbeat_at <= now + timedelta(minutes=1)
                ):
                    continue
            job.status = JobStatus.FAILED
            job.finished_at = now
            job.error_summary = "worker_lost_or_timed_out"
            job.result = {
                **job.result,
                "recovered_by": "gnn.reap_stale_jobs",
                "stale_after_minutes": settings.stale_job_minutes,
            }
            recovered += 1
        session.commit()
    return {"stale_jobs_recovered": recovered}


@celery_app.task(
    bind=True,
    name="gnn.collect_channel_job",
    autoretry_for=(OSError,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=4,
)
def collect_channel_job(
    self: Any,
    job_id: str,
    provider_name: str,
    priority: str,
) -> dict[str, str]:
    """Execute one API-enqueued collection outside the request process."""
    task_id = str(self.request.id or f"collection-{job_id}")

    async def run() -> dict[str, str]:
        database = _database()
        with database.session() as session:
            queued_job = session.get(CollectionJob, job_id)
            if queued_job is None:
                return {"job_id": job_id, "status": "not_found"}
            if queued_job.status == JobStatus.SUCCEEDED:
                return {"job_id": job_id, "status": JobStatus.SUCCEEDED.value}
            channel = (
                session.get(Channel, queued_job.channel_id)
                if queued_job.channel_id is not None
                else None
            )
            if channel is None:
                queued_job.status = JobStatus.FAILED
                queued_job.finished_at = datetime.now(UTC)
                queued_job.error_summary = "channel_not_found"
                session.commit()
                return {"job_id": job_id, "status": JobStatus.FAILED.value}
            provider = (
                DemoProvider(enabled=settings.demo_mode)
                if provider_name == "demo"
                else YouTubeOfficialProvider(
                    api_key=settings.youtube_api_key,
                    quota=QuotaService(session, settings),
                )
            )
            completed = await collect_channel(
                session,
                settings=settings,
                channel=channel,
                provider=provider,
                idempotency_key=queued_job.idempotency_key,
                correlation_id=queued_job.correlation_id or f"celery-{task_id[:48]}",
                priority=priority,
            )
            return {"job_id": completed.id, "status": completed.status.value}

    return asyncio.run(run())


@celery_app.task(
    bind=True,
    name="gnn.collect_active_channels",
    autoretry_for=(OSError,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=4,
)
def collect_active_channels(self: Any) -> dict[str, int]:
    task_id = str(self.request.id or "scheduled-collection")

    async def run() -> dict[str, int]:
        database = _database()
        succeeded = 0
        failed = 0
        now = datetime.now(UTC)
        with database.session() as session:
            candidates = session.scalars(
                select(Channel).where(
                    Channel.is_active.is_(True),
                    or_(
                        Channel.synthetic.is_(True),
                        Channel.provenance == Provenance.YOUTUBE_PUBLIC,
                    ),
                )
            ).all()
            priority_order = {"high": 0, "standard": 1, "low": 2}
            due_channels: list[Channel] = []
            for channel in candidates:
                discovery_due = channel.last_successfully_refreshed_at is None or (
                    now - ensure_utc(channel.last_successfully_refreshed_at)
                    >= timedelta(minutes=channel.collection_frequency_minutes)
                )
                refresh_due = channel.provenance == Provenance.YOUTUBE_PUBLIC and bool(
                    due_public_video_refresh_ids(
                        session,
                        settings=settings,
                        channel=channel,
                        now=now,
                    )
                )
                if discovery_due or refresh_due:
                    due_channels.append(channel)
            channels = sorted(
                due_channels,
                key=lambda channel: (priority_order[channel.priority.value], channel.id),
            )
            for channel in channels:
                provider = (
                    DemoProvider(enabled=settings.demo_mode)
                    if channel.synthetic
                    else YouTubeOfficialProvider(
                        api_key=settings.youtube_api_key,
                        quota=QuotaService(session, settings),
                    )
                )
                try:
                    job = await collect_channel(
                        session,
                        settings=settings,
                        channel=channel,
                        provider=provider,
                        idempotency_key=f"scheduled:{task_id}:{channel.id}",
                        correlation_id=f"celery-{task_id[:24]}-{channel.id[:24]}",
                        priority=channel.priority.value,
                    )
                    succeeded += job.status == JobStatus.SUCCEEDED
                except Exception:
                    channel.freshness_status = FreshnessStatus.DEGRADED
                    session.commit()
                    failed += 1
        if failed:
            raise OSError(f"{failed} channel collections failed")
        return {"succeeded": succeeded, "failed": failed}

    return asyncio.run(run())


@celery_app.task(name="gnn.generate_daily_reports")
def generate_daily_reports() -> dict[str, int]:
    """Generate every configured report cadence from the latest local schedule."""
    database = _database()
    generated = 0
    skipped = 0
    now = datetime.now(UTC)
    report_types_by_frequency = {
        "daily": ("daily",),
        "48_hour": ("48_hour",),
        "daily_and_48_hour": ("daily", "48_hour"),
    }
    with database.session() as session:
        organizations = session.scalars(select(Organization).order_by(Organization.id)).all()
        for organization in organizations:
            stored = session.scalars(
                select(AppSetting).where(
                    AppSetting.organization_id == organization.id,
                    AppSetting.is_sensitive.is_(False),
                )
            ).all()
            values = {item.key: item.value for item in stored}
            hour = int(values.get("daily_report_hour", settings.daily_report_hour))
            minute = int(values.get("daily_report_minute", settings.daily_report_minute))
            local_now = now.astimezone(ZoneInfo(organization.timezone))
            scheduled_local = local_now.replace(
                hour=hour,
                minute=minute,
                second=0,
                microsecond=0,
            )
            if scheduled_local > local_now:
                scheduled_local -= timedelta(days=1)
            scheduled_utc = scheduled_local.astimezone(UTC)
            frequency = str(values.get("report_frequency", "daily"))
            report_types = report_types_by_frequency.get(frequency, ("daily",))
            for report_type in report_types:
                latest_coverage_end = session.scalar(
                    select(Report.coverage_end)
                    .where(
                        Report.organization_id == organization.id,
                        Report.report_type == report_type,
                    )
                    .order_by(Report.coverage_end.desc())
                    .limit(1)
                )
                cadence = timedelta(hours=48 if report_type == "48_hour" else 24)
                if latest_coverage_end is not None and (
                    scheduled_utc - ensure_utc(latest_coverage_end) < cadence
                ):
                    skipped += 1
                    continue
                generate_report(
                    session,
                    settings=settings,
                    organization_id=organization.id,
                    report_type=report_type,
                    coverage_end=scheduled_utc,
                )
                session.commit()
                generated += 1
    return {"generated": generated, "skipped": skipped}


@celery_app.task(name="gnn.enforce_retention")
def enforce_retention() -> dict[str, int]:
    """Enforce tenant-specific statistics and public-metadata retention."""
    now = datetime.now(UTC)
    database = _database()
    public_deleted = 0
    owned_deleted = 0
    public_metadata_redacted = 0
    redacted_title = "[Metadata expired pending official API refresh]"
    with database.session() as session:
        organizations = session.scalars(select(Organization).order_by(Organization.id)).all()
        for organization in organizations:
            stored = session.scalars(
                select(AppSetting).where(
                    AppSetting.organization_id == organization.id,
                    AppSetting.key.in_(
                        (
                            "metadata_retention_days",
                            "owned_statistics_retention_days",
                            "public_statistics_retention_days",
                        )
                    ),
                    AppSetting.is_sensitive.is_(False),
                )
            ).all()
            policy = resolve_retention_policy(
                {item.key: item.value for item in stored},
                settings,
            )
            public_cutoff = now - timedelta(days=policy.public_statistics_days)
            owned_cutoff = now - timedelta(days=policy.owned_statistics_days)
            organization_channel_ids = select(Channel.id).where(
                Channel.organization_id == organization.id
            )
            organization_video_ids = (
                select(Video.id).join(Channel).where(Channel.organization_id == organization.id)
            )
            organization_public_video_ids = (
                select(Video.id)
                .join(Channel)
                .where(
                    Channel.organization_id == organization.id,
                    Video.provenance == Provenance.YOUTUBE_PUBLIC,
                )
            )
            session.execute(
                delete(DerivedVideoMetric).where(
                    DerivedVideoMetric.video_id.in_(organization_public_video_ids),
                    DerivedVideoMetric.calculated_at < public_cutoff,
                )
            )
            public_result = session.execute(
                delete(VideoStatisticSnapshot).where(
                    VideoStatisticSnapshot.video_id.in_(organization_video_ids),
                    VideoStatisticSnapshot.source == Provenance.YOUTUBE_PUBLIC,
                    VideoStatisticSnapshot.observed_at < public_cutoff,
                )
            )
            public_channel_result = session.execute(
                delete(ChannelStatisticSnapshot).where(
                    ChannelStatisticSnapshot.channel_id.in_(organization_channel_ids),
                    ChannelStatisticSnapshot.source == Provenance.YOUTUBE_PUBLIC,
                    ChannelStatisticSnapshot.observed_at < public_cutoff,
                )
            )
            owned_statistics_result = session.execute(
                delete(VideoStatisticSnapshot).where(
                    VideoStatisticSnapshot.video_id.in_(organization_video_ids),
                    VideoStatisticSnapshot.source == Provenance.GNN_AUTHORIZED,
                    VideoStatisticSnapshot.observed_at < owned_cutoff,
                )
            )
            owned_channel_result = session.execute(
                delete(ChannelStatisticSnapshot).where(
                    ChannelStatisticSnapshot.channel_id.in_(organization_channel_ids),
                    ChannelStatisticSnapshot.source == Provenance.GNN_AUTHORIZED,
                    ChannelStatisticSnapshot.observed_at < owned_cutoff,
                )
            )
            owned_analytics_result = session.execute(
                delete(OwnedAnalyticsSnapshot).where(
                    OwnedAnalyticsSnapshot.organization_id == organization.id,
                    OwnedAnalyticsSnapshot.observed_at < owned_cutoff,
                )
            )
            public_video_deleted = int(
                public_result.rowcount or 0  # type: ignore[attr-defined]
            )
            public_channel_deleted = int(
                public_channel_result.rowcount or 0  # type: ignore[attr-defined]
            )
            public_deleted += public_video_deleted + public_channel_deleted
            owned_statistics_deleted = int(
                owned_statistics_result.rowcount or 0  # type: ignore[attr-defined]
            )
            owned_channel_deleted = int(
                owned_channel_result.rowcount or 0  # type: ignore[attr-defined]
            )
            owned_analytics_deleted = int(
                owned_analytics_result.rowcount or 0  # type: ignore[attr-defined]
            )
            owned_deleted += (
                owned_statistics_deleted + owned_channel_deleted + owned_analytics_deleted
            )

            metadata_cutoff = now - timedelta(days=policy.metadata_days)
            expired_metadata = session.scalars(
                select(Video)
                .join(Channel)
                .where(
                    Channel.organization_id == organization.id,
                    Video.provenance == Provenance.YOUTUBE_PUBLIC,
                    func.coalesce(
                        Video.last_metadata_refresh_at,
                        Video.first_discovered_at,
                    )
                    < metadata_cutoff,
                    Video.title != redacted_title,
                )
            ).all()
            affected_channel_ids: set[str] = set()
            for video in expired_metadata:
                affected_channel_ids.add(video.channel_id)
                video.title = redacted_title
                video.description = ""
                video.tags = []
                video.category_id = None
                video.category_label = None
                video.thumbnails = {}
                video.language = None
                video.source_audit = {
                    "retention_action": "public_metadata_redacted",
                    "redacted_at": now.isoformat(),
                    "retention_days": policy.metadata_days,
                }
                video.metadata_hash = hashlib.sha256(
                    f"metadata-redacted:{video.youtube_video_id}:{now.isoformat()}".encode()
                ).hexdigest()
                video.compliance_refresh_due_at = now + timedelta(
                    days=settings.metadata_refresh_days
                )
            if affected_channel_ids:
                channels = session.scalars(
                    select(Channel).where(
                        Channel.organization_id == organization.id,
                        Channel.id.in_(affected_channel_ids),
                    )
                ).all()
                for channel in channels:
                    channel.freshness_status = FreshnessStatus.STALE
            public_metadata_redacted += len(expired_metadata)

            expired_channel_metadata = session.scalars(
                select(Channel).where(
                    Channel.organization_id == organization.id,
                    Channel.provenance == Provenance.YOUTUBE_PUBLIC,
                    func.coalesce(
                        Channel.last_successfully_refreshed_at,
                        Channel.first_seen_at,
                    )
                    < metadata_cutoff,
                )
            ).all()
            for channel in expired_channel_metadata:
                had_public_metadata = any(
                    value is not None
                    for value in (
                        channel.handle,
                        channel.thumbnail_url,
                        channel.description,
                        channel.country,
                        channel.default_language,
                    )
                )
                channel.handle = None
                channel.thumbnail_url = None
                channel.description = None
                channel.country = None
                channel.default_language = None
                channel.freshness_status = FreshnessStatus.STALE
                if had_public_metadata:
                    public_metadata_redacted += 1
        session.commit()
    return {
        "public_snapshots_deleted": public_deleted,
        "owned_snapshots_deleted": owned_deleted,
        "public_metadata_redacted": public_metadata_redacted,
    }


@celery_app.task(name="gnn.evaluate_workflows")
def evaluate_workflows() -> dict[str, int]:
    """Expire recommendations, measure linked outcomes, and emit operational alerts."""
    database = _database()
    now = datetime.now(UTC)
    expired = 0
    measured = 0
    alerts_created = 0
    with database.session() as session:
        recommendations = session.scalars(
            select(Recommendation).where(
                Recommendation.valid_until < now,
                Recommendation.status == RecommendationStatus.RECOMMENDED,
            )
        ).all()
        for recommendation in recommendations:
            recommendation.status = RecommendationStatus.EXPIRED
            expired += 1

        outcome_rows = session.execute(
            select(RecommendationOutcome, Recommendation, Video)
            .join(
                Recommendation,
                Recommendation.id == RecommendationOutcome.recommendation_id,
            )
            .join(Video, Video.id == RecommendationOutcome.published_video_id)
        ).all()
        windows = {"6h": 6, "24h": 24, "48h": 48, "7d": 168}
        for outcome, recommendation, video in outcome_rows:
            snapshots = session.scalars(
                select(VideoStatisticSnapshot)
                .where(
                    VideoStatisticSnapshot.video_id == video.id,
                    VideoStatisticSnapshot.source == video.provenance,
                    VideoStatisticSnapshot.view_count.is_not(None),
                    VideoStatisticSnapshot.validity_status == "valid",
                )
                .order_by(VideoStatisticSnapshot.observed_at)
            ).all()
            values = dict(outcome.outcomes_by_window)
            age_hours = (now - ensure_utc(video.published_at)).total_seconds() / 3600
            for label, hours in windows.items():
                if label in values or age_hours < hours or not snapshots:
                    continue
                matching_snapshots = [
                    snapshot
                    for snapshot in snapshots
                    if age_window_matches(
                        float(hours),
                        max(
                            0.0,
                            (
                                ensure_utc(snapshot.observed_at) - ensure_utc(video.published_at)
                            ).total_seconds()
                            / 3600,
                        ),
                    )
                ]
                if not matching_snapshots:
                    continue
                target = ensure_utc(video.published_at) + timedelta(hours=hours)
                nearest = min(
                    matching_snapshots,
                    key=lambda row: abs((ensure_utc(row.observed_at) - target).total_seconds()),
                )
                observed_age_hours = max(
                    0.0,
                    (
                        ensure_utc(nearest.observed_at) - ensure_utc(video.published_at)
                    ).total_seconds()
                    / 3600,
                )
                values[label] = {
                    "view_count": nearest.view_count,
                    "observed_at": ensure_utc(nearest.observed_at).isoformat(),
                    "target_age_hours": hours,
                    "observed_age_hours": round(observed_age_hours, 4),
                    "estimated": nearest.estimated,
                    "source": nearest.source.value,
                }
                measured += 1
            outcome.outcomes_by_window = values
            outcome.expected_vs_actual = {
                "expected_range": recommendation.expected_range,
                "actual_windows": values,
            }
            recommendation.status = (
                RecommendationStatus.COMPLETED if "7d" in values else RecommendationStatus.MEASURING
            )

        quota = QuotaService(session, settings).status(now)
        if quota.level in {"warning", "critical"}:
            cooldown_started_at = now - timedelta(minutes=settings.alert_cooldown_minutes)
            organization_ids = session.scalars(
                select(Organization.id).order_by(Organization.id)
            ).all()
            for organization_id in organization_ids:
                fingerprint = hashlib.sha256(
                    (f"quota:{organization_id}:{quota.usage_date}:{quota.level}").encode()
                ).hexdigest()
                lock_alert_fingerprint(
                    session,
                    organization_id=organization_id,
                    fingerprint=fingerprint,
                )
                recent_alert_id = session.scalar(
                    select(Alert.id).where(
                        Alert.organization_id == organization_id,
                        Alert.fingerprint == fingerprint,
                        Alert.created_at >= cooldown_started_at,
                    )
                )
                if recent_alert_id is not None:
                    continue
                session.add(
                    Alert(
                        organization_id=organization_id,
                        alert_type="quota_threshold",
                        severity=(
                            AlertSeverity.CRITICAL
                            if quota.level == "critical"
                            else AlertSeverity.WARNING
                        ),
                        trigger_value=f"{quota.usage_ratio:.1%} of daily quota used",
                        evidence={
                            "used_units": quota.used_units,
                            "remaining_units": quota.remaining_units,
                            "reset_at": quota.reset_at.isoformat(),
                        },
                        recommended_action=(
                            "Defer low-priority collection and review endpoint usage."
                        ),
                        fingerprint=fingerprint,
                    )
                )
                alerts_created += 1
        session.commit()
    return {
        "recommendations_expired": expired,
        "outcome_windows_measured": measured,
        "alerts_created": alerts_created,
    }
