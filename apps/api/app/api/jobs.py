from __future__ import annotations

import csv
from datetime import datetime
from io import StringIO
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile
from pydantic import ValidationError
from sqlalchemy import select

from app.api.dependencies import DbSession, provider_for
from app.enums import Role
from app.errors import AppError, NotFoundError
from app.models import CollectionJob, User
from app.schemas import (
    CollectRequest,
    JobPublic,
    ManualImportRequest,
    ManualImportRow,
)
from app.security import CurrentUser, require_csrf, require_minimum_role
from app.services.collection import (
    collect_channel,
    get_channel_for_org,
    import_manual_rows,
)
from app.services.job_queue import enqueue_collection_job

router = APIRouter(prefix="/jobs", tags=["collection jobs"])
MAX_IMPORT_BYTES = 5 * 1024 * 1024
ALLOWED_CSV_TYPES = {"text/csv", "application/csv", "application/vnd.ms-excel"}


@router.get("", response_model=list[JobPublic])
def list_jobs(
    db: DbSession,
    user: CurrentUser,
    status: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> list[CollectionJob]:
    statement = select(CollectionJob).where(CollectionJob.organization_id == user.organization_id)
    if status:
        statement = statement.where(CollectionJob.status == status)
    return list(db.scalars(statement.order_by(CollectionJob.created_at.desc()).limit(limit)).all())


@router.get("/{job_id}", response_model=JobPublic)
def get_job(job_id: str, db: DbSession, user: CurrentUser) -> CollectionJob:
    job = db.scalar(
        select(CollectionJob).where(
            CollectionJob.id == job_id,
            CollectionJob.organization_id == user.organization_id,
        )
    )
    if job is None:
        raise NotFoundError("Collection job", job_id)
    return job


@router.post(
    "/collect",
    response_model=JobPublic,
    dependencies=[Depends(require_csrf)],
)
async def start_collection(
    payload: CollectRequest,
    request: Request,
    response: Response,
    db: DbSession,
    analyst: Annotated[User, Depends(require_minimum_role(Role.ANALYST))],
) -> CollectionJob:
    channel = get_channel_for_org(db, analyst.organization_id, payload.channel_id)
    provider = provider_for(
        session=db,
        settings=request.app.state.settings,
        channel=channel,
        provider_name=payload.provider,
    )
    idempotency_key = payload.idempotency_key or f"api:{uuid4()}"
    settings = request.app.state.settings
    if settings.demo_mode and not settings.redis_url.strip():
        return await collect_channel(
            db,
            settings=settings,
            channel=channel,
            provider=provider,
            idempotency_key=idempotency_key,
            correlation_id=request.state.correlation_id,
            priority=payload.priority,
        )
    if not settings.redis_url.strip():
        raise AppError(
            "collection_queue_required",
            "API collection requires the worker queue. Use the operator CLI only "
            "for an intentional foreground collection.",
            status_code=503,
        )
    response.status_code = 202
    return enqueue_collection_job(
        db,
        settings=settings,
        channel=channel,
        provider_name=provider.name,
        idempotency_key=idempotency_key,
        correlation_id=request.state.correlation_id,
        priority=payload.priority,
    )


@router.post(
    "/import",
    response_model=list[JobPublic],
    dependencies=[Depends(require_csrf)],
)
async def import_json(
    payload: ManualImportRequest,
    request: Request,
    db: DbSession,
    analyst: Annotated[User, Depends(require_minimum_role(Role.ANALYST))],
) -> list[CollectionJob]:
    return await import_manual_rows(
        db,
        settings=request.app.state.settings,
        organization_id=analyst.organization_id,
        rows=payload.rows,
        idempotency_key=payload.idempotency_key,
        correlation_id=request.state.correlation_id,
    )


@router.post(
    "/import.csv",
    response_model=list[JobPublic],
    dependencies=[Depends(require_csrf)],
)
async def import_csv(
    request: Request,
    db: DbSession,
    analyst: Annotated[User, Depends(require_minimum_role(Role.ANALYST))],
    file: Annotated[UploadFile, File()],
    idempotency_key: str = Query(min_length=8, max_length=200),
) -> list[CollectionJob]:
    if file.content_type not in ALLOWED_CSV_TYPES:
        raise AppError(
            "invalid_file_type",
            "Manual import accepts CSV files only.",
            status_code=415,
            details={"allowed_mime_types": sorted(ALLOWED_CSV_TYPES)},
        )
    raw = await file.read(MAX_IMPORT_BYTES + 1)
    if len(raw) > MAX_IMPORT_BYTES:
        raise AppError(
            "file_too_large",
            "The CSV exceeds the 5 MiB import limit.",
            status_code=413,
        )
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AppError("invalid_csv_encoding", "CSV files must use UTF-8 encoding.") from exc
    rows: list[ManualImportRow] = []
    try:
        for row_number, row in enumerate(csv.DictReader(StringIO(text)), start=2):
            tags = [item.strip() for item in (row.get("tags") or "").split("|") if item.strip()]
            try:
                parsed = ManualImportRow.model_validate(
                    {
                        "youtube_video_id": row.get("youtube_video_id"),
                        "channel_youtube_id": row.get("channel_youtube_id"),
                        "channel_name": row.get("channel_name"),
                        "title": row.get("title"),
                        "published_at": datetime.fromisoformat(
                            (row.get("published_at") or "").replace("Z", "+00:00")
                        ),
                        "view_count": int(row.get("view_count") or ""),
                        "like_count": (int(row["like_count"]) if row.get("like_count") else None),
                        "comment_count": (
                            int(row["comment_count"]) if row.get("comment_count") else None
                        ),
                        "description": row.get("description") or "",
                        "duration_seconds": (
                            int(row["duration_seconds"]) if row.get("duration_seconds") else None
                        ),
                        "tags": tags,
                    }
                )
            except (ValueError, ValidationError) as exc:
                raise AppError(
                    "invalid_csv_row",
                    f"CSV row {row_number} is invalid.",
                    field_errors=[{"field": "row", "message": str(exc), "row": row_number}],
                ) from exc
            rows.append(parsed)
    except csv.Error as exc:
        raise AppError("invalid_csv", "The uploaded CSV is malformed.") from exc
    if not rows:
        raise AppError("empty_csv", "The CSV contains no data rows.")
    return await import_manual_rows(
        db,
        settings=request.app.state.settings,
        organization_id=analyst.organization_id,
        rows=rows,
        idempotency_key=idempotency_key,
        correlation_id=request.state.correlation_id,
    )
