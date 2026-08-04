from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.enums import JobStatus
from app.metrics import ensure_utc
from app.models import CollectionJob


def recover_stale_running_jobs(
    session: Session,
    settings: Settings,
    *,
    now: datetime | None = None,
    recovered_by: str,
) -> int:
    """Fail abandoned running jobs while preserving jobs with a current heartbeat."""
    observed_at = ensure_utc(now or datetime.now(UTC))
    cutoff = observed_at - timedelta(minutes=settings.stale_job_minutes)
    jobs = session.scalars(
        select(CollectionJob).where(
            CollectionJob.status == JobStatus.RUNNING,
            CollectionJob.started_at.is_not(None),
            CollectionJob.started_at < cutoff,
        )
    ).all()
    recovered = 0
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
                and heartbeat_at <= observed_at + timedelta(minutes=1)
            ):
                continue
        job.status = JobStatus.FAILED
        job.finished_at = observed_at
        job.error_summary = "worker_lost_or_timed_out"
        job.result = {
            **job.result,
            "recovered_by": recovered_by,
            "stale_after_minutes": settings.stale_job_minutes,
        }
        recovered += 1
    return recovered
