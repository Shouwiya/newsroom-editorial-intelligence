from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request

from app.api.dependencies import DbSession, RequestSettings, record_audit
from app.enums import Role
from app.models import User
from app.security import require_csrf, require_minimum_role
from app.services.owned_analytics import (
    MAX_LOOKBACK_DAYS,
    MAX_VIDEOS_PER_RUN,
    collect_owned_analytics,
)

router = APIRouter(
    prefix="/owned-analytics",
    tags=["owned YouTube analytics"],
)


@router.post("/collect", dependencies=[Depends(require_csrf)])
def collect(
    request: Request,
    db: DbSession,
    settings: RequestSettings,
    analyst: Annotated[
        User,
        Depends(require_minimum_role(Role.ANALYST)),
    ],
    channel_id: str | None = Query(default=None, min_length=1, max_length=36),
    lookback_days: int = Query(
        default=MAX_LOOKBACK_DAYS,
        ge=1,
        le=MAX_LOOKBACK_DAYS,
    ),
    video_limit: int = Query(
        default=MAX_VIDEOS_PER_RUN,
        ge=1,
        le=MAX_VIDEOS_PER_RUN,
    ),
) -> dict[str, Any]:
    result = collect_owned_analytics(
        db,
        settings,
        organization_id=analyst.organization_id,
        channel_id=channel_id,
        lookback_days=lookback_days,
        video_limit=video_limit,
    )
    record_audit(
        db,
        actor=analyst,
        correlation_id=request.state.correlation_id,
        action="owned_analytics.collect",
        object_type="owned_channel" if channel_id else "organization",
        object_id=channel_id or analyst.organization_id,
        details={
            "data_scope": "authorized_first_party_only",
            "metric_scope": result["metric_scope"],
            "requested_start_date": result["requested_start_date"],
            "requested_end_date": result["requested_end_date"],
            "videos_requested": result["videos_requested"],
            "rows_received": result["rows_received"],
            "snapshots_created": result["snapshots_created"],
            "snapshots_updated": result["snapshots_updated"],
        },
    )
    db.commit()
    return result
