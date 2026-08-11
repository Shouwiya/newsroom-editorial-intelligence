from __future__ import annotations

import logging
from collections.abc import Iterator

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Database, normalize_database_url
from app.enums import Role
from app.main import create_app
from app.observability import JsonFormatter

from .conftest import TEST_PASSWORD, AppHarness, create_organization, create_user, login


def test_provider_postgresql_url_uses_installed_psycopg_driver() -> None:
    assert normalize_database_url("postgresql://user:password@db/name") == (
        "postgresql+psycopg://user:password@db/name"
    )


def test_expensive_video_search_is_rate_limited(harness: AppHarness) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="search-rate-limit")
        create_user(
            session,
            organization,
            email="search-limit@example.test",
            role=Role.VIEWER,
        )
        session.commit()
    login(harness.client, "search-limit@example.test")
    harness.settings.search_rate_limit_per_minute = 1

    first = harness.client.get("/api/videos", params={"q": "live"})
    second = harness.client.get("/api/videos", params={"q": "live"})

    assert first.status_code == 200
    assert first.headers["x-ratelimit-limit"] == "1"
    assert second.status_code == 429
    assert second.headers["retry-after"]
    assert second.json()["error"]["details"] == {"scope": "video-search"}


def test_structured_logs_redact_secrets_from_fields_and_text() -> None:
    record = logging.LogRecord(
        "newsroom.api",
        logging.ERROR,
        __file__,
        1,
        "provider failed at https://example.test?api_key=raw-provider-secret",
        (),
        None,
    )
    record.authorization = "Bearer raw-access-token"
    record.context = {
        "client_secret": "raw-client-secret",
        "detail": "password=raw-password",
    }

    rendered = JsonFormatter().format(record)

    assert "raw-provider-secret" not in rendered
    assert "raw-access-token" not in rendered
    assert "raw-client-secret" not in rendered
    assert "raw-password" not in rendered
    assert rendered.count("[REDACTED]") == 4


def _production_client() -> Iterator[TestClient]:
    settings = Settings(
        _env_file=None,
        environment="production",
        database_url="postgresql://newsroom:safe-password@postgres/newsroom",
        redis_url="",
        database_worker_mode=True,
        secret_key="a-production-secret-that-is-longer-than-thirty-two-characters",
        demo_mode=False,
        cookie_secure=True,
        report_storage_path="/var/lib/newsroom/reports",
        cors_origins=["https://newsroom.example.test"],
        public_app_url="https://newsroom.example.test",
        privacy_contact_email="privacy@newsroom.example.test",
        trusted_hosts=["newsroom.example.test"],
    )
    database = Database("sqlite://")
    database.create_schema()
    application = create_app(settings=settings, database=database)
    with TestClient(application, base_url="https://newsroom.example.test") as client:
        yield client
    database.engine.dispose()


def test_production_headers_hosts_docs_and_secure_session_cookie() -> None:
    production_client = _production_client()
    client = next(production_client)
    try:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.headers["strict-transport-security"].startswith("max-age=31536000")
        assert health.headers["content-security-policy"] == (
            "default-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        )
        assert health.headers["x-content-type-options"] == "nosniff"
        assert health.headers["referrer-policy"] == "no-referrer"
        assert health.headers["permissions-policy"]
        assert client.get("/api/docs").status_code == 404
        assert (
            client.get(
                "/api/health",
                headers={"host": "untrusted.example.test"},
            ).status_code
            == 400
        )

        with client.app.state.database.session() as session:
            organization = create_organization(session, slug="production-security")
            create_user(
                session,
                organization,
                email="production-login@example.test",
                role=Role.VIEWER,
            )
            session.commit()
        response = client.post(
            "/api/auth/login",
            json={"email": "production-login@example.test", "password": TEST_PASSWORD},
        )
        cookies = response.headers.get_list("set-cookie")
        access_cookie = next(item for item in cookies if item.startswith("gnn_access_token="))
        assert "HttpOnly" in access_cookie
        assert "Secure" in access_cookie
        assert "SameSite=lax" in access_cookie
    finally:
        try:
            next(production_client)
        except StopIteration:
            pass
