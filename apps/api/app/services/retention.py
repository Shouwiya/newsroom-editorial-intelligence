from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import Database
from app.enums import (
    EventState,
    EventTypeSource,
    FreshnessStatus,
    JobStatus,
    Provenance,
    VideoType,
)
from app.metrics import ensure_utc
from app.models import (
    Alert,
    AppSetting,
    Channel,
    ChannelStatisticSnapshot,
    CollectionJob,
    DerivedVideoMetric,
    OAuthCredential,
    Organization,
    OwnedAnalyticsSnapshot,
    Recommendation,
    RecommendationOutcome,
    Report,
    ReviewItem,
    ReviewItemHistory,
    ServiceHeartbeat,
    ThumbnailAnalysis,
    Topic,
    Video,
    VideoPlaylistMembership,
    VideoProgramMatch,
    VideoProgramMatchHistory,
    VideoStatisticSnapshot,
    VideoTopic,
    VideoUploadClassification,
    VideoUploadClassificationHistory,
)
from app.services.leases import acquire_lease, release_lease

RETENTION_CONFIRMATION = "ENFORCE-YOUTUBE-RETENTION"
RETENTION_LEASE_KEY = "retention:youtube-data"
RETENTION_HEARTBEAT = "retention"
YOUTUBE_OAUTH_PROVIDER = "youtube_owned_analytics"
PUBLIC_IMPORT_CLASSIFICATION = "public_youtube_api_copy"
PUBLIC_VIDEO_REDACTED_TITLE = "[YouTube metadata expired]"
PUBLIC_CHANNEL_REDACTED_NAME = "[YouTube channel metadata expired]"
AUTOMATIC_REVIEW_SOURCES = frozenset({"deterministic_evidence"})
MANUAL_DECISION_METHODS = frozenset({"manual_correction", "admin_confirmed"})

_YOUTUBE_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YOUTUBE_CHANNEL_ID = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
_REPORT_TIMESTAMP_KEYS = frozenset(
    {
        "collection_timestamp",
        "last_refreshed_at",
        "observed_at",
        "last_updated",
        "last_successfully_refreshed_at",
        "oldest_channel_refresh",
    }
)


class YouTubeDataClass(StrEnum):
    PUBLIC_API = "public_youtube_api_data"
    INDEPENDENT_USER = "independent_newsroom_user_data"
    AUTHORIZED = "authorized_youtube_analytics_data"
    DERIVED = "internally_generated_derived_data"


@dataclass(frozen=True, slots=True)
class RetentionPolicy:
    public_statistics_days: int
    owned_statistics_days: int
    metadata_days: int


@dataclass(frozen=True, slots=True)
class RetentionResult:
    mode: str
    scope: str
    observed_at: str
    affected_counts: dict[str, int]
    policies: dict[str, dict[str, int]]
    warnings: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _validated_override(
    value: Any,
    *,
    fallback: int,
    minimum: int,
    maximum: int,
) -> int:
    """Accept only settings values that satisfy the API's validated bounds."""
    if isinstance(value, bool) or not isinstance(value, int):
        return fallback
    if value < minimum or value > maximum:
        return fallback
    return int(value)


def resolve_retention_policy(
    values: Mapping[str, Any],
    settings: Settings,
) -> RetentionPolicy:
    """Resolve tenant overrides without trusting historical or direct DB writes."""
    return RetentionPolicy(
        public_statistics_days=_validated_override(
            values.get("public_statistics_retention_days"),
            fallback=settings.public_statistics_retention_days,
            minimum=1,
            maximum=30,
        ),
        owned_statistics_days=_validated_override(
            values.get("owned_statistics_retention_days"),
            fallback=settings.owned_statistics_retention_days,
            minimum=30,
            maximum=3650,
        ),
        metadata_days=_validated_override(
            values.get("metadata_retention_days"),
            fallback=settings.metadata_retention_days,
            minimum=1,
            maximum=30,
        ),
    )


def manual_import_source_audit(source_row: int) -> dict[str, Any]:
    """Mark copied YouTube import data explicitly instead of trusting MANUAL provenance."""
    return {
        "manual_import": True,
        "source_row": source_row,
        "retention_data_class": PUBLIC_IMPORT_CLASSIFICATION,
    }


def classify_video_data(video: Video) -> YouTubeDataClass:
    if video.provenance == Provenance.YOUTUBE_PUBLIC:
        return YouTubeDataClass.PUBLIC_API
    if video.provenance == Provenance.GNN_AUTHORIZED:
        return YouTubeDataClass.AUTHORIZED
    if video.provenance == Provenance.DERIVED:
        return YouTubeDataClass.DERIVED
    audit = video.source_audit if isinstance(video.source_audit, dict) else {}
    if (
        audit.get("retention_data_class") == PUBLIC_IMPORT_CLASSIFICATION
        or audit.get("manual_import") is True
        or (
            video.provenance == Provenance.MANUAL
            and _YOUTUBE_VIDEO_ID.fullmatch(video.youtube_video_id) is not None
        )
    ):
        return YouTubeDataClass.PUBLIC_API
    return YouTubeDataClass.INDEPENDENT_USER


def classify_channel_data(
    channel: Channel,
    *,
    contains_public_import: bool = False,
) -> YouTubeDataClass:
    if channel.provenance == Provenance.YOUTUBE_PUBLIC:
        return YouTubeDataClass.PUBLIC_API
    if channel.provenance == Provenance.GNN_AUTHORIZED:
        return YouTubeDataClass.AUTHORIZED
    if channel.provenance == Provenance.DERIVED:
        return YouTubeDataClass.DERIVED
    if contains_public_import or (
        channel.provenance == Provenance.MANUAL
        and _YOUTUBE_CHANNEL_ID.fullmatch(channel.youtube_channel_id) is not None
    ):
        return YouTubeDataClass.PUBLIC_API
    return YouTubeDataClass.INDEPENDENT_USER


def _settings_values(session: Session, organization_id: str) -> dict[str, Any]:
    rows = session.scalars(
        select(AppSetting).where(
            AppSetting.organization_id == organization_id,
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
    return {row.key: row.value for row in rows}


def _increment(counts: defaultdict[str, int], key: str, amount: int = 1) -> None:
    counts[key] += amount


def _delete_rows(
    session: Session,
    rows: Iterable[Any],
    *,
    counts: defaultdict[str, int],
    key: str,
    dry_run: bool,
) -> None:
    materialized = list(rows)
    _increment(counts, key, len(materialized))
    if not dry_run:
        for row in materialized:
            session.delete(row)


def _parse_report_datetime(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return ensure_utc(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except ValueError:
        return None


def _walk_json(value: object) -> Iterable[tuple[str | None, object]]:
    if isinstance(value, dict):
        for key, item in value.items():
            yield str(key), item
            yield from _walk_json(item)
    elif isinstance(value, list):
        for item in value:
            yield None, item
            yield from _walk_json(item)


def _contains_youtube_source(value: object) -> bool:
    for key, item in _walk_json(value):
        if key in {"youtube_video_id", "youtube_channel_id", "youtube_url"} and item:
            return True
        if isinstance(item, str) and (
            item
            in {
                Provenance.YOUTUBE_PUBLIC.value,
                Provenance.GNN_AUTHORIZED.value,
                PUBLIC_IMPORT_CLASSIFICATION,
            }
            or "youtube.com/" in item.lower()
            or "youtu.be/" in item.lower()
        ):
            return True
    return False


def _contains_authorized_source(value: object) -> bool:
    owned_keys = {
        "owned_analytics",
        "impressions",
        "impression_click_through_rate",
        "watch_time_minutes",
        "average_view_duration_seconds",
        "average_percentage_viewed",
    }
    for key, item in _walk_json(value):
        if key in owned_keys:
            return True
        if item == Provenance.GNN_AUTHORIZED.value:
            return True
    return False


def _contains_identifier(value: object, identifiers: set[str]) -> bool:
    if not identifiers:
        return False
    for _, item in _walk_json(value):
        if not isinstance(item, str):
            continue
        if item in identifiers or any(identifier in item for identifier in identifiers):
            return True
    return False


def _contains_expired_timestamp(value: object, cutoff: datetime) -> bool:
    for key, item in _walk_json(value):
        if key not in _REPORT_TIMESTAMP_KEYS:
            continue
        observed = _parse_report_datetime(item)
        if observed is not None and observed < cutoff:
            return True
    return False


def _report_artifact_references(report: Report) -> set[str]:
    references = {value for value in (report.html_location, report.pdf_location) if value}
    artifacts = report.content.get("artifacts") if isinstance(report.content, dict) else None
    if isinstance(artifacts, dict):
        references.update(
            value
            for key, value in artifacts.items()
            if key in {"html", "csv", "pdf"} and isinstance(value, str)
        )
    return references


def _owned_artifact_path(
    value: str,
    *,
    report: Report,
    settings: Settings,
) -> Path | None:
    if not settings.report_storage_path:
        return None
    root = Path(settings.report_storage_path).expanduser().resolve()
    candidate = Path(value).expanduser().resolve()
    try:
        relative = candidate.relative_to(root)
    except ValueError:
        return None
    expected_prefix = (report.organization_id, report.id)
    if len(relative.parts) != 3 or tuple(relative.parts[:2]) != expected_prefix:
        return None
    if relative.name not in {"report.html", "evidence.csv", "report.pdf"}:
        return None
    return candidate


def _redact_report(
    report: Report,
    *,
    settings: Settings,
    reason: str,
    now: datetime,
    counts: defaultdict[str, int],
    warnings: list[str],
    dry_run: bool,
) -> None:
    references = _report_artifact_references(report)
    for value in references:
        path = _owned_artifact_path(value, report=report, settings=settings)
        if path is None:
            _increment(counts, "artifact_files_unmanaged")
            warnings.append(
                "A report artifact reference was outside its configured owned storage path; "
                "the database reference was redacted but the external copy requires "
                "operator cleanup."
            )
            continue
        if path.is_file():
            _increment(counts, "artifact_files_deleted")
            if not dry_run:
                path.unlink()
        else:
            _increment(counts, "artifact_files_missing")
    _increment(counts, "reports_redacted")
    if dry_run:
        return
    report.html_location = None
    report.pdf_location = None
    report.html_content = (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<title>Report data expired</title></head><body>"
        "<h1>Report data expired</h1><p>The stored YouTube data in this report was "
        "removed by the retention policy.</p></body></html>"
    )
    report.content = {
        "retention": {
            "status": "redacted",
            "reason": reason,
            "redacted_at": now.isoformat(),
        }
    }
    report.data_freshness = {
        "state": "expired",
        "message": "Stored YouTube report data was removed by retention policy.",
        "redacted_at": now.isoformat(),
    }


def _redact_public_video(video: Video, *, policy: RetentionPolicy, now: datetime) -> None:
    preserve_admin_confirmation = video.event_type_source == EventTypeSource.ADMIN_CONFIRMED
    video.title = PUBLIC_VIDEO_REDACTED_TITLE
    video.description = ""
    video.tags = []
    video.category_id = None
    video.category_label = None
    video.published_at = ensure_utc(video.first_discovered_at)
    video.duration_seconds = None
    video.thumbnails = {}
    if not preserve_admin_confirmation:
        video.video_type = VideoType.STANDARD
        video.event_type_source = EventTypeSource.UNCONFIRMED
        video.event_type_review_required = False
        video.event_type_established_at = None
        video.event_type_confirmed_by_id = None
        video.event_type_confirmed_at = None
        video.event_type_confirmation_note = None
    video.live_status = None
    video.event_state = EventState.NOT_APPLICABLE
    video.language = None
    video.source_audit = {
        "retention_action": "public_metadata_redacted",
        "retention_data_class": PUBLIC_IMPORT_CLASSIFICATION,
        "redacted_at": now.isoformat(),
        "retention_days": policy.metadata_days,
    }
    video.metadata_hash = hashlib.sha256(
        f"metadata-redacted:{video.youtube_video_id}:{now.isoformat()}".encode()
    ).hexdigest()
    video.compliance_refresh_due_at = now


def _redact_public_channel(channel: Channel) -> None:
    channel.name = PUBLIC_CHANNEL_REDACTED_NAME
    channel.handle = None
    channel.thumbnail_url = None
    channel.description = None
    channel.uploads_playlist_id = None
    channel.country = None
    channel.default_language = None
    channel.collector_cursor = None
    channel.freshness_status = FreshnessStatus.STALE


def _terminal_public_job(job: CollectionJob, cutoff: datetime) -> bool:
    if job.status not in {JobStatus.SUCCEEDED, JobStatus.FAILED, JobStatus.DEAD_LETTER}:
        return False
    finished = job.finished_at or job.updated_at
    if ensure_utc(finished) >= cutoff:
        return False
    result = job.result if isinstance(job.result, dict) else {}
    return result.get("provenance") == Provenance.YOUTUBE_PUBLIC.value or result.get(
        "provider"
    ) in {"youtube_official", "manual_import"}


def _redact_linked_derived_records(
    session: Session,
    *,
    organization_id: str,
    expired_video_ids: set[str],
    metadata_cutoff: datetime,
    now: datetime,
    counts: defaultdict[str, int],
    dry_run: bool,
) -> None:
    if not expired_video_ids:
        return
    match_history = session.scalars(
        select(VideoProgramMatchHistory).where(
            VideoProgramMatchHistory.video_id.in_(expired_video_ids)
        )
    ).all()
    automatic_match_history = [
        row for row in match_history if row.method not in MANUAL_DECISION_METHODS
    ]
    manual_match_history = [
        row for row in match_history if row.method in MANUAL_DECISION_METHODS and row.evidence
    ]
    _delete_rows(
        session,
        automatic_match_history,
        counts=counts,
        key="automatic_program_history_deleted",
        dry_run=dry_run,
    )
    _increment(counts, "manual_program_evidence_redacted", len(manual_match_history))
    if not dry_run:
        for history_row in manual_match_history:
            history_row.evidence = {
                "retention_action": "source_metadata_expired",
                "redacted_at": now.isoformat(),
            }

    matches = session.scalars(
        select(VideoProgramMatch).where(VideoProgramMatch.video_id.in_(expired_video_ids))
    ).all()
    automatic_matches = [row for row in matches if row.method not in MANUAL_DECISION_METHODS]
    manual_matches = [
        row for row in matches if row.method in MANUAL_DECISION_METHODS and row.evidence
    ]
    _delete_rows(
        session,
        automatic_matches,
        counts=counts,
        key="automatic_program_matches_deleted",
        dry_run=dry_run,
    )
    _increment(counts, "manual_program_evidence_redacted", len(manual_matches))
    if not dry_run:
        for match_row in manual_matches:
            match_row.evidence = {
                "retention_action": "source_metadata_expired",
                "redacted_at": now.isoformat(),
            }

    classification_history = session.scalars(
        select(VideoUploadClassificationHistory).where(
            VideoUploadClassificationHistory.video_id.in_(expired_video_ids)
        )
    ).all()
    automatic_classification_history = [
        row for row in classification_history if row.method not in MANUAL_DECISION_METHODS
    ]
    manual_classification_history = [
        row
        for row in classification_history
        if row.method in MANUAL_DECISION_METHODS and row.evidence
    ]
    _delete_rows(
        session,
        automatic_classification_history,
        counts=counts,
        key="automatic_classification_history_deleted",
        dry_run=dry_run,
    )
    _increment(
        counts,
        "manual_classification_evidence_redacted",
        len(manual_classification_history),
    )
    if not dry_run:
        for classification_history_row in manual_classification_history:
            classification_history_row.evidence = {
                "retention_action": "source_metadata_expired",
                "redacted_at": now.isoformat(),
            }

    classifications = session.scalars(
        select(VideoUploadClassification).where(
            VideoUploadClassification.video_id.in_(expired_video_ids)
        )
    ).all()
    automatic_classifications = [
        row for row in classifications if row.method not in MANUAL_DECISION_METHODS
    ]
    manual_classifications = [
        row for row in classifications if row.method in MANUAL_DECISION_METHODS and row.evidence
    ]
    _delete_rows(
        session,
        automatic_classifications,
        counts=counts,
        key="automatic_classifications_deleted",
        dry_run=dry_run,
    )
    _increment(
        counts,
        "manual_classification_evidence_redacted",
        len(manual_classifications),
    )
    if not dry_run:
        for classification_row in manual_classifications:
            classification_row.evidence = {
                "retention_action": "source_metadata_expired",
                "redacted_at": now.isoformat(),
            }

    automatic_review_items = session.scalars(
        select(ReviewItem).where(
            ReviewItem.organization_id == organization_id,
            ReviewItem.video_id.in_(expired_video_ids),
            ReviewItem.source.in_(AUTOMATIC_REVIEW_SOURCES),
        )
    ).all()
    review_ids = {row.id for row in automatic_review_items}
    review_history = (
        session.scalars(
            select(ReviewItemHistory).where(ReviewItemHistory.review_item_id.in_(review_ids))
        ).all()
        if review_ids
        else []
    )
    _delete_rows(
        session,
        review_history,
        counts=counts,
        key="automatic_review_history_deleted",
        dry_run=dry_run,
    )
    _delete_rows(
        session,
        automatic_review_items,
        counts=counts,
        key="automatic_review_items_deleted",
        dry_run=dry_run,
    )

    all_topic_links = session.scalars(select(VideoTopic)).all()
    automatic_topic_links = [
        row
        for row in all_topic_links
        if row.video_id in expired_video_ids
        and row.tag_origin == "gnn_derived"
        and not row.editorially_confirmed
    ]
    automatic_link_ids = {row.id for row in automatic_topic_links}
    candidate_topic_ids = {row.topic_id for row in automatic_topic_links}
    remaining_topic_ids = {
        row.topic_id for row in all_topic_links if row.id not in automatic_link_ids
    }
    orphan_topic_ids = candidate_topic_ids - remaining_topic_ids
    orphan_topics = (
        session.scalars(select(Topic).where(Topic.id.in_(orphan_topic_ids))).all()
        if orphan_topic_ids
        else []
    )
    _delete_rows(
        session,
        automatic_topic_links,
        counts=counts,
        key="automatic_topic_links_deleted",
        dry_run=dry_run,
    )
    _delete_rows(
        session,
        orphan_topics,
        counts=counts,
        key="orphan_automatic_topics_deleted",
        dry_run=dry_run,
    )

    recommendations = session.scalars(
        select(Recommendation).where(
            Recommendation.organization_id == organization_id,
            Recommendation.linked_video_id.in_(expired_video_ids),
        )
    ).all()
    _increment(counts, "recommendations_redacted", len(recommendations))
    recommendation_ids = {row.id for row in recommendations}
    outcomes = (
        session.scalars(
            select(RecommendationOutcome).where(
                RecommendationOutcome.recommendation_id.in_(recommendation_ids)
            )
        ).all()
        if recommendation_ids
        else []
    )
    _increment(counts, "recommendation_outcomes_redacted", len(outcomes))
    alerts = session.scalars(
        select(Alert).where(
            Alert.organization_id == organization_id,
            Alert.video_id.in_(expired_video_ids),
        )
    ).all()
    _increment(counts, "alerts_redacted", len(alerts))
    if not dry_run:
        tombstone = {"retention_action": "source_metadata_expired", "redacted_at": now.isoformat()}
        for recommendation in recommendations:
            recommendation.evidence = tombstone
            recommendation.suggested_titles = []
            recommendation.thumbnail_direction = ""
            recommendation.format_recommendation = "source_data_expired"
            recommendation.suggested_publication_window = ""
            recommendation.expected_range = ""
        for outcome in outcomes:
            outcome.outcomes_by_window = {}
            outcome.expected_vs_actual = {}
        for alert in alerts:
            alert.evidence = tombstone
            alert.trigger_value = "Source data expired"
            alert.recommended_action = "No action; source data expired."


def enforce_youtube_retention(
    session: Session,
    settings: Settings,
    *,
    now: datetime | None = None,
    dry_run: bool = True,
    organization_id: str | None = None,
) -> RetentionResult:
    """Plan or enforce all in-application YouTube retention in one transaction scope."""
    observed_at = ensure_utc(now or datetime.now(UTC))
    counts: defaultdict[str, int] = defaultdict(int)
    warnings: list[str] = []
    statement = select(Organization).order_by(Organization.id)
    if organization_id is not None:
        statement = statement.where(Organization.id == organization_id)
    organizations = list(session.scalars(statement).all())
    policies: dict[str, dict[str, int]] = {}

    for organization in organizations:
        policy = resolve_retention_policy(
            _settings_values(session, organization.id),
            settings,
        )
        policies[organization.id] = asdict(policy)
        public_cutoff = observed_at - timedelta(days=policy.public_statistics_days)
        metadata_cutoff = observed_at - timedelta(days=policy.metadata_days)
        authorized_cutoff = observed_at - timedelta(days=policy.owned_statistics_days)

        channels = list(
            session.scalars(select(Channel).where(Channel.organization_id == organization.id)).all()
        )
        channel_ids = {channel.id for channel in channels}
        videos = (
            list(session.scalars(select(Video).where(Video.channel_id.in_(channel_ids))).all())
            if channel_ids
            else []
        )
        public_videos = [
            video for video in videos if classify_video_data(video) == YouTubeDataClass.PUBLIC_API
        ]
        public_video_ids = {video.id for video in public_videos}
        public_import_channel_ids = {video.channel_id for video in public_videos}
        public_channels = [
            channel
            for channel in channels
            if classify_channel_data(
                channel,
                contains_public_import=channel.id in public_import_channel_ids,
            )
            == YouTubeDataClass.PUBLIC_API
        ]
        public_channel_ids = {channel.id for channel in public_channels}

        video_snapshots = (
            list(
                session.scalars(
                    select(VideoStatisticSnapshot).where(
                        VideoStatisticSnapshot.video_id.in_(public_video_ids)
                    )
                ).all()
            )
            if public_video_ids
            else []
        )
        stale_public_video_snapshots = [
            row
            for row in video_snapshots
            if ensure_utc(row.observed_at) < public_cutoff
            and row.source in {Provenance.YOUTUBE_PUBLIC, Provenance.MANUAL}
        ]
        _delete_rows(
            session,
            stale_public_video_snapshots,
            counts=counts,
            key="public_video_snapshots_deleted",
            dry_run=dry_run,
        )

        channel_snapshots = (
            list(
                session.scalars(
                    select(ChannelStatisticSnapshot).where(
                        ChannelStatisticSnapshot.channel_id.in_(public_channel_ids)
                    )
                ).all()
            )
            if public_channel_ids
            else []
        )
        stale_public_channel_snapshots = [
            row
            for row in channel_snapshots
            if ensure_utc(row.observed_at) < public_cutoff
            and row.source in {Provenance.YOUTUBE_PUBLIC, Provenance.MANUAL}
        ]
        _delete_rows(
            session,
            stale_public_channel_snapshots,
            counts=counts,
            key="public_channel_snapshots_deleted",
            dry_run=dry_run,
        )

        all_video_snapshots = (
            session.scalars(
                select(VideoStatisticSnapshot).where(
                    VideoStatisticSnapshot.video_id.in_({video.id for video in videos}),
                    VideoStatisticSnapshot.source == Provenance.GNN_AUTHORIZED,
                    VideoStatisticSnapshot.observed_at < authorized_cutoff,
                )
            ).all()
            if videos
            else []
        )
        all_channel_snapshots = (
            session.scalars(
                select(ChannelStatisticSnapshot).where(
                    ChannelStatisticSnapshot.channel_id.in_(channel_ids),
                    ChannelStatisticSnapshot.source == Provenance.GNN_AUTHORIZED,
                    ChannelStatisticSnapshot.observed_at < authorized_cutoff,
                )
            ).all()
            if channel_ids
            else []
        )
        owned_snapshots = session.scalars(
            select(OwnedAnalyticsSnapshot).where(
                OwnedAnalyticsSnapshot.organization_id == organization.id,
                OwnedAnalyticsSnapshot.observed_at < authorized_cutoff,
            )
        ).all()
        _delete_rows(
            session,
            [*all_video_snapshots, *all_channel_snapshots, *owned_snapshots],
            counts=counts,
            key="authorized_snapshots_deleted",
            dry_run=dry_run,
        )

        expired_videos = [
            video
            for video in public_videos
            if ensure_utc(video.last_metadata_refresh_at or video.first_discovered_at)
            < metadata_cutoff
            and video.title != PUBLIC_VIDEO_REDACTED_TITLE
        ]
        expired_video_ids = {video.id for video in expired_videos}
        expired_identifiers = expired_video_ids | {
            video.youtube_video_id for video in expired_videos
        }
        _increment(counts, "public_video_metadata_redacted", len(expired_videos))
        if not dry_run:
            for video in expired_videos:
                _redact_public_video(video, policy=policy, now=observed_at)
            expired_video_channel_ids = {video.channel_id for video in expired_videos}
            for channel in channels:
                if channel.id in expired_video_channel_ids:
                    channel.freshness_status = FreshnessStatus.STALE

        expired_channels = [
            channel
            for channel in public_channels
            if ensure_utc(channel.last_successfully_refreshed_at or channel.first_seen_at)
            < metadata_cutoff
            and (
                channel.name != PUBLIC_CHANNEL_REDACTED_NAME
                or channel.uploads_playlist_id is not None
                or channel.collector_cursor is not None
                or any(
                    value is not None
                    for value in (
                        channel.handle,
                        channel.thumbnail_url,
                        channel.description,
                        channel.country,
                        channel.default_language,
                    )
                )
            )
        ]
        expired_channel_ids = {channel.id for channel in expired_channels}
        expired_identifiers.update(expired_channel_ids)
        expired_identifiers.update(channel.youtube_channel_id for channel in expired_channels)
        _increment(counts, "public_channel_metadata_redacted", len(expired_channels))
        if not dry_run:
            for channel in expired_channels:
                _redact_public_channel(channel)

        playlist_rows = (
            session.scalars(
                select(VideoPlaylistMembership).where(
                    VideoPlaylistMembership.video_id.in_(public_video_ids),
                    VideoPlaylistMembership.observed_at < metadata_cutoff,
                )
            ).all()
            if public_video_ids
            else []
        )
        _delete_rows(
            session,
            playlist_rows,
            counts=counts,
            key="playlist_memberships_deleted",
            dry_run=dry_run,
        )
        metrics = (
            session.scalars(
                select(DerivedVideoMetric).where(DerivedVideoMetric.video_id.in_(public_video_ids))
            ).all()
            if public_video_ids
            else []
        )
        expired_metrics = [
            metric
            for metric in metrics
            if ensure_utc(metric.calculated_at) < public_cutoff
            or metric.video_id in expired_video_ids
        ]
        _delete_rows(
            session,
            expired_metrics,
            counts=counts,
            key="derived_metrics_deleted",
            dry_run=dry_run,
        )
        thumbnails = (
            session.scalars(
                select(ThumbnailAnalysis).where(ThumbnailAnalysis.video_id.in_(public_video_ids))
            ).all()
            if public_video_ids
            else []
        )
        expired_thumbnails = [
            thumbnail
            for thumbnail in thumbnails
            if ensure_utc(thumbnail.processed_at) < metadata_cutoff
            or (
                thumbnail.raw_image_retention_expires_at is not None
                and ensure_utc(thumbnail.raw_image_retention_expires_at) < observed_at
            )
        ]
        _delete_rows(
            session,
            expired_thumbnails,
            counts=counts,
            key="thumbnail_analyses_deleted",
            dry_run=dry_run,
        )

        _redact_linked_derived_records(
            session,
            organization_id=organization.id,
            expired_video_ids=expired_video_ids,
            metadata_cutoff=metadata_cutoff,
            now=observed_at,
            counts=counts,
            dry_run=dry_run,
        )

        jobs = session.scalars(
            select(CollectionJob).where(CollectionJob.organization_id == organization.id)
        ).all()
        stale_jobs = [job for job in jobs if _terminal_public_job(job, public_cutoff)]
        _increment(counts, "collection_job_payloads_redacted", len(stale_jobs))
        if not dry_run:
            for job in stale_jobs:
                job.result = {
                    "retention_action": "public_collection_payload_redacted",
                    "redacted_at": observed_at.isoformat(),
                }

        reports = session.scalars(
            select(Report).where(Report.organization_id == organization.id)
        ).all()
        for report in reports:
            payload = {"content": report.content, "freshness": report.data_freshness}
            contains_youtube = _contains_youtube_source(payload)
            contains_authorized = _contains_authorized_source(payload)
            cutoff = (
                authorized_cutoff
                if contains_authorized and not contains_youtube
                else min(
                    public_cutoff,
                    metadata_cutoff,
                )
            )
            should_redact = (
                _contains_identifier(payload, expired_identifiers)
                or (contains_youtube and ensure_utc(report.generated_at) < cutoff)
                or (contains_youtube and _contains_expired_timestamp(payload, cutoff))
            )
            if should_redact:
                _redact_report(
                    report,
                    settings=settings,
                    reason="underlying_youtube_data_expired",
                    now=observed_at,
                    counts=counts,
                    warnings=warnings,
                    dry_run=dry_run,
                )

    counts["public_snapshots_deleted"] = (
        counts["public_video_snapshots_deleted"] + counts["public_channel_snapshots_deleted"]
    )
    counts["owned_snapshots_deleted"] = counts["authorized_snapshots_deleted"]
    counts["public_metadata_redacted"] = (
        counts["public_video_metadata_redacted"] + counts["public_channel_metadata_redacted"]
    )
    return RetentionResult(
        mode="dry-run" if dry_run else "executed",
        scope=organization_id or "all_organizations",
        observed_at=observed_at.isoformat(),
        affected_counts=dict(sorted(counts.items())),
        policies=policies,
        warnings=tuple(dict.fromkeys(warnings)),
    )


def purge_authorized_youtube_data(
    session: Session,
    settings: Settings,
    *,
    organization_id: str,
    authorization_started_at: datetime | None = None,
    redact_ambiguous_reports: bool = False,
    now: datetime | None = None,
    dry_run: bool = False,
) -> RetentionResult:
    """Remove credentials and all in-application data tied to a revoked authorization."""
    observed_at = ensure_utc(now or datetime.now(UTC))
    counts: defaultdict[str, int] = defaultdict(int)
    warnings: list[str] = []
    video_ids = set(
        session.scalars(
            select(Video.id).join(Channel).where(Channel.organization_id == organization_id)
        ).all()
    )
    channel_ids = set(
        session.scalars(select(Channel.id).where(Channel.organization_id == organization_id)).all()
    )
    authorized_rows: list[Any] = list(
        session.scalars(
            select(OwnedAnalyticsSnapshot).where(
                OwnedAnalyticsSnapshot.organization_id == organization_id
            )
        ).all()
    )
    if video_ids:
        authorized_rows.extend(
            session.scalars(
                select(VideoStatisticSnapshot).where(
                    VideoStatisticSnapshot.video_id.in_(video_ids),
                    VideoStatisticSnapshot.source == Provenance.GNN_AUTHORIZED,
                )
            ).all()
        )
    if channel_ids:
        authorized_rows.extend(
            session.scalars(
                select(ChannelStatisticSnapshot).where(
                    ChannelStatisticSnapshot.channel_id.in_(channel_ids),
                    ChannelStatisticSnapshot.source == Provenance.GNN_AUTHORIZED,
                )
            ).all()
        )
    _delete_rows(
        session,
        authorized_rows,
        counts=counts,
        key="authorized_snapshots_deleted",
        dry_run=dry_run,
    )

    credentials = session.scalars(
        select(OAuthCredential).where(
            OAuthCredential.organization_id == organization_id,
            OAuthCredential.provider == YOUTUBE_OAUTH_PROVIDER,
        )
    ).all()
    _delete_rows(
        session,
        credentials,
        counts=counts,
        key="oauth_credentials_deleted",
        dry_run=dry_run,
    )

    reports = session.scalars(select(Report).where(Report.organization_id == organization_id)).all()
    for report in reports:
        payload = {"content": report.content, "freshness": report.data_freshness}
        ambiguous_during_authorization = (
            redact_ambiguous_reports
            and authorization_started_at is not None
            and ensure_utc(report.generated_at) >= ensure_utc(authorization_started_at)
        )
        if _contains_authorized_source(payload) or ambiguous_during_authorization:
            _redact_report(
                report,
                settings=settings,
                reason="youtube_authorization_revoked",
                now=observed_at,
                counts=counts,
                warnings=warnings,
                dry_run=dry_run,
            )

    return RetentionResult(
        mode="dry-run" if dry_run else "executed",
        scope=organization_id,
        observed_at=observed_at.isoformat(),
        affected_counts=dict(sorted(counts.items())),
        policies={},
        warnings=tuple(dict.fromkeys(warnings)),
    )


def run_due_retention_cycle(
    database: Database,
    *,
    settings: Settings,
    owner_token: str,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Run at most once per UTC day under a recoverable database lease."""
    observed_at = ensure_utc(now or datetime.now(UTC))
    owner = owner_token[:160]
    with database.session() as session:
        heartbeat = session.get(ServiceHeartbeat, RETENTION_HEARTBEAT)
        if heartbeat is not None and ensure_utc(heartbeat.observed_at).date() == observed_at.date():
            return {
                "status": "not_due",
                "last_run_at": ensure_utc(heartbeat.observed_at).isoformat(),
            }
        acquired = acquire_lease(
            session,
            lock_key=RETENTION_LEASE_KEY,
            owner_token=owner,
            ttl=timedelta(minutes=15),
            now=observed_at,
            details={"kind": "youtube_data_retention"},
        )
        session.commit()
        if not acquired:
            return {"status": "lease_unavailable"}
        try:
            result = enforce_youtube_retention(
                session,
                settings,
                now=observed_at,
                dry_run=False,
            )
            heartbeat = session.get(ServiceHeartbeat, RETENTION_HEARTBEAT)
            if heartbeat is None:
                heartbeat = ServiceHeartbeat(
                    service_name=RETENTION_HEARTBEAT,
                    observed_at=observed_at,
                    status="healthy",
                    details={},
                )
                session.add(heartbeat)
            heartbeat.observed_at = observed_at
            heartbeat.status = "healthy"
            heartbeat.details = {
                "mode": "database-worker-retention",
                "owner_token": owner,
                "affected_counts": result.affected_counts,
            }
            session.commit()
            return {"status": "executed", **result.as_dict()}
        except Exception:
            session.rollback()
            raise
        finally:
            session.rollback()
            release_lease(
                session,
                lock_key=RETENTION_LEASE_KEY,
                owner_token=owner,
            )
            session.commit()
