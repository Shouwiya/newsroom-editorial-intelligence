from __future__ import annotations

from datetime import UTC, datetime, time

import pytest
from sqlalchemy import func, select

from app.enums import ChannelKind, PriorityTier, Provenance, Role, VideoType
from app.errors import AppError
from app.models import (
    AppSetting,
    Channel,
    Program,
    ProgramAlias,
    ProgramMatchRule,
    ProgramSchedule,
    User,
    Video,
    VideoPlaylistMembership,
    VideoProgramMatchHistory,
)
from app.schemas import ProgramMatchRuleCreate
from app.services.program_matching import (
    apply_automatic_match,
    create_match_rule,
    evaluate_video_match,
    manually_correct_match,
    normalize_match_text,
)

from .conftest import AppHarness, create_organization, create_user, login


def _seed(harness: AppHarness) -> dict[str, str]:
    now = datetime.now(UTC)
    harness.settings.youtube_derived_analytics_external_approval = True
    harness.settings.advanced_derived_metrics = True
    harness.settings.policy_amendment_accepted_at = now
    with harness.session() as session:
        organization = create_organization(session, slug="program-matching")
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
            email="matching-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        editor = create_user(
            session,
            organization,
            email="matching-editor@example.test",
            role=Role.EDITOR,
        )
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UCmatching00000000001",
            name="GNN",
            kind=ChannelKind.OWNED,
            priority=PriorityTier.HIGH,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.commit()
        return {
            "organization_id": organization.id,
            "administrator_id": administrator.id,
            "editor_id": editor.id,
            "channel_id": channel.id,
        }


def _program(
    session,
    seeded: dict[str, str],
    name: str,
    *,
    playlist_id: str | None = None,
    aliases: list[str] | None = None,
    expected_window: tuple[time, time] | None = None,
) -> Program:
    program = Program(
        organization_id=seeded["organization_id"],
        channel_id=seeded["channel_id"],
        canonical_name=name,
        normalized_name=name.casefold(),
        official_youtube_playlist_id=playlist_id,
        is_active=True,
        created_by_id=seeded["administrator_id"],
        updated_by_id=seeded["administrator_id"],
    )
    program.aliases = [
        ProgramAlias(alias=alias, normalized_alias=alias.casefold())
        for alias in (aliases or [name])
    ]
    if expected_window:
        program.schedules = [
            ProgramSchedule(
                broadcast_time=time(19),
                broadcast_days=["monday"],
                expected_upload_start=expected_window[0],
                expected_upload_end=expected_window[1],
                timezone="Asia/Karachi",
            )
        ]
    session.add(program)
    session.flush()
    return program


def _video(session, seeded: dict[str, str], title: str, *, hour: int = 14) -> Video:
    video = Video(
        channel_id=seeded["channel_id"],
        youtube_video_id=f"video-{abs(hash(title))}",
        title=title,
        description="",
        published_at=datetime(2026, 8, 3, hour, tzinfo=UTC),
        duration_seconds=1800,
        thumbnails={},
        video_type=VideoType.STANDARD,
        metadata_hash="m" * 64,
        source_audit={},
        provenance=Provenance.YOUTUBE_PUBLIC,
    )
    session.add(video)
    session.flush()
    return video


def test_playlist_membership_has_priority_over_title_alias(harness: AppHarness) -> None:
    seeded = _seed(harness)
    with harness.session() as session:
        playlist_program = _program(
            session,
            seeded,
            "Playlist Show",
            playlist_id="PLofficialprogram01",
        )
        _program(session, seeded, "Report Card", aliases=["Report Card"])
        video = _video(session, seeded, "Report Card")
        session.add(
            VideoPlaylistMembership(
                video_id=video.id,
                playlist_id="PLofficialprogram01",
                source="youtube_api",
                observed_at=datetime.now(UTC),
            )
        )
        session.flush()
        decision = evaluate_video_match(session, video)
        assert decision.program_id == playlist_program.id
        assert decision.method == "official_playlist"
        assert decision.confidence == 1.0


def test_exact_alias_normalizes_multilingual_punctuation_case_and_spacing(
    harness: AppHarness,
) -> None:
    seeded = _seed(harness)
    with harness.session() as session:
        program = _program(session, seeded, "Report Card", aliases=["Report Card"])
        video = _video(session, seeded, "  REPORT—CARD  ")
        decision = evaluate_video_match(session, video)
        assert normalize_match_text("رپورٹ، کارڈ") == normalize_match_text("رپورٹ کارڈ")
        assert decision.program_id == program.id
        assert decision.method == "exact_alias"


def test_approved_rules_precede_upload_window_evidence(harness: AppHarness) -> None:
    seeded = _seed(harness)
    with harness.session() as session:
        program = _program(
            session,
            seeded,
            "Capital Talk",
            aliases=["Capital Talk"],
            expected_window=(time(18), time(22)),
        )
        program.match_rules = [
            ProgramMatchRule(
                rule_type="contains",
                pattern="capital talk",
                normalized_pattern="capital talk",
                created_by_id=seeded["administrator_id"],
            )
        ]
        video = _video(session, seeded, "Tonight: Capital Talk special")
        session.flush()
        decision = evaluate_video_match(session, video)
        assert decision.program_id == program.id
        assert decision.method == "approved_rule"


def test_upload_window_requires_alias_evidence_and_an_explicit_window(
    harness: AppHarness,
) -> None:
    seeded = _seed(harness)
    with harness.session() as session:
        program = _program(
            session,
            seeded,
            "News Edge",
            aliases=["News Edge"],
            expected_window=(time(18), time(22)),
        )
        within_window = _video(session, seeded, "Tonight News Edge analysis")
        decision = evaluate_video_match(session, within_window)
        assert decision.program_id == program.id
        assert decision.method == "schedule_alias"
        assert decision.confidence == 0.75

        outside_window = _video(session, seeded, "News Edge morning edition", hour=5)
        decision = evaluate_video_match(session, outside_window)
        assert decision.program_id is None
        assert decision.review_status == "pending_review"


def test_ambiguous_exact_alias_remains_unresolved(harness: AppHarness) -> None:
    seeded = _seed(harness)
    with harness.session() as session:
        first = _program(session, seeded, "First Show", aliases=["Election Desk"])
        second = _program(session, seeded, "Second Show", aliases=["Election Desk"])
        video = _video(session, seeded, "ELECTION\u2014DESK")
        decision = evaluate_video_match(session, video)
        assert decision.program_id is None
        assert decision.review_status == "pending_review"
        assert decision.evidence == {
            "reason": "multiple_exact_alias_candidates",
            "candidate_program_ids": sorted([first.id, second.id]),
        }


def test_approved_rules_reject_unsafe_and_duplicate_patterns(
    harness: AppHarness,
) -> None:
    seeded = _seed(harness)
    with harness.session() as session:
        program = _program(session, seeded, "News Edge")
        actor = session.get(User, seeded["administrator_id"])
        assert actor is not None

        with pytest.raises(AppError, match="bounded regular expression") as unsafe:
            create_match_rule(
                session,
                actor=actor,
                program=program,
                payload=ProgramMatchRuleCreate(
                    rule_type="regex",
                    pattern="(news+)+$",
                ),
            )
        assert unsafe.value.status_code == 422

        payload = ProgramMatchRuleCreate(rule_type="contains", pattern="News Edge")
        create_match_rule(session, actor=actor, program=program, payload=payload)
        with pytest.raises(AppError, match="equivalent approved match rule") as duplicate:
            create_match_rule(session, actor=actor, program=program, payload=payload)
        assert duplicate.value.status_code == 409


def test_matching_is_idempotent_and_manual_corrections_are_preserved(
    harness: AppHarness,
) -> None:
    seeded = _seed(harness)
    with harness.session() as session:
        first = _program(session, seeded, "First Show")
        second = _program(session, seeded, "Second Show")
        video = _video(session, seeded, "First Show")
        match, changed = apply_automatic_match(session, video)
        assert changed is True
        assert match.program_id == first.id
        _same, changed = apply_automatic_match(session, video)
        assert changed is False
        assert session.scalar(select(func.count()).select_from(VideoProgramMatchHistory)) == 1

        actor = session.get(User, seeded["administrator_id"])
        assert actor is not None
        manually_correct_match(
            session,
            actor=actor,
            video=video,
            program_id=second.id,
            note="Confirmed against the newsroom rundown.",
        )
        preserved, changed = apply_automatic_match(session, video)
        assert changed is False
        assert preserved.program_id == second.id
        assert preserved.method == "manual_correction"
        assert session.scalar(select(func.count()).select_from(VideoProgramMatchHistory)) == 2


def test_matching_api_enforces_review_roles_and_keeps_history(harness: AppHarness) -> None:
    seeded = _seed(harness)
    with harness.session() as session:
        program = _program(session, seeded, "Khabar Hai")
        video = _video(session, seeded, "Khabar Hai")
        session.commit()
        program_id = program.id
        video_id = video.id

    editor_csrf = login(harness.client, "matching-editor@example.test")
    evaluated = harness.client.post(
        f"/api/videos/{video_id}/program-match/evaluate",
        headers={"X-CSRF-Token": editor_csrf},
    )
    assert evaluated.status_code == 200, evaluated.text
    assert evaluated.json()["program_id"] == program_id

    forbidden = harness.client.patch(
        f"/api/videos/{video_id}/program-match",
        json={"program_id": None, "note": "Keep unresolved after review."},
        headers={"X-CSRF-Token": editor_csrf},
    )
    assert forbidden.status_code == 403

    admin_csrf = login(harness.client, "matching-admin@example.test")
    corrected = harness.client.patch(
        f"/api/videos/{video_id}/program-match",
        json={"program_id": None, "note": "Keep unresolved after review."},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert corrected.status_code == 200, corrected.text
    assert corrected.json()["review_status"] == "reviewed_unresolved"
    assert len(corrected.json()["history"]) == 2
