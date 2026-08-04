from __future__ import annotations

import base64
import binascii
import csv
import hashlib
import json
from datetime import UTC, date, datetime, time, timedelta
from io import StringIO
from math import ceil
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import String, and_, case, cast, func, or_, select
from sqlalchemy.orm import aliased, selectinload
from sqlalchemy.sql import Select

from app.api.dependencies import DbSession, RequestSettings, record_audit
from app.enums import (
    AvailabilityStatus,
    EventState,
    EventTypeSource,
    FreshnessStatus,
    JobStatus,
    MomentumStatus,
    Provenance,
    Role,
    VideoFormat,
    VideoType,
)
from app.errors import AppError, NotFoundError
from app.metrics import ensure_utc
from app.models import (
    Channel,
    ChannelStatisticSnapshot,
    CollectionJob,
    DerivedVideoMetric,
    EditorialNote,
    OwnedAnalyticsSnapshot,
    Topic,
    User,
    Video,
    VideoStatisticSnapshot,
    VideoTopic,
)
from app.observation_metrics import Observation, calculate_observation_metrics
from app.presentation import freshness, latest_visible_metric, present_video
from app.schemas import (
    EditorialNoteCreate,
    EditorialNotePublic,
    EditorialNoteUpdate,
    EventClassificationUpdate,
    MetricPublic,
    SnapshotPublic,
)
from app.security import CurrentUser, require_csrf, require_minimum_role
from app.services.collection import organization_live_derivation_allowed
from app.services.review_queue import sync_video_review_items
from app.video_classification import public_video_format

router = APIRouter(prefix="/videos", tags=["videos"])

VideoAge = Literal[
    "0_1h",
    "1_3h",
    "3_6h",
    "6_12h",
    "12_24h",
    "1_3d",
    "3_7d",
    "7d_plus",
    "0_6h",
    "6_24h",
    "24_48h",
    "2_7d",
]
PublishedWindow = Literal["1h", "6h", "12h", "24h", "48h", "7d", "30d", "custom"]
VideoSort = Literal[
    "-published_at",
    "published_at",
    "-recent_velocity",
    "recent_velocity",
    "-acceleration",
    "acceleration",
    "-relative_performance",
    "relative_performance",
    "-momentum",
    "momentum",
    "-views",
    "views",
    "-likes",
    "likes",
    "-comments",
    "comments",
    "-views_gained",
    "views_gained",
    "-recent_pace_15m",
    "recent_pace_15m",
    "-sustained_pace_1h",
    "sustained_pace_1h",
    "-views_gained_6h",
    "views_gained_6h",
    "-views_gained_24h",
    "views_gained_24h",
    "-duration",
    "duration",
    "-freshness",
    "freshness",
]

KARACHI_TIMEZONE = ZoneInfo("Asia/Karachi")
SAFE_DERIVED_PROVENANCE = (Provenance.DEMO, Provenance.MANUAL)
DERIVED_SORTS = frozenset(
    {
        "-recent_velocity",
        "recent_velocity",
        "-acceleration",
        "acceleration",
        "-relative_performance",
        "relative_performance",
        "-momentum",
        "momentum",
    }
)
DERIVED_SORT_UNAVAILABLE_REASON = "Unavailable until advanced derived intelligence is authorized."
VIDEO_CURSOR_MAX_AGE = timedelta(hours=24)


def _video_query_fingerprint(values: dict[str, Any]) -> str:
    serialized = json.dumps(
        values,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(serialized.encode()).hexdigest()[:24]


def _encode_video_cursor(
    *,
    offset: int,
    snapshot_at: datetime,
    page_size: int,
    fingerprint: str,
) -> str:
    payload = {
        "v": 1,
        "o": offset,
        "a": ensure_utc(snapshot_at).isoformat(),
        "z": page_size,
        "f": fingerprint,
    }
    encoded = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    return base64.urlsafe_b64encode(encoded).decode().rstrip("=")


def _decode_video_cursor(
    cursor: str,
    *,
    expected_page_size: int,
    expected_fingerprint: str,
) -> tuple[int, datetime]:
    try:
        padding = "=" * (-len(cursor) % 4)
        payload = json.loads(base64.urlsafe_b64decode(cursor + padding).decode())
        if (
            not isinstance(payload, dict)
            or payload.get("v") != 1
            or not isinstance(payload.get("o"), int)
            or payload["o"] < 0
            or not isinstance(payload.get("z"), int)
            or not isinstance(payload.get("f"), str)
            or not isinstance(payload.get("a"), str)
        ):
            raise ValueError
        offset = int(payload["o"])
        page_size = int(payload["z"])
        fingerprint = str(payload["f"])
        snapshot_at = ensure_utc(datetime.fromisoformat(str(payload["a"])))
    except (
        ValueError,
        TypeError,
        KeyError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        binascii.Error,
    ) as exc:
        raise AppError("invalid_cursor", "The pagination cursor is invalid.") from exc

    if page_size != expected_page_size:
        raise AppError(
            "pagination_cursor_page_size_mismatch",
            "The page size changed. Restart pagination from page 1.",
            status_code=409,
        )
    if fingerprint != expected_fingerprint:
        raise AppError(
            "pagination_cursor_query_mismatch",
            "The filters or sorting changed. Restart pagination from page 1.",
            status_code=409,
        )
    now = datetime.now(UTC)
    if snapshot_at > now + timedelta(seconds=5):
        raise AppError("invalid_cursor", "The pagination cursor is invalid.")
    if now - snapshot_at > VIDEO_CURSOR_MAX_AGE:
        raise AppError(
            "pagination_cursor_expired",
            "The pagination cursor expired. Restart pagination from page 1.",
            status_code=409,
        )
    if offset % page_size:
        raise AppError("invalid_cursor", "The pagination cursor is invalid.")
    return offset, snapshot_at


def _video_for_org(db: DbSession, organization_id: str, video_id: str) -> Video:
    video = db.scalar(
        select(Video)
        .join(Channel)
        .where(Video.id == video_id, Channel.organization_id == organization_id)
    )
    if video is None:
        raise NotFoundError("Video", video_id)
    return video


def _editorial_note_rows(
    db: DbSession,
    *,
    organization_id: str,
    video_id: str,
    note_id: str | None = None,
) -> list[tuple[EditorialNote, User, User | None]]:
    author = aliased(User)
    action_owner = aliased(User)
    statement = (
        select(EditorialNote, author, action_owner)
        .join(author, author.id == EditorialNote.author_user_id)
        .outerjoin(action_owner, action_owner.id == EditorialNote.action_owner_id)
        .where(
            EditorialNote.organization_id == organization_id,
            EditorialNote.object_type == "video",
            EditorialNote.object_id == video_id,
        )
    )
    if note_id is not None:
        statement = statement.where(EditorialNote.id == note_id)
    rows = db.execute(
        statement.order_by(EditorialNote.created_at.desc(), EditorialNote.id.desc())
    ).all()
    return [(note, note_author, owner) for note, note_author, owner in rows]


def _present_editorial_note(
    note: EditorialNote,
    author: User,
    action_owner: User | None,
) -> dict[str, Any]:
    return {
        "id": note.id,
        "video_id": note.object_id,
        "author": {"id": author.id, "name": author.name},
        "note": note.note,
        "mentioned_user_ids": note.mentioned_user_ids,
        "action_owner": (
            {"id": action_owner.id, "name": action_owner.name} if action_owner is not None else None
        ),
        "deadline": ensure_utc(note.deadline) if note.deadline else None,
        "completed_at": ensure_utc(note.completed_at) if note.completed_at else None,
        "completion_state": "completed" if note.completed_at is not None else "open",
        "created_at": ensure_utc(note.created_at),
        "updated_at": ensure_utc(note.updated_at),
    }


def _validate_note_users(
    db: DbSession,
    *,
    organization_id: str,
    user_ids: set[str],
) -> None:
    if not user_ids:
        return
    valid_user_ids = set(
        db.scalars(
            select(User.id).where(
                User.id.in_(user_ids),
                User.organization_id == organization_id,
                User.is_active.is_(True),
            )
        ).all()
    )
    missing = sorted(user_ids - valid_user_ids)
    if missing:
        raise NotFoundError("User", missing[0])


def _csv_safe(value: Any) -> Any:
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _as_karachi_aware_utc(
    value: str | datetime | None,
    *,
    inclusive_date_end: bool = False,
) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, str):
        raw_value = value.strip()
        try:
            if len(raw_value) == 10:
                parsed_date = date.fromisoformat(raw_value)
                value = datetime.combine(
                    parsed_date,
                    time.max if inclusive_date_end else time.min,
                    tzinfo=KARACHI_TIMEZONE,
                )
            else:
                value = datetime.fromisoformat(raw_value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise AppError(
                "invalid_published_window",
                "Published date bounds must be ISO dates or timestamps.",
                status_code=422,
            ) from exc
    if value.tzinfo is None:
        value = value.replace(tzinfo=KARACHI_TIMEZONE)
    return value.astimezone(UTC)


def _published_window_bounds(
    *,
    window: PublishedWindow | None,
    published_from: str | datetime | None,
    published_to: str | datetime | None,
    as_of: datetime,
) -> tuple[datetime | None, datetime | None]:
    lower = _as_karachi_aware_utc(published_from)
    upper = _as_karachi_aware_utc(published_to, inclusive_date_end=True)
    if window == "custom" and lower is None and upper is None:
        raise AppError(
            "custom_published_window_required",
            "Custom published windows require published_from, published_to, or both.",
            status_code=422,
        )
    if window and window != "custom":
        quantity = int(window[:-1])
        delta = timedelta(days=quantity) if window.endswith("d") else timedelta(hours=quantity)
        now = ensure_utc(as_of).astimezone(KARACHI_TIMEZONE)
        lower = (now - delta).astimezone(UTC)
        upper = now.astimezone(UTC)
    if lower is not None and upper is not None and lower > upper:
        raise AppError(
            "invalid_published_window",
            "published_from must be earlier than or equal to published_to.",
            status_code=422,
        )
    return lower, upper


def _channel_ids(value: str | None) -> list[str]:
    if value is None:
        return []
    identifiers = list(dict.fromkeys(part.strip() for part in value.split(",") if part.strip()))
    if len(identifiers) > 100:
        raise AppError(
            "too_many_channel_filters",
            "At most 100 channels can be selected at once.",
            status_code=422,
        )
    return identifiers


def _video_statement(
    *,
    organization_id: str,
    channel: str | None = None,
    channels: str | None = None,
    availability: AvailabilityStatus | None = None,
    provenance: Provenance | None = None,
    synthetic: bool | None = None,
    q: str | None = None,
    topic: str | None = None,
    video_format: VideoFormat | None = None,
    event_type: VideoType | None = None,
    event_state: EventState | None = None,
    event_type_source: EventTypeSource | None = None,
    event_review_required: bool | None = None,
    age: VideoAge | None = None,
    window: PublishedWindow | None = None,
    published_from: str | datetime | None = None,
    published_to: str | datetime | None = None,
    as_of: datetime | None = None,
    live_topic_derivation_allowed: bool = False,
) -> Select[tuple[Video]]:
    effective_as_of = ensure_utc(as_of or datetime.now(UTC))
    statement = (
        select(Video)
        .join(Channel)
        .where(
            Channel.organization_id == organization_id,
            Video.created_at <= effective_as_of,
        )
    )
    selected_channel_ids = _channel_ids(channels)
    if selected_channel_ids:
        statement = statement.where(Video.channel_id.in_(selected_channel_ids))
    if channel:
        value = channel.strip()
        statement = statement.where(
            or_(
                Video.channel_id == value,
                Channel.youtube_channel_id == value,
                Channel.handle == value,
            )
        )
    if availability:
        statement = statement.where(Video.availability_status == availability)
    if provenance:
        statement = statement.where(Video.provenance == provenance)
    if synthetic is not None:
        statement = statement.where(Video.synthetic == synthetic)
    if q:
        pattern = f"%{q.strip()}%"
        topic_search = (
            select(VideoTopic.id)
            .join(Topic, Topic.id == VideoTopic.topic_id)
            .where(
                VideoTopic.video_id == Video.id,
                or_(
                    Topic.canonical_label.ilike(pattern),
                    cast(Topic.alternate_labels, String).ilike(pattern),
                    cast(Topic.named_entities, String).ilike(pattern),
                ),
            )
            .exists()
        )
        if not live_topic_derivation_allowed:
            topic_search = topic_search.where(Video.provenance.in_(SAFE_DERIVED_PROVENANCE))
        statement = statement.where(
            or_(
                Video.title.ilike(pattern),
                Video.description.ilike(pattern),
                Channel.name.ilike(pattern),
                Channel.handle.ilike(pattern),
                topic_search,
            )
        )
    if topic:
        topic_value = topic.strip()
        topic_match = (
            select(VideoTopic.id)
            .join(Topic, Topic.id == VideoTopic.topic_id)
            .where(
                VideoTopic.video_id == Video.id,
                or_(
                    Topic.id == topic_value,
                    Topic.canonical_label.ilike(f"%{topic_value}%"),
                ),
            )
            .exists()
        )
        if not live_topic_derivation_allowed:
            topic_match = topic_match.where(Video.provenance.in_(SAFE_DERIVED_PROVENANCE))
        statement = statement.where(topic_match)
    if event_type is not None:
        statement = statement.where(Video.video_type == event_type)
    if event_state is not None:
        statement = statement.where(Video.event_state == event_state)
    if event_type_source is not None:
        statement = statement.where(Video.event_type_source == event_type_source)
    if event_review_required is not None:
        statement = statement.where(Video.event_type_review_required == event_review_required)
    if video_format:
        if video_format == VideoFormat.LIVESTREAM:
            statement = statement.where(
                Video.video_type.in_(
                    {
                        VideoType.LIVESTREAM,
                        VideoType.LIVE_EVENT_UNCONFIRMED,
                    }
                )
            )
        elif video_format == VideoFormat.UPCOMING_LIVESTREAM:
            statement = statement.where(
                Video.video_type.in_(
                    {
                        VideoType.LIVESTREAM,
                        VideoType.LIVE_EVENT_UNCONFIRMED,
                    }
                ),
                Video.live_status == "upcoming",
            )
        elif video_format == VideoFormat.LIVE_NOW:
            statement = statement.where(
                Video.video_type.in_(
                    {
                        VideoType.LIVESTREAM,
                        VideoType.LIVE_EVENT_UNCONFIRMED,
                    }
                ),
                Video.live_status == "live",
            )
        elif video_format == VideoFormat.COMPLETED_LIVESTREAM:
            statement = statement.where(
                Video.video_type.in_(
                    {
                        VideoType.LIVESTREAM,
                        VideoType.LIVE_EVENT_UNCONFIRMED,
                    }
                ),
                Video.live_status == "completed",
            )
        elif video_format in {
            VideoFormat.UPCOMING_PREMIERE,
            VideoFormat.PREMIERING_NOW,
            VideoFormat.PREMIERED,
        }:
            premiere_state = {
                VideoFormat.UPCOMING_PREMIERE: "upcoming",
                VideoFormat.PREMIERING_NOW: "live",
                VideoFormat.PREMIERED: "completed",
            }[video_format]
            statement = statement.where(
                Video.video_type == VideoType.PREMIERE,
                Video.live_status == premiere_state,
            )
        elif video_format in {
            VideoFormat.LIVE_EVENT_UNCONFIRMED,
            VideoFormat.UPCOMING_LIVE_EVENT,
            VideoFormat.LIVE_EVENT_NOW,
            VideoFormat.COMPLETED_LIVE_EVENT,
        }:
            statement = statement.where(Video.video_type == VideoType.LIVE_EVENT_UNCONFIRMED)
            unconfirmed_state = {
                VideoFormat.UPCOMING_LIVE_EVENT: "upcoming",
                VideoFormat.LIVE_EVENT_NOW: "live",
                VideoFormat.COMPLETED_LIVE_EVENT: "completed",
            }.get(video_format)
            if unconfirmed_state is not None:
                statement = statement.where(Video.live_status == unconfirmed_state)
        else:
            statement = statement.where(Video.video_type == VideoType(video_format.value))

    now = effective_as_of
    if age == "0_1h":
        statement = statement.where(
            Video.published_at >= now - timedelta(hours=1),
            Video.published_at <= now,
        )
    elif age == "1_3h":
        statement = statement.where(
            Video.published_at >= now - timedelta(hours=3),
            Video.published_at < now - timedelta(hours=1),
        )
    elif age == "3_6h":
        statement = statement.where(
            Video.published_at >= now - timedelta(hours=6),
            Video.published_at < now - timedelta(hours=3),
        )
    elif age == "6_12h":
        statement = statement.where(
            Video.published_at >= now - timedelta(hours=12),
            Video.published_at < now - timedelta(hours=6),
        )
    elif age == "12_24h":
        statement = statement.where(
            Video.published_at >= now - timedelta(hours=24),
            Video.published_at < now - timedelta(hours=12),
        )
    elif age == "1_3d":
        statement = statement.where(
            Video.published_at >= now - timedelta(days=3),
            Video.published_at < now - timedelta(hours=24),
        )
    elif age == "3_7d":
        statement = statement.where(
            Video.published_at >= now - timedelta(days=7),
            Video.published_at < now - timedelta(days=3),
        )
    elif age == "7d_plus":
        statement = statement.where(Video.published_at < now - timedelta(days=7))
    elif age == "0_6h":
        statement = statement.where(
            Video.published_at >= now - timedelta(hours=6),
            Video.published_at <= now,
        )
    elif age == "6_24h":
        statement = statement.where(
            Video.published_at >= now - timedelta(hours=24),
            Video.published_at < now - timedelta(hours=6),
        )
    elif age == "24_48h":
        statement = statement.where(
            Video.published_at >= now - timedelta(hours=48),
            Video.published_at < now - timedelta(hours=24),
        )
    elif age == "2_7d":
        statement = statement.where(
            Video.published_at >= now - timedelta(days=7),
            Video.published_at < now - timedelta(hours=48),
        )
    lower_bound, upper_bound = _published_window_bounds(
        window=window,
        published_from=published_from,
        published_to=published_to,
        as_of=effective_as_of,
    )
    if lower_bound:
        statement = statement.where(Video.published_at >= lower_bound)
    if upper_bound:
        statement = statement.where(Video.published_at <= upper_bound)
    return statement


def _latest_metric_value(
    column: Any,
    *,
    live_youtube_allowed: bool,
    as_of: datetime,
) -> Any:
    statement = select(column).where(
        DerivedVideoMetric.video_id == Video.id,
        DerivedVideoMetric.calculated_at <= as_of,
    )
    if not live_youtube_allowed:
        source = DerivedVideoMetric.explanation["source"].as_string()
        known_sources = tuple(item.value for item in Provenance)
        statement = statement.where(
            or_(
                source.in_(tuple(item.value for item in SAFE_DERIVED_PROVENANCE)),
                and_(
                    Video.provenance.in_(SAFE_DERIVED_PROVENANCE),
                    or_(source.is_(None), source.not_in(known_sources)),
                ),
            )
        )
    return (
        statement.order_by(
            DerivedVideoMetric.calculated_at.desc(),
            DerivedVideoMetric.id.desc(),
        )
        .limit(1)
        .correlate(Video)
        .scalar_subquery()
    )


def _visible_metric_value(
    column: Any,
    *,
    live_youtube_allowed: bool,
    as_of: datetime,
) -> Any:
    return _latest_metric_value(
        column,
        live_youtube_allowed=live_youtube_allowed,
        as_of=as_of,
    )


def _snapshot_value_at_offset(
    column: Any,
    *,
    as_of: datetime,
    offset: int,
) -> Any:
    return (
        select(column)
        .where(
            VideoStatisticSnapshot.video_id == Video.id,
            VideoStatisticSnapshot.source == Video.provenance,
            VideoStatisticSnapshot.validity_status == "valid",
            VideoStatisticSnapshot.observed_at <= as_of,
        )
        .order_by(
            VideoStatisticSnapshot.observed_at.desc(),
            VideoStatisticSnapshot.id.desc(),
        )
        .limit(1)
        .offset(offset)
        .correlate(Video)
        .scalar_subquery()
    )


def _latest_snapshot_value(column: Any, *, as_of: datetime) -> Any:
    return _snapshot_value_at_offset(column, as_of=as_of, offset=0)


def _snapshot_change_value(column: Any, *, as_of: datetime) -> Any:
    latest = _snapshot_value_at_offset(column, as_of=as_of, offset=0)
    previous = _snapshot_value_at_offset(column, as_of=as_of, offset=1)
    return latest - previous


def _subtract_seconds(value: Any, seconds: int, *, dialect_name: str) -> Any:
    if dialect_name == "sqlite":
        return func.datetime(value, f"-{seconds} seconds")
    return value - timedelta(seconds=seconds)


def _rolling_view_metric_value(
    *,
    as_of: datetime,
    dialect_name: str,
    target_seconds: int,
    minimum_seconds: int,
    maximum_deviation_seconds: int,
    rate: bool,
) -> Any:
    latest_at = _snapshot_value_at_offset(
        VideoStatisticSnapshot.observed_at,
        as_of=as_of,
        offset=0,
    )
    latest_views = _snapshot_value_at_offset(
        VideoStatisticSnapshot.view_count,
        as_of=as_of,
        offset=0,
    )
    target_at = _subtract_seconds(latest_at, target_seconds, dialect_name=dialect_name)
    latest_eligible_at = _subtract_seconds(
        latest_at,
        minimum_seconds,
        dialect_name=dialect_name,
    )

    def candidate_at(*, before_target: bool) -> Any:
        comparison = (
            VideoStatisticSnapshot.observed_at <= target_at
            if before_target
            else VideoStatisticSnapshot.observed_at >= target_at
        )
        ordering = (
            VideoStatisticSnapshot.observed_at.desc()
            if before_target
            else VideoStatisticSnapshot.observed_at.asc()
        )
        return (
            select(VideoStatisticSnapshot.observed_at)
            .where(
                VideoStatisticSnapshot.video_id == Video.id,
                VideoStatisticSnapshot.source == Video.provenance,
                VideoStatisticSnapshot.validity_status == "valid",
                VideoStatisticSnapshot.view_count.is_not(None),
                VideoStatisticSnapshot.observed_at <= as_of,
                VideoStatisticSnapshot.observed_at <= latest_eligible_at,
                comparison,
            )
            .order_by(ordering, VideoStatisticSnapshot.id.desc())
            .limit(1)
            .correlate(Video)
            .scalar_subquery()
        )

    before_at = candidate_at(before_target=True)
    after_at = candidate_at(before_target=False)
    if dialect_name == "sqlite":
        before_distance = func.abs(func.julianday(target_at) - func.julianday(before_at))
        after_distance = func.abs(func.julianday(after_at) - func.julianday(target_at))
    else:
        before_distance = func.abs(func.extract("epoch", target_at - before_at))
        after_distance = func.abs(func.extract("epoch", after_at - target_at))
    start_at = case(
        (before_at.is_(None), after_at),
        (after_at.is_(None), before_at),
        (before_distance <= after_distance, before_at),
        else_=after_at,
    )
    start_views = (
        select(VideoStatisticSnapshot.view_count)
        .where(
            VideoStatisticSnapshot.video_id == Video.id,
            VideoStatisticSnapshot.source == Video.provenance,
            VideoStatisticSnapshot.validity_status == "valid",
            VideoStatisticSnapshot.observed_at == start_at,
        )
        .order_by(VideoStatisticSnapshot.id.desc())
        .limit(1)
        .correlate(Video)
        .scalar_subquery()
    )
    if dialect_name == "sqlite":
        elapsed_seconds = (func.julianday(latest_at) - func.julianday(start_at)) * 86_400.0
    else:
        elapsed_seconds = func.extract("epoch", latest_at - start_at)
    change = latest_views - start_views
    value = change / (elapsed_seconds / 3600.0) if rate else change
    lower_bound = max(minimum_seconds, target_seconds - maximum_deviation_seconds)
    upper_bound = target_seconds + maximum_deviation_seconds
    return case(
        (
            and_(
                elapsed_seconds >= lower_bound,
                elapsed_seconds <= upper_bound,
            ),
            value,
        ),
        else_=None,
    )


def _organization_derived_sorts_available(
    db: DbSession,
    *,
    organization_id: str,
    live_youtube_allowed: bool,
    as_of: datetime,
) -> bool:
    if live_youtube_allowed:
        return True
    policy_limited_video_id = db.scalar(
        select(Video.id)
        .join(Channel)
        .where(
            Channel.organization_id == organization_id,
            Video.provenance.not_in(SAFE_DERIVED_PROVENANCE),
            Video.created_at <= as_of,
        )
        .limit(1)
    )
    return policy_limited_video_id is None


def _sort_capabilities(derived_sorts_available: bool) -> dict[str, dict[str, Any]]:
    reason = None if derived_sorts_available else DERIVED_SORT_UNAVAILABLE_REASON
    return {
        sort: {
            "available": derived_sorts_available,
            "reason": reason,
        }
        for sort in sorted(DERIVED_SORTS)
    }


def _organization_collection_status(
    db: DbSession,
    settings: RequestSettings,
    *,
    organization_id: str,
    as_of: datetime,
) -> dict[str, Any]:
    channels = list(
        db.scalars(
            select(Channel).where(
                Channel.organization_id == organization_id,
                Channel.is_active.is_(True),
                Channel.created_at <= as_of,
            )
        ).all()
    )
    channel_ids = [channel.id for channel in channels]
    observed_by_channel: dict[str, datetime] = {}
    if channel_ids:
        observed_by_channel = {
            channel_id: ensure_utc(observed_at)
            for channel_id, observed_at in db.execute(
                select(
                    ChannelStatisticSnapshot.channel_id,
                    func.max(ChannelStatisticSnapshot.observed_at),
                )
                .join(Channel, Channel.id == ChannelStatisticSnapshot.channel_id)
                .where(
                    ChannelStatisticSnapshot.channel_id.in_(channel_ids),
                    ChannelStatisticSnapshot.source == Channel.provenance,
                    ChannelStatisticSnapshot.observed_at <= as_of,
                )
                .group_by(ChannelStatisticSnapshot.channel_id)
            ).all()
            if observed_at is not None
        }

    job_time = func.coalesce(
        CollectionJob.finished_at,
        CollectionJob.updated_at,
        CollectionJob.created_at,
    )
    jobs = list(
        db.scalars(
            select(CollectionJob)
            .where(
                CollectionJob.organization_id == organization_id,
                CollectionJob.job_type == "collect_channel",
                CollectionJob.created_at <= as_of,
                job_time <= as_of,
            )
            .order_by(job_time.desc(), CollectionJob.id.desc())
        ).all()
    )
    latest_job_by_channel: dict[str, CollectionJob] = {}
    for job in jobs:
        if job.channel_id and job.channel_id not in latest_job_by_channel:
            latest_job_by_channel[job.channel_id] = job
    successful_job_times = [
        ensure_utc(job.finished_at)
        for job in jobs
        if job.status == JobStatus.SUCCEEDED and job.finished_at is not None
    ]
    database_collected_at = max(successful_job_times) if successful_job_times else None
    statistics_observed_at = max(observed_by_channel.values()) if observed_by_channel else None

    failed_channel_ids: set[str] = set()
    for channel in channels:
        latest_channel_job = latest_job_by_channel.get(channel.id)
        if channel.freshness_status == FreshnessStatus.DEGRADED or (
            latest_channel_job is not None
            and latest_channel_job.status in {JobStatus.FAILED, JobStatus.DEAD_LETTER}
        ):
            failed_channel_ids.add(channel.id)
    channel_states: list[str] = []
    for channel in channels:
        observed_at = observed_by_channel.get(channel.id)
        if channel.id in failed_channel_ids:
            channel_states.append("collection_failed")
        elif (
            channel.freshness_status in {FreshnessStatus.STALE, FreshnessStatus.NEVER_COLLECTED}
            or observed_at is None
        ):
            channel_states.append("stale")
        else:
            channel_states.append(
                str(
                    freshness(
                        observed_at,
                        channel.collection_frequency_minutes,
                        as_of=as_of,
                        delayed_multiplier=settings.freshness_delayed_multiplier,
                        stale_multiplier=settings.freshness_stale_multiplier,
                    )["state"]
                )
            )

    if "collection_failed" in channel_states:
        state = "collection_failed"
        message = "The latest collection attempt failed for one or more monitored channels."
    elif "stale" in channel_states or not channel_states:
        state = "stale"
        message = "One or more monitored channels are stale or have not been collected."
    elif "delayed" in channel_states:
        state = "delayed"
        message = "One or more monitored channels are past their configured collection time."
    else:
        state = "fresh"
        message = "All monitored channels are within their configured collection schedule."

    age_seconds = (
        max(0, int((as_of - database_collected_at).total_seconds()))
        if database_collected_at
        else None
    )
    return {
        "state": state,
        "label": state.replace("_", " ").title(),
        "database_collected_at": (
            database_collected_at.isoformat() if database_collected_at else None
        ),
        "database_collected_at_local": (
            database_collected_at.astimezone(KARACHI_TIMEZONE).isoformat()
            if database_collected_at
            else None
        ),
        "latest_statistics_observed_at": (
            statistics_observed_at.isoformat() if statistics_observed_at else None
        ),
        "age_seconds": age_seconds,
        "timezone": "Asia/Karachi",
        "message": message,
        "status_tooltip": (
            "Fresh, delayed, and stale use the shared cadence freshness rules scaled "
            "from each channel's configured collection interval. Stored stale health "
            "or no successful observation is stale. Collection failed means the latest "
            "channel job failed."
        ),
        "schedule_basis": {
            "source": "channel.collection_frequency_minutes",
            "configured_intervals_minutes": sorted(
                {channel.collection_frequency_minutes for channel in channels}
            ),
            "active_channel_count": len(channels),
            "failed_channel_count": len(failed_channel_ids),
            "delayed_multiplier": settings.freshness_delayed_multiplier,
            "stale_multiplier": settings.freshness_stale_multiplier,
            "uses_hardcoded_age_thresholds": False,
        },
        "health_path": "/system/health",
        "is_real_time": False,
    }


def _require_sort_available(
    *,
    sort: VideoSort,
    derived_sorts_available: bool,
) -> None:
    if sort not in DERIVED_SORTS or derived_sorts_available:
        return
    raise AppError(
        "derived_sort_unavailable",
        DERIVED_SORT_UNAVAILABLE_REASON,
        status_code=409,
        details={
            "sort": sort,
            "sort_capabilities": _sort_capabilities(derived_sorts_available),
        },
    )


def _momentum_sort_value(*, live_youtube_allowed: bool, as_of: datetime) -> Any:
    status = _visible_metric_value(
        DerivedVideoMetric.momentum_status,
        live_youtube_allowed=live_youtube_allowed,
        as_of=as_of,
    )
    return case(
        (status == MomentumStatus.BREAKOUT, 6),
        (status == MomentumStatus.ACCELERATING, 5),
        (status == MomentumStatus.EMERGING, 4),
        (status == MomentumStatus.STABLE, 3),
        (status == MomentumStatus.SLOWING, 2),
        (status == MomentumStatus.UNDERPERFORMING, 1),
        (status == MomentumStatus.INSUFFICIENT_DATA, 0),
        else_=None,
    )


def _ordered_video_statement(
    statement: Select[tuple[Video]],
    *,
    live_youtube_allowed: bool,
    sort: VideoSort,
    as_of: datetime,
    dialect_name: str,
) -> Select[tuple[Video]]:
    if sort in {"-published_at", "published_at"}:
        published_order = (
            Video.published_at.desc() if sort.startswith("-") else Video.published_at.asc()
        )
        identifier_order = Video.id.desc() if sort.startswith("-") else Video.id.asc()
        return statement.order_by(published_order, identifier_order)
    if sort in {"-recent_velocity", "recent_velocity"}:
        value = _visible_metric_value(
            DerivedVideoMetric.recent_view_velocity,
            live_youtube_allowed=live_youtube_allowed,
            as_of=as_of,
        )
    elif sort in {"-acceleration", "acceleration"}:
        value = _visible_metric_value(
            DerivedVideoMetric.view_acceleration,
            live_youtube_allowed=live_youtube_allowed,
            as_of=as_of,
        )
    elif sort in {"-relative_performance", "relative_performance"}:
        value = _visible_metric_value(
            DerivedVideoMetric.actual_vs_expected_ratio,
            live_youtube_allowed=live_youtube_allowed,
            as_of=as_of,
        )
    elif sort in {"-momentum", "momentum"}:
        value = _momentum_sort_value(
            live_youtube_allowed=live_youtube_allowed,
            as_of=as_of,
        )
    elif sort in {"-views", "views"}:
        value = _latest_snapshot_value(VideoStatisticSnapshot.view_count, as_of=as_of)
    elif sort in {"-likes", "likes"}:
        value = _latest_snapshot_value(VideoStatisticSnapshot.like_count, as_of=as_of)
    elif sort in {"-comments", "comments"}:
        value = _latest_snapshot_value(VideoStatisticSnapshot.comment_count, as_of=as_of)
    elif sort in {"-views_gained", "views_gained"}:
        value = _snapshot_change_value(VideoStatisticSnapshot.view_count, as_of=as_of)
    elif sort in {"-recent_pace_15m", "recent_pace_15m"}:
        value = _rolling_view_metric_value(
            as_of=as_of,
            dialect_name=dialect_name,
            target_seconds=15 * 60,
            minimum_seconds=5 * 60,
            maximum_deviation_seconds=10 * 60,
            rate=True,
        )
    elif sort in {"-sustained_pace_1h", "sustained_pace_1h"}:
        value = _rolling_view_metric_value(
            as_of=as_of,
            dialect_name=dialect_name,
            target_seconds=60 * 60,
            minimum_seconds=30 * 60,
            maximum_deviation_seconds=30 * 60,
            rate=True,
        )
    elif sort in {"-views_gained_6h", "views_gained_6h"}:
        value = _rolling_view_metric_value(
            as_of=as_of,
            dialect_name=dialect_name,
            target_seconds=6 * 60 * 60,
            minimum_seconds=4 * 60 * 60,
            maximum_deviation_seconds=2 * 60 * 60,
            rate=False,
        )
    elif sort in {"-views_gained_24h", "views_gained_24h"}:
        value = _rolling_view_metric_value(
            as_of=as_of,
            dialect_name=dialect_name,
            target_seconds=24 * 60 * 60,
            minimum_seconds=20 * 60 * 60,
            maximum_deviation_seconds=4 * 60 * 60,
            rate=False,
        )
    elif sort in {"-duration", "duration"}:
        value = Video.duration_seconds
    elif sort in {"-freshness", "freshness"}:
        value = _latest_snapshot_value(VideoStatisticSnapshot.observed_at, as_of=as_of)
    else:
        raise AssertionError(f"Unhandled video sort: {sort}")
    value_order = value.desc() if sort.startswith("-") else value.asc()
    return statement.order_by(
        case((value.is_(None), 1), else_=0).asc(),
        value_order,
        Video.published_at.desc(),
        Video.id.desc(),
    )


@router.get("/export.csv", response_class=Response)
def export_videos_csv(
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
    q: str | None = Query(default=None, max_length=200),
    channel: str | None = None,
    channel_id: str | None = None,
    channels: str | None = Query(default=None, max_length=5000),
    topic: str | None = None,
    format: VideoFormat | None = None,
    event_type: VideoType | None = None,
    event_state: EventState | None = None,
    event_type_source: EventTypeSource | None = None,
    event_review_required: bool | None = None,
    momentum: MomentumStatus | None = None,
    age: VideoAge | None = None,
    window: PublishedWindow | None = None,
    sort: VideoSort = "-published_at",
    availability: AvailabilityStatus | None = None,
    provenance: Provenance | None = None,
    synthetic: bool | None = None,
    published_from: str | None = None,
    published_to: str | None = None,
    limit: int = Query(default=10_000, ge=1, le=50_000),
) -> Response:
    as_of = datetime.now(UTC)
    live_youtube_allowed = organization_live_derivation_allowed(
        db,
        organization_id=user.organization_id,
        provenance=Provenance.YOUTUBE_PUBLIC,
        settings=settings,
    )
    derived_sorts_available = _organization_derived_sorts_available(
        db,
        organization_id=user.organization_id,
        live_youtube_allowed=live_youtube_allowed,
        as_of=as_of,
    )
    _require_sort_available(
        sort=sort,
        derived_sorts_available=derived_sorts_available,
    )
    statement = _video_statement(
        organization_id=user.organization_id,
        channel=channel or channel_id,
        channels=channels,
        availability=availability,
        provenance=provenance,
        synthetic=synthetic,
        q=q,
        topic=topic,
        video_format=format,
        event_type=event_type,
        event_state=event_state,
        event_type_source=event_type_source,
        event_review_required=event_review_required,
        age=age,
        window=window,
        published_from=published_from,
        published_to=published_to,
        as_of=as_of,
        live_topic_derivation_allowed=live_youtube_allowed,
    )
    if momentum is not None:
        latest_momentum = _visible_metric_value(
            DerivedVideoMetric.momentum_status,
            live_youtube_allowed=live_youtube_allowed,
            as_of=as_of,
        )
        statement = statement.where(
            or_(latest_momentum == momentum, latest_momentum.is_(None))
            if momentum == MomentumStatus.INSUFFICIENT_DATA
            else latest_momentum == momentum
        )
    statement = _ordered_video_statement(
        statement,
        live_youtube_allowed=live_youtube_allowed,
        sort=sort,
        as_of=as_of,
        dialect_name=db.get_bind().dialect.name,
    )
    videos = (
        db.scalars(statement.options(selectinload(Video.snapshots)).limit(limit)).unique().all()
    )
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        [
            "video_id",
            "youtube_video_id",
            "channel_id",
            "title",
            "published_at_utc",
            "latest_observed_at_utc",
            "views",
            "likes",
            "comments",
            "recent_pace_15m",
            "recent_pace_15m_status",
            "recent_pace_15m_window_seconds",
            "sustained_pace_1h",
            "sustained_pace_1h_status",
            "sustained_pace_1h_window_seconds",
            "views_gained_6h",
            "views_gained_6h_status",
            "views_gained_24h",
            "views_gained_24h_status",
            "views_at_6h",
            "views_at_6h_status",
            "views_at_12h",
            "views_at_12h_status",
            "views_at_24h",
            "views_at_24h_status",
            "views_at_48h",
            "views_at_48h_status",
            "video_age_seconds",
            "video_age_bucket",
            "observation_window_seconds",
            "calculation_basis",
            "format",
            "event_type",
            "event_state",
            "event_type_source",
            "event_type_review_required",
            "event_type_established_at_utc",
            "event_type_confirmed_at_utc",
            "live_status",
            "availability",
            "provenance",
            "synthetic",
        ]
    )
    for video in videos:
        canonical_snapshots = [
            snapshot
            for snapshot in video.snapshots
            if snapshot.source == video.provenance
            and snapshot.validity_status == "valid"
            and ensure_utc(snapshot.observed_at) <= as_of
        ]
        latest = (
            max(
                canonical_snapshots,
                key=lambda item: (ensure_utc(item.observed_at), item.id),
            )
            if canonical_snapshots
            else None
        )
        performance = calculate_observation_metrics(
            [
                Observation(
                    id=snapshot.id,
                    observed_at=snapshot.observed_at,
                    views=snapshot.view_count,
                    likes=snapshot.like_count,
                    comments=snapshot.comment_count,
                )
                for snapshot in canonical_snapshots
            ],
            published_at=video.published_at,
            as_of=as_of,
        )
        metrics = performance["metrics"]
        checkpoints = performance["checkpoints"]
        writer.writerow(
            [
                _csv_safe(video.id),
                _csv_safe(video.youtube_video_id),
                _csv_safe(video.channel_id),
                _csv_safe(video.title),
                ensure_utc(video.published_at).isoformat(),
                ensure_utc(latest.observed_at).isoformat() if latest else None,
                latest.view_count if latest else None,
                latest.like_count if latest else None,
                latest.comment_count if latest else None,
                metrics["recent_pace_15m"]["value"],
                metrics["recent_pace_15m"]["status"],
                metrics["recent_pace_15m"]["actual_seconds"],
                metrics["sustained_pace_1h"]["value"],
                metrics["sustained_pace_1h"]["status"],
                metrics["sustained_pace_1h"]["actual_seconds"],
                metrics["views_gained_6h"]["value"],
                metrics["views_gained_6h"]["status"],
                metrics["views_gained_24h"]["value"],
                metrics["views_gained_24h"]["status"],
                checkpoints["6h"]["value"],
                checkpoints["6h"]["status"],
                checkpoints["12h"]["value"],
                checkpoints["12h"]["status"],
                checkpoints["24h"]["value"],
                checkpoints["24h"]["status"],
                checkpoints["48h"]["value"],
                checkpoints["48h"]["status"],
                performance["video_age_seconds"],
                performance["video_age_bucket"],
                (
                    performance["observation_window"]["seconds"]
                    if performance["observation_window"]
                    else None
                ),
                "Calculated from stored observations; not provided by YouTube.",
                public_video_format(video.video_type, video.live_status).value,
                video.video_type.value,
                video.event_state.value,
                video.event_type_source.value,
                video.event_type_review_required,
                (
                    ensure_utc(video.event_type_established_at).isoformat()
                    if video.event_type_established_at
                    else None
                ),
                (
                    ensure_utc(video.event_type_confirmed_at).isoformat()
                    if video.event_type_confirmed_at
                    else None
                ),
                video.live_status,
                video.availability_status.value,
                video.provenance.value,
                video.synthetic,
            ]
        )
    return Response(
        output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="gnn-videos.csv"'},
    )


@router.get("")
def list_videos(
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
    q: str | None = Query(default=None, max_length=200),
    channel: str | None = None,
    channel_id: str | None = None,
    channels: str | None = Query(default=None, max_length=5000),
    topic: str | None = None,
    format: VideoFormat | None = None,
    event_type: VideoType | None = None,
    event_state: EventState | None = None,
    event_type_source: EventTypeSource | None = None,
    event_review_required: bool | None = None,
    momentum: MomentumStatus | None = None,
    age: VideoAge | None = None,
    window: PublishedWindow | None = None,
    sort: VideoSort = "-published_at",
    availability: AvailabilityStatus | None = None,
    provenance: Provenance | None = None,
    synthetic: bool | None = None,
    search: str | None = Query(default=None, max_length=200),
    published_from: str | None = None,
    published_to: str | None = None,
    cursor: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    query_fingerprint = _video_query_fingerprint(
        {
            "q": q or search,
            "channel": channel or channel_id,
            "channels": sorted(_channel_ids(channels)),
            "topic": topic,
            "format": format,
            "event_type": event_type,
            "event_state": event_state,
            "event_type_source": event_type_source,
            "event_review_required": event_review_required,
            "momentum": momentum,
            "age": age,
            "window": window,
            "sort": sort,
            "availability": availability,
            "provenance": provenance,
            "synthetic": synthetic,
            "published_from": published_from,
            "published_to": published_to,
        }
    )
    if cursor:
        offset, as_of = _decode_video_cursor(
            cursor,
            expected_page_size=limit,
            expected_fingerprint=query_fingerprint,
        )
    else:
        offset, as_of = 0, datetime.now(UTC)

    live_youtube_allowed = organization_live_derivation_allowed(
        db,
        organization_id=user.organization_id,
        provenance=Provenance.YOUTUBE_PUBLIC,
        settings=settings,
    )
    derived_sorts_available = _organization_derived_sorts_available(
        db,
        organization_id=user.organization_id,
        live_youtube_allowed=live_youtube_allowed,
        as_of=as_of,
    )
    _require_sort_available(
        sort=sort,
        derived_sorts_available=derived_sorts_available,
    )
    statement = _video_statement(
        organization_id=user.organization_id,
        channel=channel or channel_id,
        channels=channels,
        availability=availability,
        provenance=provenance,
        synthetic=synthetic,
        q=q or search,
        topic=topic,
        video_format=format,
        event_type=event_type,
        event_state=event_state,
        event_type_source=event_type_source,
        event_review_required=event_review_required,
        age=age,
        window=window,
        published_from=published_from,
        published_to=published_to,
        as_of=as_of,
        live_topic_derivation_allowed=live_youtube_allowed,
    )
    if momentum is not None:
        latest_momentum = _visible_metric_value(
            DerivedVideoMetric.momentum_status,
            live_youtube_allowed=live_youtube_allowed,
            as_of=as_of,
        )
        statement = statement.where(
            or_(latest_momentum == momentum, latest_momentum.is_(None))
            if momentum == MomentumStatus.INSUFFICIENT_DATA
            else latest_momentum == momentum
        )

    total = int(
        db.scalar(select(func.count()).select_from(statement.order_by(None).subquery())) or 0
    )
    if offset > 0 and offset >= total:
        raise AppError(
            "pagination_cursor_out_of_range",
            "The result set changed or this page no longer exists. Restart from page 1.",
            status_code=409,
        )

    statement = _ordered_video_statement(
        statement,
        live_youtube_allowed=live_youtube_allowed,
        sort=sort,
        as_of=as_of,
        dialect_name=db.get_bind().dialect.name,
    )
    items = list(db.scalars(statement.offset(offset).limit(limit)).all())
    result_end = offset + len(items)
    has_more = result_end < total
    total_pages = max(1, ceil(total / limit))
    operational_as_of = datetime.now(UTC)
    collection_status = _organization_collection_status(
        db,
        settings,
        organization_id=user.organization_id,
        as_of=operational_as_of,
    )
    return {
        "items": [
            present_video(
                db,
                item,
                settings,
                as_of=as_of,
                freshness_as_of=operational_as_of,
            )
            for item in items
        ],
        "next_cursor": (
            _encode_video_cursor(
                offset=result_end,
                snapshot_at=as_of,
                page_size=limit,
                fingerprint=query_fingerprint,
            )
            if has_more and items
            else None
        ),
        "previous_cursor": (
            _encode_video_cursor(
                offset=max(0, offset - limit),
                snapshot_at=as_of,
                page_size=limit,
                fingerprint=query_fingerprint,
            )
            if offset > 0
            else None
        ),
        "limit": limit,
        "total": total,
        "page": (offset // limit) + 1,
        "page_size": limit,
        "total_pages": total_pages,
        "result_start": offset + 1 if items else 0,
        "result_end": result_end,
        "pagination_snapshot_at": as_of.isoformat(),
        "sort_capabilities": _sort_capabilities(derived_sorts_available),
        "collection_status": collection_status,
        "data_last_collected": collection_status["database_collected_at"],
    }


@router.get("/{video_id}")
def get_video(
    video_id: str,
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
) -> dict[str, Any]:
    video = _video_for_org(db, user.organization_id, video_id)
    data = present_video(db, video, settings)
    note_rows = _editorial_note_rows(
        db,
        organization_id=user.organization_id,
        video_id=video.id,
    )
    timeline = db.scalars(
        select(VideoStatisticSnapshot)
        .where(
            VideoStatisticSnapshot.video_id == video.id,
            VideoStatisticSnapshot.source == video.provenance,
            VideoStatisticSnapshot.validity_status == "valid",
        )
        .order_by(
            VideoStatisticSnapshot.observed_at,
            VideoStatisticSnapshot.id,
        )
    ).all()
    metric = latest_visible_metric(
        db,
        video,
        settings,
        organization_id=user.organization_id,
    )
    data.update(
        {
            "timeline": [
                {
                    "timestamp": ensure_utc(item.observed_at).isoformat(),
                    "value": item.view_count,
                    "views": item.view_count,
                    "likes": item.like_count,
                    "comments": item.comment_count,
                    "estimated": item.estimated,
                }
                for item in timeline
            ],
            "comparables": [],
            "topic_context": None,
            "title_analysis": [],
            "thumbnail_analysis": [],
            "performance_explanation": (
                [
                    {
                        "label": "Momentum classification",
                        "finding": metric.momentum_status.value,
                        "confidence": metric.confidence,
                        "limitation": "; ".join(metric.explanation.get("limitations", [])),
                        "evidence": [],
                    }
                ]
                if metric
                else []
            ),
            "model_explanation": [],
            "editorial_notes": [
                _present_editorial_note(note, author, action_owner)
                for note, author, action_owner in note_rows
            ],
            "recommendation_opportunities": [],
            "limitations": [
                "Competitor CTR, retention, and watch time are not public.",
                (
                    "Current policy settings suppress calculations over live YouTube API Data."
                    if metric is None
                    and video.provenance in {Provenance.YOUTUBE_PUBLIC, Provenance.GNN_AUTHORIZED}
                    else "No missing observation is interpolated."
                ),
            ],
        }
    )
    return data


@router.patch(
    "/{video_id}/event-classification",
    dependencies=[Depends(require_csrf)],
)
def update_event_classification(
    video_id: str,
    payload: EventClassificationUpdate,
    request: Request,
    db: DbSession,
    settings: RequestSettings,
    administrator: Annotated[
        User,
        Depends(require_minimum_role(Role.ADMINISTRATOR)),
    ],
) -> dict[str, Any]:
    """Confirm or reopen an ambiguous public live-event type."""
    video = _video_for_org(db, administrator.organization_id, video_id)
    previous_type = video.video_type
    previous_source = video.event_type_source
    changed_at = datetime.now(UTC)
    reopened = payload.video_type == VideoType.LIVE_EVENT_UNCONFIRMED
    video.video_type = payload.video_type
    video.event_type_source = (
        EventTypeSource.UNCONFIRMED if reopened else EventTypeSource.ADMIN_CONFIRMED
    )
    video.event_type_review_required = reopened
    video.event_type_established_at = changed_at
    video.event_type_confirmed_by_id = None if reopened else administrator.id
    video.event_type_confirmed_at = None if reopened else changed_at
    video.event_type_confirmation_note = payload.note

    history_value = video.source_audit.get("event_type_history")
    history = list(history_value) if isinstance(history_value, list) else []
    history.append(
        {
            "from_type": previous_type.value,
            "from_source": previous_source.value,
            "to_type": video.video_type.value,
            "to_source": video.event_type_source.value,
            "changed_at": changed_at.isoformat(),
            "changed_by_user_id": administrator.id,
            "note": payload.note,
        }
    )
    video.source_audit = {
        **video.source_audit,
        "admin_event_confirmation": history[-1],
        "event_type_history": history[-100:],
    }
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action=(
            "video.event_classification_reopened"
            if reopened
            else "video.event_classification_confirmed"
        ),
        object_type="video",
        object_id=video.id,
        details={
            "previous_type": previous_type.value,
            "previous_source": previous_source.value,
            "event_type": video.video_type.value,
            "event_state": video.event_state.value,
            "event_type_source": video.event_type_source.value,
            "review_required": video.event_type_review_required,
        },
    )
    sync_video_review_items(db, video)
    db.commit()
    db.refresh(video)
    return present_video(db, video, settings)


@router.get("/{video_id}/notes", response_model=list[EditorialNotePublic])
def list_editorial_notes(
    video_id: str,
    db: DbSession,
    user: CurrentUser,
) -> list[dict[str, Any]]:
    video = _video_for_org(db, user.organization_id, video_id)
    return [
        _present_editorial_note(note, author, action_owner)
        for note, author, action_owner in _editorial_note_rows(
            db,
            organization_id=user.organization_id,
            video_id=video.id,
        )
    ]


@router.post(
    "/{video_id}/notes",
    response_model=EditorialNotePublic,
    status_code=201,
    dependencies=[Depends(require_csrf)],
)
def create_editorial_note(
    video_id: str,
    payload: EditorialNoteCreate,
    request: Request,
    db: DbSession,
    analyst: Annotated[User, Depends(require_minimum_role(Role.ANALYST))],
) -> dict[str, Any]:
    video = _video_for_org(db, analyst.organization_id, video_id)
    _validate_note_users(
        db,
        organization_id=analyst.organization_id,
        user_ids={
            *payload.mentioned_user_ids,
            *([payload.action_owner_id] if payload.action_owner_id else []),
        },
    )
    note = EditorialNote(
        organization_id=analyst.organization_id,
        object_type="video",
        object_id=video.id,
        author_user_id=analyst.id,
        note=payload.note,
        mentioned_user_ids=payload.mentioned_user_ids,
        action_owner_id=payload.action_owner_id,
        deadline=payload.deadline,
    )
    db.add(note)
    db.flush()
    record_audit(
        db,
        actor=analyst,
        correlation_id=request.state.correlation_id,
        action="editorial_note.create",
        object_type="editorial_note",
        object_id=note.id,
        details={
            "video_id": video.id,
            "action_owner_id": note.action_owner_id,
            "deadline": note.deadline.isoformat() if note.deadline else None,
            "mentioned_user_ids": note.mentioned_user_ids,
        },
    )
    db.commit()
    row = _editorial_note_rows(
        db,
        organization_id=analyst.organization_id,
        video_id=video.id,
        note_id=note.id,
    )[0]
    return _present_editorial_note(*row)


@router.patch(
    "/{video_id}/notes/{note_id}",
    response_model=EditorialNotePublic,
    dependencies=[Depends(require_csrf)],
)
def update_editorial_note(
    video_id: str,
    note_id: str,
    payload: EditorialNoteUpdate,
    request: Request,
    db: DbSession,
    analyst: Annotated[User, Depends(require_minimum_role(Role.ANALYST))],
) -> dict[str, Any]:
    video = _video_for_org(db, analyst.organization_id, video_id)
    rows = _editorial_note_rows(
        db,
        organization_id=analyst.organization_id,
        video_id=video.id,
        note_id=note_id,
    )
    if not rows:
        raise NotFoundError("EditorialNote", note_id)
    note = rows[0][0]
    if "action_owner_id" in payload.model_fields_set:
        _validate_note_users(
            db,
            organization_id=analyst.organization_id,
            user_ids={payload.action_owner_id} if payload.action_owner_id else set(),
        )
        note.action_owner_id = payload.action_owner_id
    if "deadline" in payload.model_fields_set:
        note.deadline = payload.deadline
    if "completed" in payload.model_fields_set:
        note.completed_at = note.completed_at or datetime.now(UTC) if payload.completed else None
    record_audit(
        db,
        actor=analyst,
        correlation_id=request.state.correlation_id,
        action="editorial_note.update",
        object_type="editorial_note",
        object_id=note.id,
        details={
            "video_id": video.id,
            "completed": note.completed_at is not None,
            "action_owner_id": note.action_owner_id,
            "deadline": note.deadline.isoformat() if note.deadline else None,
            "changed_fields": sorted(payload.model_fields_set),
        },
    )
    db.commit()
    updated_row = _editorial_note_rows(
        db,
        organization_id=analyst.organization_id,
        video_id=video.id,
        note_id=note.id,
    )[0]
    return _present_editorial_note(*updated_row)


@router.get("/{video_id}/timeline", response_model=list[SnapshotPublic])
def video_timeline(video_id: str, db: DbSession, user: CurrentUser) -> list[VideoStatisticSnapshot]:
    video = _video_for_org(db, user.organization_id, video_id)
    return list(
        db.scalars(
            select(VideoStatisticSnapshot)
            .where(
                VideoStatisticSnapshot.video_id == video.id,
                VideoStatisticSnapshot.source == video.provenance,
                VideoStatisticSnapshot.validity_status == "valid",
            )
            .order_by(
                VideoStatisticSnapshot.observed_at,
                VideoStatisticSnapshot.id,
            )
        ).all()
    )


@router.get("/{video_id}/comparables")
def video_comparables(
    video_id: str,
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
    limit: int = Query(default=10, ge=1, le=50),
) -> dict[str, Any]:
    video = _video_for_org(db, user.organization_id, video_id)
    candidates = db.execute(
        select(Video, DerivedVideoMetric)
        .join(DerivedVideoMetric, DerivedVideoMetric.video_id == Video.id)
        .where(Video.channel_id == video.channel_id, Video.id != video.id)
        .order_by(
            DerivedVideoMetric.calculated_at.desc(),
            DerivedVideoMetric.performance_percentile.desc(),
        )
        .limit(limit * 4)
    ).all()
    seen: set[str] = set()
    items: list[dict[str, Any]] = []
    for candidate, metric in candidates:
        if candidate.id in seen:
            continue
        source_value = metric.explanation.get("source")
        try:
            metric_source = (
                Provenance(source_value) if isinstance(source_value, str) else candidate.provenance
            )
        except (TypeError, ValueError):
            metric_source = candidate.provenance
        if not organization_live_derivation_allowed(
            db,
            organization_id=user.organization_id,
            provenance=metric_source,
            settings=settings,
        ):
            continue
        seen.add(candidate.id)
        items.append(
            {
                **present_video(db, candidate, settings),
                "comparison_basis": "same channel; latest policy-permitted baseline",
            }
        )
        if len(items) == limit:
            break
    return {
        "video_id": video.id,
        "items": items,
        "sample_size": len(items),
        "limitation": (
            "Comparable-age filtering is applied when metrics are calculated; this list "
            "shows the latest stored metric for each same-channel video."
        ),
    }


@router.get("/{video_id}/explanation")
def video_explanation(
    video_id: str,
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
) -> dict[str, Any]:
    video = _video_for_org(db, user.organization_id, video_id)
    metric = latest_visible_metric(
        db,
        video,
        settings,
        organization_id=user.organization_id,
    )
    if metric is None:
        policy_blocked = video.provenance in {
            Provenance.YOUTUBE_PUBLIC,
            Provenance.GNN_AUTHORIZED,
        }
        return {
            "video_id": video.id,
            "status": "not_calculated",
            "reason": (
                "YouTube API Data calculations are disabled pending documented policy "
                "review and acceptance."
                if policy_blocked
                else "No valid pair of observations is available."
            ),
            "provenance": video.provenance.value,
            "live_youtube_derivation_permitted": (
                settings.live_youtube_derivation_permitted if policy_blocked else None
            ),
        }
    return {
        "video_id": video.id,
        "metric": MetricPublic.model_validate(metric).model_dump(mode="json"),
        "raw_source": video.provenance.value,
        "derived_source": Provenance.DERIVED.value,
    }


@router.get("/{video_id}/owned-analytics")
def owned_analytics(video_id: str, db: DbSession, user: CurrentUser) -> dict[str, Any]:
    video = _video_for_org(db, user.organization_id, video_id)
    rows = db.scalars(
        select(OwnedAnalyticsSnapshot)
        .where(
            OwnedAnalyticsSnapshot.video_id == video.id,
            OwnedAnalyticsSnapshot.organization_id == user.organization_id,
        )
        .order_by(OwnedAnalyticsSnapshot.observed_at)
    ).all()
    return {
        "video_id": video.id,
        "data_scope": "authorized_first_party_only",
        "provenance": Provenance.GNN_AUTHORIZED.value,
        "separate_from_public_metrics": True,
        "status": "available" if rows else "not_connected_or_no_data",
        "items": [
            {
                "observed_at": row.observed_at.isoformat(),
                "metric_scope": row.metric_scope,
                "impressions": row.impressions,
                "impression_click_through_rate": row.impression_click_through_rate,
                "watch_time_minutes": row.watch_time_minutes,
                "average_view_duration_seconds": row.average_view_duration_seconds,
                "average_percentage_viewed": row.average_percentage_viewed,
                "subscribers_gained": row.subscribers_gained,
                "subscribers_lost": row.subscribers_lost,
                "dimensions": row.dimensions,
            }
            for row in rows
        ],
    }
