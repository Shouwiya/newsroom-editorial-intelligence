from __future__ import annotations

import pytest
from sqlalchemy import select

from app.enums import Role
from app.errors import PermissionDeniedError
from app.models import AuditLog, User
from app.security import require_minimum_role

from .conftest import (
    TEST_PASSWORD,
    AppHarness,
    create_organization,
    create_user,
)


def test_sign_in_email_cannot_be_reused_across_organizations(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        first_org = create_organization(session, slug="first")
        second_org = create_organization(session, slug="second")
        create_user(
            session,
            first_org,
            email="reserved@example.test",
            role=Role.VIEWER,
        )
        create_user(
            session,
            second_org,
            email="second-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        session.commit()

    login_response = harness.client.post(
        "/api/auth/login",
        json={"email": "second-admin@example.test", "password": TEST_PASSWORD},
    )
    response = harness.client.post(
        "/api/users",
        json={
            "name": "Duplicate sign-in",
            "email": "reserved@example.test",
            "password": "AnotherSecurePassword!123",
            "role": "viewer",
        },
        headers={"X-CSRF-Token": login_response.json()["csrf_token"]},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "duplicate_user"


def test_executive_is_read_only_for_editor_permissions() -> None:
    executive = type("UserLike", (), {"role": Role.EXECUTIVE})()

    with pytest.raises(PermissionDeniedError):
        require_minimum_role(Role.EDITOR)(executive)  # type: ignore[arg-type]


def test_executive_cannot_deliver_a_report(harness: AppHarness) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="executive-read-only")
        create_user(
            session,
            organization,
            email="executive@example.test",
            role=Role.EXECUTIVE,
        )
        session.commit()

    csrf = harness.client.post(
        "/api/auth/login",
        json={"email": "executive@example.test", "password": TEST_PASSWORD},
    ).json()["csrf_token"]
    response = harness.client.post(
        "/api/reports/not-a-report/deliver",
        json={"recipients": ["newsroom@example.test"]},
        headers={"X-CSRF-Token": csrf},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"


def test_organization_administrator_cannot_manage_platform_accounts(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="platform-account-boundary")
        create_user(
            session,
            organization,
            email="organization-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        platform = create_user(
            session,
            organization,
            email="platform-admin@example.test",
            role=Role.PLATFORM_ADMIN,
        )
        viewer = create_user(
            session,
            organization,
            email="platform-target@example.test",
            role=Role.VIEWER,
        )
        session.commit()
        platform_id = platform.id
        viewer_id = viewer.id

    login_response = harness.client.post(
        "/api/auth/login",
        json={"email": "organization-admin@example.test", "password": TEST_PASSWORD},
    )
    csrf = login_response.json()["csrf_token"]
    listed = harness.client.get("/api/users")
    assert listed.status_code == 200, listed.text
    assert platform_id not in {user["id"] for user in listed.json()["items"]}

    created = harness.client.post(
        "/api/users",
        json={
            "name": "Second platform owner",
            "email": "second-platform@example.test",
            "password": "AnotherSecurePassword!123",
            "role": "platform_admin",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert created.status_code == 403
    assert created.json()["error"]["code"] == "platform_role_forbidden"

    promoted = harness.client.patch(
        f"/api/users/{viewer_id}",
        json={"role": "platform_admin"},
        headers={"X-CSRF-Token": csrf},
    )
    assert promoted.status_code == 403
    assert promoted.json()["error"]["code"] == "platform_role_forbidden"

    reset = harness.client.post(
        f"/api/users/{platform_id}/reset-password",
        json={"new_password": "ReplacementPassword!123"},
        headers={"X-CSRF-Token": csrf},
    )
    assert reset.status_code == 403
    assert reset.json()["error"]["code"] == "platform_role_forbidden"

    platform_login = harness.client.post(
        "/api/auth/login",
        json={"email": "platform-admin@example.test", "password": TEST_PASSWORD},
    )
    assert platform_login.status_code == 200, platform_login.text
    platform_list = harness.client.get("/api/users")
    assert platform_list.status_code == 200, platform_list.text
    assert platform_id in {user["id"] for user in platform_list.json()["items"]}


def test_user_can_change_password_and_revoke_the_active_session(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="password-change")
        user = create_user(
            session,
            organization,
            email="password-change@example.test",
            role=Role.ANALYST,
        )
        session.commit()
        user_id = user.id

    csrf = harness.client.post(
        "/api/auth/login",
        json={
            "email": "password-change@example.test",
            "password": TEST_PASSWORD,
        },
    ).json()["csrf_token"]
    incorrect = harness.client.post(
        "/api/auth/change-password",
        json={
            "current_password": "IncorrectPassword!123",
            "new_password": "ReplacementPassword!123",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert incorrect.status_code == 400
    assert incorrect.json()["error"]["code"] == "invalid_current_password"

    changed = harness.client.post(
        "/api/auth/change-password",
        json={
            "current_password": TEST_PASSWORD,
            "new_password": "ReplacementPassword!123",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json() == {
        "status": "password_changed",
        "reauthentication_required": True,
    }
    assert harness.client.get("/api/auth/me").status_code == 401
    assert (
        harness.client.post(
            "/api/auth/login",
            json={
                "email": "password-change@example.test",
                "password": TEST_PASSWORD,
            },
        ).status_code
        == 401
    )
    assert (
        harness.client.post(
            "/api/auth/login",
            json={
                "email": "password-change@example.test",
                "password": "ReplacementPassword!123",
            },
        ).status_code
        == 200
    )
    with harness.session() as session:
        stored = session.get(User, user_id)
        assert stored is not None
        assert stored.session_version == 1
        assert session.scalar(
            select(AuditLog).where(
                AuditLog.actor_user_id == user_id,
                AuditLog.action == "auth.password_change",
            )
        )


def test_administrator_can_reset_another_local_users_password(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="password-reset")
        administrator = create_user(
            session,
            organization,
            email="reset-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        target = create_user(
            session,
            organization,
            email="reset-target@example.test",
            role=Role.VIEWER,
        )
        session.commit()
        administrator_id = administrator.id
        target_id = target.id

    csrf = harness.client.post(
        "/api/auth/login",
        json={"email": "reset-admin@example.test", "password": TEST_PASSWORD},
    ).json()["csrf_token"]
    response = harness.client.post(
        f"/api/users/{target_id}/reset-password",
        json={"new_password": "AdministratorReset!123"},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 200, response.text
    assert response.json()["sessions_revoked"] is True
    with harness.session() as session:
        stored = session.get(User, target_id)
        assert stored is not None
        assert stored.session_version == 1
        audit = session.scalar(
            select(AuditLog).where(
                AuditLog.actor_user_id == administrator_id,
                AuditLog.object_id == target_id,
                AuditLog.action == "user.password_reset",
            )
        )
        assert audit is not None
        assert audit.details == {"sessions_revoked": True}

    harness.client.post(
        "/api/auth/logout",
        headers={"X-CSRF-Token": csrf},
    )
    old_password = harness.client.post(
        "/api/auth/login",
        json={"email": "reset-target@example.test", "password": TEST_PASSWORD},
    )
    assert old_password.status_code == 401
    new_password = harness.client.post(
        "/api/auth/login",
        json={
            "email": "reset-target@example.test",
            "password": "AdministratorReset!123",
        },
    )
    assert new_password.status_code == 200


def test_stale_session_can_still_clear_authentication_cookies(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="stale-session-logout")
        user = create_user(
            session,
            organization,
            email="stale-session@example.test",
            role=Role.ANALYST,
        )
        session.commit()
        user_id = user.id

    csrf = harness.client.post(
        "/api/auth/login",
        json={"email": "stale-session@example.test", "password": TEST_PASSWORD},
    ).json()["csrf_token"]
    with harness.session() as session:
        stored = session.get(User, user_id)
        assert stored is not None
        stored.session_version += 1
        session.commit()

    assert harness.client.get("/api/auth/me").status_code == 401
    signed_out = harness.client.post(
        "/api/auth/logout",
        headers={"X-CSRF-Token": csrf},
    )
    assert signed_out.status_code == 200, signed_out.text
    assert signed_out.json() == {
        "status": "signed_out",
        "sessions_revoked": False,
    }
    assert harness.client.cookies.get("gnn_access_token") is None
    assert harness.client.cookies.get("gnn_csrf_token") is None


def test_logout_revokes_presented_session_generation(harness: AppHarness) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="logout-revocation")
        user = create_user(
            session,
            organization,
            email="logout-revocation@example.test",
            role=Role.VIEWER,
        )
        session.commit()
        user_id = user.id

    login_response = harness.client.post(
        "/api/auth/login",
        json={"email": "logout-revocation@example.test", "password": TEST_PASSWORD},
    )
    csrf = login_response.json()["csrf_token"]
    stolen_token = harness.client.cookies.get("gnn_access_token")
    assert stolen_token

    signed_out = harness.client.post(
        "/api/auth/logout",
        headers={"X-CSRF-Token": csrf},
    )

    assert signed_out.status_code == 200
    assert signed_out.json() == {"status": "signed_out", "sessions_revoked": True}
    with harness.session() as session:
        stored = session.get(User, user_id)
        assert stored is not None
        assert stored.session_version == 1
        assert session.scalar(
            select(AuditLog).where(
                AuditLog.actor_user_id == user_id,
                AuditLog.action == "auth.logout",
            )
        )

    harness.client.cookies.set("gnn_access_token", stolen_token)
    assert harness.client.get("/api/auth/me").status_code == 401


def test_login_failure_is_generic_and_temporarily_throttled(harness: AppHarness) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="login-throttle")
        create_user(
            session,
            organization,
            email="known-login@example.test",
            role=Role.VIEWER,
        )
        session.commit()

    limiter = harness.client.app.state.login_rate_limiter
    limiter.account_limit = 2
    limiter.ip_limit = 8
    limiter.lockout_seconds = 60

    known = harness.client.post(
        "/api/auth/login",
        json={"email": "known-login@example.test", "password": "WrongPassword!123"},
    )
    unknown = harness.client.post(
        "/api/auth/login",
        json={"email": "missing-login@example.test", "password": "WrongPassword!123"},
    )
    throttled = harness.client.post(
        "/api/auth/login",
        json={"email": "known-login@example.test", "password": "WrongPassword!123"},
    )

    assert known.status_code == unknown.status_code == 401
    assert known.json()["error"]["code"] == unknown.json()["error"]["code"]
    assert known.json()["error"]["message"] == unknown.json()["error"]["message"]
    assert throttled.status_code == 429
    assert throttled.headers["retry-after"]
    assert throttled.json()["error"]["code"] == "rate_limited"


def test_last_active_administrator_cannot_be_demoted(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="last-administrator")
        administrator = create_user(
            session,
            organization,
            email="only-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        session.commit()
        administrator_id = administrator.id

    csrf = harness.client.post(
        "/api/auth/login",
        json={"email": "only-admin@example.test", "password": TEST_PASSWORD},
    ).json()["csrf_token"]
    demoted = harness.client.patch(
        f"/api/users/{administrator_id}",
        json={"role": "viewer"},
        headers={"X-CSRF-Token": csrf},
    )

    assert demoted.status_code == 409
    assert demoted.json()["error"]["code"] == "cannot_change_own_role"
    with harness.session() as session:
        stored = session.get(User, administrator_id)
        assert stored is not None
        assert stored.role == Role.ADMINISTRATOR


def test_administrator_can_be_demoted_when_another_active_admin_remains(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="administrator-handoff")
        first = create_user(
            session,
            organization,
            email="handoff-first@example.test",
            role=Role.ADMINISTRATOR,
        )
        create_user(
            session,
            organization,
            email="handoff-second@example.test",
            role=Role.ADMINISTRATOR,
        )
        session.commit()
        first_id = first.id

    csrf = harness.client.post(
        "/api/auth/login",
        json={"email": "handoff-second@example.test", "password": TEST_PASSWORD},
    ).json()["csrf_token"]
    demoted = harness.client.patch(
        f"/api/users/{first_id}",
        json={"role": "viewer"},
        headers={"X-CSRF-Token": csrf},
    )

    assert demoted.status_code == 200, demoted.text
    assert demoted.json()["role"] == Role.VIEWER.value
