from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select

from app.api.dependencies import DbSession, record_audit, require_approved_youtube_derivation
from app.enums import Role
from app.errors import AppError
from app.models import Channel, Program, ReviewItem, User, Video
from app.schemas import (
    ReviewItemAction,
    ReviewItemCreate,
    ReviewItemPublic,
    ReviewQueueSyncResult,
)
from app.security import CurrentUser, require_any_role, require_csrf
from app.services.review_queue import (
    apply_review_action,
    create_review_item,
    present_review_item,
    review_item_for_org,
    sync_organization_review_queue,
)

router = APIRouter(
    prefix="/review-items",
    tags=["review-items"],
    dependencies=[Depends(require_approved_youtube_derivation)],
)


def _validate_targets(db: DbSession, organization_id: str, payload: ReviewItemCreate) -> None:
    channel = None
    video = None
    program = None
    if payload.channel_id:
        channel = db.scalar(
            select(Channel).where(
                Channel.id == payload.channel_id,
                Channel.organization_id == organization_id,
            )
        )
        if channel is None:
            raise AppError("channel_not_found", "Configured channel not found.", status_code=404)
    if payload.video_id:
        video = db.scalar(
            select(Video)
            .join(Channel, Channel.id == Video.channel_id)
            .where(
                Video.id == payload.video_id,
                Channel.organization_id == organization_id,
            )
        )
        if video is None:
            raise AppError("video_not_found", "Video not found.", status_code=404)
    if payload.program_id:
        program = db.scalar(
            select(Program).where(
                Program.id == payload.program_id,
                Program.organization_id == organization_id,
            )
        )
        if program is None:
            raise AppError("program_not_found", "Program not found.", status_code=404)
    channel_ids = {target.channel_id for target in (video, program) if target is not None}
    if channel is not None:
        channel_ids.add(channel.id)
    if len(channel_ids) > 1:
        raise AppError(
            "review_target_mismatch",
            "The supplied review targets do not belong to the same channel.",
            status_code=409,
        )

    program_types = {"proposed_alias", "possible_host_change", "possible_slot_change"}
    video_types = {
        "unresolved_program_match",
        "ambiguous_live_event",
        "outside_upload_window",
        "duplicate_full_program_candidate",
        "uncertain_upload_classification",
    }
    if payload.item_type in program_types and program is None:
        raise AppError(
            "review_program_required",
            "This review item type requires a Program Registry entry.",
            status_code=422,
        )
    if payload.item_type == "possible_program_name" and not channel_ids:
        raise AppError(
            "review_channel_required",
            "A possible program name must identify a configured channel.",
            status_code=422,
        )
    if payload.item_type in video_types and video is None:
        raise AppError(
            "review_video_required",
            "This review item type requires a stored video.",
            status_code=422,
        )


@router.get("")
def list_review_items(
    db: DbSession,
    user: CurrentUser,
    status: Literal["pending", "approved", "rejected", "deferred", "resolved", "all"] = "pending",
    item_type: str | None = Query(default=None, max_length=64),
    channel_id: str | None = Query(default=None, max_length=36),
    limit: int = Query(default=200, ge=1, le=500),
) -> dict[str, object]:
    statement = select(ReviewItem).where(ReviewItem.organization_id == user.organization_id)
    if status != "all":
        statement = statement.where(ReviewItem.status == status)
    if item_type:
        statement = statement.where(ReviewItem.item_type == item_type)
    if channel_id:
        statement = statement.where(ReviewItem.channel_id == channel_id)
    items = list(
        db.scalars(
            statement.order_by(ReviewItem.created_at.desc(), ReviewItem.id).limit(limit)
        ).all()
    )
    return {
        "items": [present_review_item(db, item) for item in items],
        "total": len(items),
        "limit": limit,
    }


@router.get("/{item_id}", response_model=ReviewItemPublic)
def get_review_item(item_id: str, db: DbSession, user: CurrentUser) -> dict[str, object]:
    return present_review_item(
        db,
        review_item_for_org(db, user.organization_id, item_id),
    )


@router.post(
    "",
    response_model=ReviewItemPublic,
    status_code=201,
    dependencies=[Depends(require_csrf)],
)
def propose_review_item(
    payload: ReviewItemCreate,
    request: Request,
    db: DbSession,
    editor: Annotated[User, Depends(require_any_role(Role.EDITOR, Role.ADMINISTRATOR))],
) -> dict[str, object]:
    _validate_targets(db, editor.organization_id, payload)
    item = create_review_item(db, actor=editor, payload=payload)
    record_audit(
        db,
        actor=editor,
        correlation_id=request.state.correlation_id,
        action="review_item.create",
        object_type="review_item",
        object_id=item.id,
        details={"item_type": item.item_type, "source": item.source},
    )
    db.commit()
    db.refresh(item)
    return present_review_item(db, item)


@router.post(
    "/sync",
    response_model=ReviewQueueSyncResult,
    dependencies=[Depends(require_csrf)],
)
def sync_review_items(
    request: Request,
    db: DbSession,
    editor: Annotated[User, Depends(require_any_role(Role.EDITOR, Role.ADMINISTRATOR))],
) -> dict[str, int]:
    result = sync_organization_review_queue(db, editor.organization_id)
    record_audit(
        db,
        actor=editor,
        correlation_id=request.state.correlation_id,
        action="review_queue.sync",
        object_type="review_queue",
        object_id=None,
        details={key: value for key, value in result.items()},
    )
    db.commit()
    return result


@router.patch(
    "/{item_id}",
    response_model=ReviewItemPublic,
    dependencies=[Depends(require_csrf)],
)
def review_item_action(
    item_id: str,
    payload: ReviewItemAction,
    request: Request,
    db: DbSession,
    administrator: Annotated[User, Depends(require_any_role(Role.ADMINISTRATOR))],
) -> dict[str, object]:
    item = review_item_for_org(db, administrator.organization_id, item_id)
    apply_review_action(db, actor=administrator, item=item, payload=payload)
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action=f"review_item.{payload.action}",
        object_type="review_item",
        object_id=item.id,
        details={"item_type": item.item_type, "status": item.status},
    )
    db.commit()
    db.refresh(item)
    return present_review_item(db, item)
