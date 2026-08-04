from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.errors import AppError
from app.models import (
    Program,
    ProgramMatchRule,
    ProgramSchedule,
    User,
    Video,
    VideoPlaylistMembership,
    VideoProgramMatch,
    VideoProgramMatchHistory,
)
from app.schemas import ProgramMatchRuleCreate
from app.services.review_queue import sync_video_review_items


@dataclass(frozen=True, slots=True)
class MatchDecision:
    program_id: str | None
    method: str
    confidence: float
    evidence: dict[str, object]
    review_status: str


def normalize_match_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    characters = [
        " " if unicodedata.category(character)[0] in {"P", "S", "Z"} else character
        for character in value
    ]
    return " ".join("".join(characters).split())


def _safe_regex(pattern: str) -> re.Pattern[str]:
    if re.search(r"\\[1-9]|\(\?[:=!<]|\([^)]*[+*][^)]*\)[+*]", pattern):
        raise AppError(
            "unsafe_program_regex",
            "Use a bounded regular expression without backreferences, lookarounds, "
            "or nested repetition.",
            status_code=422,
        )
    try:
        return re.compile(pattern, re.IGNORECASE)
    except re.error as error:
        raise AppError(
            "invalid_program_regex",
            f"The approved regular expression is invalid: {error.msg}.",
            status_code=422,
        ) from error


def create_match_rule(
    db: Session, *, actor: User, program: Program, payload: ProgramMatchRuleCreate
) -> ProgramMatchRule:
    pattern = " ".join(unicodedata.normalize("NFKC", payload.pattern).split())
    normalized = normalize_match_text(pattern)
    if payload.rule_type == "regex":
        _safe_regex(pattern)
        normalized = pattern
    existing = db.scalar(
        select(ProgramMatchRule.id).where(
            ProgramMatchRule.program_id == program.id,
            ProgramMatchRule.rule_type == payload.rule_type,
            ProgramMatchRule.normalized_pattern == normalized,
        )
    )
    if existing is not None:
        raise AppError(
            "duplicate_program_match_rule",
            "An equivalent approved match rule already exists for this program.",
            status_code=409,
        )
    rule = ProgramMatchRule(
        program_id=program.id,
        rule_type=payload.rule_type,
        pattern=pattern,
        normalized_pattern=normalized,
        is_active=payload.is_active,
        created_by_id=actor.id,
    )
    db.add(rule)
    db.flush()
    return rule


def _schedule_applies(schedule: ProgramSchedule, published_at: datetime) -> bool:
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=UTC)
    local = published_at.astimezone(ZoneInfo(schedule.timezone))
    local_date = local.date()
    if schedule.effective_start and local_date < schedule.effective_start:
        return False
    if schedule.effective_end and local_date > schedule.effective_end:
        return False
    if local.strftime("%A").lower() not in schedule.broadcast_days:
        return False
    start = schedule.expected_upload_start
    end = schedule.expected_upload_end
    observed = local.time().replace(tzinfo=None)
    if start is None and end is None:
        return False
    if start is not None and end is None:
        return observed >= start
    if start is None and end is not None:
        return observed <= end
    assert start is not None and end is not None
    return start <= observed <= end if start <= end else observed >= start or observed <= end


def _ambiguous(method: str, program_ids: set[str]) -> MatchDecision:
    return MatchDecision(
        program_id=None,
        method="unresolved",
        confidence=0.0,
        evidence={
            "reason": f"multiple_{method}_candidates",
            "candidate_program_ids": sorted(program_ids),
        },
        review_status="pending_review",
    )


def evaluate_video_match(db: Session, video: Video) -> MatchDecision:
    programs = list(
        db.scalars(
            select(Program)
            .options(
                selectinload(Program.aliases),
                selectinload(Program.schedules),
                selectinload(Program.match_rules),
            )
            .where(Program.channel_id == video.channel_id, Program.is_active.is_(True))
            .order_by(Program.canonical_name, Program.id)
        ).all()
    )
    if not programs:
        return MatchDecision(
            None,
            "unresolved",
            0.0,
            {"reason": "no_active_programs_for_channel"},
            "pending_review",
        )

    memberships = set(
        db.scalars(
            select(VideoPlaylistMembership.playlist_id).where(
                VideoPlaylistMembership.video_id == video.id,
                VideoPlaylistMembership.is_active.is_(True),
            )
        ).all()
    )
    playlist_candidates = {
        program.id for program in programs if program.official_youtube_playlist_id in memberships
    }
    if len(playlist_candidates) == 1:
        program_id = next(iter(playlist_candidates))
        return MatchDecision(
            program_id,
            "official_playlist",
            1.0,
            {
                "playlist_id": next(
                    program.official_youtube_playlist_id
                    for program in programs
                    if program.id == program_id
                )
            },
            "auto_matched",
        )
    if playlist_candidates:
        return _ambiguous("official_playlist", playlist_candidates)

    normalized_title = normalize_match_text(video.title)
    exact_candidates = {
        program.id
        for program in programs
        if any(normalize_match_text(alias.alias) == normalized_title for alias in program.aliases)
    }
    if len(exact_candidates) == 1:
        return MatchDecision(
            next(iter(exact_candidates)),
            "exact_alias",
            0.98,
            {"normalized_title": normalized_title},
            "auto_matched",
        )
    if exact_candidates:
        return _ambiguous("exact_alias", exact_candidates)

    rule_candidates: set[str] = set()
    matched_rules: list[str] = []
    for program in programs:
        for rule in program.match_rules:
            if not rule.is_active:
                continue
            matches = (
                f" {rule.normalized_pattern} " in f" {normalized_title} "
                if rule.rule_type == "contains"
                else bool(_safe_regex(rule.pattern).search(video.title))
            )
            if matches:
                rule_candidates.add(program.id)
                matched_rules.append(rule.id)
    if len(rule_candidates) == 1:
        return MatchDecision(
            next(iter(rule_candidates)),
            "approved_rule",
            0.9,
            {"rule_ids": sorted(matched_rules)},
            "auto_matched",
        )
    if rule_candidates:
        return _ambiguous("approved_rule", rule_candidates)

    schedule_candidates: set[str] = set()
    alias_evidence: dict[str, list[str]] = {}
    for program in programs:
        contained = sorted(
            {
                alias.id
                for alias in program.aliases
                if f" {normalize_match_text(alias.alias)} " in f" {normalized_title} "
            }
        )
        if contained and any(
            _schedule_applies(schedule, video.published_at) for schedule in program.schedules
        ):
            schedule_candidates.add(program.id)
            alias_evidence[program.id] = contained
    if len(schedule_candidates) == 1:
        program_id = next(iter(schedule_candidates))
        return MatchDecision(
            program_id,
            "schedule_alias",
            0.75,
            {
                "alias_ids": alias_evidence[program_id],
                "published_at": video.published_at.isoformat(),
            },
            "auto_matched",
        )
    if schedule_candidates:
        return _ambiguous("schedule_alias", schedule_candidates)
    return MatchDecision(
        None,
        "unresolved",
        0.0,
        {"reason": "no_deterministic_match"},
        "pending_review",
    )


def _same_decision(current: VideoProgramMatch, decision: MatchDecision) -> bool:
    return (
        current.program_id == decision.program_id
        and current.method == decision.method
        and current.confidence == decision.confidence
        and current.evidence == decision.evidence
        and current.review_status == decision.review_status
    )


def apply_automatic_match(db: Session, video: Video) -> tuple[VideoProgramMatch, bool]:
    current = db.scalar(select(VideoProgramMatch).where(VideoProgramMatch.video_id == video.id))
    if current is not None and current.method == "manual_correction":
        sync_video_review_items(db, video)
        return current, False
    decision = evaluate_video_match(db, video)
    if current is not None and _same_decision(current, decision):
        sync_video_review_items(db, video)
        return current, False
    now = datetime.now(UTC)
    previous_program_id = current.program_id if current else None
    if current is None:
        current = VideoProgramMatch(
            video_id=video.id,
            program_id=decision.program_id,
            method=decision.method,
            confidence=decision.confidence,
            evidence=decision.evidence,
            review_status=decision.review_status,
            matched_at=now,
        )
        db.add(current)
    else:
        current.program_id = decision.program_id
        current.method = decision.method
        current.confidence = decision.confidence
        current.evidence = decision.evidence
        current.review_status = decision.review_status
        current.matched_at = now
        current.reviewed_by_id = None
        current.reviewed_at = None
        current.reviewer_note = None
    db.add(
        VideoProgramMatchHistory(
            video_id=video.id,
            from_program_id=previous_program_id,
            to_program_id=decision.program_id,
            method=decision.method,
            confidence=decision.confidence,
            evidence=decision.evidence,
            action="automatic_evaluation",
        )
    )
    db.flush()
    sync_video_review_items(db, video)
    return current, True


def manually_correct_match(
    db: Session,
    *,
    actor: User,
    video: Video,
    program_id: str | None,
    note: str,
) -> VideoProgramMatch:
    if program_id is not None:
        program = db.scalar(
            select(Program).where(
                Program.id == program_id,
                Program.organization_id == actor.organization_id,
                Program.channel_id == video.channel_id,
            )
        )
        if program is None:
            raise AppError(
                "invalid_program_match",
                "The selected program does not belong to this video's configured channel.",
                status_code=409,
            )
    current = db.scalar(select(VideoProgramMatch).where(VideoProgramMatch.video_id == video.id))
    now = datetime.now(UTC)
    previous_program_id = current.program_id if current else None
    if current is None:
        current = VideoProgramMatch(
            video_id=video.id,
            matched_at=now,
            method="manual_correction",
            confidence=1.0,
            evidence={},
            review_status="manually_confirmed" if program_id else "reviewed_unresolved",
        )
        db.add(current)
    current.program_id = program_id
    current.method = "manual_correction"
    current.confidence = 1.0
    current.evidence = {"basis": "administrator_review"}
    current.review_status = "manually_confirmed" if program_id else "reviewed_unresolved"
    current.matched_at = now
    current.reviewed_by_id = actor.id
    current.reviewed_at = now
    current.reviewer_note = note
    db.add(
        VideoProgramMatchHistory(
            video_id=video.id,
            from_program_id=previous_program_id,
            to_program_id=program_id,
            method="manual_correction",
            confidence=1.0,
            evidence={"basis": "administrator_review"},
            action="manual_correction",
            actor_user_id=actor.id,
            note=note,
        )
    )
    db.flush()
    sync_video_review_items(db, video)
    return current


def run_matching_for_channel(db: Session, channel_id: str) -> dict[str, int]:
    videos = list(
        db.scalars(
            select(Video).where(Video.channel_id == channel_id).order_by(Video.published_at.desc())
        ).all()
    )
    changed = 0
    matched = 0
    unresolved = 0
    for video in videos:
        match, was_changed = apply_automatic_match(db, video)
        changed += int(was_changed)
        if match.program_id:
            matched += 1
        else:
            unresolved += 1
    return {
        "evaluated": len(videos),
        "changed": changed,
        "matched": matched,
        "unresolved": unresolved,
    }


def present_program_match(db: Session, match: VideoProgramMatch) -> dict[str, object]:
    program_name = (
        db.scalar(select(Program.canonical_name).where(Program.id == match.program_id))
        if match.program_id
        else None
    )
    history = list(
        db.scalars(
            select(VideoProgramMatchHistory)
            .where(VideoProgramMatchHistory.video_id == match.video_id)
            .order_by(VideoProgramMatchHistory.created_at.desc())
            .limit(100)
        ).all()
    )
    return {
        "id": match.id,
        "video_id": match.video_id,
        "program_id": match.program_id,
        "program_name": program_name,
        "method": match.method,
        "confidence": match.confidence,
        "evidence": match.evidence,
        "review_status": match.review_status,
        "matched_at": match.matched_at,
        "reviewed_by_id": match.reviewed_by_id,
        "reviewed_at": match.reviewed_at,
        "reviewer_note": match.reviewer_note,
        "history": [
            {
                "id": item.id,
                "from_program_id": item.from_program_id,
                "to_program_id": item.to_program_id,
                "method": item.method,
                "confidence": item.confidence,
                "action": item.action,
                "actor_user_id": item.actor_user_id,
                "note": item.note,
                "created_at": item.created_at,
            }
            for item in history
        ],
    }
