from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app import cli
from app.enums import Role
from app.legal import PRIVACY_NOTICE_VERSION, TERMS_OF_USE_VERSION
from app.models import AuditLog, User
from app.security import hash_password

from .conftest import TEST_PASSWORD, AppHarness, create_organization


def _unaccepted_user(harness: AppHarness, *, email: str) -> str:
    with harness.session() as session:
        organization = create_organization(session, slug=email.split("@", 1)[0])
        user = User(
            organization_id=organization.id,
            name="Consent test user",
            email=email,
            password_hash=hash_password(TEST_PASSWORD),
            role=Role.VIEWER,
        )
        session.add(user)
        session.commit()
        return user.id


def test_login_requires_and_audits_current_privacy_acceptance(harness: AppHarness) -> None:
    user_id = _unaccepted_user(harness, email="consent-required@example.test")

    rejected = harness.client.post(
        "/api/auth/login",
        json={"email": "consent-required@example.test", "password": TEST_PASSWORD},
    )
    assert rejected.status_code == 403
    assert rejected.json()["error"]["code"] == "privacy_acknowledgement_required"
    assert "gnn_access_token" not in rejected.cookies

    accepted = harness.client.post(
        "/api/auth/login",
        json={
            "email": "consent-required@example.test",
            "password": TEST_PASSWORD,
            "privacy_policy_accepted": True,
        },
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["user"]["privacy_policy_version"] == PRIVACY_NOTICE_VERSION
    assert accepted.json()["user"]["terms_version"] == TERMS_OF_USE_VERSION

    with harness.session() as session:
        user = session.get(User, user_id)
        assert user is not None
        assert user.privacy_policy_accepted_at is not None
        assert user.terms_accepted_at is not None
        audit = session.scalar(
            select(AuditLog).where(
                AuditLog.object_id == user_id,
                AuditLog.action == "legal.privacy_terms.accept",
            )
        )
        assert audit is not None
        assert audit.details == {
            "privacy_notice_version": PRIVACY_NOTICE_VERSION,
            "terms_of_use_version": TERMS_OF_USE_VERSION,
            "surface": "login",
        }


def test_expired_account_cannot_sign_in_or_reuse_a_session(harness: AppHarness) -> None:
    user_id = _unaccepted_user(harness, email="temporary-access@example.test")
    with harness.session() as session:
        user = session.get(User, user_id)
        assert user is not None
        user.access_expires_at = datetime.now(UTC) + timedelta(minutes=5)
        session.commit()

    signed_in = harness.client.post(
        "/api/auth/login",
        json={
            "email": "temporary-access@example.test",
            "password": TEST_PASSWORD,
            "privacy_policy_accepted": True,
        },
    )
    assert signed_in.status_code == 200

    with harness.session() as session:
        user = session.get(User, user_id)
        assert user is not None
        user.privacy_policy_version = "superseded"
        session.commit()
    assert harness.client.get("/api/auth/me").status_code == 401

    with harness.session() as session:
        user = session.get(User, user_id)
        assert user is not None
        user.privacy_policy_version = PRIVACY_NOTICE_VERSION
        user.access_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        session.commit()

    assert harness.client.get("/api/auth/me").status_code == 401
    rejected = harness.client.post(
        "/api/auth/login",
        json={
            "email": "temporary-access@example.test",
            "password": TEST_PASSWORD,
            "privacy_policy_accepted": True,
        },
    )
    assert rejected.status_code == 401


def test_reviewer_tooling_creates_full_access_temporary_account_and_can_expire_it(
    harness: AppHarness,
    monkeypatch,
) -> None:
    with harness.session() as session:
        create_organization(session, slug="review-workspace")
        session.commit()

    answers = iter(["TemporaryReviewer!123", "TemporaryReviewer!123"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: next(answers))
    expires_at = datetime.now(UTC) + timedelta(days=2)
    cli._create_admin(
        harness.database,
        email="reviewer@example.test",
        name="Compliance Reviewer",
        organization_slug="review-workspace",
        role=Role.PLATFORM_ADMIN,
        access_expires_at=expires_at,
        reviewer_account=True,
    )

    with harness.session() as session:
        reviewer = session.scalar(select(User).where(User.email == "reviewer@example.test"))
        assert reviewer is not None
        assert reviewer.role == Role.PLATFORM_ADMIN
        assert reviewer.access_expires_at is not None
        assert session.scalar(
            select(AuditLog.id).where(
                AuditLog.object_id == reviewer.id,
                AuditLog.action == "cli.reviewer.create",
            )
        )

    cli._expire_reviewer(harness.database, email="reviewer@example.test")
    with harness.session() as session:
        reviewer = session.scalar(select(User).where(User.email == "reviewer@example.test"))
        assert reviewer is not None
        assert reviewer.access_expires_at is not None
        expires = reviewer.access_expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        assert expires <= datetime.now(UTC)
        assert reviewer.session_version == 1
