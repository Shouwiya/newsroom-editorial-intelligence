from __future__ import annotations

from datetime import UTC, datetime, time

from sqlalchemy import func, select

from app.enums import ChannelKind, PriorityTier, Provenance, Role, VideoType
from app.models import (
    AppSetting,
    Channel,
    Program,
    ProgramAlias,
    ProgramSchedule,
    ReviewItem,
    UploadClassificationRule,
    User,
    Video,
    VideoPlaylistMembership,
    VideoUploadClassificationHistory,
)
from app.services.program_matching import apply_automatic_match
from app.services.upload_classification import (
    apply_automatic_classification,
    evaluate_upload_classification,
    manually_correct_classification,
)

from .conftest import AppHarness, create_organization, create_user, login


def _seed(harness: AppHarness) -> dict[str, str]:
    now = datetime.now(UTC)
    harness.settings.youtube_derived_analytics_external_approval = True
    harness.settings.advanced_derived_metrics = True
    harness.settings.policy_amendment_accepted_at = now
    with harness.session() as session:
        organization = create_organization(session, slug="upload-classification")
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
            email="classification-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        editor = create_user(
            session,
            organization,
            email="classification-editor@example.test",
            role=Role.EDITOR,
        )
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UCclassification000001",
            name="GNN",
            kind=ChannelKind.OWNED,
            priority=PriorityTier.HIGH,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.flush()
        program = Program(
            organization_id=organization.id,
            channel_id=channel.id,
            canonical_name="Khabar Hai",
            normalized_name="khabar hai",
            is_active=True,
            created_by_id=administrator.id,
            updated_by_id=administrator.id,
        )
        program.aliases = [
            ProgramAlias(alias="Khabar Hai", normalized_alias="khabar hai", language="en")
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
        session.commit()
        return {
            "organization_id": organization.id,
            "administrator_id": administrator.id,
            "editor_id": editor.id,
            "channel_id": channel.id,
            "program_id": program.id,
        }


def _video(
    session,
    seeded: dict[str, str],
    title: str,
    *,
    suffix: str,
    duration: int = 300,
) -> Video:
    video = Video(
        channel_id=seeded["channel_id"],
        youtube_video_id=f"classification-{suffix}",
        title=title,
        description="",
        published_at=datetime(2026, 8, 3, 14, tzinfo=UTC),
        duration_seconds=duration,
        thumbnails={},
        video_type=VideoType.STANDARD,
        metadata_hash=suffix.ljust(64, "x")[:64],
        source_audit={},
        provenance=Provenance.YOUTUBE_PUBLIC,
    )
    session.add(video)
    session.flush()
    apply_automatic_match(session, video)
    return video


def _rule(
    seeded: dict[str, str],
    classification: str,
    evidence_type: str,
    pattern: str,
) -> UploadClassificationRule:
    return UploadClassificationRule(
        program_id=seeded["program_id"],
        classification=classification,
        evidence_type=evidence_type,
        pattern=pattern,
        normalized_pattern=pattern.casefold(),
        created_by_id=seeded["administrator_id"],
    )


def test_approved_playlist_rule_precedes_conflicting_title_rule(
    harness: AppHarness,
) -> None:
    seeded = _seed(harness)
    with harness.session() as session:
        video = _video(session, seeded, "Khabar Hai clip", suffix="playlist")
        session.add_all(
            [
                _rule(seeded, "full_program", "playlist", "PLfullprogram0001"),
                _rule(seeded, "clip", "title_contains", "khabar hai clip"),
                VideoPlaylistMembership(
                    video_id=video.id,
                    playlist_id="PLfullprogram0001",
                    source="youtube_api",
                    observed_at=datetime.now(UTC),
                ),
            ]
        )
        session.flush()
        decision = evaluate_upload_classification(session, video)
        assert decision.classification == "full_program"
        assert decision.method == "approved_playlist_rule"
        assert decision.confidence == 1.0


def test_conflicting_approved_title_rules_remain_unknown(harness: AppHarness) -> None:
    seeded = _seed(harness)
    with harness.session() as session:
        video = _video(session, seeded, "Khabar Hai special", suffix="ambiguous")
        session.add_all(
            [
                _rule(seeded, "clip", "title_contains", "khabar hai"),
                _rule(seeded, "full_program", "title_contains", "khabar hai"),
            ]
        )
        session.flush()
        decision = evaluate_upload_classification(session, video)
        assert decision.classification == "unknown"
        assert decision.method == "ambiguous_approved_rules"
        assert decision.review_status == "pending_review"


def test_duration_timing_and_alias_are_supporting_only(harness: AppHarness) -> None:
    seeded = _seed(harness)
    with harness.session() as session:
        video = _video(
            session,
            seeded,
            "Khabar Hai",
            suffix="supporting",
            duration=3_600,
        )
        decision = evaluate_upload_classification(session, video)
        assert decision.classification == "unknown"
        assert decision.method == "supporting_evidence_only"
        assert decision.evidence["suggested_classification"] == "full_program"
        assert decision.evidence["duration_is_supporting_only"] is True


def test_manual_correction_is_preserved_and_resolves_uncertain_review(
    harness: AppHarness,
) -> None:
    seeded = _seed(harness)
    with harness.session() as session:
        video = _video(session, seeded, "Khabar Hai segment", suffix="manual")
        automatic, changed = apply_automatic_classification(session, video)
        assert changed is True
        assert automatic.classification == "unknown"
        queue_item = session.scalar(
            select(ReviewItem).where(ReviewItem.item_type == "uncertain_upload_classification")
        )
        assert queue_item is not None and queue_item.status == "pending"
        actor = session.get(User, seeded["administrator_id"])
        assert actor is not None
        manual = manually_correct_classification(
            session,
            actor=actor,
            video=video,
            classification="clip",
            note="Confirmed from the newsroom publishing record.",
        )
        preserved, changed = apply_automatic_classification(session, video)
        assert changed is False
        assert preserved.id == manual.id
        assert preserved.classification == "clip"
        assert preserved.method == "manual_correction"
        session.refresh(queue_item)
        assert queue_item.status == "resolved"
        assert (
            session.scalar(select(func.count()).select_from(VideoUploadClassificationHistory)) == 2
        )


def test_multiple_full_programs_create_one_review_item(harness: AppHarness) -> None:
    seeded = _seed(harness)
    with harness.session() as session:
        actor = session.get(User, seeded["administrator_id"])
        assert actor is not None
        first = _video(session, seeded, "Khabar Hai full A", suffix="full-a")
        second = _video(session, seeded, "Khabar Hai full B", suffix="full-b")
        for video in (first, second):
            manually_correct_classification(
                session,
                actor=actor,
                video=video,
                classification="full_program",
                note="Confirmed full-program upload.",
            )
        duplicates = list(
            session.scalars(
                select(ReviewItem).where(ReviewItem.item_type == "duplicate_full_program_candidate")
            ).all()
        )
        assert len(duplicates) == 1
        assert duplicates[0].status == "pending"
        assert set(duplicates[0].evidence["candidate_video_ids"]) == {
            first.id,
            second.id,
        }


def test_upload_classification_api_enforces_roles_and_audits_rules(
    harness: AppHarness,
) -> None:
    seeded = _seed(harness)
    with harness.session() as session:
        video = _video(session, seeded, "Khabar Hai clip 1", suffix="api")
        session.commit()
        video_id = video.id

    admin_csrf = login(harness.client, "classification-admin@example.test")
    rule = harness.client.post(
        f"/api/programs/{seeded['program_id']}/upload-classification-rules",
        json={
            "classification": "clip",
            "evidence_type": "title_contains",
            "pattern": "Khabar Hai clip",
        },
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert rule.status_code == 201, rule.text

    editor_csrf = login(harness.client, "classification-editor@example.test")
    evaluated = harness.client.post(
        f"/api/videos/{video_id}/upload-classification/evaluate",
        headers={"X-CSRF-Token": editor_csrf},
    )
    assert evaluated.status_code == 200, evaluated.text
    assert evaluated.json()["classification"] == "clip"

    forbidden = harness.client.patch(
        f"/api/videos/{video_id}/upload-classification",
        json={"classification": "excluded", "note": "Editorial exclusion."},
        headers={"X-CSRF-Token": editor_csrf},
    )
    assert forbidden.status_code == 403

    admin_csrf = login(harness.client, "classification-admin@example.test")
    corrected = harness.client.patch(
        f"/api/videos/{video_id}/upload-classification",
        json={"classification": "excluded", "note": "Editorial exclusion."},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert corrected.status_code == 200, corrected.text
    assert corrected.json()["classification"] == "excluded"
    assert len(corrected.json()["history"]) >= 2
