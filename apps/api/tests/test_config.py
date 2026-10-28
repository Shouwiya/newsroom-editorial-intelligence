from __future__ import annotations

import logging

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.providers.youtube import YouTubeOfficialProvider


class _UnusedQuota:
    pass


def test_environment_aliases_match_the_distributed_template() -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        TZ="UTC",
        SMTP_FROM="briefing@example.test",
        SMTP_USE_TLS=False,
    )

    assert settings.timezone == "UTC"
    assert settings.smtp_from_address == "briefing@example.test"
    assert settings.smtp_use_tls is False


def test_freshness_multipliers_are_environment_configurable_and_ordered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FRESHNESS_DELAYED_MULTIPLIER", "1.5")
    monkeypatch.setenv("FRESHNESS_STALE_MULTIPLIER", "3")
    settings = Settings(_env_file=None, environment="test")

    assert settings.freshness_delayed_multiplier == 1.5
    assert settings.freshness_stale_multiplier == 3

    with pytest.raises(
        ValidationError,
        match="freshness_delayed_multiplier must be below freshness_stale_multiplier",
    ):
        Settings(
            _env_file=None,
            environment="test",
            freshness_delayed_multiplier=2,
            freshness_stale_multiplier=2,
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("demo_mode", True),
        ("auto_create_schema", True),
        ("cookie_secure", False),
        ("secret_key", "CHANGE_ME_generate_at_least_32_random_bytes"),
        ("database_url", "postgresql://gnn:CHANGE_ME@postgres/gnn"),
        ("database_url", "sqlite:///production.db"),
        ("redis_url", ""),
        ("report_storage_path", None),
        ("cors_origins", ["http://gnn.example"]),
        ("privacy_contact_email", None),
    ],
)
def test_production_configuration_fails_closed(field: str, value: object) -> None:
    values: dict[str, object] = {
        "_env_file": None,
        "environment": "production",
        "database_url": "postgresql://gnn:safe-password@postgres/gnn",
        "secret_key": "a-production-secret-that-is-longer-than-thirty-two-characters",
        "demo_mode": False,
        "cookie_secure": True,
        "redis_url": "redis://redis:6379/0",
        "report_storage_path": "/var/lib/gnn/reports",
        "cors_origins": ["https://gnn.example"],
        "public_app_url": "https://gnn.example",
        "privacy_contact_email": "privacy@gnn.example",
        "trusted_hosts": ["gnn.example"],
    }
    values[field] = value

    with pytest.raises(ValidationError, match="unsafe production configuration"):
        Settings(**values)


def test_safe_production_core_configuration_validates() -> None:
    settings = Settings(
        _env_file=None,
        environment="production",
        database_url="postgresql+psycopg://gnn:safe-password@postgres/gnn",
        redis_url="redis://redis:6379/0",
        secret_key="a-production-secret-that-is-longer-than-thirty-two-characters",
        demo_mode=False,
        cookie_secure=True,
        report_storage_path="/var/lib/gnn/reports",
        cors_origins=["https://gnn.example"],
        public_app_url="https://gnn.example",
        privacy_contact_email="privacy@gnn.example",
        trusted_hosts=["gnn.example"],
    )

    assert settings.environment == "production"


def test_safe_production_database_worker_configuration_validates_without_redis() -> None:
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
        cors_origins=["https://newsroom.example"],
        public_app_url="https://newsroom.example",
        privacy_contact_email="privacy@newsroom.example",
        trusted_hosts=["newsroom.example"],
    )

    assert settings.database_worker_mode is True
    assert settings.redis_url == ""


def test_youtube_provider_suppresses_url_logging() -> None:
    logging.getLogger("httpx").setLevel(logging.INFO)
    logging.getLogger("httpcore").setLevel(logging.INFO)

    YouTubeOfficialProvider(
        api_key="not-a-live-key",
        quota=_UnusedQuota(),  # type: ignore[arg-type]
    )

    assert logging.getLogger("httpx").level == logging.WARNING
    assert logging.getLogger("httpcore").level == logging.WARNING
