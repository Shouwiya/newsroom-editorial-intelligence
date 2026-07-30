from __future__ import annotations

from datetime import UTC, datetime

from celery import Celery
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings
from app.enums import JobStatus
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
    collection_scope: dict[str, object] | None = None,
    request_origin: str = "system",
    requested_by_user_id: str | None = None,
    estimated_quota_cost: int = 0,
    available_at: datetime | None = None,
) -> CollectionJob:
    """Persist one durable job before optionally notifying a Celery worker."""
    existing = session.scalar(
        select(CollectionJob).where(
            CollectionJob.organization_id == channel.organization_id,
            CollectionJob.idempotency_key == idempotency_key,
        )
    )
    if existing is not None and existing.status in {
        JobStatus.PENDING,
        JobStatus.RUNNING,
        JobStatus.SUCCEEDED,
        JobStatus.DEFERRED,
    }:
        return existing
    should_dispatch = False
    if existing is not None:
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
        job.available_at = available_at or datetime.now(UTC)
        should_dispatch = True
    else:
        job = CollectionJob(
            organization_id=channel.organization_id,
            channel_id=channel.id,
            requested_by_user_id=requested_by_user_id,
            request_origin=request_origin,
            job_type="collect_channel",
            idempotency_key=idempotency_key,
            status=JobStatus.PENDING,
            available_at=available_at or datetime.now(UTC),
            attempts=0,
            estimated_quota_cost=estimated_quota_cost,
            correlation_id=correlation_id,
        )
        session.add(job)
        should_dispatch = True
    job.requested_by_user_id = requested_by_user_id
    job.request_origin = request_origin
    job.estimated_quota_cost = max(0, estimated_quota_cost)
    initial_dispatch = "celery" if settings.redis_url.strip() else "database"
    job.result = {
        **(job.result or {}),
        "provider": provider_name,
        "priority": priority,
        "dispatch": initial_dispatch,
        **(
            {"collection_scope": dict(collection_scope)}
            if collection_scope is not None
            else {}
        ),
    }
    try:
        session.commit()
    except IntegrityError:
        # Concurrent requests with the same organization/idempotency key join
        # the committed winner rather than creating or dispatching duplicate work.
        session.rollback()
        concurrent = session.scalar(
            select(CollectionJob).where(
                CollectionJob.organization_id == channel.organization_id,
                CollectionJob.idempotency_key == idempotency_key,
            )
        )
        if concurrent is None:
            raise
        return concurrent
    session.refresh(job)
    if not should_dispatch or not settings.redis_url.strip():
        return job
    try:
        _send_collection_task(settings, job)
    except Exception:
        # The database row remains pending so the safe local worker or an
        # operator recovery cycle can consume it after the broker recovers.
        job.error_summary = "queue_dispatch_delayed"
        job.result = {
            **(job.result or {}),
            "dispatch": "database_fallback",
            "dispatch_message": (
                "The broker notification was delayed; the durable database "
                "job remains pending."
            ),
        }
        session.commit()
    return job
