from __future__ import annotations

from datetime import time
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.dependencies import DbSession, record_audit
from app.enums import Role
from app.models import Program, ProgramAlias, ProgramHost, ProgramSchedule, User
from app.schemas import KnownProgramImportResult, ProgramCreate, ProgramPublic, ProgramUpdate
from app.security import CurrentUser, require_csrf, require_minimum_role
from app.services.program_registry import (
    create_program,
    get_program_for_org,
    import_known_programs,
    present_program,
    update_program,
)

router = APIRouter(prefix="/programs", tags=["programs"])


@router.get("")
def list_programs(
    db: DbSession,
    user: CurrentUser,
    channel_id: str | None = Query(default=None, max_length=36),
    slot: time | None = None,
    active: bool | None = None,
    q: str | None = Query(default=None, max_length=240),
    limit: int = Query(default=200, ge=1, le=500),
) -> dict[str, object]:
    statement = (
        select(Program)
        .options(
            selectinload(Program.channel),
            selectinload(Program.aliases),
            selectinload(Program.hosts),
            selectinload(Program.schedules),
        )
        .where(Program.organization_id == user.organization_id)
    )
    if channel_id:
        statement = statement.where(Program.channel_id == channel_id)
    if active is not None:
        statement = statement.where(Program.is_active == active)
    if slot is not None:
        statement = statement.where(Program.schedules.any(ProgramSchedule.broadcast_time == slot))
    query = (q or "").strip()
    if query:
        pattern = f"%{query}%"
        statement = statement.where(
            Program.canonical_name.ilike(pattern)
            | Program.aliases.any(ProgramAlias.alias.ilike(pattern))
            | Program.hosts.any(ProgramHost.name.ilike(pattern))
        )
    programs = list(
        db.scalars(statement.order_by(Program.canonical_name, Program.id).limit(limit)).all()
    )
    return {
        "items": [present_program(program) for program in programs],
        "total": len(programs),
        "limit": limit,
    }


@router.post(
    "",
    response_model=ProgramPublic,
    status_code=201,
    dependencies=[Depends(require_csrf)],
)
def create_program_endpoint(
    payload: ProgramCreate,
    request: Request,
    db: DbSession,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> dict[str, object]:
    program = create_program(db, actor=administrator, payload=payload)
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="program.create",
        object_type="program",
        object_id=program.id,
        details={"channel_id": program.channel_id, "canonical_name": program.canonical_name},
    )
    db.commit()
    return present_program(program)


@router.post(
    "/import-known",
    response_model=KnownProgramImportResult,
    dependencies=[Depends(require_csrf)],
)
def import_known_programs_endpoint(
    request: Request,
    db: DbSession,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> dict[str, object]:
    created, skipped, missing = import_known_programs(db, actor=administrator)
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="program.import_known",
        object_type="program_registry",
        object_id=None,
        details={
            "created_count": len(created),
            "skipped_count": len(skipped),
            "missing_channels": missing,
        },
    )
    db.commit()
    return {
        "created": [present_program(program) for program in created],
        "skipped_existing": skipped,
        "missing_channels": missing,
    }


@router.get("/{program_id}", response_model=ProgramPublic)
def get_program(
    program_id: str,
    db: DbSession,
    user: CurrentUser,
) -> dict[str, object]:
    program = db.scalar(
        select(Program)
        .options(
            selectinload(Program.channel),
            selectinload(Program.aliases),
            selectinload(Program.hosts),
            selectinload(Program.schedules),
        )
        .where(
            Program.id == program_id,
            Program.organization_id == user.organization_id,
        )
    )
    if program is None:
        get_program_for_org(db, user.organization_id, program_id)
        raise AssertionError("unreachable")
    return present_program(program)


@router.patch(
    "/{program_id}",
    response_model=ProgramPublic,
    dependencies=[Depends(require_csrf)],
)
def update_program_endpoint(
    program_id: str,
    payload: ProgramUpdate,
    request: Request,
    db: DbSession,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> dict[str, object]:
    program = get_program_for_org(db, administrator.organization_id, program_id)
    fields = update_program(db, actor=administrator, program=program, payload=payload)
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="program.update",
        object_type="program",
        object_id=program.id,
        details={"fields": fields},
    )
    db.commit()
    return present_program(program)
