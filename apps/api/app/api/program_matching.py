from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select

from app.api.dependencies import DbSession, record_audit, require_approved_youtube_derivation
from app.enums import Role
from app.errors import AppError
from app.models import Channel, Program, User, Video, VideoPlaylistMembership, VideoProgramMatch
from app.schemas import (
    ManualProgramMatch,
    PlaylistMembershipRecord,
    ProgramMatchingRunResult,
    VideoProgramMatchPublic,
)
from app.security import CurrentUser, require_any_role, require_csrf
from app.services.program_matching import (
    apply_automatic_match,
    manually_correct_match,
    present_program_match,
    run_matching_for_channel,
)
from app.services.upload_classification import (
    apply_automatic_classification,
    run_classification_for_channel,
)

router = APIRouter(
    prefix="/videos",
    tags=["program-matching"],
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


@router.get("/{video_id}/program-match", response_model=VideoProgramMatchPublic)
def get_video_program_match(
    video_id: str,
    db: DbSession,
    user: CurrentUser,
) -> dict[str, object]:
    video = _video_for_org(db, user.organization_id, video_id)
    match = db.scalar(select(VideoProgramMatch).where(VideoProgramMatch.video_id == video.id))
    if match is None:
        raise AppError(
            "program_match_not_evaluated",
            "This video has not been evaluated against the Program Registry.",
            status_code=404,
        )
    return present_program_match(db, match)


@router.post(
    "/{video_id}/program-match/evaluate",
    response_model=VideoProgramMatchPublic,
    dependencies=[Depends(require_csrf)],
)
def evaluate_video_program_match(
    video_id: str,
    request: Request,
    db: DbSession,
    editor: Annotated[User, Depends(require_any_role(Role.EDITOR, Role.ADMINISTRATOR))],
) -> dict[str, object]:
    video = _video_for_org(db, editor.organization_id, video_id)
    match, changed = apply_automatic_match(db, video)
    classification, classification_changed = apply_automatic_classification(db, video)
    record_audit(
        db,
        actor=editor,
        correlation_id=request.state.correlation_id,
        action="video.program_match_evaluate",
        object_type="video",
        object_id=video.id,
        details={
            "changed": changed,
            "method": match.method,
            "program_id": match.program_id,
            "upload_classification": classification.classification,
            "upload_classification_changed": classification_changed,
        },
    )
    db.commit()
    return present_program_match(db, match)


@router.patch(
    "/{video_id}/program-match",
    response_model=VideoProgramMatchPublic,
    dependencies=[Depends(require_csrf)],
)
def correct_video_program_match(
    video_id: str,
    payload: ManualProgramMatch,
    request: Request,
    db: DbSession,
    administrator: Annotated[User, Depends(require_any_role(Role.ADMINISTRATOR))],
) -> dict[str, object]:
    video = _video_for_org(db, administrator.organization_id, video_id)
    match = manually_correct_match(
        db,
        actor=administrator,
        video=video,
        program_id=payload.program_id,
        note=payload.note,
    )
    classification, classification_changed = apply_automatic_classification(db, video)
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="video.program_match_correct",
        object_type="video",
        object_id=video.id,
        details={
            "program_id": payload.program_id,
            "upload_classification": classification.classification,
            "upload_classification_changed": classification_changed,
        },
    )
    db.commit()
    db.refresh(match)
    return present_program_match(db, match)


@router.post(
    "/{video_id}/playlist-memberships",
    dependencies=[Depends(require_csrf)],
)
def record_playlist_membership(
    video_id: str,
    payload: PlaylistMembershipRecord,
    request: Request,
    db: DbSession,
    administrator: Annotated[User, Depends(require_any_role(Role.ADMINISTRATOR))],
) -> dict[str, object]:
    video = _video_for_org(db, administrator.organization_id, video_id)
    official_program = db.scalar(
        select(Program).where(
            Program.channel_id == video.channel_id,
            Program.official_youtube_playlist_id == payload.playlist_id,
        )
    )
    if official_program is None:
        raise AppError(
            "unknown_program_playlist",
            "The playlist is not registered as an official program playlist for this channel.",
            status_code=409,
        )
    membership = db.scalar(
        select(VideoPlaylistMembership).where(
            VideoPlaylistMembership.video_id == video.id,
            VideoPlaylistMembership.playlist_id == payload.playlist_id,
        )
    )
    if membership is None:
        membership = VideoPlaylistMembership(
            video_id=video.id,
            playlist_id=payload.playlist_id,
            source="admin_confirmed",
            observed_at=payload.observed_at or datetime.now(UTC),
            recorded_by_id=administrator.id,
        )
        db.add(membership)
    membership.is_active = payload.is_active
    membership.observed_at = payload.observed_at or datetime.now(UTC)
    membership.recorded_by_id = administrator.id
    match, _changed = apply_automatic_match(db, video)
    classification, classification_changed = apply_automatic_classification(db, video)
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="video.playlist_membership_record",
        object_type="video",
        object_id=video.id,
        details={
            "playlist_id": payload.playlist_id,
            "is_active": payload.is_active,
            "upload_classification": classification.classification,
            "upload_classification_changed": classification_changed,
        },
    )
    db.commit()
    return {
        "membership_id": membership.id,
        "playlist_id": membership.playlist_id,
        "is_active": membership.is_active,
        "match": present_program_match(db, match),
    }


@router.post(
    "/matching/run/{channel_id}",
    response_model=ProgramMatchingRunResult,
    dependencies=[Depends(require_csrf)],
)
def run_channel_program_matching(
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
    result = run_matching_for_channel(db, channel.id)
    classification = run_classification_for_channel(db, channel.id)
    audit_details: dict[str, object] = {key: value for key, value in result.items()}
    audit_details["upload_classification"] = classification
    record_audit(
        db,
        actor=editor,
        correlation_id=request.state.correlation_id,
        action="program_matching.run",
        object_type="channel",
        object_id=channel.id,
        details=audit_details,
    )
    db.commit()
    return result
