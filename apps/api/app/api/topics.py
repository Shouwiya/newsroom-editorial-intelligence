from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, select

from app.api.dependencies import DbSession, RequestSettings, require_approved_youtube_derivation
from app.enums import Role
from app.errors import AppError, NotFoundError
from app.models import Channel, Topic, User, Video, VideoTopic
from app.pagination import decode_offset_cursor, encode_offset_cursor
from app.schemas import TopicCreate, TopicPublic
from app.security import CurrentUser, require_csrf, require_minimum_role
from app.services.bounded_presentation import (
    TOPIC_VIDEO_SAMPLE_LIMIT,
    policy_permitted_provenances,
    present_topic_bounded,
)

router = APIRouter(
    prefix="/topics",
    tags=["topics"],
    dependencies=[Depends(require_approved_youtube_derivation)],
)

TopicLifecycle = Literal["emerging", "accelerating", "saturated", "fading"]
TopicCoverage = Literal["missing", "early", "covered", "late"]
TopicWindow = Literal["6h", "24h", "48h", "7d"]
TopicSort = Literal["-updated_at", "-attention", "-relative_performance", "label"]
COMPUTED_FILTER_SCAN_MULTIPLIER = 8


def _topic_for_org(db: DbSession, organization_id: str, topic_id: str) -> Topic:
    topic = db.scalar(
        select(Topic).where(Topic.id == topic_id, Topic.organization_id == organization_id)
    )
    if topic is None:
        raise NotFoundError("Topic", topic_id)
    return topic


def _topic_policy_scope(
    db: DbSession,
    topic: Topic,
    settings: RequestSettings,
) -> tuple[tuple[Any, ...], int, int]:
    permitted = policy_permitted_provenances(
        db,
        organization_id=topic.organization_id,
        settings=settings,
    )
    total_count, visible_count = db.execute(
        select(
            func.count(Video.id),
            func.sum(case((Video.provenance.in_(permitted), 1), else_=0)),
        )
        .select_from(VideoTopic)
        .join(Video, Video.id == VideoTopic.video_id)
        .join(Channel, Channel.id == Video.channel_id)
        .where(
            VideoTopic.topic_id == topic.id,
            Channel.organization_id == topic.organization_id,
        )
    ).one()
    return permitted, int(total_count or 0), int(visible_count or 0)


def _policy_safe_topic_public(
    topic: Topic,
    *,
    fully_suppressed: bool,
) -> dict[str, Any]:
    data = TopicPublic.model_validate(topic).model_dump(mode="json")
    if fully_suppressed:
        data.update(
            {
                "canonical_label": "Policy-limited topic",
                "alternate_labels": [],
                "named_entities": [],
                "language": "und",
                "active_from": None,
                "active_until": None,
            }
        )
    return data


@router.get("")
def list_topics(
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
    q: str | None = Query(default=None, max_length=200),
    search: str | None = Query(default=None, max_length=200),
    state: TopicLifecycle | None = None,
    lifecycle: TopicLifecycle | None = None,
    coverage: TopicCoverage | None = None,
    window: TopicWindow | None = None,
    sort: TopicSort = "-updated_at",
    cursor: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    statement = select(Topic).where(Topic.organization_id == user.organization_id)
    query = (q or search or "").strip()
    window_hours = {"6h": 6, "24h": 24, "48h": 48, "7d": 24 * 7}
    window_end = datetime.now(UTC) if window else None
    window_start = (
        window_end - timedelta(hours=window_hours[window])
        if window is not None and window_end is not None
        else None
    )
    effective_state = state or lifecycle
    offset = decode_offset_cursor(cursor) if cursor else 0
    requires_computed_evaluation = (
        bool(query)
        or window is not None
        or effective_state is not None
        or coverage is not None
        or sort in {"-attention", "-relative_performance"}
    )
    candidate_order: tuple[Any, Any]
    if sort == "label":
        candidate_order = (Topic.canonical_label.asc(), Topic.id.asc())
        candidate_order_name = "label"
    else:
        candidate_order = (Topic.updated_at.desc(), Topic.id.desc())
        candidate_order_name = "-updated_at"

    if not requires_computed_evaluation:
        total = int(db.scalar(select(func.count()).select_from(statement.subquery())) or 0)
        rows = list(
            db.scalars(statement.order_by(*candidate_order).offset(offset).limit(limit + 1)).all()
        )
        page = rows[:limit]
        items = [
            present_topic_bounded(
                db,
                topic,
                settings,
                video_limit=TOPIC_VIDEO_SAMPLE_LIMIT,
            )
            for topic in page
        ]
        next_offset = offset + len(page)
        return {
            "items": items,
            "next_cursor": (encode_offset_cursor(next_offset) if len(rows) > limit else None),
            "limit": limit,
            "total": total,
            "evaluation_scope": {
                "candidate_order": candidate_order_name,
                "complete": True,
                "topic_video_sample_limit": TOPIC_VIDEO_SAMPLE_LIMIT,
            },
        }

    scan_limit = limit * COMPUTED_FILTER_SCAN_MULTIPLIER
    candidates = list(
        db.scalars(statement.order_by(*candidate_order).offset(offset).limit(scan_limit + 1)).all()
    )
    presented: list[tuple[Topic, dict[str, Any]]] = []
    consumed = 0
    match_count = 0
    last_returned_consumed = 0
    for topic in candidates[:scan_limit]:
        consumed += 1
        item = present_topic_bounded(
            db,
            topic,
            settings,
            window_start=window_start,
            window_end=window_end,
            video_limit=TOPIC_VIDEO_SAMPLE_LIMIT,
        )
        if query:
            identity_redacted = item["canonical_label"] == "Policy-limited topic"
            searchable = [
                item["canonical_label"],
                *([] if identity_redacted else topic.alternate_labels),
                *([] if identity_redacted else topic.named_entities),
            ]
            if query.casefold() not in " ".join(str(value) for value in searchable).casefold():
                continue
        if window is not None and item["state"] == "unknown":
            continue
        if effective_state is not None and item["state"] != effective_state:
            continue
        if coverage is not None and item["gnn_coverage_status"] != coverage:
            continue
        match_count += 1
        if len(presented) < limit:
            presented.append((topic, item))
            last_returned_consumed = consumed
            if len(presented) == limit and not query:
                break
    if sort == "-attention":
        presented.sort(
            key=lambda item: (int(item[1]["monitored_attention"] or 0), item[0].id),
            reverse=True,
        )
    elif sort == "-relative_performance":
        presented.sort(
            key=lambda item: (
                float(item[1]["relative_performance"] or -1),
                item[0].id,
            ),
            reverse=True,
        )
    candidate_scan_complete = len(candidates) <= scan_limit
    has_more = match_count > limit or not candidate_scan_complete
    next_offset = offset + last_returned_consumed if match_count > limit else offset + consumed
    return {
        "items": [item[1] for item in presented],
        "next_cursor": encode_offset_cursor(next_offset) if has_more else None,
        "limit": limit,
        "total": match_count if offset == 0 and candidate_scan_complete else None,
        "evaluation_scope": {
            "candidate_order": candidate_order_name,
            "candidate_scan_limit": scan_limit,
            "candidates_scanned": consumed,
            "complete": not has_more,
            "topic_video_sample_limit": TOPIC_VIDEO_SAMPLE_LIMIT,
            "computed_sort_scope": (
                "returned cursor page" if sort in {"-attention", "-relative_performance"} else None
            ),
            "limitation": (
                "Computed lifecycle, coverage, window, attention, and relative-performance "
                "operations are evaluated over a bounded cursor scan. Follow next_cursor "
                "to continue the configured topic set; computed sorts are page-local."
            ),
        },
    }


@router.post(
    "",
    response_model=TopicPublic,
    status_code=201,
    dependencies=[Depends(require_csrf)],
)
def create_topic(
    payload: TopicCreate,
    db: DbSession,
    analyst: Annotated[User, Depends(require_minimum_role(Role.ANALYST))],
) -> Topic:
    label = payload.canonical_label.strip().lower()
    existing = db.scalar(
        select(Topic).where(
            Topic.organization_id == analyst.organization_id,
            Topic.canonical_label == label,
        )
    )
    if existing:
        raise AppError("duplicate_topic", "This canonical topic already exists.", status_code=409)
    topic = Topic(
        organization_id=analyst.organization_id,
        canonical_label=label,
        alternate_labels=payload.alternate_labels,
        named_entities=payload.named_entities,
        language=payload.language,
    )
    db.add(topic)
    db.commit()
    db.refresh(topic)
    return topic


@router.get("/{topic_id}")
def get_topic(
    topic_id: str,
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
) -> dict[str, Any]:
    topic = _topic_for_org(db, user.organization_id, topic_id)
    return present_topic_bounded(
        db,
        topic,
        settings,
        video_limit=TOPIC_VIDEO_SAMPLE_LIMIT,
    )


@router.get("/{topic_id}/timeline")
def topic_timeline(
    topic_id: str,
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
    cursor: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    topic = _topic_for_org(db, user.organization_id, topic_id)
    permitted, total_count, visible_count = _topic_policy_scope(db, topic, settings)
    fully_suppressed = total_count > 0 and visible_count == 0
    offset = decode_offset_cursor(cursor) if cursor else 0
    rows = db.execute(
        select(
            Video.id,
            Video.title,
            Video.published_at,
            Channel.id,
            Channel.name,
            VideoTopic.confidence,
        )
        .join(VideoTopic, VideoTopic.video_id == Video.id)
        .join(Channel, Channel.id == Video.channel_id)
        .where(
            VideoTopic.topic_id == topic.id,
            Channel.organization_id == user.organization_id,
            Video.provenance.in_(permitted),
        )
        .order_by(Video.published_at, Video.id)
        .offset(offset)
        .limit(limit + 1)
    ).all()
    page = rows[:limit]
    return {
        "topic": _policy_safe_topic_public(
            topic,
            fully_suppressed=fully_suppressed,
        ),
        "items": [
            {
                "video_id": video_id,
                "title": title,
                "published_at": published_at.isoformat(),
                "channel_id": channel_id,
                "channel_name": channel_name,
                "topic_confidence": confidence,
            }
            for video_id, title, published_at, channel_id, channel_name, confidence in page
        ],
        "next_cursor": (encode_offset_cursor(offset + len(page)) if len(rows) > limit else None),
        "limit": limit,
        "policy_limited": visible_count != total_count,
        "suppressed_item_count": total_count - visible_count,
    }


@router.get("/{topic_id}/coverage")
def topic_coverage(
    topic_id: str,
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
    cursor: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    topic = _topic_for_org(db, user.organization_id, topic_id)
    permitted, total_count, visible_count = _topic_policy_scope(db, topic, settings)
    offset = decode_offset_cursor(cursor) if cursor else 0
    configured_channel_count = int(
        db.scalar(
            select(func.count(func.distinct(Channel.id)))
            .select_from(Channel)
            .join(Video, Video.channel_id == Channel.id)
            .join(VideoTopic, VideoTopic.video_id == Video.id)
            .where(
                Channel.organization_id == user.organization_id,
                VideoTopic.topic_id == topic.id,
                Video.provenance.in_(permitted),
            )
        )
        or 0
    )
    rows = db.execute(
        select(
            Channel.id,
            Channel.name,
            func.count(Video.id),
            func.min(Video.published_at),
            func.max(Video.published_at),
        )
        .join(Video, Video.channel_id == Channel.id)
        .join(VideoTopic, VideoTopic.video_id == Video.id)
        .where(
            Channel.organization_id == user.organization_id,
            VideoTopic.topic_id == topic.id,
            Video.provenance.in_(permitted),
        )
        .group_by(Channel.id, Channel.name)
        .order_by(func.count(Video.id).desc(), Channel.name)
        .offset(offset)
        .limit(limit + 1)
    ).all()
    page = rows[:limit]
    return {
        "topic_id": topic.id,
        "configured_channel_count": configured_channel_count,
        "coverage": [
            {
                "channel_id": channel_id,
                "channel_name": channel_name,
                "video_count": video_count,
                "first_published_at": first_published.isoformat(),
                "last_published_at": last_published.isoformat(),
            }
            for channel_id, channel_name, video_count, first_published, last_published in page
        ],
        "next_cursor": (encode_offset_cursor(offset + len(page)) if len(rows) > limit else None),
        "limit": limit,
        "policy_limited": visible_count != total_count,
        "suppressed_item_count": total_count - visible_count,
        "definition": ("Coverage across the configured monitored set; not all of YouTube."),
    }
