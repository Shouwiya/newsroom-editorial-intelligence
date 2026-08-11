from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import String, and_, cast, or_, select

from app.api.dependencies import DbSession, RequestSettings, record_audit
from app.enums import DeliveryStatus, Provenance, ReportStatus, Role
from app.errors import AppError
from app.models import Report, User
from app.pagination import decode_cursor, encode_cursor
from app.presentation import present_report_detail, present_report_summary
from app.schemas import ReportApproval, ReportDeliver, ReportGenerate
from app.security import CurrentUser, require_any_role, require_csrf, require_minimum_role
from app.services.collection import organization_live_derivation_allowed
from app.services.report_xlsx import XLSX_MEDIA_TYPE, report_xlsx, report_xlsx_filename
from app.services.reports import (
    deliver_report,
    generate_report,
    get_report,
    regenerate_report,
    report_csv,
    report_requires_live_policy,
    set_report_approval,
)

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("")
def list_reports(
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
    q: str | None = Query(default=None, max_length=200),
    search: str | None = Query(default=None, max_length=200),
    report_type: str | None = None,
    type_: str | None = Query(default=None, alias="type", max_length=40),
    status: ReportStatus | None = None,
    delivery_status: DeliveryStatus | None = None,
    delivery: DeliveryStatus | None = None,
    cursor: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, object]:
    statement = select(Report).where(Report.organization_id == user.organization_id)
    live_policy_access = organization_live_derivation_allowed(
        db,
        organization_id=user.organization_id,
        provenance=Provenance.YOUTUBE_PUBLIC,
        settings=settings,
    )
    query = (q or search or "").strip()
    if query and live_policy_access:
        pattern = f"%{query}%"
        statement = statement.where(
            or_(
                Report.id.ilike(pattern),
                Report.report_type.ilike(pattern),
                Report.version.ilike(pattern),
                cast(Report.content, String).ilike(pattern),
                cast(Report.recipients, String).ilike(pattern),
            )
        )
    effective_type = report_type or type_
    if effective_type:
        statement = statement.where(Report.report_type == effective_type)
    if status:
        statement = statement.where(Report.status == status)
    effective_delivery = delivery_status or delivery
    if effective_delivery:
        statement = statement.where(Report.delivery_status == effective_delivery)
    if cursor:
        generated_at, identifier = decode_cursor(cursor)
        statement = statement.where(
            or_(
                Report.generated_at < generated_at,
                and_(Report.generated_at == generated_at, Report.id < identifier),
            )
        )
    visible_rows: list[Report] = []
    batch_size = min(max(limit + 1, 100), 501)
    while len(visible_rows) <= limit:
        batch = list(
            db.scalars(
                statement.order_by(Report.generated_at.desc(), Report.id.desc()).limit(batch_size)
            ).all()
        )
        if not batch:
            break
        for row in batch:
            if not live_policy_access and report_requires_live_policy(row):
                continue
            if query and not live_policy_access:
                needle = query.casefold()
                searchable_values = (
                    row.id,
                    row.report_type,
                    row.version,
                    json.dumps(row.content, sort_keys=True, default=str),
                    json.dumps(row.recipients, sort_keys=True, default=str),
                )
                if not any(needle in value.casefold() for value in searchable_values):
                    continue
            visible_rows.append(row)
            if len(visible_rows) > limit:
                break
        if len(visible_rows) > limit or len(batch) < batch_size:
            break
        last_examined = batch[-1]
        statement = statement.where(
            or_(
                Report.generated_at < last_examined.generated_at,
                and_(
                    Report.generated_at == last_examined.generated_at,
                    Report.id < last_examined.id,
                ),
            )
        )
    items = visible_rows[:limit]
    return {
        "items": [present_report_summary(row) for row in items],
        "next_cursor": (
            encode_cursor(items[-1].generated_at, items[-1].id)
            if len(visible_rows) > limit and items
            else None
        ),
        "limit": limit,
    }


@router.post(
    "/generate",
    status_code=201,
    dependencies=[Depends(require_csrf)],
)
def generate(
    payload: ReportGenerate,
    request: Request,
    db: DbSession,
    settings: RequestSettings,
    analyst: Annotated[User, Depends(require_minimum_role(Role.ANALYST))],
) -> dict[str, object]:
    report = generate_report(
        db,
        settings=settings,
        organization_id=analyst.organization_id,
        report_type=payload.report_type,
        coverage_start=payload.coverage_start,
        coverage_end=payload.coverage_end,
        report_date=payload.report_date,
        broadcast_slot=payload.broadcast_slot,
        channel_ids=payload.channel_ids,
        checkpoint=payload.checkpoint,
    )
    record_audit(
        db,
        actor=analyst,
        correlation_id=request.state.correlation_id,
        action="report.generate",
        object_type="report",
        object_id=report.id,
        details={
            "report_type": report.report_type,
            "configuration": report.configuration,
            "provider_requests_during_generation": 0,
        },
    )
    db.commit()
    return present_report_detail(report)


@router.post(
    "/{report_id}/regenerate",
    status_code=201,
    dependencies=[Depends(require_csrf)],
)
def regenerate(
    report_id: str,
    request: Request,
    db: DbSession,
    settings: RequestSettings,
    analyst: Annotated[User, Depends(require_minimum_role(Role.ANALYST))],
) -> dict[str, object]:
    source = get_report(
        db,
        analyst.organization_id,
        report_id,
        settings=settings,
    )
    report = regenerate_report(db, settings=settings, report=source)
    record_audit(
        db,
        actor=analyst,
        correlation_id=request.state.correlation_id,
        action="report.regenerate",
        object_type="report",
        object_id=report.id,
        details={
            "source_report_id": source.id,
            "configuration": report.configuration,
            "provider_requests_during_generation": 0,
        },
    )
    db.commit()
    return present_report_detail(report)


@router.post(
    "/{report_id}/approval",
    dependencies=[Depends(require_csrf)],
)
def update_approval(
    report_id: str,
    payload: ReportApproval,
    request: Request,
    db: DbSession,
    settings: RequestSettings,
    editor: Annotated[
        User,
        Depends(require_any_role(Role.EDITOR, Role.ADMINISTRATOR)),
    ],
) -> dict[str, object]:
    report = get_report(
        db,
        editor.organization_id,
        report_id,
        settings=settings,
    )
    set_report_approval(report, action=payload.action, actor_user_id=editor.id)
    record_audit(
        db,
        actor=editor,
        correlation_id=request.state.correlation_id,
        action=f"report.{payload.action}",
        object_type="report",
        object_id=report.id,
        details={"approval_status": report.approval_status, "note": payload.note},
    )
    db.commit()
    return present_report_detail(report)


@router.get("/{report_id}")
def get_one(
    report_id: str,
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
) -> dict[str, object]:
    return present_report_detail(
        get_report(
            db,
            user.organization_id,
            report_id,
            settings=settings,
        )
    )


@router.get("/{report_id}/print", response_class=Response)
def report_print(
    report_id: str,
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
) -> Response:
    report = get_report(
        db,
        user.organization_id,
        report_id,
        settings=settings,
    )
    return Response(report.html_content, media_type="text/html; charset=utf-8")


@router.get("/{report_id}/export.csv", response_class=Response)
def export_report(
    report_id: str,
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
) -> Response:
    report = get_report(
        db,
        user.organization_id,
        report_id,
        settings=settings,
    )
    return Response(
        report_csv(report, session=db, settings=settings),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="gnn-{report.report_type}-{report.id}.csv"'
            )
        },
    )


@router.get("/{report_id}/export.xlsx", response_class=Response)
def export_report_xlsx(
    report_id: str,
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
) -> Response:
    report = get_report(
        db,
        user.organization_id,
        report_id,
        settings=settings,
    )
    workbook: bytes = report_xlsx(report)
    return Response(
        workbook,
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": (f'attachment; filename="{report_xlsx_filename(report)}"')},
    )


@router.post(
    "/{report_id}/deliver",
    dependencies=[Depends(require_csrf)],
)
def deliver(
    report_id: str,
    payload: ReportDeliver,
    request: Request,
    db: DbSession,
    settings: RequestSettings,
    editor: Annotated[
        User,
        Depends(require_any_role(Role.EDITOR, Role.ADMINISTRATOR)),
    ],
) -> dict[str, object]:
    report = get_report(
        db,
        editor.organization_id,
        report_id,
        settings=settings,
    )
    try:
        delivered = deliver_report(
            db,
            settings=settings,
            report=report,
            recipients=payload.recipients,
        )
    except AppError as exc:
        record_audit(
            db,
            actor=editor,
            correlation_id=request.state.correlation_id,
            action="report.deliver_failed",
            object_type="report",
            object_id=report.id,
            details={
                "recipient_count": len(payload.recipients),
                "error_code": exc.code,
                "delivery_status": report.delivery_status.value,
            },
        )
        db.commit()
        raise
    record_audit(
        db,
        actor=editor,
        correlation_id=request.state.correlation_id,
        action="report.deliver",
        object_type="report",
        object_id=delivered.id,
        details={
            "recipient_count": len(payload.recipients),
            "delivery_status": delivered.delivery_status.value,
        },
    )
    db.commit()
    return present_report_detail(delivered)
