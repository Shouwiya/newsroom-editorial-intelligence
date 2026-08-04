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
    ProgramSchedule,
    UploadClassificationRule,
    User,
    Video,
    VideoPlaylistMembership,
    VideoProgramMatch,
    VideoUploadClassification,
    VideoUploadClassificationHistory,
)
from app.schemas import UploadClassificationRuleCreate
from app.services.program_matching import normalize_match_text
from app.services.review_queue import sync_video_review_items


@dataclass(frozen=True, slots=True)
class UploadClassificationDecision:
    classification: str
    method: str
    confidence: float
    evidence: dict[str, object]
    review_status: str
    program_id: str | None


def _safe_regex(pattern: str) -> re.Pattern[str]:
    if re.search(r"\\[1-9]|\(\?[:=!<]|\([^)]*[+*][^)]*\)[+*]", pattern):
        raise AppError(
            "unsafe_upload_classification_regex",
            "Use a bounded regular expression without backreferences, lookarounds, "
            "or nested repetition.",
            status_code=422,
        )
    try:
        return re.compile(pattern, re.IGNORECASE)
    except re.error as error:
        raise AppError(
            "invalid_upload_classification_regex",
            f"The approved regular expression is invalid: {error.msg}.",
            status_code=422,
        ) from error


def create_classification_rule(
    db: Session,
    *,
    actor: User,
    program: Program,
    payload: UploadClassificationRuleCreate,
) -> UploadClassificationRule:
    pattern = " ".join(unicodedata.normalize("NFKC", payload.pattern).split())
    if payload.evidence_type == "title_regex":
        _safe_regex(pattern)
        normalized = pattern
    elif payload.evidence_type == "playlist":
        if not re.fullmatch(r"[A-Za-z0-9_-]{10,128}", pattern):
            raise AppError(
                "invalid_classification_playlist",
                "Enter a valid YouTube playlist ID, not a search phrase or URL.",
                status_code=422,
            )
        normalized = pattern
    else:
        normalized = normalize_match_text(pattern)
    duplicate = db.scalar(
        select(UploadClassificationRule.id).where(
            UploadClassificationRule.program_id == program.id,
            UploadClassificationRule.classification == payload.classification,
            UploadClassificationRule.evidence_type == payload.evidence_type,
            UploadClassificationRule.normalized_pattern == normalized,
        )
    )
    if duplicate:
        raise AppError(
            "duplicate_upload_classification_rule",
            "An equivalent upload classification rule already exists.",
            status_code=409,
        )
    rule = UploadClassificationRule(
        program_id=program.id,
        classification=payload.classification,
        evidence_type=payload.evidence_type,
        pattern=pattern,
        normalized_pattern=normalized,
        is_active=payload.is_active,
        created_by_id=actor.id,
    )
    db.add(rule)
    db.flush()
    return rule


def _schedule_applies(schedule: ProgramSchedule, published_at: datetime) -> bool:
    if schedule.expected_upload_start is None and schedule.expected_upload_end is None:
        return False
    observed = published_at if published_at.tzinfo else published_at.replace(tzinfo=UTC)
    local = observed.astimezone(ZoneInfo(schedule.timezone))
    if schedule.effective_start and local.date() < schedule.effective_start:
        return False
    if schedule.effective_end and local.date() > schedule.effective_end:
        return False
    if local.strftime("%A").lower() not in schedule.broadcast_days:
        return False
    clock = local.time().replace(tzinfo=None)
    start = schedule.expected_upload_start
    end = schedule.expected_upload_end
    if start is not None and end is None:
        return clock >= start
    if start is None and end is not None:
        return clock <= end
    assert start is not None and end is not None
    return start <= clock <= end if start <= end else clock >= start or clock <= end


def _rule_decision(
    rules: list[UploadClassificationRule],
    *,
    evidence_type: str,
    title: str,
    normalized_title: str,
    playlists: set[str],
    program_id: str,
) -> UploadClassificationDecision | None:
    matched: list[UploadClassificationRule] = []
    for rule in rules:
        if not rule.is_active or rule.evidence_type != evidence_type:
            continue
        if evidence_type == "playlist":
            applies = rule.pattern in playlists
        elif evidence_type == "title_contains":
            applies = f" {rule.normalized_pattern} " in f" {normalized_title} "
        else:
            applies = bool(_safe_regex(rule.pattern).search(title))
        if applies:
            matched.append(rule)
    if not matched:
        return None
    classifications = {rule.classification for rule in matched}
    if len(classifications) > 1:
        return UploadClassificationDecision(
            "unknown",
            "ambiguous_approved_rules",
            0.0,
            {
                "rule_ids": sorted(rule.id for rule in matched),
                "candidate_classifications": sorted(classifications),
            },
            "pending_review",
            program_id,
        )
    return UploadClassificationDecision(
        next(iter(classifications)),
        "approved_playlist_rule" if evidence_type == "playlist" else "approved_title_rule",
        1.0 if evidence_type == "playlist" else 0.95,
        {"rule_ids": sorted(rule.id for rule in matched), "evidence_type": evidence_type},
        "auto_classified",
        program_id,
    )


def evaluate_upload_classification(db: Session, video: Video) -> UploadClassificationDecision:
    match = db.scalar(select(VideoProgramMatch).where(VideoProgramMatch.video_id == video.id))
    if match is None or match.program_id is None:
        return UploadClassificationDecision(
            "unknown",
            "supporting_evidence_only",
            0.0,
            {"reason": "program_match_required"},
            "pending_review",
            None,
        )
    program = db.scalar(
        select(Program)
        .options(
            selectinload(Program.aliases),
            selectinload(Program.schedules),
        )
        .where(Program.id == match.program_id)
    )
    assert program is not None
    rules = list(
        db.scalars(
            select(UploadClassificationRule).where(
                UploadClassificationRule.program_id == program.id
            )
        ).all()
    )
    playlists = set(
        db.scalars(
            select(VideoPlaylistMembership.playlist_id).where(
                VideoPlaylistMembership.video_id == video.id,
                VideoPlaylistMembership.is_active.is_(True),
            )
        ).all()
    )
    normalized_title = normalize_match_text(video.title)
    for evidence_type in ("playlist", "title_contains", "title_regex"):
        decision = _rule_decision(
            rules,
            evidence_type=evidence_type,
            title=video.title,
            normalized_title=normalized_title,
            playlists=playlists,
            program_id=program.id,
        )
        if decision is not None:
            return decision

    normalized_aliases = [normalize_match_text(alias.alias) for alias in program.aliases]
    exact_alias = normalized_title in normalized_aliases
    contained_alias = any(f" {alias} " in f" {normalized_title} " for alias in normalized_aliases)
    within_window = any(
        _schedule_applies(schedule, video.published_at) for schedule in program.schedules
    )
    has_title_structure = bool(re.search(r"[-|:]", video.title)) or any(
        marker in video.title for marker in ("\u2014", "\u2013")
    )
    duration_seconds = video.duration_seconds
    suggested = None
    if exact_alias and within_window and duration_seconds is not None and duration_seconds >= 1_200:
        suggested = "full_program"
    elif (
        contained_alias
        and has_title_structure
        and within_window
        and duration_seconds is not None
        and duration_seconds <= 900
    ):
        suggested = "clip"
    return UploadClassificationDecision(
        "unknown",
        "supporting_evidence_only",
        0.4 if suggested else 0.0,
        {
            "reason": "no_approved_classification_rule",
            "suggested_classification": suggested,
            "exact_alias": exact_alias,
            "contained_alias": contained_alias,
            "within_expected_upload_window": within_window,
            "structured_title": has_title_structure,
            "duration_seconds": duration_seconds,
            "duration_is_supporting_only": True,
        },
        "pending_review",
        program.id,
    )


def _same(current: VideoUploadClassification, decision: UploadClassificationDecision) -> bool:
    return (
        current.program_id == decision.program_id
        and current.classification == decision.classification
        and current.method == decision.method
        and current.confidence == decision.confidence
        and current.evidence == decision.evidence
        and current.review_status == decision.review_status
    )


def apply_automatic_classification(
    db: Session, video: Video
) -> tuple[VideoUploadClassification, bool]:
    current = db.scalar(
        select(VideoUploadClassification).where(VideoUploadClassification.video_id == video.id)
    )
    if current is not None and current.method == "manual_correction":
        sync_video_review_items(db, video)
        return current, False
    decision = evaluate_upload_classification(db, video)
    if current is not None and _same(current, decision):
        sync_video_review_items(db, video)
        return current, False
    previous = current.classification if current else None
    now = datetime.now(UTC)
    if current is None:
        current = VideoUploadClassification(
            video_id=video.id,
            classified_at=now,
            classification=decision.classification,
            method=decision.method,
            confidence=decision.confidence,
            evidence=decision.evidence,
            review_status=decision.review_status,
        )
        db.add(current)
    current.program_id = decision.program_id
    current.classification = decision.classification
    current.method = decision.method
    current.confidence = decision.confidence
    current.evidence = decision.evidence
    current.review_status = decision.review_status
    current.classified_at = now
    current.reviewed_by_id = None
    current.reviewed_at = None
    current.reviewer_note = None
    db.add(
        VideoUploadClassificationHistory(
            video_id=video.id,
            from_classification=previous,
            to_classification=decision.classification,
            method=decision.method,
            confidence=decision.confidence,
            evidence=decision.evidence,
            action="automatic_evaluation",
        )
    )
    db.flush()
    sync_video_review_items(db, video)
    return current, True


def manually_correct_classification(
    db: Session,
    *,
    actor: User,
    video: Video,
    classification: str,
    note: str,
) -> VideoUploadClassification:
    current = db.scalar(
        select(VideoUploadClassification).where(VideoUploadClassification.video_id == video.id)
    )
    previous = current.classification if current else None
    match = db.scalar(select(VideoProgramMatch).where(VideoProgramMatch.video_id == video.id))
    now = datetime.now(UTC)
    if current is None:
        current = VideoUploadClassification(
            video_id=video.id,
            classified_at=now,
            classification=classification,
            method="manual_correction",
            confidence=1.0,
            evidence={},
            review_status="manually_confirmed",
        )
        db.add(current)
    current.program_id = match.program_id if match else None
    current.classification = classification
    current.method = "manual_correction"
    current.confidence = 1.0
    current.evidence = {"basis": "administrator_review"}
    current.review_status = "manually_confirmed"
    current.classified_at = now
    current.reviewed_by_id = actor.id
    current.reviewed_at = now
    current.reviewer_note = note
    db.add(
        VideoUploadClassificationHistory(
            video_id=video.id,
            from_classification=previous,
            to_classification=classification,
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


def run_classification_for_channel(db: Session, channel_id: str) -> dict[str, int]:
    videos = list(db.scalars(select(Video).where(Video.channel_id == channel_id)).all())
    changed = clips = full_programs = unknown = excluded = 0
    for video in videos:
        classification, was_changed = apply_automatic_classification(db, video)
        changed += int(was_changed)
        if classification.classification == "clip":
            clips += 1
        elif classification.classification == "full_program":
            full_programs += 1
        elif classification.classification == "excluded":
            excluded += 1
        else:
            unknown += 1
    return {
        "evaluated": len(videos),
        "changed": changed,
        "clips": clips,
        "full_programs": full_programs,
        "unknown": unknown,
        "excluded": excluded,
    }


def present_upload_classification(
    db: Session, item: VideoUploadClassification
) -> dict[str, object]:
    program_name = db.scalar(select(Program.canonical_name).where(Program.id == item.program_id))
    history = list(
        db.scalars(
            select(VideoUploadClassificationHistory)
            .where(VideoUploadClassificationHistory.video_id == item.video_id)
            .order_by(VideoUploadClassificationHistory.created_at.desc())
            .limit(100)
        ).all()
    )
    return {
        "id": item.id,
        "video_id": item.video_id,
        "program_id": item.program_id,
        "program_name": program_name,
        "classification": item.classification,
        "method": item.method,
        "confidence": item.confidence,
        "evidence": item.evidence,
        "review_status": item.review_status,
        "classified_at": item.classified_at,
        "reviewed_by_id": item.reviewed_by_id,
        "reviewed_at": item.reviewed_at,
        "reviewer_note": item.reviewer_note,
        "history": [
            {
                "id": record.id,
                "from_classification": record.from_classification,
                "to_classification": record.to_classification,
                "method": record.method,
                "confidence": record.confidence,
                "action": record.action,
                "actor_user_id": record.actor_user_id,
                "note": record.note,
                "created_at": record.created_at,
            }
            for record in history
        ],
    }
