from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import and_, or_, select

from app.api.dependencies import (
    DbSession,
    RequestSettings,
    record_audit,
    require_approved_youtube_derivation,
)
from app.enums import AlertSeverity, Role
from app.errors import AppError, NotFoundError
from app.models import Alert, Channel, User, Video
from app.pagination import decode_cursor, encode_cursor
from app.presentation import present_alert
from app.schemas import AlertAction, AlertCreate
from app.security import CurrentUser, require_csrf, require_minimum_role
from app.services.alert_cooldown import lock_alert_fingerprint

router = APIRouter(
    prefix="/alerts",
    tags=["alerts"],
    dependencies=[Depends(require_approved_youtube_derivation)],
)

AlertStatus = Literal["active", "acknowledged", "resolved"]


def _alert_matches_visible_filters(
    item: dict[str, object],
    *,
    query: str,
    alert_type: str | None,
) -> bool:
    if alert_type and item["alert_type"] != alert_type:
        return False
    if not query:
        return True
    searchable = {
        "alert_type": item["alert_type"],
        "title": item["title"],
        "trigger_value": item["trigger_value"],
        "evidence": item["raw_evidence"],
        "recommended_action": item["recommended_action"],
    }
    return query.casefold() in json.dumps(searchable, sort_keys=True, default=str).casefold()


def _alert_for_org(db: DbSession, organization_id: str, alert_id: str) -> Alert:
    alert = db.scalar(
        select(Alert).where(Alert.id == alert_id, Alert.organization_id == organization_id)
    )
    if alert is None:
        raise NotFoundError("Alert", alert_id)
    return alert


def _validate_assignee(db: DbSession, organization_id: str, user_id: str | None) -> str | None:
    if user_id is None:
        return None
    assignee = db.scalar(
        select(User.id).where(
            User.id == user_id,
            User.organization_id == organization_id,
            User.is_active.is_(True),
        )
    )
    if assignee is None:
        raise NotFoundError("User", user_id)
    return assignee


@router.get("")
def list_alerts(
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
    q: str | None = Query(default=None, max_length=200),
    search: str | None = Query(default=None, max_length=200),
    severity: AlertSeverity | None = None,
    status: AlertStatus | None = None,
    type_: str | None = Query(default=None, alias="type", max_length=80),
    alert_type: str | None = Query(default=None, max_length=80),
    active_only: bool | None = None,
    cursor: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, object]:
    statement = select(Alert).where(Alert.organization_id == user.organization_id)
    query = (q or search or "").strip()
    if severity:
        statement = statement.where(Alert.severity == severity)
    if status == "active":
        statement = statement.where(Alert.acknowledged_at.is_(None), Alert.resolved_at.is_(None))
    elif status == "acknowledged":
        statement = statement.where(Alert.acknowledged_at.is_not(None), Alert.resolved_at.is_(None))
    elif status == "resolved":
        statement = statement.where(Alert.resolved_at.is_not(None))
    elif active_only:
        statement = statement.where(Alert.resolved_at.is_(None))
    effective_type = type_ or alert_type
    cursor_value = decode_cursor(cursor) if cursor else None
    if cursor:
        assert cursor_value is not None
        created_at, identifier = cursor_value
        statement = statement.where(
            or_(
                Alert.created_at < created_at,
                and_(Alert.created_at == created_at, Alert.id < identifier),
            )
        )
    ordered = statement.order_by(Alert.created_at.desc(), Alert.id.desc())
    requires_visible_filter = bool(query or effective_type)
    if not requires_visible_filter:
        rows = list(db.scalars(ordered.limit(limit + 1)).all())
        items = rows[:limit]
        presented_items = [present_alert(db, row, settings) for row in items]
        has_next = len(rows) > limit
    else:
        matches: list[tuple[Alert, dict[str, object]]] = []
        batch_size = min(500, max(100, limit * 2))
        scan_statement = ordered
        while len(matches) <= limit:
            batch = list(db.scalars(scan_statement.limit(batch_size)).all())
            if not batch:
                break
            for row in batch:
                presented = present_alert(db, row, settings)
                if _alert_matches_visible_filters(
                    presented,
                    query=query,
                    alert_type=effective_type,
                ):
                    matches.append((row, presented))
                    if len(matches) > limit:
                        break
            if len(matches) > limit or len(batch) < batch_size:
                break
            last = batch[-1]
            scan_statement = ordered.where(
                or_(
                    Alert.created_at < last.created_at,
                    and_(Alert.created_at == last.created_at, Alert.id < last.id),
                )
            )
        selected = matches[:limit]
        items = [row for row, _ in selected]
        presented_items = [presented for _, presented in selected]
        has_next = len(matches) > limit
    return {
        "items": presented_items,
        "next_cursor": (
            encode_cursor(items[-1].created_at, items[-1].id) if has_next and items else None
        ),
        "limit": limit,
    }


@router.post(
    "",
    status_code=201,
    dependencies=[Depends(require_csrf)],
)
def create_alert(
    payload: AlertCreate,
    request: Request,
    db: DbSession,
    analyst: Annotated[User, Depends(require_minimum_role(Role.ANALYST))],
) -> dict[str, object]:
    channel: Channel | None = None
    if payload.channel_id is not None:
        channel = db.scalar(
            select(Channel).where(
                Channel.id == payload.channel_id,
                Channel.organization_id == analyst.organization_id,
            )
        )
        if channel is None:
            raise NotFoundError("Channel", payload.channel_id)
    if payload.video_id is not None:
        video = db.scalar(
            select(Video)
            .join(Channel, Channel.id == Video.channel_id)
            .where(
                Video.id == payload.video_id,
                Channel.organization_id == analyst.organization_id,
            )
        )
        if video is None:
            raise NotFoundError("Video", payload.video_id)
        if channel is not None and video.channel_id != channel.id:
            raise AppError(
                "alert_object_mismatch",
                "The alert video does not belong to the supplied channel.",
                status_code=409,
            )
    fingerprint_payload = {
        "type": payload.alert_type,
        "channel_id": payload.channel_id,
        "video_id": payload.video_id,
        "trigger": payload.trigger_value,
    }
    fingerprint = hashlib.sha256(
        json.dumps(fingerprint_payload, sort_keys=True).encode()
    ).hexdigest()
    lock_alert_fingerprint(
        db,
        organization_id=analyst.organization_id,
        fingerprint=fingerprint,
    )
    cooldown_cutoff = datetime.now(UTC) - timedelta(
        minutes=request.app.state.settings.alert_cooldown_minutes
    )
    existing = db.scalar(
        select(Alert)
        .where(
            Alert.organization_id == analyst.organization_id,
            Alert.fingerprint == fingerprint,
            Alert.created_at >= cooldown_cutoff,
        )
        .order_by(Alert.created_at.desc())
    )
    if existing is not None:
        return present_alert(db, existing, request.app.state.settings)
    alert = Alert(
        organization_id=analyst.organization_id,
        alert_type=payload.alert_type,
        severity=payload.severity,
        channel_id=payload.channel_id,
        video_id=payload.video_id,
        trigger_value=payload.trigger_value,
        evidence=payload.evidence,
        recommended_action=payload.recommended_action,
        fingerprint=fingerprint,
    )
    db.add(alert)
    db.flush()
    record_audit(
        db,
        actor=analyst,
        correlation_id=request.state.correlation_id,
        action="alert.create",
        object_type="alert",
        object_id=alert.id,
        details={
            "alert_type": alert.alert_type,
            "severity": alert.severity.value,
        },
    )
    db.commit()
    db.refresh(alert)
    return present_alert(db, alert, request.app.state.settings)


@router.post(
    "/{alert_id}/acknowledge",
    dependencies=[Depends(require_csrf)],
)
def acknowledge_alert(
    alert_id: str,
    payload: AlertAction,
    request: Request,
    db: DbSession,
    analyst: Annotated[User, Depends(require_minimum_role(Role.ANALYST))],
) -> dict[str, object]:
    alert = _alert_for_org(db, analyst.organization_id, alert_id)
    assignee_id = _validate_assignee(
        db,
        analyst.organization_id,
        payload.assigned_user_id,
    )
    alert.acknowledged_at = datetime.now(UTC)
    alert.assigned_user_id = assignee_id or analyst.id
    record_audit(
        db,
        actor=analyst,
        correlation_id=request.state.correlation_id,
        action="alert.acknowledge",
        object_type="alert",
        object_id=alert.id,
        details={"assigned_user_id": alert.assigned_user_id},
    )
    db.commit()
    db.refresh(alert)
    return present_alert(db, alert, request.app.state.settings)


@router.post(
    "/{alert_id}/resolve",
    dependencies=[Depends(require_csrf)],
)
def resolve_alert(
    alert_id: str,
    payload: AlertAction,
    request: Request,
    db: DbSession,
    editor: Annotated[User, Depends(require_minimum_role(Role.EDITOR))],
) -> dict[str, object]:
    alert = _alert_for_org(db, editor.organization_id, alert_id)
    assignee_id = _validate_assignee(
        db,
        editor.organization_id,
        payload.assigned_user_id,
    )
    alert.resolved_at = datetime.now(UTC)
    alert.assigned_user_id = assignee_id or alert.assigned_user_id
    record_audit(
        db,
        actor=editor,
        correlation_id=request.state.correlation_id,
        action="alert.resolve",
        object_type="alert",
        object_id=alert.id,
        details={"assigned_user_id": alert.assigned_user_id},
    )
    db.commit()
    db.refresh(alert)
    return present_alert(db, alert, request.app.state.settings)
