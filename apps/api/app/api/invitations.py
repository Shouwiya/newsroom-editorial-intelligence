from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import DbSession, record_audit
from app.enums import Role
from app.errors import AppError, NotFoundError
from app.models import Organization, User, UserInvitation
from app.schemas import (
    InvitationAccept,
    InvitationAccepted,
    InvitationCreate,
    InvitationCreated,
    InvitationInspection,
    InvitationPage,
    InvitationPublic,
    InvitationTokenRequest,
)
from app.security import hash_password, require_csrf, require_minimum_role
from app.services.invitations import (
    invitation_for_token,
    invitation_status,
    invitation_token,
    invitation_token_digest,
)

INVITATION_LIFETIME = timedelta(hours=72)

router = APIRouter(prefix="/invitations", tags=["invitations"])
public_router = APIRouter(prefix="/invitation-access", tags=["invitation-access"])


def _present(
    invitation: UserInvitation, *, observed_at: datetime | None = None
) -> InvitationPublic:
    return InvitationPublic(
        id=invitation.id,
        name=invitation.name,
        email=invitation.email,
        role=invitation.role,
        status=invitation_status(invitation, observed_at=observed_at),
        expires_at=invitation.expires_at,
        created_at=invitation.created_at,
    )


def _assert_assignable_role(actor: User, role: Role) -> None:
    if role == Role.PLATFORM_ADMIN and actor.role != Role.PLATFORM_ADMIN:
        raise AppError(
            "platform_role_forbidden",
            "Only a platform administrator can invite a platform administrator.",
            status_code=403,
        )


@router.get("", response_model=InvitationPage)
def list_invitations(
    db: DbSession,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
    status: Literal["pending", "expired", "revoked", "accepted", "all"] = "pending",
    limit: int = Query(default=100, ge=1, le=200),
) -> InvitationPage:
    now = datetime.now(UTC)
    conditions = [UserInvitation.organization_id == administrator.organization_id]
    if status == "accepted":
        conditions.append(UserInvitation.accepted_at.is_not(None))
    elif status == "revoked":
        conditions.extend(
            [UserInvitation.accepted_at.is_(None), UserInvitation.revoked_at.is_not(None)]
        )
    elif status == "expired":
        conditions.extend(
            [
                UserInvitation.accepted_at.is_(None),
                UserInvitation.revoked_at.is_(None),
                UserInvitation.expires_at <= now,
            ]
        )
    elif status == "pending":
        conditions.extend(
            [
                UserInvitation.accepted_at.is_(None),
                UserInvitation.revoked_at.is_(None),
                UserInvitation.expires_at > now,
            ]
        )
    statement = select(UserInvitation).where(*conditions)
    total = int(db.scalar(select(func.count()).select_from(statement.subquery())) or 0)
    rows = list(
        db.scalars(
            statement.order_by(UserInvitation.created_at.desc(), UserInvitation.id.desc()).limit(
                limit
            )
        ).all()
    )
    return InvitationPage(items=[_present(row, observed_at=now) for row in rows], total=total)


@router.post(
    "",
    response_model=InvitationCreated,
    status_code=201,
    dependencies=[Depends(require_csrf)],
)
def create_invitation(
    payload: InvitationCreate,
    request: Request,
    db: DbSession,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> InvitationCreated:
    _assert_assignable_role(administrator, payload.role)
    if db.scalar(select(User.id).where(User.email == payload.email)) is not None:
        raise AppError(
            "invitation_unavailable",
            "An invitation cannot be created for this email address.",
            status_code=409,
        )
    now = datetime.now(UTC)
    pending = db.scalar(
        select(UserInvitation).where(
            UserInvitation.organization_id == administrator.organization_id,
            UserInvitation.email == payload.email,
            UserInvitation.accepted_at.is_(None),
            UserInvitation.revoked_at.is_(None),
        )
    )
    if pending is not None and invitation_status(pending, observed_at=now) == "pending":
        raise AppError(
            "pending_invitation_exists",
            "A pending invitation already exists for this employee.",
            status_code=409,
        )
    if pending is not None:
        pending.revoked_at = now

    raw_token = invitation_token()
    invitation = UserInvitation(
        organization_id=administrator.organization_id,
        name=payload.name,
        email=payload.email,
        role=payload.role,
        token_digest=invitation_token_digest(raw_token),
        expires_at=now + INVITATION_LIFETIME,
        invited_by_user_id=administrator.id,
    )
    db.add(invitation)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            "pending_invitation_exists",
            "A pending invitation already exists for this employee.",
            status_code=409,
        ) from exc
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="invitation.create",
        object_type="user_invitation",
        object_id=invitation.id,
        details={
            "email": invitation.email,
            "role": invitation.role.value,
            "expires_at": invitation.expires_at.isoformat(),
        },
    )
    db.commit()
    db.refresh(invitation)
    return InvitationCreated(**_present(invitation).model_dump(), token=raw_token)


@router.delete(
    "/{invitation_id}",
    response_model=InvitationPublic,
    dependencies=[Depends(require_csrf)],
)
def revoke_invitation(
    invitation_id: str,
    request: Request,
    db: DbSession,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> InvitationPublic:
    invitation = db.scalar(
        select(UserInvitation).where(
            UserInvitation.id == invitation_id,
            UserInvitation.organization_id == administrator.organization_id,
        )
    )
    if invitation is None:
        raise NotFoundError("Invitation", invitation_id)
    if invitation_status(invitation) != "pending":
        raise AppError(
            "invitation_not_pending",
            "Only a pending invitation can be revoked.",
            status_code=409,
        )
    invitation.revoked_at = datetime.now(UTC)
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="invitation.revoke",
        object_type="user_invitation",
        object_id=invitation.id,
        details={"email": invitation.email, "role": invitation.role.value},
    )
    db.commit()
    db.refresh(invitation)
    return _present(invitation)


@public_router.post("/inspect", response_model=InvitationInspection)
def inspect_invitation(payload: InvitationTokenRequest, db: DbSession) -> InvitationInspection:
    invitation = invitation_for_token(db, payload.token)
    if invitation is None:
        raise AppError(
            "invitation_invalid",
            "This invitation link is invalid or no longer available.",
            status_code=404,
        )
    state = invitation_status(invitation)
    if state != "pending":
        return InvitationInspection(status=state)
    organization = db.get(Organization, invitation.organization_id)
    if organization is None:
        raise AppError(
            "invitation_invalid",
            "This invitation link is invalid or no longer available.",
            status_code=404,
        )
    return InvitationInspection(
        status="valid",
        organization_name=organization.name,
        name=invitation.name,
        email=invitation.email,
        role=invitation.role,
        expires_at=invitation.expires_at,
    )


@public_router.post("/accept", response_model=InvitationAccepted)
def accept_invitation(
    payload: InvitationAccept,
    request: Request,
    db: DbSession,
) -> InvitationAccepted:
    invitation = invitation_for_token(db, payload.token, for_update=True)
    if invitation is None:
        raise AppError(
            "invitation_invalid",
            "This invitation link is invalid or no longer available.",
            status_code=404,
        )
    state = invitation_status(invitation)
    if state != "pending":
        raise AppError(
            f"invitation_{state}",
            "This invitation can no longer be accepted.",
            status_code=409,
        )
    if db.scalar(select(User.id).where(User.email == invitation.email)) is not None:
        raise AppError(
            "invitation_unavailable",
            "This invitation can no longer be accepted.",
            status_code=409,
        )
    user = User(
        organization_id=invitation.organization_id,
        name=invitation.name,
        email=invitation.email,
        password_hash=hash_password(payload.password),
        role=invitation.role,
        authentication_provider="local",
        is_active=True,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            "invitation_unavailable",
            "This invitation can no longer be accepted.",
            status_code=409,
        ) from exc
    invitation.accepted_at = datetime.now(UTC)
    invitation.accepted_user_id = user.id
    record_audit(
        db,
        actor=user,
        correlation_id=request.state.correlation_id,
        action="invitation.accept",
        object_type="user_invitation",
        object_id=invitation.id,
        details={"role": user.role.value, "accepted_user_id": user.id},
    )
    db.commit()
    return InvitationAccepted(status="accepted", email=user.email)
