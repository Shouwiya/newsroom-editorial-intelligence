from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.db import Database
from app.enums import Role
from app.main import create_app
from app.models import AuditLog, User, UserInvitation
from app.services.invitations import invitation_token_digest

from .conftest import AppHarness, create_organization, create_user, login


def _setup(harness: AppHarness) -> tuple[str, str, str]:
    with harness.session() as session:
        org_a = create_organization(session, slug="team-a")
        org_b = create_organization(session, slug="team-b")
        admin_a = create_user(session, org_a, email="admin-a@example.test", role=Role.ADMINISTRATOR)
        viewer_a = create_user(session, org_a, email="viewer-a@example.test", role=Role.VIEWER)
        viewer_b = create_user(session, org_b, email="viewer-b@example.test", role=Role.VIEWER)
        session.commit()
        return admin_a.id, viewer_a.id, viewer_b.id


def test_roster_is_minimized_filtered_paginated_and_tenant_scoped(harness: AppHarness) -> None:
    _setup(harness)
    login(harness.client, "admin-a@example.test")
    response = harness.client.get("/api/users?search=viewer&role=viewer&status=active&limit=1")
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["next_cursor"] is None
    assert payload["items"][0]["email"] == "viewer-a@example.test"
    assert set(payload["items"][0]) == {
        "id",
        "name",
        "email",
        "role",
        "is_active",
        "last_login_at",
        "created_at",
    }


def test_member_mutations_enforce_tenant_csrf_self_and_role_boundaries(harness: AppHarness) -> None:
    admin_id, viewer_id, other_id = _setup(harness)
    csrf = login(harness.client, "admin-a@example.test")
    assert (
        harness.client.patch(f"/api/users/{viewer_id}", json={"role": "editor"}).status_code == 403
    )
    changed = harness.client.patch(
        f"/api/users/{viewer_id}", json={"role": "editor"}, headers={"X-CSRF-Token": csrf}
    )
    assert changed.status_code == 200
    assert (
        harness.client.patch(
            f"/api/users/{other_id}", json={"role": "editor"}, headers={"X-CSRF-Token": csrf}
        ).status_code
        == 404
    )
    assert (
        harness.client.patch(
            f"/api/users/{admin_id}", json={"role": "viewer"}, headers={"X-CSRF-Token": csrf}
        ).status_code
        == 409
    )
    assert (
        harness.client.patch(
            f"/api/users/{viewer_id}",
            json={"role": "platform_admin"},
            headers={"X-CSRF-Token": csrf},
        ).status_code
        == 403
    )
    with harness.session() as session:
        stored = session.get(User, viewer_id)
        assert stored and stored.session_version == 1
        audit = session.scalar(
            select(AuditLog).where(
                AuditLog.object_id == viewer_id, AuditLog.action == "user.role_change"
            )
        )
        assert audit and audit.details["changes"]["role"] == {"old": "viewer", "new": "editor"}


def test_invitation_token_is_digested_tenant_bound_single_use_and_audited(
    harness: AppHarness,
) -> None:
    _setup(harness)
    csrf = login(harness.client, "admin-a@example.test")
    created = harness.client.post(
        "/api/invitations",
        json={"name": "  New   Editor ", "email": "NEW@example.test ", "role": "editor"},
        headers={"X-CSRF-Token": csrf},
    )
    assert created.status_code == 201, created.text
    raw = created.json()["token"]
    with harness.session() as session:
        invitation = session.scalar(
            select(UserInvitation).where(UserInvitation.email == "new@example.test")
        )
        assert invitation and invitation.token_digest == invitation_token_digest(raw)
        assert invitation.token_digest != raw and invitation.name == "New Editor"
    inspected = harness.client.post("/api/invitation-access/inspect", json={"token": raw})
    assert (
        inspected.status_code == 200
        and inspected.json()["organization_name"] == "Test Gourmet News Network"
    )
    accepted = harness.client.post(
        "/api/invitation-access/accept", json={"token": raw, "password": "NewEmployeePassword!123"}
    )
    assert accepted.status_code == 200 and accepted.json() == {
        "status": "accepted",
        "email": "new@example.test",
    }
    assert (
        harness.client.post(
            "/api/invitation-access/accept",
            json={"token": raw, "password": "NewEmployeePassword!123"},
        ).status_code
        == 409
    )
    assert (
        harness.client.post("/api/invitation-access/inspect", json={"token": raw + "x"}).status_code
        == 404
    )
    with harness.session() as session:
        user = session.scalar(select(User).where(User.email == "new@example.test"))
        invitation = session.scalar(
            select(UserInvitation).where(UserInvitation.email == "new@example.test")
        )
        assert user and invitation and user.organization_id == invitation.organization_id
        actions = set(
            session.scalars(
                select(AuditLog.action).where(AuditLog.object_id == invitation.id)
            ).all()
        )
        assert {"invitation.create", "invitation.accept"} <= actions


def test_concurrent_invitation_acceptance_creates_exactly_one_user(
    tmp_path: Path,
    settings: Settings,
) -> None:
    database_path = tmp_path / "concurrent-invitation.sqlite3"
    race_settings = settings.model_copy(
        update={"database_url": f"sqlite:///{database_path.as_posix()}"}
    )
    database = Database(race_settings.database_url)
    database.create_schema()
    application = create_app(settings=race_settings, database=database)

    try:
        with database.session() as session:
            organization = create_organization(session, slug="invitation-race")
            create_user(
                session,
                organization,
                email="race-admin@example.test",
                role=Role.ADMINISTRATOR,
            )
            session.commit()

        with TestClient(application) as setup_client:
            csrf = login(setup_client, "race-admin@example.test")
            created = setup_client.post(
                "/api/invitations",
                json={
                    "name": "Concurrent Employee",
                    "email": "concurrent@example.test",
                    "role": "editor",
                },
                headers={"X-CSRF-Token": csrf},
            )
            assert created.status_code == 201, created.text
            invitation_id = created.json()["id"]
            raw_token = created.json()["token"]

        start = Barrier(2)

        def accept() -> tuple[int, str]:
            with TestClient(application) as client:
                start.wait(timeout=10)
                response = client.post(
                    "/api/invitation-access/accept",
                    json={
                        "token": raw_token,
                        "password": "ConcurrentEmployeePassword!123",
                    },
                )
                error_code = response.json().get("error", {}).get("code", "")
                return response.status_code, error_code

        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(lambda _: accept(), range(2)))

        assert sorted(status for status, _ in outcomes) == [200, 409]
        assert sum(status == 200 for status, _ in outcomes) == 1
        assert {code for status, code in outcomes if status == 409} <= {
            "invitation_accepted",
            "invitation_unavailable",
        }

        with database.session() as session:
            users = list(
                session.scalars(select(User).where(User.email == "concurrent@example.test")).all()
            )
            invitation = session.get(UserInvitation, invitation_id)
            acceptance_audits = list(
                session.scalars(
                    select(AuditLog).where(
                        AuditLog.object_id == invitation_id,
                        AuditLog.action == "invitation.accept",
                    )
                ).all()
            )

            assert len(users) == 1
            assert invitation is not None
            assert invitation.accepted_at is not None
            assert invitation.accepted_user_id == users[0].id
            assert len(acceptance_audits) == 1
            assert invitation.token_digest == invitation_token_digest(raw_token)
            assert invitation.token_digest != raw_token
            assert raw_token not in str(acceptance_audits[0].details)
            assert "token" not in {column.name for column in UserInvitation.__table__.columns} - {
                "token_digest"
            }
    finally:
        database.engine.dispose()


def test_duplicate_expired_revoked_and_unsafe_role_invitations(harness: AppHarness) -> None:
    _setup(harness)
    csrf = login(harness.client, "admin-a@example.test")
    body = {"name": "Pending", "email": "pending@example.test", "role": "viewer"}
    created = harness.client.post("/api/invitations", json=body, headers={"X-CSRF-Token": csrf})
    assert created.status_code == 201
    assert (
        harness.client.post(
            "/api/invitations", json=body, headers={"X-CSRF-Token": csrf}
        ).status_code
        == 409
    )
    assert (
        harness.client.post(
            "/api/invitations",
            json={**body, "email": "platform@example.test", "role": "platform_admin"},
            headers={"X-CSRF-Token": csrf},
        ).status_code
        == 403
    )
    invitation_id = created.json()["id"]
    revoked = harness.client.delete(
        f"/api/invitations/{invitation_id}", headers={"X-CSRF-Token": csrf}
    )
    assert revoked.status_code == 200
    assert (
        harness.client.post(
            "/api/invitation-access/accept",
            json={"token": created.json()["token"], "password": "AnotherPassword!123"},
        ).status_code
        == 409
    )
    with harness.session() as session:
        invitation = session.get(UserInvitation, invitation_id)
        assert invitation
        invitation.revoked_at = None
        invitation.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        session.commit()
    assert (
        harness.client.post(
            "/api/invitation-access/accept",
            json={"token": created.json()["token"], "password": "AnotherPassword!123"},
        ).status_code
        == 409
    )


def test_non_admin_roles_cannot_mutate_team(harness: AppHarness) -> None:
    with harness.session() as session:
        org = create_organization(session, slug="role-deny")
        for role in (Role.VIEWER, Role.ANALYST, Role.EDITOR, Role.EXECUTIVE):
            create_user(session, org, email=f"{role.value}@example.test", role=role)
        session.commit()
    for role in (Role.VIEWER, Role.ANALYST, Role.EDITOR, Role.EXECUTIVE):
        csrf = login(harness.client, f"{role.value}@example.test")
        response = harness.client.post(
            "/api/invitations",
            json={"name": "No", "email": f"no-{role.value}@example.test", "role": "viewer"},
            headers={"X-CSRF-Token": csrf},
        )
        assert response.status_code == 403
