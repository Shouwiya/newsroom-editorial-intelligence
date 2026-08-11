from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import Database
from app.enums import Role
from app.legal import PRIVACY_NOTICE_VERSION, TERMS_OF_USE_VERSION
from app.main import create_app
from app.models import Organization, User
from app.security import hash_password

TEST_PASSWORD = "TestPassword!123"


@dataclass(slots=True)
class AppHarness:
    client: TestClient
    database: Database
    settings: Settings

    def session(self) -> Session:
        return self.database.session()


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        database_url="sqlite://",
        redis_url="",
        auto_create_schema=False,
        demo_mode=False,
        secret_key="test-secret-key-that-is-longer-than-32-characters",
        cors_origins=["http://testserver"],
        youtube_daily_quota=10,
        quota_warning_ratio=0.8,
        quota_critical_ratio=0.95,
    )


@pytest.fixture
def harness(settings: Settings) -> Iterator[AppHarness]:
    database = Database(settings.database_url)
    database.create_schema()
    application = create_app(settings=settings, database=database)
    with TestClient(application) as client:
        yield AppHarness(client=client, database=database, settings=settings)
    database.engine.dispose()


def create_organization(session: Session, *, slug: str = "test-gnn") -> Organization:
    organization = Organization(
        name="Test Gourmet News Network",
        slug=slug,
        timezone="Asia/Karachi",
    )
    session.add(organization)
    session.flush()
    return organization


def create_user(
    session: Session,
    organization: Organization,
    *,
    email: str,
    role: Role,
) -> User:
    accepted_at = datetime.now(UTC)
    user = User(
        organization_id=organization.id,
        name=f"Test {role.value}",
        email=email,
        password_hash=hash_password(TEST_PASSWORD),
        role=role,
        privacy_policy_accepted_at=accepted_at,
        privacy_policy_version=PRIVACY_NOTICE_VERSION,
        terms_accepted_at=accepted_at,
        terms_version=TERMS_OF_USE_VERSION,
    )
    session.add(user)
    session.flush()
    return user


def login(client: TestClient, email: str) -> str:
    response = client.post(
        "/api/auth/login",
        json={
            "email": email,
            "password": TEST_PASSWORD,
            "privacy_policy_accepted": True,
        },
    )
    assert response.status_code == 200, response.text
    return str(response.json()["csrf_token"])
