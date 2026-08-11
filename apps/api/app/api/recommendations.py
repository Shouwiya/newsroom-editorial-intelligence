from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import or_, select

from app.api.dependencies import (
    DbSession,
    RequestSettings,
    record_audit,
    require_approved_youtube_derivation,
)
from app.enums import RecommendationStatus, Role
from app.models import Recommendation, RecommendationOutcome, Topic, User
from app.pagination import decode_offset_cursor, encode_offset_cursor
from app.presentation import present_recommendation, present_recommendation_outcome
from app.schemas import (
    RecommendationAssign,
    RecommendationDecision,
    RecommendationGenerate,
    RecommendationLinkVideo,
)
from app.security import CurrentUser, require_csrf, require_minimum_role
from app.services.recommendations import (
    assign_recommendation,
    decide_recommendation,
    generate_recommendation,
    get_recommendation,
    link_recommendation_video,
)

router = APIRouter(
    prefix="/recommendations",
    tags=["recommendations"],
    dependencies=[Depends(require_approved_youtube_derivation)],
)

RecommendationPriority = Literal[
    "critical",
    "high",
    "normal",
    "standard",
    "low",
]
RecommendationWorkflow = Literal["active", "closed", "assigned", "unassigned"]


def _matches_visible_filters(
    recommendation: Recommendation,
    item: dict[str, Any],
    *,
    query: str,
    priority: RecommendationPriority | None,
    topic: str | None,
    type_: str | None,
) -> bool:
    if query:
        searchable = {
            key: item.get(key)
            for key in (
                "type",
                "topic",
                "title",
                "what_is_happening",
                "why_it_matters",
                "suggested_action",
                "suggested_execution",
                "suggested_titles",
                "thumbnail_direction",
                "format_recommendation",
                "publication_window",
                "risks",
                "limitations",
                "raw_evidence",
                "assigned_user_id",
            )
        }
        if query.casefold() not in json.dumps(searchable, sort_keys=True, default=str).casefold():
            return False
    if priority:
        visible_priority = {
            "critical": "high",
            "high": "high",
            "normal": "standard",
            "standard": "standard",
            "low": "low",
        }[priority]
        if item["priority"] != visible_priority:
            return False
    if topic:
        topic_value = topic.strip()
        visible_topic = item.get("topic")
        if not isinstance(visible_topic, str):
            return False
        if (
            recommendation.topic_id != topic_value
            and topic_value.casefold() not in visible_topic.casefold()
        ):
            return False
    return not type_ or item["type"] == type_


@router.get("")
def list_recommendations(
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
    q: str | None = Query(default=None, max_length=200),
    search: str | None = Query(default=None, max_length=200),
    status: RecommendationStatus | None = None,
    priority: RecommendationPriority | None = None,
    topic: str | None = Query(default=None, max_length=240),
    owner: str | None = Query(default=None, max_length=320),
    workflow: RecommendationWorkflow | None = None,
    type_: str | None = Query(default=None, alias="type", max_length=80),
    assigned_user_id: str | None = None,
    cursor: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    statement = (
        select(Recommendation)
        .outerjoin(Topic, Topic.id == Recommendation.topic_id)
        .outerjoin(User, User.id == Recommendation.assigned_user_id)
        .where(Recommendation.organization_id == user.organization_id)
    )
    query = (q or search or "").strip()
    if status:
        statement = statement.where(Recommendation.status == status)
    effective_owner = owner or assigned_user_id
    if effective_owner:
        owner_value = effective_owner.strip()
        if owner_value == "unassigned":
            statement = statement.where(Recommendation.assigned_user_id.is_(None))
        else:
            statement = statement.where(
                or_(
                    Recommendation.assigned_user_id == owner_value,
                    User.email.ilike(owner_value),
                    User.name.ilike(f"%{owner_value}%"),
                )
            )
    if workflow == "active":
        statement = statement.where(
            Recommendation.status.in_(
                [
                    RecommendationStatus.RECOMMENDED,
                    RecommendationStatus.ACCEPTED,
                    RecommendationStatus.IN_PRODUCTION,
                    RecommendationStatus.PUBLISHED,
                    RecommendationStatus.MEASURING,
                    RecommendationStatus.COMPLETED,
                ]
            )
        )
    elif workflow == "closed":
        statement = statement.where(
            Recommendation.status.in_(
                [
                    RecommendationStatus.COMPLETED,
                    RecommendationStatus.REJECTED,
                    RecommendationStatus.EXPIRED,
                ]
            )
        )
    elif workflow == "assigned":
        statement = statement.where(Recommendation.assigned_user_id.is_not(None))
    elif workflow == "unassigned":
        statement = statement.where(Recommendation.assigned_user_id.is_(None))

    offset = decode_offset_cursor(cursor) if cursor else 0
    ordered = statement.order_by(Recommendation.generated_at.desc(), Recommendation.id.desc())
    requires_visible_filter = bool(query or priority or topic or type_)
    if not requires_visible_filter:
        rows = list(db.scalars(ordered.offset(offset).limit(limit + 1)).all())
        items = rows[:limit]
        presented_items = [present_recommendation(db, row, settings) for row in items]
        next_offset = offset + len(items) if len(rows) > limit and items else None
        candidates_scanned = len(items)
        scan_complete = len(rows) <= limit
    else:
        scan_limit = min(4_000, max(100, limit * 8))
        rows = list(db.scalars(ordered.offset(offset).limit(scan_limit + 1)).all())
        matches: list[tuple[Recommendation, dict[str, Any], int]] = []
        candidates_scanned = 0
        for row in rows[:scan_limit]:
            candidates_scanned += 1
            presented = present_recommendation(db, row, settings)
            if _matches_visible_filters(
                row,
                presented,
                query=query,
                priority=priority,
                topic=topic,
                type_=type_,
            ):
                matches.append((row, presented, offset + candidates_scanned))
                if len(matches) > limit:
                    break
        selected = matches[:limit]
        items = [row for row, _, _ in selected]
        presented_items = [presented for _, presented, _ in selected]
        if len(matches) > limit and selected:
            next_offset = selected[-1][2]
        elif candidates_scanned < len(rows):
            next_offset = offset + candidates_scanned
        else:
            next_offset = None
        scan_complete = next_offset is None
    return {
        "items": presented_items,
        "next_cursor": encode_offset_cursor(next_offset) if next_offset is not None else None,
        "limit": limit,
        "evaluation_scope": {
            "candidates_scanned": candidates_scanned,
            "complete": scan_complete,
            "visible_policy_filtering": requires_visible_filter,
        },
    }


@router.post(
    "/generate",
    status_code=201,
    dependencies=[Depends(require_csrf)],
)
def generate(
    payload: RecommendationGenerate,
    request: Request,
    db: DbSession,
    settings: RequestSettings,
    editor: Annotated[User, Depends(require_minimum_role(Role.EDITOR))],
) -> dict[str, Any]:
    topic_id = payload.topic_id
    if topic_id is None and payload.topic:
        normalized = payload.topic.strip().lower()
        topic = db.scalar(
            select(Topic).where(
                Topic.organization_id == editor.organization_id,
                Topic.canonical_label == normalized,
            )
        )
        if topic is None:
            topic = Topic(
                organization_id=editor.organization_id,
                canonical_label=normalized,
                alternate_labels=[],
                named_entities=[],
                language="und",
            )
            db.add(topic)
            db.flush()
        topic_id = topic.id
    recommendation = generate_recommendation(
        db,
        settings=settings,
        organization_id=editor.organization_id,
        topic_id=topic_id,
        target_channel_id=payload.target_channel_id,
        verified_facts=list(payload.verified_facts),
        editorial_angle=payload.editorial_angle,
        preferred_format=payload.preferred_format,
        requested_outputs=payload.requested_outputs,
        commit=False,
    )
    record_audit(
        db,
        actor=editor,
        correlation_id=request.state.correlation_id,
        action="recommendation.generate",
        object_type="recommendation",
        object_id=recommendation.id,
        details={
            "target_channel_id": recommendation.target_channel_id,
            "topic_id": recommendation.topic_id,
            "model_version": recommendation.model_version,
        },
    )
    db.commit()
    return present_recommendation(db, recommendation, settings)


@router.get("/{recommendation_id}")
def get_one(
    recommendation_id: str,
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
) -> dict[str, Any]:
    recommendation = get_recommendation(db, user.organization_id, recommendation_id)
    return present_recommendation(db, recommendation, settings)


@router.post(
    "/{recommendation_id}/accept",
    dependencies=[Depends(require_csrf)],
)
def accept(
    recommendation_id: str,
    payload: RecommendationDecision,
    request: Request,
    db: DbSession,
    editor: Annotated[User, Depends(require_minimum_role(Role.EDITOR))],
) -> dict[str, Any]:
    recommendation = get_recommendation(db, editor.organization_id, recommendation_id)
    updated = decide_recommendation(
        db,
        recommendation=recommendation,
        decision="accept",
        note=payload.note,
        commit=False,
    )
    record_audit(
        db,
        actor=editor,
        correlation_id=request.state.correlation_id,
        action="recommendation.accept",
        object_type="recommendation",
        object_id=updated.id,
        details={"note_supplied": payload.note is not None},
    )
    db.commit()
    return present_recommendation(db, updated, request.app.state.settings)


@router.post(
    "/{recommendation_id}/reject",
    dependencies=[Depends(require_csrf)],
)
def reject(
    recommendation_id: str,
    payload: RecommendationDecision,
    request: Request,
    db: DbSession,
    editor: Annotated[User, Depends(require_minimum_role(Role.EDITOR))],
) -> dict[str, Any]:
    recommendation = get_recommendation(db, editor.organization_id, recommendation_id)
    updated = decide_recommendation(
        db,
        recommendation=recommendation,
        decision="reject",
        note=payload.note,
        commit=False,
    )
    record_audit(
        db,
        actor=editor,
        correlation_id=request.state.correlation_id,
        action="recommendation.reject",
        object_type="recommendation",
        object_id=updated.id,
        details={"note_supplied": payload.note is not None},
    )
    db.commit()
    return present_recommendation(db, updated, request.app.state.settings)


@router.post(
    "/{recommendation_id}/assign",
    dependencies=[Depends(require_csrf)],
)
def assign(
    recommendation_id: str,
    payload: RecommendationAssign,
    request: Request,
    db: DbSession,
    editor: Annotated[User, Depends(require_minimum_role(Role.EDITOR))],
) -> dict[str, Any]:
    recommendation = get_recommendation(db, editor.organization_id, recommendation_id)
    updated = assign_recommendation(
        db,
        recommendation=recommendation,
        organization_id=editor.organization_id,
        user_id=payload.user_id,
        note=payload.note,
        commit=False,
    )
    record_audit(
        db,
        actor=editor,
        correlation_id=request.state.correlation_id,
        action="recommendation.assign",
        object_type="recommendation",
        object_id=updated.id,
        details={"assigned_user_id": payload.user_id},
    )
    db.commit()
    return present_recommendation(db, updated, request.app.state.settings)


@router.post(
    "/{recommendation_id}/link-video",
    dependencies=[Depends(require_csrf)],
)
def link_video(
    recommendation_id: str,
    payload: RecommendationLinkVideo,
    request: Request,
    db: DbSession,
    editor: Annotated[User, Depends(require_minimum_role(Role.EDITOR))],
) -> dict[str, Any]:
    recommendation = get_recommendation(db, editor.organization_id, recommendation_id)
    updated = link_recommendation_video(
        db,
        recommendation=recommendation,
        organization_id=editor.organization_id,
        video_id=payload.video_id,
        adopted_elements=payload.adopted_elements,
        commit=False,
    )
    record_audit(
        db,
        actor=editor,
        correlation_id=request.state.correlation_id,
        action="recommendation.link_video",
        object_type="recommendation",
        object_id=updated.id,
        details={
            "video_id": payload.video_id,
            "adopted_elements": list(payload.adopted_elements),
        },
    )
    db.commit()
    return present_recommendation(db, updated, request.app.state.settings)


@router.get("/{recommendation_id}/outcome")
def recommendation_outcome(
    recommendation_id: str,
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
) -> dict[str, Any]:
    recommendation = get_recommendation(db, user.organization_id, recommendation_id)
    outcome = db.scalar(
        select(RecommendationOutcome).where(
            RecommendationOutcome.recommendation_id == recommendation.id
        )
    )
    if outcome is None:
        return {
            "recommendation_id": recommendation.id,
            "status": "not_linked",
            "measurement_windows": ["6h", "24h", "48h", "7d"],
        }
    return present_recommendation_outcome(
        db,
        outcome,
        recommendation,
        settings,
    )
