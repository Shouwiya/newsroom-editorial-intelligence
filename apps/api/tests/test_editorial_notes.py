from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.enums import Provenance, Role
from app.models import AuditLog, Channel, EditorialNote, Video

from .conftest import AppHarness, create_organization, create_user, login


def _seed_note_fixture(harness: AppHarness) -> dict[str, str]:
    with harness.session() as session:
        organization = create_organization(session, slug="editorial-notes")
        analyst = create_user(
            session,
            organization,
            email="notes-analyst@example.test",
            role=Role.ANALYST,
        )
        editor = create_user(
            session,
            organization,
            email="notes-editor@example.test",
            role=Role.EDITOR,
        )
        viewer = create_user(
            session,
            organization,
            email="notes-viewer@example.test",
            role=Role.VIEWER,
        )
        executive = create_user(
            session,
            organization,
            email="notes-executive@example.test",
            role=Role.EXECUTIVE,
        )
        inactive = create_user(
            session,
            organization,
            email="notes-inactive@example.test",
            role=Role.ANALYST,
        )
        inactive.is_active = False
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="NOTES_CHANNEL",
            name="Editorial notes channel",
            provenance=Provenance.MANUAL,
        )
        session.add(channel)
        session.flush()
        video = Video(
            channel_id=channel.id,
            youtube_video_id="notes-video",
            title="Editorial note fixture",
            published_at=datetime.now(UTC),
            metadata_hash="a" * 64,
            provenance=Provenance.MANUAL,
        )
        session.add(video)

        foreign_organization = create_organization(session, slug="editorial-notes-foreign")
        foreign_user = create_user(
            session,
            foreign_organization,
            email="notes-foreign@example.test",
            role=Role.ANALYST,
        )
        foreign_channel = Channel(
            organization_id=foreign_organization.id,
            youtube_channel_id="FOREIGN_NOTES_CHANNEL",
            name="Foreign editorial notes channel",
            provenance=Provenance.MANUAL,
        )
        session.add(foreign_channel)
        session.flush()
        foreign_video = Video(
            channel_id=foreign_channel.id,
            youtube_video_id="foreign-notes-video",
            title="Foreign editorial note fixture",
            published_at=datetime.now(UTC),
            metadata_hash="b" * 64,
            provenance=Provenance.MANUAL,
        )
        session.add(foreign_video)
        session.flush()
        foreign_note = EditorialNote(
            organization_id=foreign_organization.id,
            object_type="video",
            object_id=foreign_video.id,
            author_user_id=foreign_user.id,
            note="A private note in another organization.",
        )
        session.add(foreign_note)
        session.commit()
        return {
            "organization_id": organization.id,
            "analyst_id": analyst.id,
            "editor_id": editor.id,
            "viewer_id": viewer.id,
            "executive_id": executive.id,
            "inactive_id": inactive.id,
            "video_id": video.id,
            "foreign_user_id": foreign_user.id,
            "foreign_video_id": foreign_video.id,
            "foreign_note_id": foreign_note.id,
        }


def test_notes_are_created_hydrated_completed_and_audited(
    harness: AppHarness,
) -> None:
    fixture = _seed_note_fixture(harness)
    csrf = login(harness.client, "notes-analyst@example.test")
    deadline = datetime.now(UTC).replace(microsecond=0) + timedelta(days=2)

    missing_csrf = harness.client.post(
        f"/api/videos/{fixture['video_id']}/notes",
        json={"note": "Review this framing."},
    )
    assert missing_csrf.status_code == 403

    created = harness.client.post(
        f"/api/videos/{fixture['video_id']}/notes",
        json={
            "note": "  Review this framing before the morning meeting.  ",
            "mentioned_user_ids": [fixture["editor_id"], fixture["editor_id"]],
            "action_owner_id": fixture["editor_id"],
            "deadline": deadline.isoformat(),
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert created.status_code == 201, created.text
    payload = created.json()
    assert payload["video_id"] == fixture["video_id"]
    assert payload["note"] == "Review this framing before the morning meeting."
    assert payload["author"] == {
        "id": fixture["analyst_id"],
        "name": "Test analyst",
    }
    assert payload["action_owner"] == {
        "id": fixture["editor_id"],
        "name": "Test editor",
    }
    assert payload["mentioned_user_ids"] == [fixture["editor_id"]]
    assert payload["completion_state"] == "open"
    note_id = payload["id"]

    detail = harness.client.get(f"/api/videos/{fixture['video_id']}")
    assert detail.status_code == 200
    assert detail.json()["editorial_notes"] == [payload]

    listed = harness.client.get(f"/api/videos/{fixture['video_id']}/notes")
    assert listed.status_code == 200
    assert listed.json() == [payload]

    completed = harness.client.patch(
        f"/api/videos/{fixture['video_id']}/notes/{note_id}",
        json={"completed": True, "action_owner_id": None, "deadline": None},
        headers={"X-CSRF-Token": csrf},
    )
    assert completed.status_code == 200, completed.text
    completed_payload = completed.json()
    assert completed_payload["completion_state"] == "completed"
    assert completed_payload["completed_at"] is not None
    assert completed_payload["action_owner"] is None
    assert completed_payload["deadline"] is None

    with harness.session() as session:
        audit_rows = list(
            session.scalars(
                select(AuditLog)
                .where(
                    AuditLog.organization_id == fixture["organization_id"],
                    AuditLog.object_id == note_id,
                )
                .order_by(AuditLog.created_at)
            ).all()
        )
        assert [row.action for row in audit_rows] == [
            "editorial_note.create",
            "editorial_note.update",
        ]
        assert all(row.actor_user_id == fixture["analyst_id"] for row in audit_rows)
        assert audit_rows[0].details["video_id"] == fixture["video_id"]
        assert audit_rows[1].details["changed_fields"] == [
            "action_owner_id",
            "completed",
            "deadline",
        ]


def test_note_tenant_boundaries_and_referenced_users_are_enforced(
    harness: AppHarness,
) -> None:
    fixture = _seed_note_fixture(harness)
    csrf = login(harness.client, "notes-analyst@example.test")

    foreign_video = harness.client.post(
        f"/api/videos/{fixture['foreign_video_id']}/notes",
        json={"note": "This must not cross tenants."},
        headers={"X-CSRF-Token": csrf},
    )
    assert foreign_video.status_code == 404

    for user_id in (fixture["foreign_user_id"], fixture["inactive_id"]):
        invalid_reference = harness.client.post(
            f"/api/videos/{fixture['video_id']}/notes",
            json={
                "note": "Assign this safely.",
                "action_owner_id": user_id,
            },
            headers={"X-CSRF-Token": csrf},
        )
        assert invalid_reference.status_code == 404

    foreign_note = harness.client.patch(
        (f"/api/videos/{fixture['video_id']}/notes/{fixture['foreign_note_id']}"),
        json={"completed": True},
        headers={"X-CSRF-Token": csrf},
    )
    assert foreign_note.status_code == 404

    listed = harness.client.get(f"/api/videos/{fixture['video_id']}/notes")
    assert listed.status_code == 200
    assert listed.json() == []
    with harness.session() as session:
        local_notes = session.scalars(
            select(EditorialNote).where(EditorialNote.organization_id == fixture["organization_id"])
        ).all()
        assert local_notes == []


def test_note_mutations_require_analyst_editor_or_administrator_role(
    harness: AppHarness,
) -> None:
    fixture = _seed_note_fixture(harness)
    endpoint = f"/api/videos/{fixture['video_id']}/notes"

    for email in (
        "notes-viewer@example.test",
        "notes-executive@example.test",
    ):
        csrf = login(harness.client, email)
        denied = harness.client.post(
            endpoint,
            json={"note": "This role is read-only."},
            headers={"X-CSRF-Token": csrf},
        )
        assert denied.status_code == 403

    editor_csrf = login(harness.client, "notes-editor@example.test")
    allowed = harness.client.post(
        endpoint,
        json={"note": "An editor can add editorial context."},
        headers={"X-CSRF-Token": editor_csrf},
    )
    assert allowed.status_code == 201
    assert allowed.json()["author"]["id"] == fixture["editor_id"]

    viewer_csrf = login(harness.client, "notes-viewer@example.test")
    del viewer_csrf
    readable = harness.client.get(endpoint)
    assert readable.status_code == 200
    assert len(readable.json()) == 1


def test_note_payloads_reject_empty_text_ambiguous_deadlines_and_empty_updates(
    harness: AppHarness,
) -> None:
    fixture = _seed_note_fixture(harness)
    csrf = login(harness.client, "notes-analyst@example.test")
    endpoint = f"/api/videos/{fixture['video_id']}/notes"

    empty_note = harness.client.post(
        endpoint,
        json={"note": "   "},
        headers={"X-CSRF-Token": csrf},
    )
    assert empty_note.status_code == 422

    ambiguous_deadline = harness.client.post(
        endpoint,
        json={"note": "A note", "deadline": "2026-08-03T12:00:00"},
        headers={"X-CSRF-Token": csrf},
    )
    assert ambiguous_deadline.status_code == 422

    valid = harness.client.post(
        endpoint,
        json={"note": "A note"},
        headers={"X-CSRF-Token": csrf},
    )
    assert valid.status_code == 201
    empty_update = harness.client.patch(
        f"{endpoint}/{valid.json()['id']}",
        json={},
        headers={"X-CSRF-Token": csrf},
    )
    assert empty_update.status_code == 422
