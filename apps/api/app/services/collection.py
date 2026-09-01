from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import logging
import math
from collections.abc import Awaitable
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings
from app.enums import (
    AlertSeverity,
    AvailabilityStatus,
    EventState,
    EventTypeSource,
    FreshnessStatus,
    JobStatus,
    Provenance,
)
from app.errors import AppError, NotFoundError
from app.metrics import MetricSnapshot, age_window_matches, calculate_metrics, ensure_utc
from app.models import (
    Alert,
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
from app.providers.base import ChannelData, CollectionBatch, Provider, VideoData
from app.providers.manual import ManualImportProvider
from app.providers.youtube import cursor_boundary_video_id, playlist_page_budget
from app.schemas import ManualImportRow
from app.services.alert_cooldown import lock_alert_fingerprint
from app.services.alert_policy import (
    editorial_momentum_alert_allowed,
    organization_alert_sensitivity,
)
from app.services.leases import acquire_lease, release_lease, renew_lease
from app.services.program_matching import apply_automatic_match
from app.services.quota import QuotaClass, QuotaRequestContext
from app.services.upload_classification import apply_automatic_classification
from app.video_classification import (
    VIDEO_FORMAT_CLASSIFICATION_VERSION,
    classification_version,
)
from app.youtube_policy import (
    organization_youtube_derivation_allowed,
    youtube_derived_analytics_approved,
)

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class CollectionLockHandle:
    lock_key: str
    owner_token: str
    ttl_seconds: int


def _acquire_channel_lock(
    session: Session,
    settings: Settings,
    *,
    organization_id: str,
    channel_id: str,
    job_id: str,
) -> CollectionLockHandle:
    """Acquire a shared-database lease before any provider request is allowed."""
    lock_key = f"collection-channel:{organization_id}:{channel_id}"
    owner_token = f"collection:{job_id}:{uuid4().hex}"[:160]
    acquired = acquire_lease(
        session,
        lock_key=lock_key,
        owner_token=owner_token,
        ttl=timedelta(seconds=settings.collection_lock_ttl_seconds),
        details={
            "organization_id": organization_id,
            "channel_id": channel_id,
            "job_id": job_id,
        },
    )
    session.commit()
    if not acquired:
        raise AppError(
            "collection_in_progress",
            "A collection is already running for this channel.",
            status_code=409,
        )
    return CollectionLockHandle(
        lock_key=lock_key,
        owner_token=owner_token,
        ttl_seconds=settings.collection_lock_ttl_seconds,
    )


def _release_channel_lock(
    handle: CollectionLockHandle | None,
    *,
    session: Session,
) -> None:
    if handle is None:
        return
    try:
        release_lease(
            session,
            lock_key=handle.lock_key,
            owner_token=handle.owner_token,
        )
        session.commit()
    except Exception:
        session.rollback()
        logger.warning("collection_lock_release_failed", exc_info=True)


def _renew_channel_lock(
    handle: CollectionLockHandle,
    *,
    session: Session,
    job_id: str,
) -> bool:
    """Refresh the database lease and persist liveness for the stale-job reaper."""
    try:
        if not renew_lease(
            session,
            lock_key=handle.lock_key,
            owner_token=handle.owner_token,
            ttl=timedelta(seconds=handle.ttl_seconds),
        ):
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
    derivation_allowed = organization_youtube_derivation_allowed(
        session,
        organization_id=channel.organization_id,
        provenance=channel.provenance,
        settings=settings,
    )
    latest_snapshot = (
        select(
            VideoStatisticSnapshot.video_id,
            func.max(VideoStatisticSnapshot.observed_at).label("last_observed_at"),
        )
        .where(VideoStatisticSnapshot.source == Provenance.YOUTUBE_PUBLIC)
        .group_by(VideoStatisticSnapshot.video_id)
        .subquery()
    )
    latest_valid_snapshot = (
        select(
            VideoStatisticSnapshot.video_id,
            func.max(VideoStatisticSnapshot.observed_at).label("last_valid_observed_at"),
        )
        .where(
            VideoStatisticSnapshot.source == Provenance.YOUTUBE_PUBLIC,
            VideoStatisticSnapshot.validity_status == "valid",
            VideoStatisticSnapshot.view_count.is_not(None),
        )
        .group_by(VideoStatisticSnapshot.video_id)
        .subquery()
    )
    candidate_limit = min(settings.max_refresh_videos_per_cycle * 4, 8_000)
    rows = session.execute(
        select(
            Video.youtube_video_id,
            Video.published_at,
            Video.event_state,
            Video.source_audit,
            Video.provenance,
            latest_snapshot.c.last_observed_at,
            latest_valid_snapshot.c.last_valid_observed_at,
        )
        .outerjoin(latest_snapshot, latest_snapshot.c.video_id == Video.id)
        .outerjoin(
            latest_valid_snapshot,
            latest_valid_snapshot.c.video_id == Video.id,
        )
        .where(
            Video.channel_id == channel.id,
            Video.availability_status == AvailabilityStatus.AVAILABLE,
            or_(
                Video.published_at
                >= observed_now - timedelta(hours=settings.active_video_observation_hours),
                Video.event_state.in_((EventState.UPCOMING, EventState.IN_PROGRESS)),
            ),
        )
        # Within the active observation horizon, work from the least recently
        # observed records so the bounded scan stays fair across recent uploads.
        .order_by(
            latest_valid_snapshot.c.last_valid_observed_at.asc().nulls_first(),
            Video.published_at.desc(),
            Video.id,
        )
        .limit(candidate_limit)
    ).all()
    due: list[tuple[int, datetime, str]] = []
    for (
        youtube_video_id,
        published_at,
        event_state,
        source_audit,
        provenance,
        last_observed_at,
        last_valid_observed_at,
    ) in rows:
        age_hours = max(
            0.0,
            (observed_now - ensure_utc(published_at)).total_seconds() / 3600,
        )
        lifecycle_active = event_state in {EventState.UPCOMING, EventState.IN_PROGRESS}
        if lifecycle_active or age_hours < 6:
            interval_minutes = settings.new_video_refresh_minutes
        elif age_hours < 24:
            interval_minutes = settings.video_refresh_6_24_minutes
        else:
            interval_minutes = settings.video_refresh_1_3d_minutes
        classification_stale = (
            derivation_allowed
            and provenance == Provenance.YOUTUBE_PUBLIC
            and classification_version(source_audit) != VIDEO_FORMAT_CLASSIFICATION_VERSION
        )
        # An invalid observation must not postpone the next valid-statistics
        # attempt. Use the latest valid snapshot as the scheduling watermark.
        refresh_due = last_valid_observed_at is None or (
            observed_now - ensure_utc(last_valid_observed_at) >= timedelta(minutes=interval_minutes)
        )
        if classification_stale or refresh_due:
            published = ensure_utc(published_at)
            is_new_upload = last_observed_at is None
            is_recent = age_hours < 24
            previous_failed = last_observed_at is not None and (
                last_valid_observed_at is None
                or ensure_utc(last_observed_at) > ensure_utc(last_valid_observed_at)
            )
            priority_rank = (
                0
                if classification_stale
                else 1
                if is_new_upload
                else 2
                if is_recent
                else 3
                if previous_failed
                else 4
            )
            due.append((priority_rank, published, str(youtube_video_id)))
    due.sort(key=lambda item: (item[0], -item[1].timestamp(), item[2]))
    return [
        youtube_video_id for _, _, youtube_video_id in due[: settings.max_refresh_videos_per_cycle]
    ]


def live_derivation_allowed(provenance: Provenance, settings: Settings) -> bool:
    del provenance
    return youtube_derived_analytics_approved(settings)


def organization_live_derivation_allowed(
    session: Session,
    *,
    organization_id: str,
    provenance: Provenance,
    settings: Settings,
) -> bool:
    return organization_youtube_derivation_allowed(
        session,
        organization_id=organization_id,
        provenance=provenance,
        settings=settings,
    )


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
        "event_state": video.event_state.value,
        "event_type_source": video.event_type_source.value,
        "event_type_review_required": video.event_type_review_required,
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
    collected_at = batch.collected_at or batch.channel.observed_at
    derivation_allowed = organization_live_derivation_allowed(
        session,
        organization_id=channel.organization_id,
        provenance=batch.provenance,
        settings=settings,
    )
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
        if batch.uploads_discovered:
            channel.collector_cursor = batch.next_cursor
            channel.last_uploads_discovered_at = collected_at
        if batch.channel_statistics_refreshed:
            channel.last_channel_statistics_refreshed_at = collected_at
        channel.last_successfully_refreshed_at = collected_at
        channel.freshness_status = FreshnessStatus.FRESH
        channel.synthetic = batch.synthetic
        channel.provenance = batch.provenance

    if batch.channel_statistics_refreshed:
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
        classification_allowed = derivation_allowed and item.derived_classification_applied
        source_audit = dict(item.raw_audit)
        if not derivation_allowed:
            source_audit.pop("format_classification", None)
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
            classification_values = (
                {
                    "video_type": item.video_type,
                    "event_type_source": item.event_type_source,
                    "event_type_review_required": item.event_type_review_required,
                    "event_type_established_at": item.observed_at,
                }
                if classification_allowed
                else {}
            )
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
                **classification_values,
                live_status=item.live_status,
                event_state=item.event_state,
                language=item.language,
                availability_status=item.availability_status,
                last_metadata_refresh_at=item.observed_at,
                metadata_hash=digest,
                source_audit=source_audit,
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
                preserve_admin_event_type = (
                    video.event_type_source == EventTypeSource.ADMIN_CONFIRMED
                )
                admin_confirmation_audit = video.source_audit.get("admin_event_confirmation")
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
                        **source_audit,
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
                    video.source_audit = {
                        **source_audit,
                        **(
                            {"admin_event_confirmation": admin_confirmation_audit}
                            if admin_confirmation_audit is not None
                            else {}
                        ),
                    }
                if item.availability_status == AvailabilityStatus.AVAILABLE:
                    video.title = item.title
                    video.description = item.description
                    video.tags = item.tags
                    video.category_id = item.category_id
                    video.category_label = item.category_label
                    video.published_at = item.published_at
                    video.duration_seconds = item.duration_seconds
                    video.thumbnails = item.thumbnails
                    if classification_allowed and not preserve_admin_event_type:
                        video.video_type = item.video_type
                        video.event_type_source = item.event_type_source
                        video.event_type_review_required = item.event_type_review_required
                        video.event_type_established_at = item.observed_at
                    if (
                        not preserve_admin_event_type
                        or item.event_state != EventState.NOT_APPLICABLE
                    ):
                        video.event_state = item.event_state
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
                    concurrent_viewer_count=item.concurrent_viewer_count,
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
    if derivation_allowed:
        for video in touched_videos:
            apply_automatic_match(session, video)
            apply_automatic_classification(session, video)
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
        **(job.result or {}),
        "provider": batch.provider_name,
        "provenance": batch.provenance.value,
        "synthetic": batch.synthetic,
        "snapshot_records_created": snapshots_created,
        "uploads_discovered": batch.uploads_discovered,
        "channel_statistics_refreshed": batch.channel_statistics_refreshed,
        "collected_at": collected_at.isoformat(),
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
    discover_uploads: bool | None = None,
    refresh_channel_statistics: bool | None = None,
    refresh_video_ids: list[str] | None = None,
    quota_class: QuotaClass | None = None,
    initial_lookback_hours: int | None = None,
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
            session,
            settings,
            organization_id=channel.organization_id,
            channel_id=channel.id,
            job_id=job.id,
        )
        should_discover_uploads = True if discover_uploads is None else discover_uploads
        should_refresh_channel_statistics = (
            True if refresh_channel_statistics is None else refresh_channel_statistics
        )
        selected_refresh_video_ids = (
            refresh_video_ids
            if refresh_video_ids is not None
            else due_public_video_refresh_ids(
                session,
                settings=settings,
                channel=channel,
                now=datetime.now(UTC),
            )
            if provider.provenance == Provenance.YOUTUBE_PUBLIC
            else None
        )
        latest_channel_snapshot = session.scalar(
            select(ChannelStatisticSnapshot)
            .where(
                ChannelStatisticSnapshot.channel_id == channel.id,
                ChannelStatisticSnapshot.source == channel.provenance,
            )
            .order_by(ChannelStatisticSnapshot.observed_at.desc())
            .limit(1)
        )
        channel_context = ChannelData(
            youtube_channel_id=channel.youtube_channel_id,
            name=channel.name,
            uploads_playlist_id=channel.uploads_playlist_id,
            observed_at=(
                latest_channel_snapshot.observed_at
                if latest_channel_snapshot is not None
                else channel.last_successfully_refreshed_at or datetime.now(UTC)
            ),
            subscriber_count=(
                latest_channel_snapshot.subscriber_count
                if latest_channel_snapshot is not None
                else None
            ),
            total_view_count=(
                latest_channel_snapshot.total_view_count
                if latest_channel_snapshot is not None
                else None
            ),
            total_video_count=(
                latest_channel_snapshot.total_video_count
                if latest_channel_snapshot is not None
                else None
            ),
            handle=channel.handle,
            description=channel.description,
            thumbnail_url=channel.thumbnail_url,
            country=channel.country,
            default_language=channel.default_language,
        )
        if hasattr(provider, "quota"):
            playlist_pages = (
                playlist_page_budget(
                    None if initial_lookback_hours is not None else channel.collector_cursor,
                    initial_lookback_hours=(
                        initial_lookback_hours
                        if initial_lookback_hours is not None
                        else settings.initial_collection_lookback_hours
                    ),
                )
                if should_discover_uploads
                else 0
            )
            channel_lookup_cost = int(
                should_refresh_channel_statistics
                or (should_discover_uploads and not channel.uploads_playlist_id)
            )
            refresh_batch_budget = math.ceil(len(selected_refresh_video_ids or []) / 50)
            estimated_cost = channel_lookup_cost + (playlist_pages * 2) + refresh_batch_budget
            effective_quota_class: QuotaClass = (
                quota_class
                if quota_class is not None
                else "retry"
                if job.attempts > 1
                else "discovery"
                if should_discover_uploads
                else "standard"
            )
            job.estimated_quota_cost = estimated_cost
            provider.quota.ensure_job_allowed(
                estimated_cost,
                priority,
                effective_quota_class,
            )
            bind_request_context = getattr(
                provider,
                "bind_request_context",
                None,
            )
            if callable(bind_request_context):
                bind_request_context(
                    QuotaRequestContext(
                        channel_id=channel.id,
                        collection_job_id=job.id,
                        requesting_user_id=job.requested_by_user_id,
                        batch={
                            "discover_uploads": should_discover_uploads,
                            "refresh_channel_statistics": (should_refresh_channel_statistics),
                            "refresh_video_count": len(selected_refresh_video_ids or []),
                        },
                        quota_class=effective_quota_class,
                    )
                )
            session.commit()
        collect_arguments: dict[str, object] = {
            "youtube_channel_id": channel.youtube_channel_id,
            "uploads_playlist_id": channel.uploads_playlist_id,
            "cursor": channel.collector_cursor,
            "refresh_video_ids": selected_refresh_video_ids,
        }
        boundary_video_id = cursor_boundary_video_id(channel.collector_cursor)
        missing_boundary_published_at: datetime | None = None
        if boundary_video_id is not None:
            cursor_boundary = session.scalar(
                select(Video).where(
                    Video.channel_id == channel.id,
                    Video.youtube_video_id == boundary_video_id,
                )
            )
            if cursor_boundary is not None and cursor_boundary.availability_status in {
                AvailabilityStatus.UNAVAILABLE,
                AvailabilityStatus.DELETED,
                AvailabilityStatus.PRIVATE,
            }:
                missing_boundary_published_at = cursor_boundary.published_at
        collect_parameters = inspect.signature(provider.collect).parameters
        accepts_collection_scope = any(
            parameter.kind == inspect.Parameter.VAR_KEYWORD
            for parameter in collect_parameters.values()
        )
        if accepts_collection_scope or "discover_uploads" in collect_parameters:
            collect_arguments["discover_uploads"] = should_discover_uploads
        if accepts_collection_scope or "refresh_channel_statistics" in collect_parameters:
            collect_arguments["refresh_channel_statistics"] = should_refresh_channel_statistics
        if accepts_collection_scope or "channel_context" in collect_parameters:
            collect_arguments["channel_context"] = channel_context
        if accepts_collection_scope or "initial_lookback_hours" in collect_parameters:
            collect_arguments["initial_lookback_hours"] = initial_lookback_hours
        if accepts_collection_scope or "missing_boundary_published_at" in collect_parameters:
            collect_arguments["missing_boundary_published_at"] = missing_boundary_published_at
        batch = await _await_with_lock_renewal(
            provider.collect(**collect_arguments),  # type: ignore[arg-type]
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
            if (
                isinstance(exc, AppError)
                and exc.code
                in {
                    "job_deferred_for_quota",
                    "youtube_quota_exhausted",
                    "youtube_circuit_open",
                }
            )
            else JobStatus.FAILED
        )
        job.finished_at = utcnow()
        job.error_summary = exc.message if isinstance(exc, AppError) else type(exc).__name__
        session.commit()
        raise
    finally:
        _release_channel_lock(lock_handle, session=session)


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
