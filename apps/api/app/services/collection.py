from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
from collections.abc import Awaitable
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from redis import Redis
from redis.lock import Lock
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings
from app.enums import (
    AlertSeverity,
    AvailabilityStatus,
    FreshnessStatus,
    JobStatus,
    Provenance,
)
from app.errors import AppError, NotFoundError
from app.metrics import MetricSnapshot, age_window_matches, calculate_metrics, ensure_utc
from app.models import (
    Alert,
    AppSetting,
    Channel,
    ChannelStatisticSnapshot,
    CollectionJob,
    DerivedVideoMetric,
    Topic,
    Video,
    VideoStatisticSnapshot,
    VideoTopic,
    utcnow,
)
from app.providers.base import CollectionBatch, Provider, VideoData
from app.providers.manual import ManualImportProvider
from app.providers.youtube import playlist_page_budget
from app.schemas import ManualImportRow
from app.services.alert_cooldown import lock_alert_fingerprint
from app.services.alert_policy import (
    editorial_momentum_alert_allowed,
    organization_alert_sensitivity,
)

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class CollectionLockHandle:
    client: Redis
    lock: Lock
    ttl_seconds: int


def _acquire_channel_lock(
    settings: Settings,
    *,
    organization_id: str,
    channel_id: str,
) -> CollectionLockHandle | None:
    """Acquire the cross-process collection lock when a queue is configured."""
    if not settings.redis_url.strip():
        return None
    client = Redis.from_url(
        settings.redis_url,
        socket_connect_timeout=2,
        socket_timeout=2,
        decode_responses=True,
    )
    lock = client.lock(
        f"gnn:collection:{organization_id}:{channel_id}",
        timeout=settings.collection_lock_ttl_seconds,
        blocking_timeout=0,
        thread_local=False,
    )
    try:
        acquired = bool(lock.acquire(blocking=False))
    except Exception as exc:
        client.close()
        raise AppError(
            "collection_lock_unavailable",
            "The collection lock service is unavailable; no collection was started.",
            status_code=503,
        ) from exc
    if not acquired:
        client.close()
        raise AppError(
            "collection_in_progress",
            "A collection is already running for this channel.",
            status_code=409,
        )
    return CollectionLockHandle(
        client=client,
        lock=lock,
        ttl_seconds=settings.collection_lock_ttl_seconds,
    )


def _release_channel_lock(handle: CollectionLockHandle | None) -> None:
    if handle is None:
        return
    try:
        if handle.lock.owned():
            handle.lock.release()
    except Exception:
        logger.warning("collection_lock_release_failed", exc_info=True)
    finally:
        handle.client.close()


def _renew_channel_lock(
    handle: CollectionLockHandle,
    *,
    session: Session,
    job_id: str,
) -> bool:
    """Refresh the Redis lease and persist liveness for the stale-job reaper."""
    try:
        if not handle.lock.owned():
            return False
        if not handle.lock.extend(handle.ttl_seconds, replace_ttl=True):
            return False
        job = session.get(CollectionJob, job_id)
        if job is None or job.status != JobStatus.RUNNING:
            return False
        job.result = {
            **job.result,
            "heartbeat_at": utcnow().isoformat(),
            "collection_lock_lease_seconds": handle.ttl_seconds,
        }
        session.commit()
        return True
    except Exception:
        session.rollback()
        logger.warning(
            "collection_lock_renewal_failed",
            extra={"job_id": job_id},
            exc_info=True,
        )
        return False


async def _await_with_lock_renewal(
    operation: Awaitable[CollectionBatch],
    *,
    handle: CollectionLockHandle | None,
    session: Session,
    job_id: str,
) -> CollectionBatch:
    if handle is None:
        return await operation

    async def renew_until_failure() -> None:
        renewal_interval = max(1, handle.ttl_seconds // 3)
        while True:
            await asyncio.sleep(renewal_interval)
            if not _renew_channel_lock(handle, session=session, job_id=job_id):
                return

    operation_task = asyncio.ensure_future(operation)
    renewal_task = asyncio.create_task(renew_until_failure())
    try:
        done, _ = await asyncio.wait(
            {operation_task, renewal_task},
            return_when=asyncio.FIRST_COMPLETED,
        )
        if renewal_task in done:
            operation_task.cancel()
            with suppress(asyncio.CancelledError):
                await operation_task
            raise AppError(
                "collection_lock_lost",
                "The collection lease could not be renewed. Collection stopped before "
                "its results or cursor were persisted.",
                status_code=503,
            )
        return operation_task.result()
    finally:
        renewal_task.cancel()
        with suppress(asyncio.CancelledError):
            await renewal_task


def floor_collection_window(value: datetime, minutes: int = 1) -> datetime:
    observed = ensure_utc(value)
    minute = observed.minute - (observed.minute % minutes)
    return observed.replace(minute=minute, second=0, microsecond=0)


def due_public_video_refresh_ids(
    session: Session,
    *,
    settings: Settings,
    channel: Channel,
    now: datetime,
) -> list[str]:
    """Select known videos whose age-tier snapshot interval has elapsed."""
    observed_now = ensure_utc(now)
    latest_snapshot = (
        select(
            VideoStatisticSnapshot.video_id,
            func.max(VideoStatisticSnapshot.observed_at).label("last_observed_at"),
        )
        .where(VideoStatisticSnapshot.source == Provenance.YOUTUBE_PUBLIC)
        .group_by(VideoStatisticSnapshot.video_id)
        .subquery()
    )
    candidate_limit = min(settings.max_refresh_videos_per_cycle * 4, 8_000)
    rows = session.execute(
        select(
            Video.youtube_video_id,
            Video.published_at,
            latest_snapshot.c.last_observed_at,
        )
        .outerjoin(latest_snapshot, latest_snapshot.c.video_id == Video.id)
        .where(
            Video.channel_id == channel.id,
            Video.availability_status == AvailabilityStatus.AVAILABLE,
        )
        # Work from the least recently observed records, not merely the newest
        # uploads. This keeps the bounded candidate scan fair to the long tail
        # instead of permanently starving old videos behind a large catalog.
        .order_by(
            latest_snapshot.c.last_observed_at.asc().nulls_first(),
            Video.published_at.desc(),
            Video.id,
        )
        .limit(candidate_limit)
    ).all()
    due: list[tuple[str, datetime]] = []
    for youtube_video_id, published_at, last_observed_at in rows:
        age_hours = max(
            0.0,
            (observed_now - ensure_utc(published_at)).total_seconds() / 3600,
        )
        if age_hours < 6:
            interval_minutes = settings.new_video_refresh_minutes
        elif age_hours < 24:
            interval_minutes = settings.video_refresh_6_24_minutes
        elif age_hours < 48:
            interval_minutes = settings.video_refresh_24_48_minutes
        elif age_hours < 24 * 7:
            interval_minutes = settings.video_refresh_2_7d_minutes
        else:
            interval_minutes = settings.older_video_refresh_minutes
        if last_observed_at is None or (
            observed_now - ensure_utc(last_observed_at) >= timedelta(minutes=interval_minutes)
        ):
            due.append((str(youtube_video_id), ensure_utc(published_at)))
    due.sort(key=lambda item: (item[1], item[0]), reverse=True)
    return [
        youtube_video_id for youtube_video_id, _ in due[: settings.max_refresh_videos_per_cycle]
    ]


def live_derivation_allowed(provenance: Provenance, settings: Settings) -> bool:
    if provenance in {Provenance.DEMO, Provenance.MANUAL}:
        return True
    return settings.live_youtube_derivation_permitted


def organization_live_derivation_allowed(
    session: Session,
    *,
    organization_id: str,
    provenance: Provenance,
    settings: Settings,
) -> bool:
    if provenance in {Provenance.DEMO, Provenance.MANUAL}:
        return True
    if not settings.live_youtube_derivation_permitted:
        return False
    acceptance = session.scalar(
        select(AppSetting).where(
            AppSetting.organization_id == organization_id,
            AppSetting.key == "policy_amendment_accepted_at",
        )
    )
    return bool(acceptance and acceptance.value)


def metadata_digest(video: VideoData) -> str:
    canonical = {
        "title": video.title,
        "description": video.description,
        "tags": sorted(video.tags),
        "category_id": video.category_id,
        "published_at": ensure_utc(video.published_at).isoformat(),
        "duration_seconds": video.duration_seconds,
        "thumbnails": video.thumbnails,
        "video_type": video.video_type.value,
        "live_status": video.live_status,
        "language": video.language,
        "availability": video.availability_status.value,
    }
    return hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _find_comparable_views(
    session: Session,
    video: Video,
    observed_at: datetime,
    *,
    source: Provenance,
    limit: int = 200,
) -> list[int]:
    target_age = max(
        0.0,
        (ensure_utc(observed_at) - ensure_utc(video.published_at)).total_seconds() / 3600,
    )
    candidates = session.scalars(
        select(Video)
        .where(Video.channel_id == video.channel_id, Video.id != video.id)
        .order_by(Video.published_at.desc())
        .limit(limit)
        .options(selectinload(Video.snapshots))
    ).all()
    comparable: list[int] = []
    for candidate in candidates:
        matching = [
            snapshot
            for snapshot in candidate.snapshots
            if snapshot.source == source
            and snapshot.view_count is not None
            and age_window_matches(
                target_age,
                max(
                    0.0,
                    (
                        ensure_utc(snapshot.observed_at) - ensure_utc(candidate.published_at)
                    ).total_seconds()
                    / 3600,
                ),
            )
        ]
        if not matching:
            continue
        nearest = min(
            matching,
            key=lambda snapshot: abs(
                (
                    ensure_utc(snapshot.observed_at) - ensure_utc(candidate.published_at)
                ).total_seconds()
                / 3600
                - target_age
            ),
        )
        if nearest.view_count is not None:
            comparable.append(nearest.view_count)
    return comparable


def _store_metric(
    session: Session,
    *,
    video: Video,
    source: Provenance,
) -> DerivedVideoMetric | None:
    valid_snapshots = [
        MetricSnapshot(
            observed_at=snapshot.observed_at,
            view_count=snapshot.view_count,
            like_count=snapshot.like_count,
            comment_count=snapshot.comment_count,
        )
        for snapshot in video.snapshots
        if snapshot.source == source
        and snapshot.validity_status == "valid"
        and snapshot.view_count is not None
    ]
    if not valid_snapshots:
        return None
    observed_at = max(
        valid_snapshots,
        key=lambda snapshot: ensure_utc(snapshot.observed_at),
    ).observed_at
    existing = session.scalar(
        select(DerivedVideoMetric).where(
            DerivedVideoMetric.video_id == video.id,
            DerivedVideoMetric.calculated_at == ensure_utc(observed_at),
            DerivedVideoMetric.model_version == "baseline-v1",
        )
    )
    if existing is not None:
        return existing
    computation = calculate_metrics(
        published_at=video.published_at,
        snapshots=valid_snapshots,
        comparable_views=_find_comparable_views(
            session,
            video,
            observed_at,
            source=source,
        ),
        source=source,
    )
    metric = DerivedVideoMetric(
        video_id=video.id,
        calculated_at=computation.calculated_at,
        video_age_hours=computation.video_age_hours,
        lifetime_views_per_hour=computation.lifetime_views_per_hour,
        recent_view_velocity=computation.recent_view_velocity,
        view_acceleration=computation.view_acceleration,
        public_engagement_rate=computation.public_engagement_rate,
        performance_percentile=computation.performance_percentile,
        expected_views=computation.expected_views,
        actual_vs_expected_ratio=computation.actual_vs_expected_ratio,
        outlier_score=computation.outlier_score,
        momentum_status=computation.momentum_status,
        confidence=computation.confidence,
        explanation=computation.explanation,
    )
    session.add(metric)
    return metric


def _upsert_topic_links(
    session: Session,
    *,
    organization_id: str,
    video: Video,
    tags: list[str],
) -> None:
    for normalized in sorted({tag.strip().lower() for tag in tags if tag.strip()})[:5]:
        topic = session.scalar(
            select(Topic).where(
                Topic.organization_id == organization_id,
                Topic.canonical_label == normalized,
            )
        )
        if topic is None:
            topic = Topic(
                organization_id=organization_id,
                canonical_label=normalized,
                alternate_labels=[],
                named_entities=[],
                language=video.language or "und",
                active_from=video.published_at,
            )
            session.add(topic)
            session.flush()
        exists = session.scalar(
            select(VideoTopic.id).where(
                VideoTopic.video_id == video.id, VideoTopic.topic_id == topic.id
            )
        )
        if exists is None:
            session.add(
                VideoTopic(
                    video_id=video.id,
                    topic_id=topic.id,
                    confidence=1.0,
                    detection_method="provider_tag_exact",
                    tag_origin="gnn_derived",
                )
            )


def _apply_batch(
    session: Session,
    *,
    settings: Settings,
    channel: Channel,
    batch: CollectionBatch,
    job: CollectionJob,
) -> tuple[int, int, int]:
    created = 0
    updated = 0
    snapshots_created = 0
    preserve_canonical_channel = (
        batch.provenance == Provenance.MANUAL and channel.provenance != Provenance.MANUAL
    )
    if not preserve_canonical_channel:
        resolved_channel_id = batch.channel.youtube_channel_id
        if (
            batch.provenance in {Provenance.YOUTUBE_PUBLIC, Provenance.GNN_AUTHORIZED}
            and resolved_channel_id != channel.youtube_channel_id
        ):
            duplicate = session.scalar(
                select(Channel).where(
                    Channel.organization_id == channel.organization_id,
                    Channel.youtube_channel_id == resolved_channel_id,
                    Channel.id != channel.id,
                )
            )
            if duplicate is not None:
                raise AppError(
                    "duplicate_resolved_channel",
                    "This channel reference resolves to another configured channel. "
                    "Remove the duplicate inventory entry before collecting again.",
                    status_code=409,
                    details={
                        "resolved_youtube_channel_id": resolved_channel_id,
                        "existing_channel_id": duplicate.id,
                    },
                )
            channel.youtube_channel_id = resolved_channel_id
        channel.name = batch.channel.name
        channel.handle = batch.channel.handle
        channel.description = batch.channel.description
        channel.thumbnail_url = batch.channel.thumbnail_url
        channel.uploads_playlist_id = batch.channel.uploads_playlist_id
        channel.country = batch.channel.country
        channel.default_language = batch.channel.default_language
        channel.collector_cursor = batch.next_cursor
        channel.last_successfully_refreshed_at = batch.channel.observed_at
        channel.freshness_status = FreshnessStatus.FRESH
        channel.synthetic = batch.synthetic
        channel.provenance = batch.provenance

    channel_window = floor_collection_window(batch.channel.observed_at, 60)
    channel_snapshot = session.scalar(
        select(ChannelStatisticSnapshot).where(
            ChannelStatisticSnapshot.channel_id == channel.id,
            ChannelStatisticSnapshot.observation_window_start == channel_window,
            ChannelStatisticSnapshot.source == batch.provenance,
        )
    )
    if channel_snapshot is None:
        session.add(
            ChannelStatisticSnapshot(
                channel_id=channel.id,
                observed_at=batch.channel.observed_at,
                observation_window_start=channel_window,
                subscriber_count=batch.channel.subscriber_count,
                total_view_count=batch.channel.total_view_count,
                total_video_count=batch.channel.total_video_count,
                source=batch.provenance,
                is_derived=False,
                collector_version=batch.collector_version,
            )
        )

    touched_videos: list[Video] = []
    for item in batch.videos:
        video = session.scalar(
            select(Video)
            .where(
                Video.channel_id == channel.id,
                Video.youtube_video_id == item.youtube_video_id,
            )
            .options(selectinload(Video.snapshots))
        )
        digest = metadata_digest(item)
        if video is None:
            if item.availability_status != AvailabilityStatus.AVAILABLE:
                # A metadata-free tombstone is useful only for a video already
                # known to the inventory. Do not create placeholder records for
                # arbitrary or newly discovered unavailable IDs.
                continue
            video = Video(
                channel_id=channel.id,
                youtube_video_id=item.youtube_video_id,
                title=item.title,
                description=item.description,
                tags=item.tags,
                category_id=item.category_id,
                category_label=item.category_label,
                published_at=item.published_at,
                duration_seconds=item.duration_seconds,
                thumbnails=item.thumbnails,
                video_type=item.video_type,
                live_status=item.live_status,
                language=item.language,
                availability_status=item.availability_status,
                last_metadata_refresh_at=item.observed_at,
                metadata_hash=digest,
                source_audit=item.raw_audit,
                compliance_refresh_due_at=item.observed_at
                + timedelta(days=settings.metadata_refresh_days),
                synthetic=batch.synthetic,
                provenance=batch.provenance,
            )
            session.add(video)
            session.flush()
            created += 1
        else:
            preserve_canonical_video = (
                batch.provenance == Provenance.MANUAL and video.provenance != Provenance.MANUAL
            )
            if not preserve_canonical_video:
                video.last_metadata_refresh_at = item.observed_at
                video.compliance_refresh_due_at = item.observed_at + timedelta(
                    days=settings.metadata_refresh_days
                )
                official_unavailable_observation = (
                    batch.provenance == Provenance.YOUTUBE_PUBLIC
                    and item.availability_status != AvailabilityStatus.AVAILABLE
                )
                if official_unavailable_observation:
                    prior_misses = video.source_audit.get(
                        "consecutive_availability_misses",
                        0,
                    )
                    miss_count = (
                        int(prior_misses)
                        if isinstance(prior_misses, int | float | str)
                        and str(prior_misses).isdigit()
                        else 0
                    ) + 1
                    video.source_audit = {
                        **item.raw_audit,
                        "consecutive_availability_misses": miss_count,
                        "classification": (
                            "confirmed_unavailable"
                            if miss_count >= 2
                            else "pending_second_observation"
                        ),
                    }
                    if miss_count >= 2:
                        video.availability_status = item.availability_status
                else:
                    video.availability_status = item.availability_status
                    video.source_audit = item.raw_audit
                if item.availability_status == AvailabilityStatus.AVAILABLE:
                    video.title = item.title
                    video.description = item.description
                    video.tags = item.tags
                    video.category_id = item.category_id
                    video.category_label = item.category_label
                    video.published_at = item.published_at
                    video.duration_seconds = item.duration_seconds
                    video.thumbnails = item.thumbnails
                    video.video_type = item.video_type
                    video.live_status = item.live_status
                    video.language = item.language
                    video.metadata_hash = digest
                    video.synthetic = batch.synthetic
                    video.provenance = batch.provenance
            updated += 1

        if item.view_count is not None:
            window = floor_collection_window(item.observed_at)
            existing_snapshot = session.scalar(
                select(VideoStatisticSnapshot).where(
                    VideoStatisticSnapshot.video_id == video.id,
                    VideoStatisticSnapshot.observation_window_start == window,
                    VideoStatisticSnapshot.source == batch.provenance,
                )
            )
            if existing_snapshot is None:
                snapshot = VideoStatisticSnapshot(
                    video_id=video.id,
                    observed_at=item.observed_at,
                    observation_window_start=window,
                    view_count=item.view_count,
                    like_count=item.like_count,
                    comment_count=item.comment_count,
                    concurrent_viewer_count=None,
                    source=batch.provenance,
                    collection_job_id=job.id,
                    validity_status=(
                        "valid"
                        if item.availability_status == AvailabilityStatus.AVAILABLE
                        else "unavailable"
                    ),
                    estimated=False,
                )
                session.add(snapshot)
                video.snapshots.append(snapshot)
                snapshots_created += 1
        touched_videos.append(video)

    session.flush()
    derivation_allowed = organization_live_derivation_allowed(
        session,
        organization_id=channel.organization_id,
        provenance=batch.provenance,
        settings=settings,
    )
    alert_sensitivity = organization_alert_sensitivity(
        session,
        organization_id=channel.organization_id,
    )
    if derivation_allowed:
        for video in touched_videos:
            if video.provenance != batch.provenance:
                continue
            _upsert_topic_links(
                session,
                organization_id=channel.organization_id,
                video=video,
                tags=video.tags,
            )
            metric = _store_metric(session, video=video, source=batch.provenance)
            if metric and editorial_momentum_alert_allowed(
                sensitivity=alert_sensitivity,
                momentum=metric.momentum_status,
                relative_performance=metric.actual_vs_expected_ratio,
                confidence=metric.confidence,
            ):
                alert_type = (
                    "competitor_video_breakout"
                    if metric.momentum_status.value == "breakout"
                    else "competitor_video_acceleration"
                )
                fingerprint = hashlib.sha256(
                    f"{alert_type}:{channel.organization_id}:{video.id}".encode()
                ).hexdigest()
                lock_alert_fingerprint(
                    session,
                    organization_id=channel.organization_id,
                    fingerprint=fingerprint,
                )
                cooldown_cutoff = datetime.now(UTC) - timedelta(
                    minutes=settings.alert_cooldown_minutes
                )
                if (
                    session.scalar(
                        select(Alert.id).where(
                            Alert.organization_id == channel.organization_id,
                            Alert.fingerprint == fingerprint,
                            Alert.created_at >= cooldown_cutoff,
                        )
                    )
                    is None
                ):
                    session.add(
                        Alert(
                            organization_id=channel.organization_id,
                            alert_type=alert_type,
                            severity=AlertSeverity.WARNING,
                            channel_id=channel.id,
                            video_id=video.id,
                            trigger_value=(f"Momentum entered {metric.momentum_status.value}"),
                            evidence={
                                "recent_view_velocity": metric.recent_view_velocity,
                                "relative_performance": (metric.actual_vs_expected_ratio),
                                "confidence": metric.confidence,
                                "provenance": batch.provenance.value,
                                "alert_sensitivity": alert_sensitivity,
                            },
                            recommended_action=(
                                "Review the underlying evidence and assess whether a "
                                "verified differentiated angle is available."
                            ),
                            fingerprint=fingerprint,
                        )
                    )
    job.result = {
        "provider": batch.provider_name,
        "provenance": batch.provenance.value,
        "synthetic": batch.synthetic,
        "snapshot_records_created": snapshots_created,
        "derived_metrics": (
            "enabled" if derivation_allowed else "disabled_pending_policy_review_and_acceptance"
        ),
        "next_cursor": batch.next_cursor,
    }
    return created, updated, snapshots_created


async def collect_channel(
    session: Session,
    *,
    settings: Settings,
    channel: Channel,
    provider: Provider,
    idempotency_key: str,
    correlation_id: str,
    priority: str = "standard",
) -> CollectionJob:
    existing = session.scalar(
        select(CollectionJob).where(
            CollectionJob.organization_id == channel.organization_id,
            CollectionJob.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        if existing.status in {JobStatus.SUCCEEDED, JobStatus.RUNNING}:
            return existing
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
        job.status = JobStatus.RUNNING
        job.started_at = utcnow()
        job.finished_at = None
        job.error_summary = None
        job.attempts += 1
        job.correlation_id = correlation_id
    else:
        job = CollectionJob(
            organization_id=channel.organization_id,
            channel_id=channel.id,
            job_type="collect_channel",
            idempotency_key=idempotency_key,
            status=JobStatus.RUNNING,
            started_at=utcnow(),
            attempts=1,
            correlation_id=correlation_id,
        )
        session.add(job)
    session.flush()
    session.commit()
    session.refresh(job)
    lock_handle: CollectionLockHandle | None = None
    try:
        lock_handle = _acquire_channel_lock(
            settings,
            organization_id=channel.organization_id,
            channel_id=channel.id,
        )
        refresh_video_ids = (
            due_public_video_refresh_ids(
                session,
                settings=settings,
                channel=channel,
                now=datetime.now(UTC),
            )
            if provider.provenance == Provenance.YOUTUBE_PUBLIC
            else None
        )
        if hasattr(provider, "quota"):
            playlist_pages = playlist_page_budget(channel.collector_cursor)
            refresh_batch_budget = math.ceil(len(refresh_video_ids or []) / 50)
            estimated_cost = 1 + (playlist_pages * 2) + refresh_batch_budget
            provider.quota.ensure_job_allowed(estimated_cost, priority)
        batch = await _await_with_lock_renewal(
            provider.collect(
                youtube_channel_id=channel.youtube_channel_id,
                uploads_playlist_id=channel.uploads_playlist_id,
                cursor=channel.collector_cursor,
                refresh_video_ids=refresh_video_ids,
            ),
            handle=lock_handle,
            session=session,
            job_id=job.id,
        )
        with session.begin_nested():
            created, updated, _ = _apply_batch(
                session, settings=settings, channel=channel, batch=batch, job=job
            )
            session.flush()
        job.status = JobStatus.SUCCEEDED
        job.finished_at = utcnow()
        job.endpoint_usage = batch.endpoint_usage
        job.quota_consumed = batch.quota_consumed
        job.records_created = created
        job.records_updated = updated
        session.commit()
        session.refresh(job)
        return job
    except Exception as exc:
        if not session.is_active:
            session.rollback()
        job = session.get(CollectionJob, job.id) or job
        job.status = (
            JobStatus.DEFERRED
            if (isinstance(exc, AppError) and exc.code == "job_deferred_for_quota")
            else JobStatus.FAILED
        )
        job.finished_at = utcnow()
        job.error_summary = exc.message if isinstance(exc, AppError) else type(exc).__name__
        session.commit()
        raise
    finally:
        _release_channel_lock(lock_handle)


async def import_manual_rows(
    session: Session,
    *,
    settings: Settings,
    organization_id: str,
    rows: list[ManualImportRow],
    idempotency_key: str,
    correlation_id: str,
) -> list[CollectionJob]:
    grouped: dict[str, list[ManualImportRow]] = {}
    for row in rows:
        grouped.setdefault(row.channel_youtube_id, []).append(row)
    jobs: list[CollectionJob] = []
    for index, (youtube_channel_id, channel_rows) in enumerate(sorted(grouped.items())):
        channel = session.scalar(
            select(Channel).where(
                Channel.organization_id == organization_id,
                Channel.youtube_channel_id == youtube_channel_id,
            )
        )
        if channel is None:
            channel = Channel(
                organization_id=organization_id,
                youtube_channel_id=youtube_channel_id,
                name=channel_rows[0].channel_name,
                provenance=Provenance.MANUAL,
            )
            session.add(channel)
            session.flush()
        provider = ManualImportProvider(channel_rows)
        job = await collect_channel(
            session,
            settings=settings,
            channel=channel,
            provider=provider,
            idempotency_key=f"{idempotency_key}:{index}",
            correlation_id=correlation_id,
        )
        jobs.append(job)
    return jobs


def get_channel_for_org(session: Session, organization_id: str, channel_id: str) -> Channel:
    channel = session.scalar(
        select(Channel).where(
            and_(Channel.id == channel_id, Channel.organization_id == organization_id)
        )
    )
    if channel is None:
        raise NotFoundError("Channel", channel_id)
    return channel
