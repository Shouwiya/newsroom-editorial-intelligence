from __future__ import annotations

from datetime import UTC, datetime, time

from sqlalchemy import func, select

from app.enums import (
    ChannelKind,
    EventState,
    EventTypeSource,
    PriorityTier,
    Provenance,
    Role,
    VideoType,
)
from app.models import (
    AppSetting,
    Channel,
    Program,
    ProgramAlias,
    ProgramSchedule,
    ReviewItem,
    ReviewItemHistory,
    User,
    Video,
)
from app.services.program_matching import apply_automatic_match, manually_correct_match
from app.services.review_queue import sync_organization_review_queue

from .conftest import AppHarness, create_organization, create_user, login


def _seed(harness: AppHarness) -> dict[str, str]:
    now = datetime.now(UTC)
    harness.settings.youtube_derived_analytics_external_approval = True
    harness.settings.advanced_derived_metrics = True
    harness.settings.policy_amendment_accepted_at = now
    with harness.session() as session:
        organization = create_organization(session, slug="review-queue")
        session.add(
            AppSetting(
                organization_id=organization.id,
                key="policy_amendment_accepted_at",
                value=now.isoformat(),
            )
        )
        administrator = create_user(
            session,
            organization,
            email="review-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        editor = create_user(
            session,
            organization,
            email="review-editor@example.test",
            role=Role.EDITOR,
        )
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UCreviewqueue00000001",
            name="GNN",
            kind=ChannelKind.OWNED,
            priority=PriorityTier.HIGH,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.flush()
        video = Video(
            channel_id=channel.id,
            youtube_video_id="review-video-1",
            title="Unidentified live event",
            description="",
            published_at=datetime(2026, 8, 3, 5, tzinfo=UTC),
            duration_seconds=1800,
            thumbnails={},
            video_type=VideoType.LIVE_EVENT_UNCONFIRMED,
            event_state=EventState.COMPLETED,
            event_type_source=EventTypeSource.UNCONFIRMED,
            event_type_review_required=True,
            metadata_hash="r" * 64,
            source_audit={},
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(video)
        session.commit()
        return {
            "organization_id": organization.id,
            "administrator_id": administrator.id,
            "editor_id": editor.id,
            "channel_id": channel.id,
            "video_id": video.id,
        }


def _program(harness: AppHarness, seeded: dict[str, str]) -> str:
    with harness.session() as session:
        program = Program(
            organization_id=seeded["organization_id"],
            channel_id=seeded["channel_id"],
            canonical_name="Khabar Hai",
            normalized_name="khabar hai",
            is_active=True,
            created_by_id=seeded["administrator_id"],
            updated_by_id=seeded["administrator_id"],
        )
        program.aliases = [
            ProgramAlias(alias="Khabar Hai", normalized_alias="khabar hai", language="en")
        ]
        session.add(program)
        session.commit()
        return program.id


def test_automatic_queue_sync_is_idempotent_and_resolves_stale_conditions(
    harness: AppHarness,
) -> None:
    seeded = _seed(harness)
    with harness.session() as session:
        video = session.get(Video, seeded["video_id"])
        assert video is not None
        apply_automatic_match(session, video)
        first = sync_organization_review_queue(session, seeded["organization_id"])
        second = sync_organization_review_queue(session, seeded["organization_id"])
        assert first["evaluated_videos"] == 1
        assert second == {"evaluated_videos": 1, "created": 0, "updated": 0, "resolved": 0}
        assert session.scalar(select(func.count()).select_from(ReviewItem)) == 2
        assert {item.item_type for item in session.scalars(select(ReviewItem)).all()} == {
            "unresolved_program_match",
            "ambiguous_live_event",
        }
        session.commit()

    program_id = _program(harness, seeded)
    with harness.session() as session:
        video = session.get(Video, seeded["video_id"])
        actor = session.get(User, seeded["administrator_id"])
        assert video is not None and actor is not None
        manually_correct_match(
            session,
            actor=actor,
            video=video,
            program_id=program_id,
            note="Confirmed against the rundown.",
        )
        video.event_type_review_required = False
        sync_organization_review_queue(session, seeded["organization_id"])
        items = list(session.scalars(select(ReviewItem)).all())
        assert {item.status for item in items} == {"resolved"}
        assert session.scalar(select(func.count()).select_from(ReviewItemHistory)) == 4


def test_outside_upload_window_creates_a_separate_review_item(harness: AppHarness) -> None:
    seeded = _seed(harness)
    with harness.session() as session:
        program = Program(
            organization_id=seeded["organization_id"],
            channel_id=seeded["channel_id"],
            canonical_name="Unidentified live event",
            normalized_name="unidentified live event",
            is_active=True,
            created_by_id=seeded["administrator_id"],
            updated_by_id=seeded["administrator_id"],
        )
        program.aliases = [
            ProgramAlias(
                alias="Unidentified live event",
                normalized_alias="unidentified live event",
            )
        ]
        program.schedules = [
            ProgramSchedule(
                broadcast_time=time(19),
                broadcast_days=["monday"],
                expected_upload_start=time(18),
                expected_upload_end=time(22),
                timezone="Asia/Karachi",
            )
        ]
        session.add(program)
        session.flush()
        video = session.get(Video, seeded["video_id"])
        assert video is not None
        match, _changed = apply_automatic_match(session, video)
        assert match.program_id == program.id
        outside = session.scalar(
            select(ReviewItem).where(ReviewItem.item_type == "outside_upload_window")
        )
        assert outside is not None
        assert outside.program_id == program.id
        assert outside.status == "pending"


def test_review_api_supports_all_decisions_without_mutating_registry(
    harness: AppHarness,
) -> None:
    seeded = _seed(harness)
    program_id = _program(harness, seeded)
    editor_csrf = login(harness.client, "review-editor@example.test")
    proposed = harness.client.post(
        "/api/review-items",
        json={
            "item_type": "proposed_alias",
            "channel_id": seeded["channel_id"],
            "program_id": program_id,
            "evidence": {"observed_title": "Khabar Hai Special"},
            "confidence": 0.7,
            "suggested_action": "Review the proposed alias before registry entry.",
            "proposed_changes": {"alias": "Khabar Hai Special"},
        },
        headers={"X-CSRF-Token": editor_csrf},
    )
    assert proposed.status_code == 201, proposed.text
    item_id = proposed.json()["id"]

    forbidden = harness.client.patch(
        f"/api/review-items/{item_id}",
        json={"action": "approve", "note": "Editor cannot approve."},
        headers={"X-CSRF-Token": editor_csrf},
    )
    assert forbidden.status_code == 403

    admin_csrf = login(harness.client, "review-admin@example.test")
    for action, status in [("defer", "deferred"), ("reopen", "pending")]:
        response = harness.client.patch(
            f"/api/review-items/{item_id}",
            json={"action": action, "note": f"Recorded {action} decision."},
            headers={"X-CSRF-Token": admin_csrf},
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == status

    approved = harness.client.patch(
        f"/api/review-items/{item_id}",
        json={
            "action": "edit_and_approve",
            "note": "Approved as a narrower alias proposal.",
            "edited_proposal": {"alias": "Khabar Hai - Special"},
        },
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert approved.json()["proposed_changes"]["alias"] == "Khabar Hai - Special"
    assert len(approved.json()["history"]) == 4
    with harness.session() as session:
        program = session.get(Program, program_id)
        assert program is not None
        assert [alias.alias for alias in program.aliases] == ["Khabar Hai"]

    reject_proposal = harness.client.post(
        "/api/review-items",
        json={
            "item_type": "possible_host_change",
            "program_id": program_id,
            "evidence": {},
            "suggested_action": "Review host evidence.",
            "proposed_changes": {"host": "Unverified Host"},
        },
        headers={"X-CSRF-Token": admin_csrf},
    )
    rejected = harness.client.patch(
        f"/api/review-items/{reject_proposal.json()['id']}",
        json={"action": "reject", "note": "Evidence is insufficient."},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert rejected.json()["status"] == "rejected"

    approve_proposal = harness.client.post(
        "/api/review-items",
        json={
            "item_type": "possible_slot_change",
            "program_id": program_id,
            "evidence": {},
            "suggested_action": "Review the possible slot change.",
            "proposed_changes": {"slot": "20:00"},
        },
        headers={"X-CSRF-Token": admin_csrf},
    )
    approved_plain = harness.client.patch(
        f"/api/review-items/{approve_proposal.json()['id']}",
        json={"action": "approve", "note": "Proposal accepted for separate registry entry."},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert approved_plain.json()["status"] == "approved"
