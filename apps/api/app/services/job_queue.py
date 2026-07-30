from __future__ import annotations

from datetime import UTC, datetime

from celery import Celery
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.enums import JobStatus
from app.errors import AppError
from app.models import Channel, CollectionJob


def _send_collection_task(settings: Settings, job: CollectionJob) -> None:
    client = Celery("gnn_editorial_intelligence_dispatch", broker=settings.redis_url)
    try:
        client.send_task(
            "gnn.collect_channel_job",
            args=[
                job.id,
                str(job.result["provider"]),
                str(job.result["priority"]),
            ],
            task_id=f"collection-{job.id}",
        )
    finally:
        client.close()


def enqueue_collection_job(
    session: Session,
    *,
    settings: Settings,
    channel: Channel,
    provider_name: str,
    idempotency_key: str,
    correlation_id: str,
    priority: str,
) -> CollectionJob:
    """Persist a tenant job before handing its stable identifier to Celery."""
    existing = session.scalar(
        select(CollectionJob).where(
            CollectionJob.organization_id == channel.organization_id,
            CollectionJob.idempotency_key == idempotency_key,
        )
    )
    if existing is not None and existing.status in {
        JobStatus.RUNNING,
        JobStatus.SUCCEEDED,
    }:
        return existing
    if existing is not None and existing.status == JobStatus.PENDING:
        job = existing
    elif existing is not None:
        if existing.attempts >= 5:
            existing.status = JobStatus.DEAD_LETTER
            existing.result = {
                **existing.result,
                "dead_letter": True,
                "reason": "maximum collection attempts reached",
            }
            session.commit()
            return existing
        job = existing
        job.status = JobStatus.PENDING
        job.started_at = None
        job.finished_at = None
        job.error_summary = None
        job.correlation_id = correlation_id
    else:
        job = CollectionJob(
            organization_id=channel.organization_id,
            channel_id=channel.id,
            job_type="collect_channel",
            idempotency_key=idempotency_key,
            status=JobStatus.PENDING,
            attempts=0,
            correlation_id=correlation_id,
        )
        session.add(job)
    job.result = {
        **(job.result or {}),
        "provider": provider_name,
        "priority": priority,
        "dispatch": "celery",
    }
    session.commit()
    session.refresh(job)
    try:
        _send_collection_task(settings, job)
    except Exception as exc:
        job.status = JobStatus.FAILED
        job.finished_at = datetime.now(UTC)
        job.error_summary = "queue_dispatch_failed"
        job.result = {
            **(job.result or {}),
            "dispatch": "failed",
        }
        session.commit()
        raise AppError(
            "collection_queue_unavailable",
            "The collection job was not queued because the worker broker is unavailable.",
            status_code=503,
        ) from exc
    return job
