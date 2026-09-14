from __future__ import annotations

import argparse
import asyncio
import hashlib
import logging
import os
import socket
import sqlite3
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Any, TypeVar, cast
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import Database
from app.enums import JobStatus
from app.errors import AppError
from app.metrics import ensure_utc
from app.models import Channel, CollectionJob, ServiceHeartbeat
from app.providers.base import Provider
from app.providers.demo import DemoProvider
from app.providers.youtube import YouTubeOfficialProvider
from app.services.collection import collect_channel
from app.services.job_recovery import recover_stale_running_jobs
from app.services.leases import acquire_lease, release_lease
from app.services.quota import QuotaClass, QuotaService
from app.services.retention import run_due_retention_cycle
from app.services.scheduler import (
    record_scheduler_waiting_heartbeat,
    run_scheduler_cycle,
    scheduler_owner_token,
    seconds_until_next_scheduler_slot,
)
from app.youtube_policy import organization_youtube_derivation_allowed

T = TypeVar("T")


def retry_sqlite_contention(operation: Callable[[], T], *, once: bool = False) -> T:
    """Reopen rolled-back sessions on contention; leave other failures visible."""
    attempts = 0
    while True:
        try:
            return operation()
        except OperationalError as error:
            original = error.orig
            if not isinstance(original, sqlite3.OperationalError) or (
                getattr(original, "sqlite_errorcode", 0) & 0xFF
            ) not in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
                raise
            attempts += 1
            if once and attempts >= 5:
                raise
            delay = min(2 ** min(attempts, 5), 30)
            logging.getLogger(__name__).warning(
                "SQLite busy: worker will retry in %s seconds (attempt %s)", delay, attempts
            )
            time.sleep(delay)


ProviderFactory = Callable[[Session, Settings, CollectionJob, Channel, str], Provider]
RETRYABLE_COLLECTION_CODES = {
    "collection_in_progress",
    "collection_lock_unavailable",
    "job_deferred_for_quota",
    "youtube_circuit_open",
    "youtube_quota_exhausted",
    "youtube_provider_error",
}


def local_worker_owner_token() -> str:
    return (f"local-worker:{socket.gethostname()}:{os.getpid()}:{uuid4().hex}")[:160]


def collection_job_lease_key(job_id: str) -> str:
    return f"collection-job:{job_id}"


def _provider_for_job(
    session: Session,
    settings: Settings,
    job: CollectionJob,
    channel: Channel,
    provider_name: str,
) -> Provider:
    del job
    if provider_name == "demo":
        return DemoProvider(enabled=settings.demo_mode)
    return YouTubeOfficialProvider(
        api_key=settings.youtube_api_key,
        quota=QuotaService(session, settings),
        max_attempts=settings.provider_max_attempts,
        backoff_base_seconds=settings.provider_backoff_base_seconds,
        backoff_max_seconds=settings.provider_backoff_max_seconds,
        initial_lookback_hours=settings.initial_collection_lookback_hours,
        derived_analytics_approved=organization_youtube_derivation_allowed(
            session,
            organization_id=channel.organization_id,
            provenance=channel.provenance,
            settings=settings,
        ),
    )


def _is_retryable(exc: Exception) -> bool:
    return isinstance(exc, OSError) or (
        isinstance(exc, AppError) and exc.code in RETRYABLE_COLLECTION_CODES
    )


def _retry_delay(job_id: str, attempts: int) -> timedelta:
    exponent = min(max(attempts - 1, 0), 6)
    base_seconds = min(15 * (2**exponent), 15 * 60)
    digest = hashlib.sha256(f"{job_id}:{attempts}".encode()).digest()
    jitter_ratio = int.from_bytes(digest[:2], "big") / 65_535
    return timedelta(seconds=base_seconds + round(base_seconds * 0.25 * jitter_ratio))


def _job_scope(job: CollectionJob) -> dict[str, Any]:
    raw_scope = job.result.get("collection_scope")
    return dict(raw_scope) if isinstance(raw_scope, dict) else {}


def _release_job_lease(
    database: Database,
    *,
    job_id: str,
    owner_token: str,
) -> None:
    with database.session() as session:
        release_lease(
            session,
            lock_key=collection_job_lease_key(job_id),
            owner_token=owner_token,
        )
        session.commit()


async def execute_collection_job(
    database: Database,
    *,
    settings: Settings,
    job_id: str,
    owner_token: str,
    worker_name: str,
    provider_name_override: str | None = None,
    priority_override: str | None = None,
    durable_retry: bool = False,
    provider_factory: ProviderFactory | None = None,
    now: datetime | None = None,
) -> dict[str, str]:
    """Execute one durable job if this worker owns its expiring database lease."""
    observed_at = ensure_utc(now or datetime.now(UTC))
    lease_ttl = timedelta(seconds=max(30, settings.collection_lock_ttl_seconds))
    with database.session() as lease_session:
        acquired = acquire_lease(
            lease_session,
            lock_key=collection_job_lease_key(job_id),
            owner_token=owner_token,
            ttl=lease_ttl,
            now=observed_at,
            details={"worker": worker_name, "job_id": job_id},
        )
        lease_session.commit()
    if not acquired:
        return {"job_id": job_id, "status": "lease_unavailable"}

    try:
        with database.session() as session:
            job = session.get(CollectionJob, job_id)
            if job is None:
                return {"job_id": job_id, "status": "not_found"}
            if job.status == JobStatus.SUCCEEDED:
                return {"job_id": job_id, "status": JobStatus.SUCCEEDED.value}
            if job.status == JobStatus.DEAD_LETTER or job.attempts >= 5:
                return {"job_id": job_id, "status": JobStatus.DEAD_LETTER.value}
            if job.status == JobStatus.RUNNING:
                return {"job_id": job_id, "status": JobStatus.RUNNING.value}
            if ensure_utc(job.available_at) > observed_at:
                return {"job_id": job_id, "status": JobStatus.DEFERRED.value}
            channel = session.get(Channel, job.channel_id) if job.channel_id is not None else None
            if channel is None:
                job.status = JobStatus.FAILED
                job.finished_at = observed_at
                job.error_summary = "channel_not_found"
                session.commit()
                return {"job_id": job_id, "status": JobStatus.FAILED.value}

            scope = _job_scope(job)
            raw_discover_uploads = scope.get("discover_uploads")
            discover_uploads = (
                raw_discover_uploads if isinstance(raw_discover_uploads, bool) else None
            )
            raw_refresh_channel_statistics = scope.get("refresh_channel_statistics")
            refresh_channel_statistics = (
                raw_refresh_channel_statistics
                if isinstance(raw_refresh_channel_statistics, bool)
                else None
            )
            raw_refresh_video_ids = scope.get("refresh_video_ids")
            refresh_video_ids = (
                [item for item in raw_refresh_video_ids if isinstance(item, str)]
                if isinstance(raw_refresh_video_ids, list)
                else None
            )
            raw_initial_lookback_hours = scope.get("initial_lookback_hours")
            initial_lookback_hours = (
                raw_initial_lookback_hours
                if isinstance(raw_initial_lookback_hours, int)
                and not isinstance(raw_initial_lookback_hours, bool)
                else None
            )
            raw_quota_class = scope.get("quota_class")
            quota_class = (
                cast(QuotaClass, raw_quota_class)
                if raw_quota_class
                in {
                    "standard",
                    "discovery",
                    "retry",
                    "admin_emergency",
                }
                else None
            )
            provider_name = (
                provider_name_override
                or str(job.result.get("provider") or "")
                or ("demo" if channel.synthetic else "youtube_official")
            )
            priority = (
                priority_override or str(job.result.get("priority") or "") or channel.priority.value
            )
            factory = provider_factory or _provider_for_job
            provider = factory(session, settings, job, channel, provider_name)
            job.worker = worker_name[:160]
            session.commit()
            try:
                completed = await collect_channel(
                    session,
                    settings=settings,
                    channel=channel,
                    provider=provider,
                    idempotency_key=job.idempotency_key,
                    correlation_id=job.correlation_id,
                    priority=priority,
                    discover_uploads=discover_uploads,
                    refresh_channel_statistics=refresh_channel_statistics,
                    refresh_video_ids=refresh_video_ids,
                    initial_lookback_hours=initial_lookback_hours,
                    quota_class=quota_class,
                )
            except Exception as exc:
                if durable_retry:
                    retry_job = session.get(CollectionJob, job_id)
                    if retry_job is not None and _is_retryable(exc) and retry_job.attempts < 5:
                        delay = _retry_delay(retry_job.id, retry_job.attempts)
                        retry_job.status = JobStatus.DEFERRED
                        retry_job.available_at = observed_at + delay
                        retry_job.finished_at = None
                        retry_job.error_summary = (
                            exc.code if isinstance(exc, AppError) else type(exc).__name__
                        )
                        retry_job.result = {
                            **(retry_job.result or {}),
                            "collection_scope": scope,
                            "retry_scheduled_at": retry_job.available_at.isoformat(),
                            "retry_delay_seconds": round(delay.total_seconds()),
                        }
                        session.commit()
                        return {
                            "job_id": retry_job.id,
                            "status": JobStatus.DEFERRED.value,
                        }
                    if retry_job is not None:
                        if retry_job.attempts >= 5:
                            retry_job.status = JobStatus.DEAD_LETTER
                            retry_job.result = {
                                **(retry_job.result or {}),
                                "collection_scope": scope,
                                "dead_letter": True,
                                "reason": "maximum collection attempts reached",
                            }
                        session.commit()
                        return {
                            "job_id": retry_job.id,
                            "status": retry_job.status.value,
                        }
                raise

            if completed.status == JobStatus.SUCCEEDED:
                completed.worker = worker_name[:160]
                session.commit()
            return {"job_id": completed.id, "status": completed.status.value}
    finally:
        _release_job_lease(
            database,
            job_id=job_id,
            owner_token=owner_token,
        )


def execute_collection_job_sync(
    database: Database,
    *,
    settings: Settings,
    job_id: str,
    owner_token: str,
    worker_name: str,
    provider_name_override: str | None = None,
    priority_override: str | None = None,
    durable_retry: bool = False,
    provider_factory: ProviderFactory | None = None,
    now: datetime | None = None,
) -> dict[str, str]:
    return asyncio.run(
        execute_collection_job(
            database,
            settings=settings,
            job_id=job_id,
            owner_token=owner_token,
            worker_name=worker_name,
            provider_name_override=provider_name_override,
            priority_override=priority_override,
            durable_retry=durable_retry,
            provider_factory=provider_factory,
            now=now,
        )
    )


def _next_due_job_id(
    session: Session,
    *,
    now: datetime,
    excluded_job_ids: set[str],
) -> str | None:
    statement = (
        select(CollectionJob.id)
        .where(
            CollectionJob.job_type == "collect_channel",
            CollectionJob.status.in_((JobStatus.PENDING, JobStatus.DEFERRED)),
            CollectionJob.available_at <= ensure_utc(now),
        )
        .order_by(CollectionJob.available_at, CollectionJob.created_at, CollectionJob.id)
        .limit(1)
    )
    if excluded_job_ids:
        statement = statement.where(CollectionJob.id.not_in(excluded_job_ids))
    return session.scalar(statement)


def run_local_worker_cycle(
    database: Database,
    *,
    settings: Settings,
    owner_token: str,
    with_scheduler: bool = False,
    max_jobs: int = 25,
    provider_factory: ProviderFactory | None = None,
    now: datetime | None = None,
) -> dict[str, object]:
    """Plan optionally, then drain a bounded set of due durable collection jobs."""
    if max_jobs < 1:
        raise ValueError("max_jobs must be positive")
    observed_at = ensure_utc(now or datetime.now(UTC))
    with database.session() as session:
        stale_jobs_recovered = recover_stale_running_jobs(
            session,
            settings,
            now=observed_at,
            recovered_by="app.local_worker",
        )
        session.commit()
    scheduler_result: dict[str, bool | int | str] | None = None
    retention_result: dict[str, object] | None = None
    if with_scheduler:
        retention_result = run_due_retention_cycle(
            database,
            settings=settings,
            owner_token=f"retention:{owner_token}",
            now=observed_at,
        )
        scheduler_result = run_scheduler_cycle(
            database,
            settings=settings,
            owner_token=scheduler_owner_token("local-scheduler"),
            now=observed_at,
        ).as_dict()

    processed = 0
    succeeded = 0
    deferred = 0
    failed = 0
    skipped_locked = 0
    attempted_job_ids: set[str] = set()
    for _ in range(max_jobs):
        with database.session() as session:
            job_id = _next_due_job_id(
                session,
                now=observed_at,
                excluded_job_ids=attempted_job_ids,
            )
        if job_id is None:
            break
        attempted_job_ids.add(job_id)
        result = execute_collection_job_sync(
            database,
            settings=settings,
            job_id=job_id,
            owner_token=owner_token,
            worker_name=owner_token,
            durable_retry=True,
            provider_factory=provider_factory,
            now=observed_at,
        )
        if result["status"] == "lease_unavailable":
            skipped_locked += 1
            continue
        processed += 1
        succeeded += result["status"] == JobStatus.SUCCEEDED.value
        deferred += result["status"] == JobStatus.DEFERRED.value
        failed += result["status"] in {
            JobStatus.FAILED.value,
            JobStatus.DEAD_LETTER.value,
        }
    with database.session() as session:
        heartbeat = session.get(ServiceHeartbeat, "worker")
        if heartbeat is None:
            heartbeat = ServiceHeartbeat(
                service_name="worker",
                observed_at=observed_at,
                status="healthy",
                details={},
            )
            session.add(heartbeat)
        heartbeat.observed_at = observed_at
        heartbeat.status = "healthy"
        heartbeat.details = {
            "mode": "database-local-worker",
            "owner_token": owner_token,
            "processed": processed,
            "succeeded": succeeded,
            "deferred": deferred,
            "failed": failed,
            "skipped_locked": skipped_locked,
            "stale_jobs_recovered": stale_jobs_recovered,
        }
        session.commit()
    return {
        "processed": processed,
        "succeeded": succeeded,
        "deferred": deferred,
        "failed": failed,
        "skipped_locked": skipped_locked,
        "stale_jobs_recovered": stale_jobs_recovered,
        "retention": retention_result,
        "scheduler": scheduler_result,
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the durable database-backed YouTube collection worker.",
    )
    parser.add_argument(
        "--with-scheduler",
        action="store_true",
        help="Explicitly own and run the centralized scheduler in this process.",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run one bounded planning/worker pass and exit.",
    )
    parser.add_argument(
        "--poll-seconds",
        type=float,
        default=None,
        help="Seconds between durable queue polls (default: 2).",
    )
    parser.add_argument(
        "--scheduler-interval-seconds",
        type=float,
        default=None,
        help=(
            "Optional unaligned interval for diagnostics. By default the scheduler "
            "runs on Karachi quarter-hour boundaries."
        ),
    )
    parser.add_argument(
        "--max-jobs-per-cycle",
        type=int,
        default=None,
        help="Maximum jobs per poll (default: LOCAL_WORKER_BATCH_SIZE).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    args = _parser().parse_args(argv)
    settings = get_settings()
    poll_seconds = float(args.poll_seconds if args.poll_seconds is not None else 2.0)
    scheduler_interval_override = (
        float(args.scheduler_interval_seconds)
        if args.scheduler_interval_seconds is not None
        else None
    )
    max_jobs_per_cycle = int(
        args.max_jobs_per_cycle
        if args.max_jobs_per_cycle is not None
        else settings.local_worker_batch_size
    )
    if poll_seconds <= 0:
        raise SystemExit("--poll-seconds must be positive")
    if scheduler_interval_override is not None and scheduler_interval_override <= 0:
        raise SystemExit("--scheduler-interval-seconds must be positive")
    if max_jobs_per_cycle < 1:
        raise SystemExit("--max-jobs-per-cycle must be positive")

    database = Database(settings.database_url)
    owner = local_worker_owner_token()
    next_scheduler_at = 0.0
    if args.with_scheduler and not args.once and scheduler_interval_override is None:
        scheduler_now = datetime.now(UTC)
        next_scheduler_at = time.monotonic() + seconds_until_next_scheduler_slot(
            scheduler_now,
            settings,
        )
        retry_sqlite_contention(
            lambda: record_scheduler_waiting_heartbeat(
                database,
                settings=settings,
                owner_token=scheduler_owner_token("local-scheduler"),
                now=datetime.now(UTC),
            )
        )
    try:
        while True:
            monotonic_now = time.monotonic()
            run_scheduler = bool(args.with_scheduler and monotonic_now >= next_scheduler_at)
            result = retry_sqlite_contention(
                partial(
                    run_local_worker_cycle,
                    database,
                    settings=settings,
                    owner_token=owner,
                    with_scheduler=run_scheduler,
                    max_jobs=max_jobs_per_cycle,
                ),
                once=args.once,
            )
            if run_scheduler:
                if scheduler_interval_override is not None:
                    next_scheduler_at = monotonic_now + scheduler_interval_override
                else:
                    next_scheduler_at = time.monotonic() + seconds_until_next_scheduler_slot(
                        datetime.now(UTC),
                        settings,
                    )
            if args.once:
                print(result)
                return
            time.sleep(min(poll_seconds, 60.0))
    except KeyboardInterrupt:
        return
    finally:
        database.engine.dispose()


if __name__ == "__main__":
    main()
