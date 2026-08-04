from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.enums import FreshnessStatus, JobStatus, Provenance
from app.metrics import ensure_utc
from app.models import (
    Alert,
    AppSetting,
    AuditLog,
    Channel,
    ChannelStatisticSnapshot,
    CollectionJob,
    DerivedVideoMetric,
    EditorialNote,
    OAuthCredential,
    OperationalLease,
    Organization,
    OwnedAnalyticsSnapshot,
    Program,
    ProgramAlias,
    ProgramSchedule,
    QuotaUsage,
    Recommendation,
    RecommendationOutcome,
    Report,
    ReviewItem,
    ReviewItemHistory,
    ServiceHeartbeat,
    ThumbnailAnalysis,
    Topic,
    User,
    Video,
    VideoPlaylistMembership,
    VideoProgramMatch,
    VideoProgramMatchHistory,
    VideoStatisticSnapshot,
    VideoTopic,
    VideoUploadClassification,
    VideoUploadClassificationHistory,
    YouTubeQuotaRequest,
)

RESET_CONFIRMATION = "RESET-COLLECTION-DATA"
TRANSIENT_SERVICE_NAMES = ("api", "scheduler", "worker")
AUTOMATED_REVIEW_SOURCES = ("deterministic_evidence",)


@dataclass(frozen=True, slots=True)
class CollectionResetPlan:
    planned_at: str
    delete_counts: dict[str, int]
    update_counts: dict[str, int]
    preserved_counts: dict[str, int]
    blockers: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _count(session: Session, model: type[Any], *criteria: Any) -> int:
    statement = select(func.count()).select_from(model)
    if criteria:
        statement = statement.where(*criteria)
    return int(session.scalar(statement) or 0)


def _public_video_ids() -> Any:
    return select(Video.id).where(Video.provenance == Provenance.YOUTUBE_PUBLIC)


def _public_channel_ids() -> Any:
    return select(Channel.id).where(Channel.provenance == Provenance.YOUTUBE_PUBLIC)


def _automated_review_ids() -> Any:
    return select(ReviewItem.id).where(
        ReviewItem.video_id.in_(_public_video_ids()),
        ReviewItem.source.in_(AUTOMATED_REVIEW_SOURCES),
    )


def _auto_topic_ids() -> Any:
    automated_links = select(VideoTopic.topic_id).where(
        VideoTopic.video_id.in_(_public_video_ids()),
        VideoTopic.tag_origin == "gnn_derived",
        VideoTopic.editorially_confirmed.is_(False),
    )
    protected_link = (
        select(VideoTopic.id)
        .where(
            VideoTopic.topic_id == Topic.id,
            or_(
                VideoTopic.tag_origin != "gnn_derived",
                VideoTopic.editorially_confirmed.is_(True),
            ),
        )
        .exists()
    )
    return select(Topic.id).where(
        Topic.id.in_(automated_links),
        ~protected_link,
    )


def _derived_recommendation_ids() -> Any:
    return select(Recommendation.id).where(
        or_(
            Recommendation.linked_video_id.in_(_public_video_ids()),
            Recommendation.topic_id.in_(_auto_topic_ids()),
        )
    )


def build_collection_reset_plan(
    session: Session,
    *,
    now: datetime | None = None,
) -> CollectionResetPlan:
    """Describe the one-time public collection reset without changing data."""
    observed_at = ensure_utc(now or datetime.now(UTC))
    active_lease_count = _count(
        session,
        OperationalLease,
        OperationalLease.expires_at > observed_at,
    )
    running_job_count = _count(
        session,
        CollectionJob,
        CollectionJob.job_type == "collect_channel",
        CollectionJob.status == JobStatus.RUNNING,
    )
    blockers: list[str] = []
    if active_lease_count:
        blockers.append(f"{active_lease_count} unexpired operational lease(s) exist")
    if running_job_count:
        blockers.append(f"{running_job_count} collection job(s) are running")

    delete_counts = {
        "alerts": _count(session, Alert, Alert.video_id.in_(_public_video_ids())),
        "channel_statistic_snapshots": _count(
            session,
            ChannelStatisticSnapshot,
            ChannelStatisticSnapshot.channel_id.in_(_public_channel_ids()),
            ChannelStatisticSnapshot.source == Provenance.YOUTUBE_PUBLIC,
        ),
        "collection_jobs": _count(
            session,
            CollectionJob,
            CollectionJob.job_type == "collect_channel",
        ),
        "derived_video_metrics": _count(
            session, DerivedVideoMetric, DerivedVideoMetric.video_id.in_(_public_video_ids())
        ),
        "owned_analytics_snapshots": _count(
            session,
            OwnedAnalyticsSnapshot,
            OwnedAnalyticsSnapshot.video_id.in_(_public_video_ids()),
        ),
        "recommendation_outcomes": _count(
            session,
            RecommendationOutcome,
            RecommendationOutcome.recommendation_id.in_(_derived_recommendation_ids()),
        ),
        "recommendations": _count(
            session,
            Recommendation,
            Recommendation.id.in_(_derived_recommendation_ids()),
        ),
        "reports": _count(session, Report),
        "review_item_history": _count(
            session,
            ReviewItemHistory,
            ReviewItemHistory.review_item_id.in_(_automated_review_ids()),
        ),
        "review_items": _count(
            session,
            ReviewItem,
            ReviewItem.id.in_(_automated_review_ids()),
        ),
        "service_heartbeats": _count(
            session,
            ServiceHeartbeat,
            ServiceHeartbeat.service_name.in_(TRANSIENT_SERVICE_NAMES),
        ),
        "expired_operational_leases": _count(
            session,
            OperationalLease,
            OperationalLease.expires_at <= observed_at,
        ),
        "thumbnail_analyses": _count(
            session,
            ThumbnailAnalysis,
            ThumbnailAnalysis.video_id.in_(_public_video_ids()),
        ),
        "topics": _count(session, Topic, Topic.id.in_(_auto_topic_ids())),
        "video_playlist_memberships": _count(
            session,
            VideoPlaylistMembership,
            VideoPlaylistMembership.video_id.in_(_public_video_ids()),
        ),
        "video_program_match_history": _count(
            session,
            VideoProgramMatchHistory,
            VideoProgramMatchHistory.video_id.in_(_public_video_ids()),
        ),
        "video_program_matches": _count(
            session,
            VideoProgramMatch,
            VideoProgramMatch.video_id.in_(_public_video_ids()),
        ),
        "video_statistic_snapshots": _count(
            session,
            VideoStatisticSnapshot,
            VideoStatisticSnapshot.video_id.in_(_public_video_ids()),
        ),
        "video_topics": _count(
            session,
            VideoTopic,
            VideoTopic.video_id.in_(_public_video_ids()),
        ),
        "video_upload_classification_history": _count(
            session,
            VideoUploadClassificationHistory,
            VideoUploadClassificationHistory.video_id.in_(_public_video_ids()),
        ),
        "video_upload_classifications": _count(
            session,
            VideoUploadClassification,
            VideoUploadClassification.video_id.in_(_public_video_ids()),
        ),
        "videos": _count(session, Video, Video.provenance == Provenance.YOUTUBE_PUBLIC),
    }
    linked_quota_requests = _count(
        session,
        YouTubeQuotaRequest,
        YouTubeQuotaRequest.collection_job_id.in_(
            select(CollectionJob.id).where(CollectionJob.job_type == "collect_channel")
        ),
    )
    update_counts = {
        "channels_reset_to_never_collected": _count(
            session,
            Channel,
            Channel.provenance == Provenance.YOUTUBE_PUBLIC,
        ),
        "youtube_quota_requests_unlinked_not_deleted": linked_quota_requests,
    }
    preserved_counts = {
        "organizations": _count(session, Organization),
        "users": _count(session, User),
        "channels": _count(session, Channel),
        "programs": _count(session, Program),
        "program_aliases": _count(session, ProgramAlias),
        "program_schedules": _count(session, ProgramSchedule),
        "app_settings": _count(session, AppSetting),
        "oauth_credentials": _count(session, OAuthCredential),
        "audit_logs": _count(session, AuditLog),
        "editorial_notes": _count(session, EditorialNote),
        "quota_usage": _count(session, QuotaUsage),
        "youtube_quota_requests": _count(session, YouTubeQuotaRequest),
    }
    return CollectionResetPlan(
        planned_at=observed_at.isoformat(),
        delete_counts=delete_counts,
        update_counts=update_counts,
        preserved_counts=preserved_counts,
        blockers=tuple(blockers),
    )


def execute_collection_reset(
    session: Session,
    *,
    confirmation: str,
    now: datetime | None = None,
) -> CollectionResetPlan:
    """Reset only public collection-derived rows in one database transaction."""
    if confirmation != RESET_CONFIRMATION:
        raise ValueError(f"Confirmation must exactly equal {RESET_CONFIRMATION}.")
    observed_at = ensure_utc(now or datetime.now(UTC))
    plan = build_collection_reset_plan(session, now=observed_at)
    if plan.blockers:
        raise RuntimeError("Reset blocked: " + "; ".join(plan.blockers))

    session.execute(delete(ReviewItem).where(ReviewItem.id.in_(_automated_review_ids())))
    session.execute(delete(Alert).where(Alert.video_id.in_(_public_video_ids())))
    session.execute(
        delete(Recommendation).where(Recommendation.id.in_(_derived_recommendation_ids()))
    )
    session.execute(delete(Report))
    session.execute(delete(CollectionJob).where(CollectionJob.job_type == "collect_channel"))
    session.execute(
        delete(ChannelStatisticSnapshot).where(
            ChannelStatisticSnapshot.channel_id.in_(_public_channel_ids()),
            ChannelStatisticSnapshot.source == Provenance.YOUTUBE_PUBLIC,
        )
    )
    session.execute(delete(Topic).where(Topic.id.in_(_auto_topic_ids())))
    session.execute(delete(Video).where(Video.provenance == Provenance.YOUTUBE_PUBLIC))
    session.execute(delete(OperationalLease).where(OperationalLease.expires_at <= observed_at))
    session.execute(
        delete(ServiceHeartbeat).where(ServiceHeartbeat.service_name.in_(TRANSIENT_SERVICE_NAMES))
    )
    session.execute(
        update(Channel)
        .where(Channel.provenance == Provenance.YOUTUBE_PUBLIC)
        .values(
            collector_cursor=None,
            last_successfully_refreshed_at=None,
            last_uploads_discovered_at=None,
            last_channel_statistics_refreshed_at=None,
            freshness_status=FreshnessStatus.NEVER_COLLECTED,
        )
    )
    session.flush()
    return plan
