from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import UserInvitation


def invitation_token() -> str:
    return secrets.token_urlsafe(48)


def invitation_token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


InvitationState = Literal["pending", "expired", "revoked", "accepted"]


def invitation_status(
    invitation: UserInvitation, *, observed_at: datetime | None = None
) -> InvitationState:
    if invitation.accepted_at is not None:
        return "accepted"
    if invitation.revoked_at is not None:
        return "revoked"
    now = observed_at or datetime.now(UTC)
    expires_at = invitation.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    return "expired" if expires_at <= now else "pending"


def invitation_for_token(
    session: Session, token: str, *, for_update: bool = False
) -> UserInvitation | None:
    statement = select(UserInvitation).where(
        UserInvitation.token_digest == invitation_token_digest(token)
    )
    if for_update:
        statement = statement.with_for_update()
    return session.scalar(statement)
