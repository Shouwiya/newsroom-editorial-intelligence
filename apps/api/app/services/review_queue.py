from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import (
    Channel,
    Program,
    ProgramSchedule,
    ReviewItem,
    ReviewItemHistory,
    User,
    Video,
    VideoProgramMatch,
    VideoUploadClassification,
    new_id,
)
from app.schemas import ReviewItemAction, ReviewItemCreate


def _history(
    db: Session,
    item: ReviewItem,
    *,
    from_status: str | None,
    to_status: str,
    action: str,
    actor_user_id: str | None = None,
    note: str | None = None,
    edited_proposal: dict[str, object] | None = None,
) -> None:
    db.add(
        ReviewItemHistory(
            review_item_id=item.id,
            from_status=from_status,
            to_status=to_status,
            action=action,
            actor_user_id=actor_user_id,
            note=note,
            edited_proposal=edited_proposal or {},
        )
    )


def create_review_item(db: Session, *, actor: User, payload: ReviewItemCreate) -> ReviewItem:
    item = ReviewItem(
        organization_id=actor.organization_id,
        item_type=payload.item_type,
        source_key=f"manual:{new_id()}",
        source="editorial_proposal",
        channel_id=payload.channel_id,
        video_id=payload.video_id,
        program_id=payload.program_id,
        evidence=payload.evidence,
        confidence=payload.confidence,
        suggested_action=payload.suggested_action.strip(),
        proposed_changes=payload.proposed_changes,
        status="pending",
    )
    db.add(item)
    db.flush()
    _history(
        db,
        item,
        from_status=None,
        to_status="pending",
        action="created",
        actor_user_id=actor.id,
        note="Editorial review proposal created.",
    )
    db.flush()
    return item


def _upsert_automated_item(
    db: Session,
    *,
    organization_id: str,
    item_type: str,
    source_key: str,
    active: bool,
    channel_id: str,
    video_id: str,
    program_id: str | None,
    evidence: dict[str, object],
    confidence: float | None,
    suggested_action: str,
) -> str:
    item = db.scalar(
        select(ReviewItem).where(
            ReviewItem.organization_id == organization_id,
            ReviewItem.item_type == item_type,
            ReviewItem.source_key == source_key,
        )
    )
    if active and item is None:
        item = ReviewItem(
            organization_id=organization_id,
            item_type=item_type,
            source_key=source_key,
            source="deterministic_evidence",
            channel_id=channel_id,
            video_id=video_id,
            program_id=program_id,
            evidence=evidence,
            confidence=confidence,
            suggested_action=suggested_action,
            proposed_changes={},
            status="pending",
        )
        db.add(item)
        db.flush()
        _history(
            db,
            item,
            from_status=None,
            to_status="pending",
            action="source_detected",
            note="Stored deterministic evidence requires review.",
        )
        return "created"
    if item is None:
        return "unchanged"

    if not active:
        if item.status not in {"pending", "deferred"}:
            return "unchanged"
        previous = item.status
        item.status = "resolved"
        item.reviewed_at = datetime.now(UTC)
        item.reviewer_id = None
        item.reviewer_note = "The stored source evidence no longer requires review."
        _history(
            db,
            item,
            from_status=previous,
            to_status="resolved",
            action="source_resolved",
            note=item.reviewer_note,
        )
        return "resolved"

    changed = any(
        [
            item.channel_id != channel_id,
            item.video_id != video_id,
            item.program_id != program_id,
            item.evidence != evidence,
            item.confidence != confidence,
            item.suggested_action != suggested_action,
        ]
    )
    item.channel_id = channel_id
    item.video_id = video_id
    item.program_id = program_id
    item.evidence = evidence
    item.confidence = confidence
    item.suggested_action = suggested_action
    if item.status == "resolved":
        item.status = "pending"
        item.reviewed_at = None
        item.reviewer_id = None
        item.reviewer_note = None
        _history(
            db,
            item,
            from_status="resolved",
            to_status="pending",
            action="source_reopened",
            note="The review condition appeared again in stored evidence.",
        )
        return "updated"
    return "updated" if changed else "unchanged"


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


def _karachi_date(value: datetime) -> date:
    observed = value if value.tzinfo else value.replace(tzinfo=UTC)
    return observed.astimezone(ZoneInfo("Asia/Karachi")).date()


def sync_video_review_items(db: Session, video: Video) -> dict[str, int]:
    channel = db.get(Channel, video.channel_id)
    if channel is None:
        return {"created": 0, "updated": 0, "resolved": 0}
    match = db.scalar(select(VideoProgramMatch).where(VideoProgramMatch.video_id == video.id))
    outcomes: list[str] = []
    pending_match = (
        match is not None and match.program_id is None and match.review_status == "pending_review"
    )
    outcomes.append(
        _upsert_automated_item(
            db,
            organization_id=channel.organization_id,
            item_type="unresolved_program_match",
            source_key=f"video:{video.id}:program-match",
            active=pending_match,
            channel_id=channel.id,
            video_id=video.id,
            program_id=None,
            evidence=match.evidence if match else {"reason": "not_evaluated"},
            confidence=match.confidence if match else None,
            suggested_action="Review the video and record a manual Program Registry correction.",
        )
    )
    outcomes.append(
        _upsert_automated_item(
            db,
            organization_id=channel.organization_id,
            item_type="ambiguous_live_event",
            source_key=f"video:{video.id}:live-event",
            active=video.event_type_review_required,
            channel_id=channel.id,
            video_id=video.id,
            program_id=match.program_id if match else None,
            evidence={
                "event_type": video.video_type.value,
                "event_state": video.event_state.value,
                "event_type_source": video.event_type_source.value,
            },
            confidence=None,
            suggested_action=(
                "Confirm livestream or Premiere only from documented editorial evidence."
            ),
        )
    )

    program = db.get(Program, match.program_id) if match and match.program_id else None
    schedules = (
        list(
            db.scalars(
                select(ProgramSchedule).where(ProgramSchedule.program_id == program.id)
            ).all()
        )
        if program
        else []
    )
    bounded_schedules = [
        schedule
        for schedule in schedules
        if schedule.expected_upload_start is not None or schedule.expected_upload_end is not None
    ]
    outside_window = bool(bounded_schedules) and not any(
        _schedule_applies(schedule, video.published_at) for schedule in bounded_schedules
    )
    outcomes.append(
        _upsert_automated_item(
            db,
            organization_id=channel.organization_id,
            item_type="outside_upload_window",
            source_key=f"video:{video.id}:upload-window",
            active=outside_window,
            channel_id=channel.id,
            video_id=video.id,
            program_id=program.id if program else None,
            evidence={
                "published_at": video.published_at.isoformat(),
                "schedule_ids": [schedule.id for schedule in bounded_schedules],
            },
            confidence=match.confidence if match else None,
            suggested_action="Review the program assignment or effective upload-window schedule.",
        )
    )
    upload_classification = db.scalar(
        select(VideoUploadClassification).where(VideoUploadClassification.video_id == video.id)
    )
    uncertain_upload = (
        upload_classification is not None
        and upload_classification.classification == "unknown"
        and upload_classification.review_status == "pending_review"
    )
    outcomes.append(
        _upsert_automated_item(
            db,
            organization_id=channel.organization_id,
            item_type="uncertain_upload_classification",
            source_key=f"video:{video.id}:upload-classification",
            active=uncertain_upload,
            channel_id=channel.id,
            video_id=video.id,
            program_id=(upload_classification.program_id if upload_classification else None),
            evidence=(
                upload_classification.evidence
                if upload_classification
                else {"reason": "not_evaluated"}
            ),
            confidence=(upload_classification.confidence if upload_classification else None),
            suggested_action=(
                "Review clip, full-program, unknown, or excluded classification evidence."
            ),
        )
    )

    full_program_id = (
        upload_classification.program_id
        if upload_classification and upload_classification.classification == "full_program"
        else None
    )
    full_candidates: list[tuple[VideoUploadClassification, Video]] = []
    if full_program_id:
        rows = db.execute(
            select(VideoUploadClassification, Video)
            .join(Video, Video.id == VideoUploadClassification.video_id)
            .where(
                VideoUploadClassification.program_id == full_program_id,
                VideoUploadClassification.classification == "full_program",
            )
            .order_by(Video.published_at, Video.id)
        ).all()
        target_date = _karachi_date(video.published_at)
        full_candidates = [
            (classification, candidate)
            for classification, candidate in rows
            if _karachi_date(candidate.published_at) == target_date
        ]
        candidate_ids = [candidate.id for _classification, candidate in full_candidates]
        outcomes.append(
            _upsert_automated_item(
                db,
                organization_id=channel.organization_id,
                item_type="duplicate_full_program_candidate",
                source_key=f"program:{full_program_id}:full:{target_date.isoformat()}",
                active=len(full_candidates) > 1,
                channel_id=channel.id,
                video_id=candidate_ids[0] if candidate_ids else video.id,
                program_id=full_program_id,
                evidence={
                    "candidate_video_ids": candidate_ids,
                    "local_date": target_date.isoformat(),
                },
                confidence=None,
                suggested_action=(
                    "Review multiple full-program candidates; do not discard any upload "
                    "automatically."
                ),
            )
        )
    db.flush()
    return {
        "created": outcomes.count("created"),
        "updated": outcomes.count("updated"),
        "resolved": outcomes.count("resolved"),
    }


def sync_organization_review_queue(db: Session, organization_id: str) -> dict[str, int]:
    videos = list(
        db.scalars(
            select(Video)
            .join(Channel, Channel.id == Video.channel_id)
            .where(Channel.organization_id == organization_id)
        ).all()
    )
    totals = {"evaluated_videos": len(videos), "created": 0, "updated": 0, "resolved": 0}
    for video in videos:
        result = sync_video_review_items(db, video)
        for key in ("created", "updated", "resolved"):
            totals[key] += result[key]
    return totals


def review_item_for_org(db: Session, organization_id: str, item_id: str) -> ReviewItem:
    item = db.scalar(
        select(ReviewItem).where(
            ReviewItem.id == item_id,
            ReviewItem.organization_id == organization_id,
        )
    )
    if item is None:
        raise AppError("review_item_not_found", "Review item not found.", status_code=404)
    return item


def apply_review_action(
    db: Session, *, actor: User, item: ReviewItem, payload: ReviewItemAction
) -> ReviewItem:
    if payload.action == "reopen":
        if item.status == "pending":
            raise AppError(
                "review_item_already_pending",
                "This review item is already pending.",
                status_code=409,
            )
        target = "pending"
    else:
        if item.status not in {"pending", "deferred"}:
            raise AppError(
                "review_item_closed",
                "Reopen this item before recording another decision.",
                status_code=409,
            )
        target = {
            "approve": "approved",
            "reject": "rejected",
            "edit_and_approve": "approved",
            "defer": "deferred",
        }[payload.action]
    if payload.action != "edit_and_approve" and payload.edited_proposal:
        raise AppError(
            "unexpected_review_edits",
            "Edited proposal fields are accepted only with edit and approve.",
            status_code=422,
        )
    previous = item.status
    if payload.action == "edit_and_approve":
        item.proposed_changes = {**item.proposed_changes, **payload.edited_proposal}
    item.status = target
    item.reviewed_at = datetime.now(UTC) if target != "pending" else None
    item.reviewer_id = actor.id if target != "pending" else None
    item.reviewer_note = payload.note
    _history(
        db,
        item,
        from_status=previous,
        to_status=target,
        action=payload.action,
        actor_user_id=actor.id,
        note=payload.note,
        edited_proposal=payload.edited_proposal,
    )
    db.flush()
    return item


def present_review_item(db: Session, item: ReviewItem) -> dict[str, object]:
    channel_name = db.scalar(select(Channel.name).where(Channel.id == item.channel_id))
    video_title = db.scalar(select(Video.title).where(Video.id == item.video_id))
    program_name = db.scalar(select(Program.canonical_name).where(Program.id == item.program_id))
    history = list(
        db.scalars(
            select(ReviewItemHistory)
            .where(ReviewItemHistory.review_item_id == item.id)
            .order_by(ReviewItemHistory.created_at.desc(), ReviewItemHistory.id.desc())
            .limit(100)
        ).all()
    )
    return {
        "id": item.id,
        "item_type": item.item_type,
        "source": item.source,
        "channel_id": item.channel_id,
        "channel_name": channel_name,
        "video_id": item.video_id,
        "video_title": video_title,
        "program_id": item.program_id,
        "program_name": program_name,
        "evidence": item.evidence,
        "confidence": item.confidence,
        "suggested_action": item.suggested_action,
        "proposed_changes": item.proposed_changes,
        "status": item.status,
        "reviewed_at": item.reviewed_at,
        "reviewer_id": item.reviewer_id,
        "reviewer_note": item.reviewer_note,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
        "history": [
            {
                "id": record.id,
                "from_status": record.from_status,
                "to_status": record.to_status,
                "action": record.action,
                "actor_user_id": record.actor_user_id,
                "note": record.note,
                "edited_proposal": record.edited_proposal,
                "created_at": record.created_at,
            }
            for record in history
        ],
    }
