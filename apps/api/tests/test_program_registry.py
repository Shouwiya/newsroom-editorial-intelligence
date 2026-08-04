from __future__ import annotations

from sqlalchemy import func, select

from app.enums import ChannelKind, PriorityTier, Provenance, Role
from app.models import AuditLog, Channel, Program, ProgramAlias, ProgramSchedule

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
    }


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
