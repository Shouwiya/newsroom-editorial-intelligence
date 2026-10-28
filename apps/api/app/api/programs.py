from __future__ import annotations

from datetime import time
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.dependencies import DbSession, RequestSettings, record_audit
from app.enums import Provenance, Role
from app.errors import AppError
from app.models import Program, ProgramAlias, ProgramHost, ProgramMatchRule, ProgramSchedule, User
from app.schemas import (
    KnownProgramImportResult,
    ProgramAliasInput,
    ProgramCandidateApproval,
    ProgramCreate,
    ProgramMatchRuleCreate,
    ProgramMatchRulePublic,
    ProgramPublic,
    ProgramScheduleInput,
    ProgramUpdate,
)
from app.security import CurrentUser, require_csrf, require_minimum_role
from app.services.program_candidates import (
    CANDIDATE_MIN_OCCURRENCES,
    CANDIDATE_WINDOW_DAYS,
    get_program_candidate,
    ignore_program_candidate,
    list_program_candidates,
)
from app.services.program_matching import create_match_rule, run_matching_for_channel
from app.services.program_registry import (
    KNOWN_BROADCAST_DAYS,
    create_program,
    get_program_for_org,
    import_known_programs,
    present_program,
    update_program,
)
from app.services.upload_classification import run_classification_for_channel
from app.youtube_policy import (
    organization_youtube_derivation_allowed,
    require_youtube_derivation_approval,
)

router = APIRouter(prefix="/programs", tags=["programs"])


def _program_derivation_allowed(
    db: DbSession, settings: RequestSettings, organization_id: str
) -> bool:
    return organization_youtube_derivation_allowed(
        db,
        organization_id=organization_id,
        provenance=Provenance.YOUTUBE_PUBLIC,
        settings=settings,
    )


def _require_program_derivation(
    db: DbSession, settings: RequestSettings, organization_id: str
) -> None:
    require_youtube_derivation_approval(
        db,
        organization_id=organization_id,
        provenance=Provenance.YOUTUBE_PUBLIC,
        settings=settings,
    )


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
    settings: RequestSettings,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> dict[str, object]:
    program = create_program(db, actor=administrator, payload=payload)
    allowed = _program_derivation_allowed(db, settings, administrator.organization_id)
    matching = run_matching_for_channel(db, program.channel_id) if allowed else None
    classification = run_classification_for_channel(db, program.channel_id) if allowed else None
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="program.create",
        object_type="program",
        object_id=program.id,
        details={
            "channel_id": program.channel_id,
            "canonical_name": program.canonical_name,
            "matching": matching,
            "upload_classification": classification,
        },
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
    settings: RequestSettings,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> dict[str, object]:
    created, skipped, missing = import_known_programs(db, actor=administrator)
    allowed = _program_derivation_allowed(db, settings, administrator.organization_id)
    matching = (
        {
            channel_id: run_matching_for_channel(db, channel_id)
            for channel_id in sorted({program.channel_id for program in created})
        }
        if allowed
        else {}
    )
    classification = (
        {channel_id: run_classification_for_channel(db, channel_id) for channel_id in matching}
        if allowed
        else {}
    )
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
            "matching": matching,
            "upload_classification": classification,
        },
    )
    db.commit()
    return {
        "created": [present_program(program) for program in created],
        "skipped_existing": skipped,
        "missing_channels": missing,
    }


@router.get("/candidates")
def program_candidates_endpoint(
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
) -> dict[str, object]:
    _require_program_derivation(db, settings, user.organization_id)
    candidates = list_program_candidates(db, organization_id=user.organization_id)
    return {
        "items": [candidate.public() for candidate in candidates],
        "total": len(candidates),
        "window_days": CANDIDATE_WINDOW_DAYS,
        "minimum_occurrences": CANDIDATE_MIN_OCCURRENCES,
    }


@router.post(
    "/candidates/{candidate_id}/approve",
    response_model=ProgramPublic,
    status_code=201,
    dependencies=[Depends(require_csrf)],
)
def approve_program_candidate_endpoint(
    candidate_id: str,
    payload: ProgramCandidateApproval,
    request: Request,
    db: DbSession,
    settings: RequestSettings,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> dict[str, object]:
    _require_program_derivation(db, settings, administrator.organization_id)
    candidate = get_program_candidate(
        db,
        organization_id=administrator.organization_id,
        candidate_id=candidate_id,
    )
    if candidate is None:
        raise AppError(
            "program_candidate_not_found",
            "The recurring program candidate is no longer available.",
            status_code=404,
        )
    canonical_name = payload.canonical_name or candidate.likely_name
    aliases = [ProgramAliasInput(alias=candidate.likely_name), *payload.aliases]
    schedules = payload.schedules
    if schedules is None:
        schedules = (
            [
                ProgramScheduleInput(
                    broadcast_time=time.fromisoformat(candidate.likely_slot),
                    broadcast_days=KNOWN_BROADCAST_DAYS,
                )
            ]
            if candidate.likely_slot
            else []
        )
    program = create_program(
        db,
        actor=administrator,
        payload=ProgramCreate(
            channel_id=candidate.channel_id,
            canonical_name=canonical_name,
            aliases=aliases,
            hosts=payload.hosts,
            schedules=schedules,
            official_youtube_playlist_id=payload.official_youtube_playlist_id,
            official_youtube_playlist_url=payload.official_youtube_playlist_url,
            typical_duration_min_minutes=payload.typical_duration_min_minutes,
            typical_duration_max_minutes=payload.typical_duration_max_minutes,
            is_active=payload.is_active,
            notes=payload.notes,
        ),
    )
    rule = create_match_rule(
        db,
        actor=administrator,
        program=program,
        payload=ProgramMatchRuleCreate(
            rule_type="contains",
            pattern=candidate.likely_name,
        ),
    )
    matching = run_matching_for_channel(db, program.channel_id)
    classification = run_classification_for_channel(db, program.channel_id)
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="program.candidate_approve",
        object_type="program",
        object_id=program.id,
        details={
            "candidate_id": candidate.id,
            "candidate_method": candidate.public()["method"],
            "occurrence_count": candidate.occurrence_count,
            "rule_id": rule.id,
            "matching": matching,
            "upload_classification": classification,
        },
    )
    db.commit()
    return present_program(program)


@router.post(
    "/candidates/{candidate_id}/ignore",
    dependencies=[Depends(require_csrf)],
)
def ignore_program_candidate_endpoint(
    candidate_id: str,
    request: Request,
    db: DbSession,
    settings: RequestSettings,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> dict[str, str]:
    _require_program_derivation(db, settings, administrator.organization_id)
    candidate = ignore_program_candidate(
        db,
        actor=administrator,
        candidate_id=candidate_id,
    )
    if candidate is None:
        raise AppError(
            "program_candidate_not_found",
            "The recurring program candidate is no longer available.",
            status_code=404,
        )
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="program.candidate_ignore",
        object_type="program_candidate",
        object_id=candidate.id,
        details={
            "channel_id": candidate.channel_id,
            "likely_name": candidate.likely_name,
            "occurrence_count": candidate.occurrence_count,
        },
    )
    db.commit()
    return {"status": "ignored", "candidate_id": candidate.id}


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
    settings: RequestSettings,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> dict[str, object]:
    program = get_program_for_org(db, administrator.organization_id, program_id)
    fields = update_program(db, actor=administrator, program=program, payload=payload)
    allowed = _program_derivation_allowed(db, settings, administrator.organization_id)
    matching = run_matching_for_channel(db, program.channel_id) if allowed else None
    classification = run_classification_for_channel(db, program.channel_id) if allowed else None
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="program.update",
        object_type="program",
        object_id=program.id,
        details={
            "fields": fields,
            "matching": matching,
            "upload_classification": classification,
        },
    )
    db.commit()
    return present_program(program)


@router.get("/{program_id}/match-rules", response_model=list[ProgramMatchRulePublic])
def list_program_match_rules(
    program_id: str,
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
) -> list[ProgramMatchRule]:
    _require_program_derivation(db, settings, user.organization_id)
    program = get_program_for_org(db, user.organization_id, program_id)
    return list(
        db.scalars(
            select(ProgramMatchRule)
            .where(ProgramMatchRule.program_id == program.id)
            .order_by(ProgramMatchRule.created_at, ProgramMatchRule.id)
        ).all()
    )


@router.post(
    "/{program_id}/match-rules",
    response_model=ProgramMatchRulePublic,
    status_code=201,
    dependencies=[Depends(require_csrf)],
)
def add_program_match_rule(
    program_id: str,
    payload: ProgramMatchRuleCreate,
    request: Request,
    db: DbSession,
    settings: RequestSettings,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> ProgramMatchRule:
    _require_program_derivation(db, settings, administrator.organization_id)
    program = get_program_for_org(db, administrator.organization_id, program_id)
    rule = create_match_rule(db, actor=administrator, program=program, payload=payload)
    matching = run_matching_for_channel(db, program.channel_id)
    classification = run_classification_for_channel(db, program.channel_id)
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="program.match_rule_create",
        object_type="program_match_rule",
        object_id=rule.id,
        details={
            "program_id": program.id,
            "rule_type": rule.rule_type,
            "matching": matching,
            "upload_classification": classification,
        },
    )
    db.commit()
    db.refresh(rule)
    return rule


@router.delete(
    "/{program_id}/match-rules/{rule_id}",
    dependencies=[Depends(require_csrf)],
)
def delete_program_match_rule(
    program_id: str,
    rule_id: str,
    request: Request,
    db: DbSession,
    settings: RequestSettings,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> dict[str, str]:
    _require_program_derivation(db, settings, administrator.organization_id)
    program = get_program_for_org(db, administrator.organization_id, program_id)
    rule = db.scalar(
        select(ProgramMatchRule).where(
            ProgramMatchRule.id == rule_id,
            ProgramMatchRule.program_id == program.id,
        )
    )
    if rule is None:
        raise AppError("program_match_rule_not_found", "Match rule not found.", status_code=404)
    db.delete(rule)
    db.flush()
    matching = run_matching_for_channel(db, program.channel_id)
    classification = run_classification_for_channel(db, program.channel_id)
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="program.match_rule_delete",
        object_type="program_match_rule",
        object_id=rule_id,
        details={
            "program_id": program.id,
            "matching": matching,
            "upload_classification": classification,
        },
    )
    db.commit()
    return {"status": "deleted", "rule_id": rule_id}
