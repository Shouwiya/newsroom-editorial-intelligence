from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.enums import ChannelKind, PriorityTier, Provenance, Role
from app.models import (
    AppSetting,
    AuditLog,
    Channel,
    Organization,
    Program,
    ProgramAlias,
    ProgramMatchRule,
    ProgramSchedule,
    Video,
    VideoProgramMatch,
)
from app.services.program_candidates import IGNORED_CANDIDATES_SETTING
from app.services.program_matching import apply_automatic_match

from .conftest import AppHarness, create_organization, create_user, login


def _seed_registry_users(harness: AppHarness) -> dict[str, str]:
    with harness.session() as session:
        organization = create_organization(session, slug="program-registry")
        administrator = create_user(
            session,
            organization,
            email="program-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        viewer = create_user(
            session,
            organization,
            email="program-viewer@example.test",
            role=Role.VIEWER,
        )
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UCprogramregistry000001",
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
            "viewer_id": viewer.id,
            "channel_id": channel.id,
        }


def _program_payload(channel_id: str) -> dict[str, object]:
    return {
        "channel_id": channel_id,
        "canonical_name": "Live with Dr. Shahid Masood",
        "aliases": [
            {"alias": "Live with Dr Shahid Masood", "language": "en"},
            {"alias": "لائیو ود ڈاکٹر شاہد مسعود", "language": "ur"},
        ],
        "hosts": [{"name": "Dr. Shahid Masood"}],
        "schedules": [
            {
                "broadcast_time": "20:00:00",
                "broadcast_days": ["monday", "tuesday", "wednesday", "thursday"],
                "effective_start": "2026-01-01",
                "expected_upload_start": "20:00:00",
                "expected_upload_end": "23:00:00",
                "timezone": "Asia/Karachi",
            }
        ],
        "official_youtube_playlist_url": (
            "https://www.youtube.com/playlist?list=PLprogramregistry01"
        ),
        "notes": "Editable newsroom registry entry.",
        "typical_duration_min_minutes": 25,
        "typical_duration_max_minutes": 55,
    }


@pytest.mark.parametrize("minimum", [0, -1, 1441, 1.5, "30", True, 60])
def test_invalid_duration_does_not_create_program(harness: AppHarness, minimum: object) -> None:
    seeded = _seed_registry_users(harness)
    csrf = login(harness.client, "program-admin@example.test")
    payload = {**_program_payload(seeded["channel_id"]), "typical_duration_min_minutes": minimum}
    response = harness.client.post("/api/programs", json=payload, headers={"X-CSRF-Token": csrf})
    assert response.status_code == 422
    with harness.session() as db:
        assert db.scalar(select(func.count(Program.id))) == 0


def test_duration_patch_retains_bounds_and_failed_update_is_atomic(harness: AppHarness) -> None:
    seeded = _seed_registry_users(harness)
    csrf = login(harness.client, "program-admin@example.test")
    headers = {"X-CSRF-Token": csrf}
    program = harness.client.post(
        "/api/programs", json=_program_payload(seeded["channel_id"]), headers=headers
    ).json()
    url = f"/api/programs/{program['id']}"
    invalid = harness.client.patch(
        url,
        json={"canonical_name": "Must not persist", "typical_duration_min_minutes": 56},
        headers=headers,
    )
    assert invalid.status_code == 422
    saved = harness.client.get(url).json()
    assert saved["canonical_name"] == program["canonical_name"]
    assert saved["typical_duration_min_minutes"] == 25
    assert saved["typical_duration_max_minutes"] == 55
    updated = harness.client.patch(url, json={"typical_duration_max_minutes": 60}, headers=headers)
    assert updated.status_code == 200
    assert updated.json()["typical_duration_min_minutes"] == 25
    assert harness.client.get(url).json()["typical_duration_max_minutes"] == 60
    cleared = harness.client.patch(
        url,
        json={"typical_duration_min_minutes": None, "typical_duration_max_minutes": None},
        headers=headers,
    )
    assert cleared.status_code == 200
    assert cleared.json()["typical_duration_min_minutes"] is None
    assert cleared.json()["typical_duration_max_minutes"] is None
    with harness.session() as db:
        audit = db.scalars(
            select(AuditLog).where(
                AuditLog.object_id == program["id"], AuditLog.action == "program.update"
            )
        ).all()
        assert audit


def test_full_form_resubmission_preserves_alias_and_host_identity(harness: AppHarness) -> None:
    seeded = _seed_registry_users(harness)
    csrf = login(harness.client, "program-admin@example.test")
    headers = {"X-CSRF-Token": csrf}
    payload = _program_payload(seeded["channel_id"])
    created = harness.client.post("/api/programs", json=payload, headers=headers).json()
    url = f"/api/programs/{created['id']}"
    payload.pop("channel_id")
    for _ in range(2):
        saved = harness.client.patch(url, json=payload, headers=headers)
        assert saved.status_code == 200, saved.text
        assert saved.json()["aliases"] == created["aliases"]
        assert saved.json()["hosts"] == created["hosts"]
    payload["aliases"] = [{"alias": "An alternate title", "language": "en"}]
    payload["hosts"] = [{"name": "Another Host"}]
    changed = harness.client.patch(url, json=payload, headers=headers)
    assert changed.status_code == 200, changed.text
    assert {row["alias"] for row in changed.json()["aliases"]} == {
        created["canonical_name"],
        "An alternate title",
    }
    assert [row["name"] for row in changed.json()["hosts"]] == ["Another Host"]


def test_program_crud_filters_audit_and_schedule_history(harness: AppHarness) -> None:
    seeded = _seed_registry_users(harness)
    csrf = login(harness.client, "program-admin@example.test")
    created = harness.client.post(
        "/api/programs",
        json=_program_payload(seeded["channel_id"]),
        headers={"X-CSRF-Token": csrf},
    )
    assert created.status_code == 201, created.text
    program = created.json()
    assert program["canonical_name"] == "Live with Dr. Shahid Masood"
    assert program["channel_name"] == "GNN"
    assert program["official_youtube_playlist_id"] == "PLprogramregistry01"
    assert {item["language"] for item in program["aliases"]} == {None, "en", "ur"}
    assert program["schedules"][0]["broadcast_time"] == "20:00:00"
    assert program["typical_duration_min_minutes"] == 25
    assert program["typical_duration_max_minutes"] == 55

    by_slot = harness.client.get("/api/programs?slot=20%3A00&active=true")
    assert by_slot.status_code == 200
    assert [item["id"] for item in by_slot.json()["items"]] == [program["id"]]
    by_urdu_alias = harness.client.get("/api/programs?q=شاہد")
    assert by_urdu_alias.status_code == 200
    assert by_urdu_alias.json()["total"] == 1

    updated = harness.client.patch(
        f"/api/programs/{program['id']}",
        json={
            "is_active": False,
            "hosts": [{"name": "Dr Shahid Masood"}, {"name": "Dr Shahid Masood"}],
            "schedules": [
                {
                    "broadcast_time": "20:00:00",
                    "broadcast_days": ["monday", "tuesday", "wednesday", "thursday"],
                    "effective_start": "2026-01-01",
                    "effective_end": "2026-06-30",
                },
                {
                    "broadcast_time": "22:00:00",
                    "broadcast_days": ["monday", "tuesday", "wednesday", "thursday"],
                    "effective_start": "2026-07-01",
                },
            ],
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["is_active"] is False
    assert len(updated.json()["hosts"]) == 1
    assert len(updated.json()["schedules"]) == 2

    with harness.session() as session:
        assert session.scalar(select(func.count()).select_from(ProgramSchedule)) == 2
        actions = list(
            session.scalars(
                select(AuditLog.action)
                .where(AuditLog.object_id == program["id"])
                .order_by(AuditLog.created_at)
            ).all()
        )
        assert actions == ["program.create", "program.update"]


def test_program_validation_rejects_ambiguity_overlap_and_untrusted_playlist(
    harness: AppHarness,
) -> None:
    seeded = _seed_registry_users(harness)
    csrf = login(harness.client, "program-admin@example.test")
    first = harness.client.post(
        "/api/programs",
        json=_program_payload(seeded["channel_id"]),
        headers={"X-CSRF-Token": csrf},
    )
    assert first.status_code == 201

    ambiguous = _program_payload(seeded["channel_id"])
    ambiguous["canonical_name"] = "Another show"
    ambiguous["aliases"] = [{"alias": "Live with Dr Shahid Masood", "language": "en"}]
    ambiguous["official_youtube_playlist_url"] = None
    response = harness.client.post(
        "/api/programs",
        json=ambiguous,
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ambiguous_program_alias"

    overlapping = _program_payload(seeded["channel_id"])
    overlapping["canonical_name"] = "Unique show"
    overlapping["aliases"] = []
    overlapping["official_youtube_playlist_url"] = None
    overlapping["schedules"] = [
        {
            "broadcast_time": "19:00:00",
            "broadcast_days": ["monday"],
            "effective_start": "2026-01-01",
        },
        {
            "broadcast_time": "20:00:00",
            "broadcast_days": ["monday"],
            "effective_start": "2026-06-01",
        },
    ]
    response = harness.client.post(
        "/api/programs",
        json=overlapping,
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "overlapping_program_schedule"

    untrusted = _program_payload(seeded["channel_id"])
    untrusted["canonical_name"] = "Untrusted URL show"
    untrusted["aliases"] = []
    untrusted["official_youtube_playlist_url"] = (
        "https://example.test/playlist?list=PLprogramregistry02"
    )
    response = harness.client.post(
        "/api/programs",
        json=untrusted,
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_playlist_url"


def test_known_program_import_is_editable_idempotent_and_reports_missing_channels(
    harness: AppHarness,
) -> None:
    seeded = _seed_registry_users(harness)
    with harness.session() as session:
        for index, name in enumerate(["Geo News", "ARY News", "SAMAA TV"], start=2):
            session.add(
                Channel(
                    organization_id=seeded["organization_id"],
                    youtube_channel_id=f"UCprogramregistry00000{index}",
                    name=name,
                    kind=ChannelKind.COMPETITOR,
                    priority=PriorityTier.STANDARD,
                    provenance=Provenance.YOUTUBE_PUBLIC,
                )
            )
        session.commit()
    csrf = login(harness.client, "program-admin@example.test")
    imported = harness.client.post(
        "/api/programs/import-known",
        headers={"X-CSRF-Token": csrf},
    )
    assert imported.status_code == 200, imported.text
    body = imported.json()
    assert len(body["created"]) == 12
    assert body["missing_channels"] == ["DUNYA"]
    assert body["skipped_existing"] == []

    repeated = harness.client.post(
        "/api/programs/import-known",
        headers={"X-CSRF-Token": csrf},
    )
    assert repeated.status_code == 200
    assert repeated.json()["created"] == []
    assert len(repeated.json()["skipped_existing"]) == 12
    with harness.session() as session:
        assert session.scalar(select(func.count()).select_from(Program)) == 12
        assert session.scalar(select(func.count()).select_from(ProgramAlias)) == 12


def test_simple_program_creation_allows_an_unknown_broadcast_slot(
    harness: AppHarness,
) -> None:
    seeded = _seed_registry_users(harness)
    csrf = login(harness.client, "program-admin@example.test")
    response = harness.client.post(
        "/api/programs",
        json={
            "channel_id": seeded["channel_id"],
            "canonical_name": "New Programme",
            "schedules": [],
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 201, response.text
    assert response.json()["schedules"] == []
    assert [item["alias"] for item in response.json()["aliases"]] == ["New Programme"]


def test_recurring_candidates_require_explicit_approve_or_ignore(
    harness: AppHarness,
) -> None:
    seeded = _seed_registry_users(harness)
    now = datetime.now(UTC).replace(minute=5, second=0, microsecond=0)
    harness.settings.youtube_derived_analytics_external_approval = True
    harness.settings.advanced_derived_metrics = True
    harness.settings.policy_amendment_accepted_at = now
    with harness.session() as session:
        session.add(
            AppSetting(
                organization_id=seeded["organization_id"],
                key="policy_amendment_accepted_at",
                value=now.isoformat(),
            )
        )
        for index, title in enumerate(
            [
                "Morning Brief | Budget update",
                "Morning Brief | Market update",
                "News Edge | Story one",
                "News Edge | Story two",
            ]
        ):
            session.add(
                Video(
                    channel_id=seeded["channel_id"],
                    youtube_video_id=f"candidate-video-{index}",
                    title=title,
                    description="Candidate evidence",
                    tags=[],
                    published_at=(
                        now - timedelta(hours=1, minutes=index * 10)
                        if index < 2
                        else now - timedelta(hours=2, minutes=(index - 2) * 10)
                    ),
                    duration_seconds=600,
                    thumbnails={},
                    metadata_hash=str(index).ljust(64, "c"),
                    source_audit={},
                    synthetic=False,
                    provenance=Provenance.YOUTUBE_PUBLIC,
                )
            )
        session.commit()

    csrf = login(harness.client, "program-admin@example.test")
    response = harness.client.get("/api/programs/candidates")
    assert response.status_code == 200, response.text
    candidates = response.json()
    assert candidates["window_days"] == 7
    assert candidates["minimum_occurrences"] == 2
    by_name = {item["likely_name"]: item for item in candidates["items"]}
    assert {"Morning Brief", "News Edge"}.issubset(by_name)
    assert by_name["News Edge"]["occurrence_count"] == 2
    assert by_name["News Edge"]["likely_slot"] is not None
    assert len(by_name["News Edge"]["sample_videos"]) == 2
    assert all(
        sample["source_url"].startswith("https://www.youtube.com/watch?v=")
        for sample in by_name["News Edge"]["sample_videos"]
    )

    approved = harness.client.post(
        f"/api/programs/candidates/{by_name['News Edge']['id']}/approve",
        json={},
        headers={"X-CSRF-Token": csrf},
    )
    assert approved.status_code == 201, approved.text
    program = approved.json()
    assert program["canonical_name"] == "News Edge"
    assert program["schedules"]
    with harness.session() as session:
        rule = session.scalar(
            select(ProgramMatchRule).where(ProgramMatchRule.program_id == program["id"])
        )
        assert rule is not None
        assert rule.rule_type == "contains"
        assert rule.pattern == "News Edge"
        matched = list(
            session.scalars(
                select(VideoProgramMatch).where(VideoProgramMatch.program_id == program["id"])
            ).all()
        )
        assert len(matched) == 2

        future = Video(
            channel_id=seeded["channel_id"],
            youtube_video_id="candidate-video-future",
            title="News Edge | Future story",
            description="Future deterministic evidence",
            tags=[],
            published_at=now,
            duration_seconds=600,
            thumbnails={},
            metadata_hash="future".ljust(64, "c"),
            source_audit={},
            synthetic=False,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(future)
        session.flush()
        decision, changed = apply_automatic_match(session, future)
        assert changed is True
        assert decision.program_id == program["id"]
        assert decision.method == "approved_rule"
        session.rollback()

    ignored = harness.client.post(
        f"/api/programs/candidates/{by_name['Morning Brief']['id']}/ignore",
        headers={"X-CSRF-Token": csrf},
    )
    assert ignored.status_code == 200, ignored.text
    remaining = harness.client.get("/api/programs/candidates").json()["items"]
    assert not any(item["likely_name"] == "Morning Brief" for item in remaining)
    assert not any(item["likely_name"] == "News Edge" for item in remaining)
    with harness.session() as session:
        ignored_setting = session.scalar(
            select(AppSetting).where(AppSetting.key == IGNORED_CANDIDATES_SETTING)
        )
        assert ignored_setting is not None
        assert by_name["Morning Brief"]["id"] in ignored_setting.value
        assert session.scalar(select(func.count()).select_from(Program)) == 1


def test_program_mutations_require_administrator_and_csrf(harness: AppHarness) -> None:
    seeded = _seed_registry_users(harness)
    viewer_csrf = login(harness.client, "program-viewer@example.test")
    forbidden = harness.client.post(
        "/api/programs",
        json=_program_payload(seeded["channel_id"]),
        headers={"X-CSRF-Token": viewer_csrf},
    )
    assert forbidden.status_code == 403

    login(harness.client, "program-admin@example.test")
    missing_csrf = harness.client.post(
        "/api/programs",
        json=_program_payload(seeded["channel_id"]),
    )
    assert missing_csrf.status_code == 403


def test_duration_settings_are_tenant_scoped_and_write_protected(harness: AppHarness) -> None:
    seeded = _seed_registry_users(harness)
    csrf = login(harness.client, "program-admin@example.test")
    created = harness.client.post(
        "/api/programs", json=_program_payload(seeded["channel_id"]), headers={"X-CSRF-Token": csrf}
    )
    assert created.status_code == 201
    url = f"/api/programs/{created.json()['id']}"
    assert harness.client.patch(url, json={"typical_duration_max_minutes": 60}).status_code == 403
    assert (
        harness.client.patch(
            url, json={"typical_duration_max_minutes": 60}, headers={"X-CSRF-Token": "invalid"}
        ).status_code
        == 403
    )
    with harness.session() as db:
        other = create_organization(db, slug="other-registry")
        create_user(db, other, email="other-admin@example.test", role=Role.ADMINISTRATOR)
        for role in (Role.ANALYST, Role.EDITOR, Role.EXECUTIVE):
            org = db.get(Organization, seeded["organization_id"])
            assert org is not None
            create_user(db, org, email=f"registry-{role.value}@example.test", role=role)
        db.commit()
    other_csrf = login(harness.client, "other-admin@example.test")
    assert harness.client.get(url).status_code == 404
    assert harness.client.get("/api/programs").json()["items"] == []
    assert (
        harness.client.patch(
            url, json={"typical_duration_max_minutes": 60}, headers={"X-CSRF-Token": other_csrf}
        ).status_code
        == 404
    )
    for email in [
        "program-viewer@example.test",
        *[
            f"registry-{role.value}@example.test"
            for role in (Role.ANALYST, Role.EDITOR, Role.EXECUTIVE)
        ],
    ]:
        role_csrf = login(harness.client, email)
        assert (
            harness.client.patch(
                url, json={"typical_duration_max_minutes": 60}, headers={"X-CSRF-Token": role_csrf}
            ).status_code
            == 403
        )
    login(harness.client, "program-admin@example.test")
    assert harness.client.get(url).json()["typical_duration_max_minutes"] == 55
