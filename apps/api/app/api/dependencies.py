from __future__ import annotations

from typing import Annotated, cast

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import get_db
from app.enums import Provenance
from app.errors import AppError
from app.models import AuditLog, Channel, User
from app.providers.base import Provider
from app.providers.demo import DemoProvider
from app.providers.youtube import YouTubeOfficialProvider
from app.services.quota import QuotaService


def request_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


RequestSettings = Annotated[Settings, Depends(request_settings)]
DbSession = Annotated[Session, Depends(get_db)]


def provider_for(
    *,
    session: Session,
    settings: Settings,
    channel: Channel,
    provider_name: str,
) -> Provider:
    selected = provider_name
    if selected == "auto":
        if channel.provenance == Provenance.MANUAL and not channel.synthetic:
            raise AppError(
                "manual_channel_refresh_unavailable",
                "Manual-only channels are updated through a new manual import. "
                "Choose the official provider explicitly only when live collection "
                "is intended and configured.",
                status_code=409,
            )
        selected = "demo" if channel.synthetic else "youtube_official"
    if selected == "demo":
        return DemoProvider(enabled=settings.demo_mode)
    return YouTubeOfficialProvider(
        api_key=settings.youtube_api_key,
        quota=QuotaService(session, settings),
        initial_lookback_hours=settings.initial_collection_lookback_hours,
    )


def record_audit(
    session: Session,
    *,
    actor: User,
    correlation_id: str,
    action: str,
    object_type: str,
    object_id: str | None,
    details: dict[str, object] | None = None,
) -> None:
    session.add(
        AuditLog(
            organization_id=actor.organization_id,
            actor_user_id=actor.id,
            action=action,
            object_type=object_type,
            object_id=object_id,
            details=details or {},
            correlation_id=correlation_id,
        )
    )
