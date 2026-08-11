from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import and_, or_, select

from app.api.dependencies import (
    DbSession,
    RequestSettings,
    provider_for,
    record_audit,
)
from app.enums import ChannelKind, MomentumStatus, PriorityTier, Provenance, Role
from app.errors import AppError
from app.models import Channel, User, Video
from app.pagination import (
    decode_cursor,
    decode_offset_cursor,
    encode_cursor,
    encode_offset_cursor,
)
from app.presentation import present_video
from app.schemas import (
    ChannelCreate,
    ChannelPublic,
    ChannelRefreshRequest,
    ChannelUpdate,
    JobPublic,
)
from app.security import (
    ORGANIZATION_ADMIN_ROLES,
    CurrentUser,
    require_any_role,
    require_csrf,
    require_minimum_role,
)
from app.services.bounded_presentation import (
    CHANNEL_LIST_VIDEO_SAMPLE_LIMIT,
    present_channels_bounded,
)
from app.services.collection import get_channel_for_org, organization_live_derivation_allowed
from app.services.manual_refresh import request_manual_refresh

router = APIRouter(prefix="/channels", tags=["channels"])

PriorityFilter = Literal["high", "standard", "low", "tier_1", "tier_2", "tier_3"]
FreshnessFilter = Literal["fresh", "delayed", "stale", "unknown"]
COMPUTED_FILTER_SCAN_MULTIPLIER = 8
COMPUTED_FILTER_SCAN_MAX = 400
CHANNEL_DETAIL_VIDEO_SUMMARY_LIMIT = 1000


def _present_channel_detail(
    db: DbSession,
    channel: Channel,
    settings: RequestSettings,
) -> dict[str, Any]:
    item = present_channels_bounded(
        db,
        [channel],
        settings,
        video_limit=CHANNEL_DETAIL_VIDEO_SUMMARY_LIMIT,
    )[channel.id]
    if item.get("derived_analytics_enabled", True):
        item["analysis_scope"] = {
            "video_sample_limit": CHANNEL_DETAIL_VIDEO_SUMMARY_LIMIT,
            "limitation": (
                "Channel-derived summary fields use at most the 1,000 most recent stored videos."
            ),
        }
    return item


def _priority_filter(value: PriorityFilter | None) -> PriorityTier | None:
    if value is None:
        return None
    return {
        "high": PriorityTier.HIGH,
        "standard": PriorityTier.STANDARD,
        "low": PriorityTier.LOW,
        "tier_1": PriorityTier.HIGH,
        "tier_2": PriorityTier.STANDARD,
        "tier_3": PriorityTier.LOW,
    }[value]


@router.get("")
def list_channels(
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
    kind: ChannelKind | None = None,
    scope: ChannelKind | None = None,
    priority: PriorityFilter | None = None,
    active: bool | None = None,
    q: str | None = Query(default=None, max_length=200),
    search: str | None = Query(default=None, max_length=200),
    momentum: MomentumStatus | None = None,
    freshness: FreshnessFilter | None = None,
    cursor: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    live_youtube_allowed = organization_live_derivation_allowed(
        db,
        organization_id=user.organization_id,
        provenance=Provenance.YOUTUBE_PUBLIC,
        settings=settings,
    )
    if momentum is not None and not live_youtube_allowed:
        raise AppError(
            "youtube_derived_filter_not_approved",
            "Momentum filtering is unavailable before external approval.",
            status_code=409,
        )
    statement = select(Channel).where(Channel.organization_id == user.organization_id)
    effective_kind = kind or scope
    if effective_kind is not None:
        statement = statement.where(Channel.kind == effective_kind)
    effective_priority = _priority_filter(priority)
    if effective_priority is not None:
        statement = statement.where(Channel.priority == effective_priority)
    if active is not None:
        statement = statement.where(Channel.is_active == active)
    query = (q or search or "").strip()
    if query:
        pattern = f"%{query}%"
        statement = statement.where(
            or_(
                Channel.name.ilike(pattern),
                Channel.handle.ilike(pattern),
                Channel.youtube_channel_id.ilike(pattern),
                Channel.description.ilike(pattern),
            )
        )

    if momentum is not None or freshness is not None:
        offset = decode_offset_cursor(cursor) if cursor else 0
        scan_limit = min(
            limit * COMPUTED_FILTER_SCAN_MULTIPLIER,
            COMPUTED_FILTER_SCAN_MAX,
        )
        candidates = list(
            db.scalars(
                statement.order_by(Channel.created_at.desc(), Channel.id.desc())
                .offset(offset)
                .limit(scan_limit + 1)
            ).all()
        )
        candidate_page = candidates[:scan_limit]
        presented_candidates = present_channels_bounded(
            db,
            candidate_page,
            settings,
            video_limit=CHANNEL_LIST_VIDEO_SAMPLE_LIMIT,
        )
        filtered_items: list[dict[str, Any]] = []
        consumed = 0
        for channel in candidate_page:
            consumed += 1
            item = presented_candidates[channel.id]
            if momentum is not None and item["momentum"] != momentum.value:
                continue
            if freshness is not None and item.get("freshness", {}).get("state") != freshness:
                continue
            filtered_items.append(item)
            if len(filtered_items) == limit:
                break
        has_more = consumed < len(candidates)
        next_offset = offset + consumed
        return {
            "items": filtered_items,
            "next_cursor": encode_offset_cursor(next_offset) if has_more else None,
            "limit": limit,
            "total": (len(filtered_items) if offset == 0 and not has_more else None),
            "evaluation_scope": {
                "candidate_order": "-created_at",
                "candidate_scan_limit": scan_limit,
                "candidates_scanned": consumed,
                "complete": not has_more,
                "channel_video_sample_limit": CHANNEL_LIST_VIDEO_SAMPLE_LIMIT,
                "limitation": (
                    "Computed momentum and freshness filters are evaluated over a bounded "
                    "cursor window. Follow next_cursor to continue the configured monitored set."
                ),
            },
        }

    if cursor:
        created_at, identifier = decode_cursor(cursor)
        statement = statement.where(
            or_(
                Channel.created_at < created_at,
                and_(Channel.created_at == created_at, Channel.id < identifier),
            )
        )
    rows = list(
        db.scalars(
            statement.order_by(Channel.created_at.desc(), Channel.id.desc()).limit(limit + 1)
        ).all()
    )
    has_more = len(rows) > limit
    items = rows[:limit]
    next_cursor = encode_cursor(items[-1].created_at, items[-1].id) if has_more and items else None
    presented_items = present_channels_bounded(
        db,
        items,
        settings,
        video_limit=CHANNEL_LIST_VIDEO_SAMPLE_LIMIT,
    )
    return {
        "items": [presented_items[item.id] for item in items],
        "next_cursor": next_cursor,
        "limit": limit,
    }


@router.post(
    "",
    response_model=ChannelPublic,
    status_code=201,
    dependencies=[Depends(require_csrf)],
)
def create_channel(
    payload: ChannelCreate,
    request: Request,
    db: DbSession,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> Channel:
    assert payload.youtube_channel_id is not None
    assert payload.name is not None
    demo_mode = bool(request.app.state.settings.demo_mode)
    existing = db.scalar(
        select(Channel).where(
            Channel.organization_id == administrator.organization_id,
            Channel.youtube_channel_id == payload.youtube_channel_id,
        )
    )
    if existing is not None:
        raise AppError(
            "duplicate_channel",
            "This YouTube channel is already configured.",
            status_code=409,
        )
    channel = Channel(
        organization_id=administrator.organization_id,
        youtube_channel_id=payload.youtube_channel_id,
        name=payload.name,
        handle=payload.handle,
        kind=payload.kind,
        priority=payload.priority,
        collection_frequency_minutes=payload.collection_frequency_minutes,
        is_active=payload.is_active,
        synthetic=demo_mode,
        provenance=Provenance.DEMO if demo_mode else Provenance.YOUTUBE_PUBLIC,
    )
    db.add(channel)
    db.flush()
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="channel.create",
        object_type="channel",
        object_id=channel.id,
        details={"youtube_channel_id": channel.youtube_channel_id},
    )
    db.commit()
    db.refresh(channel)
    return channel


@router.get("/{channel_id}")
def get_channel(
    channel_id: str, request: Request, db: DbSession, user: CurrentUser
) -> dict[str, Any]:
    channel = get_channel_for_org(db, user.organization_id, channel_id)
    data = _present_channel_detail(db, channel, request.app.state.settings)
    videos = db.scalars(
        select(Video)
        .where(Video.channel_id == channel.id)
        .order_by(Video.published_at.desc())
        .limit(20)
    ).all()
    presented = [
        present_video(db, video, request.app.state.settings, channel=channel) for video in videos
    ]
    raw_limitations = [
        "Configured monitored set; not all of YouTube.",
        "Competitor CTR, retention, and watch time are unavailable.",
    ]
    raw_details = {
        "upload_cadence": [
            {
                "label": "Collection interval",
                "value": channel.collection_frequency_minutes,
                "unit": "minutes",
                "provenance": {
                    "source": "Manual Editorial Input",
                    "definition": "Configured collection interval.",
                },
            }
        ],
        "recent_uploads": presented,
        "limitations": raw_limitations,
    }
    data.update(raw_details)
    if data.get("derived_analytics_enabled", True):
        data.update(
            {
                "performance_timeline": [],
                "recurring_topics": [],
                "title_patterns": [],
                "thumbnail_patterns": [],
                "strong_publication_windows": [],
                "recent_winners": presented[:5],
                "recent_losers": list(reversed(presented[-5:])),
                "gnn_comparison": [],
                "limitations": [
                    *raw_limitations,
                    "Channel-derived summary fields use at most 1,000 recent stored videos.",
                ],
            }
        )
    return data


@router.patch(
    "/{channel_id}",
    response_model=ChannelPublic,
    dependencies=[Depends(require_csrf)],
)
def update_channel(
    channel_id: str,
    payload: ChannelUpdate,
    request: Request,
    db: DbSession,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> Channel:
    channel = get_channel_for_org(db, administrator.organization_id, channel_id)
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(channel, field, value)
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="channel.update",
        object_type="channel",
        object_id=channel.id,
        details={"fields": sorted(changes)},
    )
    db.commit()
    db.refresh(channel)
    return channel


@router.delete(
    "/{channel_id}",
    dependencies=[Depends(require_csrf)],
)
def delete_channel(
    channel_id: str,
    request: Request,
    db: DbSession,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
    confirm: str = Query(min_length=1, max_length=128),
) -> dict[str, str]:
    """Delete one monitored channel and its dependent data after exact confirmation."""
    channel = get_channel_for_org(db, administrator.organization_id, channel_id)
    if confirm != channel.youtube_channel_id:
        raise AppError(
            "deletion_confirmation_mismatch",
            "Confirm deletion with the exact YouTube channel ID.",
            status_code=409,
        )
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="channel.delete",
        object_type="channel",
        object_id=channel.id,
        details={
            "youtube_channel_id": channel.youtube_channel_id,
            "name": channel.name,
        },
    )
    deleted_id = channel.id
    db.delete(channel)
    db.commit()
    return {"status": "deleted", "channel_id": deleted_id}


@router.post(
    "/{channel_id}/refresh",
    response_model=JobPublic,
    dependencies=[Depends(require_csrf)],
)
def refresh_channel(
    channel_id: str,
    payload: ChannelRefreshRequest,
    request: Request,
    response: Response,
    db: DbSession,
    editor: Annotated[
        User,
        Depends(require_any_role(Role.EDITOR, Role.ADMINISTRATOR)),
    ],
) -> object:
    channel = get_channel_for_org(db, editor.organization_id, channel_id)
    if (
        payload.historical_lookback_hours is not None
        and editor.role not in ORGANIZATION_ADMIN_ROLES
    ):
        raise AppError(
            "historical_collection_forbidden",
            "Only an administrator can request a longer historical import.",
            status_code=403,
        )
    provider = provider_for(
        session=db,
        settings=request.app.state.settings,
        channel=channel,
        provider_name=payload.provider,
    )
    decision = request_manual_refresh(
        db,
        settings=request.app.state.settings,
        actor=editor,
        channel=channel,
        provider_name=provider.name,
        requested_priority=payload.priority,
        correlation_id=request.state.correlation_id,
        historical_lookback_hours=payload.historical_lookback_hours,
    )
    response.status_code = 202 if decision.outcome == "accepted" else 200
    return decision.job


@router.get("/{channel_id}/videos")
def channel_videos(
    channel_id: str,
    request: Request,
    db: DbSession,
    user: CurrentUser,
    cursor: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    channel = get_channel_for_org(db, user.organization_id, channel_id)
    statement = select(Video).where(Video.channel_id == channel.id)
    if cursor:
        published_at, identifier = decode_cursor(cursor)
        statement = statement.where(
            or_(
                Video.published_at < published_at,
                and_(Video.published_at == published_at, Video.id < identifier),
            )
        )
    rows = list(
        db.scalars(
            statement.order_by(Video.published_at.desc(), Video.id.desc()).limit(limit + 1)
        ).all()
    )
    items = rows[:limit]
    return {
        "items": [
            present_video(db, item, request.app.state.settings, channel=channel) for item in items
        ],
        "next_cursor": (
            encode_cursor(items[-1].published_at, items[-1].id)
            if len(rows) > limit and items
            else None
        ),
        "limit": limit,
    }
