from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select

from app.api.dependencies import DbSession, record_audit, require_approved_youtube_derivation
from app.enums import Role
from app.errors import AppError
from app.models import (
    Channel,
    UploadClassificationRule,
    User,
    Video,
    VideoUploadClassification,
)
from app.schemas import (
    ManualUploadClassification,
    UploadClassificationRuleCreate,
    UploadClassificationRulePublic,
    VideoUploadClassificationPublic,
)
from app.security import CurrentUser, require_any_role, require_csrf
from app.services.program_registry import get_program_for_org
from app.services.upload_classification import (
    apply_automatic_classification,
    create_classification_rule,
    manually_correct_classification,
    present_upload_classification,
    run_classification_for_channel,
)

router = APIRouter(
    tags=["upload-classification"],
    dependencies=[Depends(require_approved_youtube_derivation)],
)


def _video_for_org(db: DbSession, organization_id: str, video_id: str) -> Video:
    video = db.scalar(
        select(Video)
        .join(Channel, Channel.id == Video.channel_id)
        .where(Video.id == video_id, Channel.organization_id == organization_id)
    )
    if video is None:
        raise AppError("video_not_found", "Video not found.", status_code=404)
    return video


@router.get(
    "/videos/{video_id}/upload-classification",
    response_model=VideoUploadClassificationPublic,
)
def get_upload_classification(video_id: str, db: DbSession, user: CurrentUser) -> dict[str, object]:
    video = _video_for_org(db, user.organization_id, video_id)
    item = db.scalar(
        select(VideoUploadClassification).where(VideoUploadClassification.video_id == video.id)
    )
    if item is None:
        raise AppError(
            "upload_classification_not_evaluated",
            "This video has not been evaluated for clip or full-program classification.",
            status_code=404,
        )
    return present_upload_classification(db, item)


@router.post(
    "/videos/{video_id}/upload-classification/evaluate",
    response_model=VideoUploadClassificationPublic,
    dependencies=[Depends(require_csrf)],
)
def evaluate_upload_classification_endpoint(
    video_id: str,
    request: Request,
    db: DbSession,
    editor: Annotated[User, Depends(require_any_role(Role.EDITOR, Role.ADMINISTRATOR))],
) -> dict[str, object]:
    video = _video_for_org(db, editor.organization_id, video_id)
    item, changed = apply_automatic_classification(db, video)
    record_audit(
        db,
        actor=editor,
        correlation_id=request.state.correlation_id,
        action="video.upload_classification_evaluate",
        object_type="video",
        object_id=video.id,
        details={
            "changed": changed,
            "classification": item.classification,
            "method": item.method,
        },
    )
    db.commit()
    return present_upload_classification(db, item)


@router.patch(
    "/videos/{video_id}/upload-classification",
    response_model=VideoUploadClassificationPublic,
    dependencies=[Depends(require_csrf)],
)
def correct_upload_classification(
    video_id: str,
    payload: ManualUploadClassification,
    request: Request,
    db: DbSession,
    administrator: Annotated[User, Depends(require_any_role(Role.ADMINISTRATOR))],
) -> dict[str, object]:
    video = _video_for_org(db, administrator.organization_id, video_id)
    item = manually_correct_classification(
        db,
        actor=administrator,
        video=video,
        classification=payload.classification,
        note=payload.note,
    )
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="video.upload_classification_correct",
        object_type="video",
        object_id=video.id,
        details={"classification": item.classification},
    )
    db.commit()
    db.refresh(item)
    return present_upload_classification(db, item)


@router.post(
    "/videos/upload-classification/run/{channel_id}",
    dependencies=[Depends(require_csrf)],
)
def run_channel_upload_classification(
    channel_id: str,
    request: Request,
    db: DbSession,
    editor: Annotated[User, Depends(require_any_role(Role.EDITOR, Role.ADMINISTRATOR))],
) -> dict[str, int]:
    channel = db.scalar(
        select(Channel).where(
            Channel.id == channel_id,
            Channel.organization_id == editor.organization_id,
        )
    )
    if channel is None:
        raise AppError("channel_not_found", "Configured channel not found.", status_code=404)
    result = run_classification_for_channel(db, channel.id)
    record_audit(
        db,
        actor=editor,
        correlation_id=request.state.correlation_id,
        action="upload_classification.run",
        object_type="channel",
        object_id=channel.id,
        details={key: value for key, value in result.items()},
    )
    db.commit()
    return result


@router.get(
    "/programs/{program_id}/upload-classification-rules",
    response_model=list[UploadClassificationRulePublic],
)
def list_upload_classification_rules(
    program_id: str, db: DbSession, user: CurrentUser
) -> list[UploadClassificationRule]:
    program = get_program_for_org(db, user.organization_id, program_id)
    return list(
        db.scalars(
            select(UploadClassificationRule)
            .where(UploadClassificationRule.program_id == program.id)
            .order_by(UploadClassificationRule.created_at, UploadClassificationRule.id)
        ).all()
    )


@router.post(
    "/programs/{program_id}/upload-classification-rules",
    response_model=UploadClassificationRulePublic,
    status_code=201,
    dependencies=[Depends(require_csrf)],
)
def add_upload_classification_rule(
    program_id: str,
    payload: UploadClassificationRuleCreate,
    request: Request,
    db: DbSession,
    administrator: Annotated[User, Depends(require_any_role(Role.ADMINISTRATOR))],
) -> UploadClassificationRule:
    program = get_program_for_org(db, administrator.organization_id, program_id)
    rule = create_classification_rule(
        db,
        actor=administrator,
        program=program,
        payload=payload,
    )
    classification = run_classification_for_channel(db, program.channel_id)
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="program.upload_classification_rule_create",
        object_type="upload_classification_rule",
        object_id=rule.id,
        details={
            "program_id": program.id,
            "classification": rule.classification,
            "classification_run": classification,
        },
    )
    db.commit()
    db.refresh(rule)
    return rule


@router.delete(
    "/programs/{program_id}/upload-classification-rules/{rule_id}",
    dependencies=[Depends(require_csrf)],
)
def delete_upload_classification_rule(
    program_id: str,
    rule_id: str,
    request: Request,
    db: DbSession,
    administrator: Annotated[User, Depends(require_any_role(Role.ADMINISTRATOR))],
) -> dict[str, str]:
    program = get_program_for_org(db, administrator.organization_id, program_id)
    rule = db.scalar(
        select(UploadClassificationRule).where(
            UploadClassificationRule.id == rule_id,
            UploadClassificationRule.program_id == program.id,
        )
    )
    if rule is None:
        raise AppError(
            "upload_classification_rule_not_found",
            "Upload classification rule not found.",
            status_code=404,
        )
    db.delete(rule)
    db.flush()
    run_classification_for_channel(db, program.channel_id)
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="program.upload_classification_rule_delete",
        object_type="upload_classification_rule",
        object_id=rule_id,
        details={"program_id": program.id},
    )
    db.commit()
    return {"status": "deleted", "rule_id": rule_id}
