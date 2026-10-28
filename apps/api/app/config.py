from __future__ import annotations

import base64
import binascii
import json
from datetime import datetime
from functools import lru_cache
from typing import Annotated, Literal
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from app.youtube_policy import youtube_derived_analytics_approved


class Settings(BaseSettings):
    """Validated runtime settings. Secrets are never included in API responses."""

    model_config = SettingsConfigDict(
        env_file=("../../.env", ".env"),
        env_prefix="",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    environment: Literal["development", "test", "production"] = Field(
        default="development",
        validation_alias=AliasChoices("APP_ENV", "ENVIRONMENT", "GNN_ENVIRONMENT"),
    )
    database_url: str = Field(
        default="sqlite:///./data/gnn.db",
        validation_alias=AliasChoices("DATABASE_URL", "GNN_DATABASE_URL"),
    )
    redis_url: str = Field(
        default="redis://localhost:6379/0",
        validation_alias=AliasChoices("REDIS_URL", "GNN_REDIS_URL"),
    )
    auto_create_schema: bool = Field(
        default=False,
        validation_alias=AliasChoices("AUTO_CREATE_SCHEMA", "GNN_AUTO_CREATE_SCHEMA"),
    )
    demo_mode: bool = Field(
        default=False, validation_alias=AliasChoices("DEMO_MODE", "GNN_DEMO_MODE")
    )
    log_level: str = "INFO"
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"],
        validation_alias=AliasChoices("CORS_ORIGINS", "GNN_CORS_ORIGINS"),
    )
    public_app_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("PUBLIC_APP_URL", "GNN_PUBLIC_APP_URL"),
    )
    privacy_contact_email: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL",
            "PRIVACY_CONTACT_EMAIL",
            "GNN_PRIVACY_CONTACT_EMAIL",
        ),
    )
    trusted_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["localhost", "127.0.0.1", "testserver"],
        validation_alias=AliasChoices("TRUSTED_HOSTS", "GNN_TRUSTED_HOSTS"),
    )
    request_body_max_bytes: int = Field(
        default=10 * 1024 * 1024,
        ge=1024,
        le=100 * 1024 * 1024,
        validation_alias=AliasChoices(
            "MAX_REQUEST_BODY_BYTES",
            "REQUEST_BODY_MAX_BYTES",
            "GNN_REQUEST_BODY_MAX_BYTES",
        ),
    )

    secret_key: str = Field(
        default="development-only-change-this-secret-key",
        validation_alias=AliasChoices("JWT_SECRET", "GNN_SECRET_KEY"),
    )
    access_token_minutes: int = Field(
        default=480,
        ge=5,
        le=1440,
        validation_alias=AliasChoices(
            "SESSION_TTL_MINUTES", "ACCESS_TOKEN_MINUTES", "GNN_ACCESS_TOKEN_MINUTES"
        ),
    )
    cookie_secure: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "SESSION_COOKIE_SECURE", "COOKIE_SECURE", "GNN_COOKIE_SECURE"
        ),
    )
    login_rate_limit_attempts: int = Field(default=8, ge=2, le=100)
    invitation_rate_limit_per_minute: int = Field(default=30, ge=1, le=300)
    login_rate_limit_ip_attempts: int = Field(default=32, ge=4, le=1_000)
    login_rate_limit_window_seconds: int = Field(default=300, ge=30, le=3_600)
    login_rate_limit_lockout_seconds: int = Field(default=900, ge=30, le=86_400)
    search_rate_limit_per_minute: int = Field(default=60, ge=1, le=10_000)
    report_rate_limit_per_hour: int = Field(default=20, ge=1, le=10_000)
    provider_trigger_rate_limit_per_hour: int = Field(default=10, ge=1, le=1_000)
    admin_write_rate_limit_per_minute: int = Field(default=60, ge=1, le=10_000)
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = None

    youtube_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("YOUTUBE_API_KEY", "GNN_YOUTUBE_API_KEY"),
    )
    youtube_daily_quota: int = Field(default=10_000, ge=1)
    youtube_search_daily_limit: int = Field(default=100, ge=0, le=100)
    youtube_collector_version: str = Field(default="1.0", min_length=1, max_length=40)
    youtube_quota_reserve_ratio: float = Field(
        default=0.20,
        ge=0,
        le=100,
        validation_alias=AliasChoices(
            "YOUTUBE_QUOTA_RESERVED_PERCENT",
            "YOUTUBE_QUOTA_RESERVE_RATIO",
            "GNN_YOUTUBE_QUOTA_RESERVE_RATIO",
        ),
    )
    quota_warning_thresholds: Annotated[list[float], NoDecode] = Field(
        default_factory=lambda: [0.50, 0.75, 0.90],
        validation_alias=AliasChoices(
            "YOUTUBE_QUOTA_WARNING_THRESHOLDS",
            "QUOTA_WARNING_THRESHOLDS",
            "GNN_QUOTA_WARNING_THRESHOLDS",
        ),
    )
    quota_warning_ratio: float = Field(
        default=0.50,
        ge=0.1,
        le=100,
        validation_alias=AliasChoices(
            "YOUTUBE_QUOTA_WARNING_PERCENT",
            "QUOTA_WARNING_RATIO",
            "GNN_QUOTA_WARNING_RATIO",
        ),
    )
    quota_critical_ratio: float = Field(
        default=0.95,
        gt=0.1,
        le=100,
        validation_alias=AliasChoices(
            "YOUTUBE_QUOTA_CRITICAL_PERCENT",
            "QUOTA_CRITICAL_RATIO",
            "GNN_QUOTA_CRITICAL_RATIO",
        ),
    )
    quota_reset_timezone: str = Field(
        default="America/Los_Angeles",
        validation_alias=AliasChoices(
            "YOUTUBE_QUOTA_RESET_TIMEZONE",
            "QUOTA_RESET_TIMEZONE",
            "GNN_QUOTA_RESET_TIMEZONE",
        ),
    )
    quota_reset_hour: int = Field(
        default=0,
        ge=0,
        le=23,
        validation_alias=AliasChoices(
            "YOUTUBE_QUOTA_RESET_HOUR",
            "QUOTA_RESET_HOUR",
            "GNN_QUOTA_RESET_HOUR",
        ),
    )
    quota_reset_minute: int = Field(
        default=0,
        ge=0,
        le=59,
        validation_alias=AliasChoices(
            "YOUTUBE_QUOTA_RESET_MINUTE",
            "QUOTA_RESET_MINUTE",
            "GNN_QUOTA_RESET_MINUTE",
        ),
    )
    discovery_interval_minutes: int = Field(default=15, ge=1, le=1440)
    initial_collection_lookback_hours: int = Field(
        default=24,
        ge=1,
        le=24 * 30,
        validation_alias=AliasChoices(
            "INITIAL_COLLECTION_LOOKBACK_HOURS",
            "GNN_INITIAL_COLLECTION_LOOKBACK_HOURS",
        ),
    )
    active_video_observation_hours: int = Field(
        default=48,
        ge=1,
        le=24 * 30,
        validation_alias=AliasChoices(
            "ACTIVE_VIDEO_OBSERVATION_HOURS",
            "GNN_ACTIVE_VIDEO_OBSERVATION_HOURS",
        ),
    )
    new_video_refresh_minutes: int = Field(default=15, ge=1, le=360)
    video_refresh_6_24_minutes: int = Field(default=30, ge=1, le=720)
    video_refresh_1_3d_minutes: int = Field(default=120, ge=1, le=2_880)
    video_refresh_3_14d_minutes: int = Field(default=360, ge=1, le=10_080)
    older_video_refresh_minutes: int = Field(default=1440, ge=360, le=10_080)
    channel_statistics_refresh_minutes: int = Field(default=15, ge=1, le=1440)
    freshness_delayed_multiplier: float = Field(default=1.25, ge=1.0, le=10.0)
    freshness_stale_multiplier: float = Field(default=2.0, gt=1.0, le=20.0)
    max_refresh_videos_per_cycle: int = Field(default=500, ge=50, le=2_000)
    scheduler_poll_seconds: int = Field(default=30, ge=1, le=300)
    scheduler_lease_ttl_seconds: int = Field(default=120, ge=30, le=600)
    local_worker_batch_size: int = Field(default=10, ge=1, le=100)
    database_worker_mode: bool = Field(
        default=False,
        validation_alias=AliasChoices("DATABASE_WORKER_MODE", "GNN_DATABASE_WORKER_MODE"),
    )
    manual_refresh_cooldown_minutes: int = Field(default=30, ge=1, le=1440)
    manual_refresh_hourly_limit: int = Field(default=2, ge=1, le=100)
    manual_refresh_daily_limit: int = Field(default=10, ge=1, le=1000)
    provider_max_attempts: int = Field(default=3, ge=1, le=10)
    provider_backoff_base_seconds: float = Field(default=1.0, ge=0, le=60)
    provider_backoff_max_seconds: float = Field(default=60.0, ge=0, le=600)
    provider_failure_breaker_threshold: int = Field(default=5, ge=1, le=100)
    authorization_failure_breaker_threshold: int = Field(default=3, ge=1, le=100)
    provider_breaker_cooldown_minutes: int = Field(default=30, ge=1, le=1440)
    authorization_breaker_cooldown_minutes: int = Field(default=60, ge=1, le=1440)
    collection_lock_ttl_seconds: int = Field(
        default=30 * 60,
        ge=30,
        le=4 * 60 * 60,
        validation_alias=AliasChoices(
            "COLLECTION_LOCK_TTL_SECONDS",
            "GNN_COLLECTION_LOCK_TTL_SECONDS",
        ),
    )
    stale_job_minutes: int = Field(default=30, ge=10, le=1_440)
    alert_cooldown_minutes: int = Field(
        default=120,
        ge=1,
        le=10_080,
        validation_alias=AliasChoices(
            "ALERT_COOLDOWN_MINUTES",
            "GNN_ALERT_COOLDOWN_MINUTES",
        ),
    )

    google_client_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("YOUTUBE_OAUTH_CLIENT_ID", "GNN_GOOGLE_CLIENT_ID"),
    )
    google_client_secret: str | None = Field(
        default=None,
        validation_alias=AliasChoices("YOUTUBE_OAUTH_CLIENT_SECRET", "GNN_GOOGLE_CLIENT_SECRET"),
    )
    google_redirect_uri: str = Field(
        default="http://localhost:8000/api/oauth/youtube/callback",
        validation_alias=AliasChoices(
            "YOUTUBE_OAUTH_REDIRECT_URI",
            "GOOGLE_REDIRECT_URI",
            "GNN_GOOGLE_REDIRECT_URI",
        ),
    )
    youtube_oauth_scopes: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "https://www.googleapis.com/auth/yt-analytics.readonly",
            "https://www.googleapis.com/auth/youtube.readonly",
        ],
        validation_alias=AliasChoices("YOUTUBE_OAUTH_SCOPES", "GNN_YOUTUBE_OAUTH_SCOPES"),
    )
    oauth_token_encryption_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("TOKEN_ENCRYPTION_KEY", "GNN_OAUTH_TOKEN_ENCRYPTION_KEY"),
    )
    report_storage_path: str | None = Field(
        default=None,
        validation_alias=AliasChoices("REPORT_STORAGE_PATH", "GNN_REPORT_STORAGE_PATH"),
    )

    timezone: str = Field(
        default="Asia/Karachi",
        validation_alias=AliasChoices("TIMEZONE", "TZ", "GNN_TIMEZONE"),
    )
    daily_report_hour: int = Field(
        default=8,
        ge=0,
        le=23,
        validation_alias=AliasChoices("DAILY_REPORT_HOUR", "GNN_DAILY_REPORT_HOUR"),
    )
    daily_report_minute: int = Field(
        default=0,
        ge=0,
        le=59,
        validation_alias=AliasChoices("DAILY_REPORT_MINUTE", "GNN_DAILY_REPORT_MINUTE"),
    )
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from_address: str | None = Field(
        default=None,
        validation_alias=AliasChoices("SMTP_FROM_ADDRESS", "SMTP_FROM", "GNN_SMTP_FROM_ADDRESS"),
    )
    smtp_use_tls: bool = Field(
        default=True,
        validation_alias=AliasChoices("SMTP_USE_TLS", "GNN_SMTP_USE_TLS"),
    )
    monthly_model_budget_usd: float | None = Field(
        default=None,
        ge=0,
        validation_alias=AliasChoices("MONTHLY_MODEL_BUDGET_USD", "GNN_MONTHLY_MODEL_BUDGET_USD"),
    )
    monthly_operating_budget_usd: float | None = Field(
        default=None,
        ge=0,
        validation_alias=AliasChoices(
            "MONTHLY_OPERATING_BUDGET_USD", "GNN_MONTHLY_OPERATING_BUDGET_USD"
        ),
    )

    advanced_derived_metrics: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "ADVANCED_DERIVED_METRICS_ENABLED", "GNN_ADVANCED_DERIVED_METRICS"
        ),
    )
    youtube_derived_analytics_external_approval: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "YOUTUBE_DERIVED_ANALYTICS_EXTERNAL_APPROVAL",
            "GNN_YOUTUBE_DERIVED_ANALYTICS_EXTERNAL_APPROVAL",
        ),
    )
    basic_reporting_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("BASIC_REPORTING_ENABLED", "GNN_BASIC_REPORTING_ENABLED"),
    )
    advanced_derived_intelligence_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "ADVANCED_DERIVED_INTELLIGENCE_ENABLED",
            "GNN_ADVANCED_DERIVED_INTELLIGENCE_ENABLED",
        ),
    )
    ai_topic_clustering_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "AI_TOPIC_CLUSTERING_ENABLED", "GNN_AI_TOPIC_CLUSTERING_ENABLED"
        ),
    )
    ai_video_classification_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "AI_VIDEO_CLASSIFICATION_ENABLED", "GNN_AI_VIDEO_CLASSIFICATION_ENABLED"
        ),
    )
    ai_recommendation_phrasing_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "AI_RECOMMENDATION_PHRASING_ENABLED",
            "GNN_AI_RECOMMENDATION_PHRASING_ENABLED",
        ),
    )
    policy_amendment_accepted_at: datetime | None = None
    metadata_refresh_days: int = Field(
        default=30,
        ge=1,
        le=30,
        validation_alias=AliasChoices("METADATA_REFRESH_DAYS", "GNN_METADATA_REFRESH_DAYS"),
    )
    metadata_retention_days: int = Field(default=30, ge=1, le=30)
    public_statistics_retention_days: int = Field(default=30, ge=1, le=30)
    owned_statistics_retention_days: int = Field(default=730, ge=30)
    deletion_request_sla_days: int = Field(default=7, ge=1, le=7)
    oauth_authorization_recheck_days: int = Field(
        default=30,
        ge=1,
        le=30,
        validation_alias=AliasChoices(
            "OAUTH_AUTHORIZATION_RECHECK_DAYS",
            "GNN_OAUTH_AUTHORIZATION_RECHECK_DAYS",
        ),
    )

    @field_validator(
        "youtube_api_key",
        "google_client_id",
        "google_client_secret",
        "oauth_token_encryption_key",
        "smtp_host",
        "smtp_username",
        "smtp_password",
        "smtp_from_address",
        "report_storage_path",
        "public_app_url",
        "privacy_contact_email",
        "bootstrap_admin_email",
        "bootstrap_admin_password",
        "policy_amendment_accepted_at",
        mode="before",
    )
    @classmethod
    def empty_to_none(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("privacy_contact_email")
    @classmethod
    def validate_privacy_contact_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().lower()
        if (
            "@" not in normalized
            or normalized.startswith("@")
            or normalized.endswith("@")
            or "." not in normalized.rsplit("@", 1)[-1]
            or any(character.isspace() for character in normalized)
        ):
            raise ValueError("privacy contact must be a valid email address")
        return normalized

    @field_validator("cors_origins", "trusted_hosts", mode="before")
    @classmethod
    def parse_string_list(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        stripped = value.strip()
        if stripped.startswith("["):
            parsed = json.loads(stripped)
            if not isinstance(parsed, list):
                raise ValueError("configured list value must be a JSON array")
            return [str(item).strip() for item in parsed if str(item).strip()]
        return [item.strip() for item in stripped.split(",") if item.strip()]

    @field_validator("youtube_oauth_scopes", mode="before")
    @classmethod
    def parse_oauth_scopes(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        stripped = value.strip()
        if stripped.startswith("["):
            parsed = json.loads(stripped)
            if not isinstance(parsed, list):
                raise ValueError("YOUTUBE_OAUTH_SCOPES JSON must be an array")
            return [str(item).strip() for item in parsed if str(item).strip()]
        return [item.strip() for item in stripped.split(",") if item.strip()]

    @field_validator("quota_warning_thresholds", mode="before")
    @classmethod
    def parse_quota_warning_thresholds(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        stripped = value.strip()
        if stripped.startswith("["):
            parsed = json.loads(stripped)
            if not isinstance(parsed, list):
                raise ValueError("YOUTUBE_QUOTA_WARNING_THRESHOLDS must be an array")
            return parsed
        return [item.strip() for item in stripped.split(",") if item.strip()]

    @field_validator("timezone", "quota_reset_timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("timezone must be a valid IANA timezone") from exc
        return value

    @model_validator(mode="after")
    def validate_thresholds_and_production_secret(self) -> Settings:
        if self.quota_warning_ratio > 1:
            self.quota_warning_ratio /= 100
        if self.quota_critical_ratio > 1:
            self.quota_critical_ratio /= 100
        if self.youtube_quota_reserve_ratio > 1:
            self.youtube_quota_reserve_ratio /= 100
        if self.youtube_quota_reserve_ratio >= 0.90:
            raise ValueError("youtube_quota_reserve_ratio must be below 90 percent")
        normalized_warning_thresholds = [
            threshold / 100 if threshold > 1 else threshold
            for threshold in self.quota_warning_thresholds
        ]
        if (
            not normalized_warning_thresholds
            or any(threshold <= 0 or threshold >= 1 for threshold in normalized_warning_thresholds)
            or normalized_warning_thresholds != sorted(set(normalized_warning_thresholds))
        ):
            raise ValueError("quota_warning_thresholds must contain unique ascending percentages")
        self.quota_warning_thresholds = normalized_warning_thresholds
        if self.quota_warning_ratio >= self.quota_critical_ratio:
            raise ValueError("quota_warning_ratio must be below quota_critical_ratio")
        if self.quota_warning_thresholds[-1] >= self.quota_critical_ratio:
            raise ValueError("the highest quota warning threshold must be below the emergency stop")
        if self.provider_backoff_base_seconds > self.provider_backoff_max_seconds:
            raise ValueError(
                "provider_backoff_base_seconds must not exceed provider_backoff_max_seconds"
            )
        if self.freshness_delayed_multiplier >= self.freshness_stale_multiplier:
            raise ValueError(
                "freshness_delayed_multiplier must be below freshness_stale_multiplier"
            )
        if self.oauth_token_encryption_key:
            assert self.oauth_token_encryption_key is not None
            try:
                decoded_key = base64.urlsafe_b64decode(
                    self.oauth_token_encryption_key.encode("ascii")
                )
            except (UnicodeEncodeError, binascii.Error, ValueError) as exc:
                raise ValueError("TOKEN_ENCRYPTION_KEY must be a valid Fernet key") from exc
            if len(decoded_key) != 32:
                raise ValueError("TOKEN_ENCRYPTION_KEY must decode to 32 bytes")
        if self.environment == "production":
            errors: list[str] = []
            placeholder_values = {
                "JWT_SECRET": self.secret_key,
                "DATABASE_URL": self.database_url,
                "TOKEN_ENCRYPTION_KEY": self.oauth_token_encryption_key or "",
                "BOOTSTRAP_ADMIN_PASSWORD": self.bootstrap_admin_password or "",
            }
            for name, value in placeholder_values.items():
                normalized = value.lower()
                if "change_me" in normalized or "development-only" in normalized:
                    errors.append(f"{name} still contains a development placeholder")
            if len(self.secret_key) < 32:
                errors.append("JWT_SECRET must contain at least 32 characters")
            if not self.database_url.startswith(("postgresql://", "postgresql+psycopg://")):
                errors.append("DATABASE_URL must use PostgreSQL")
            if self.database_worker_mode:
                if self.redis_url:
                    errors.append("REDIS_URL must be empty when DATABASE_WORKER_MODE is true")
            elif not self.redis_url.startswith(("redis://", "rediss://")):
                errors.append("REDIS_URL must configure Redis unless DATABASE_WORKER_MODE is true")
            if self.demo_mode:
                errors.append("DEMO_MODE must be false")
            if self.auto_create_schema:
                errors.append("AUTO_CREATE_SCHEMA must be false; use reviewed migrations")
            if not self.cookie_secure:
                errors.append("SESSION_COOKIE_SECURE must be true")
            if not self.report_storage_path:
                errors.append("REPORT_STORAGE_PATH must be configured")
            if not self.cors_origins:
                errors.append("CORS_ORIGINS must not be empty")
            for origin in self.cors_origins:
                if origin == "*" or not origin.startswith("https://"):
                    errors.append("CORS_ORIGINS must contain explicit HTTPS origins only")
                    break
            if not self.public_app_url:
                errors.append("PUBLIC_APP_URL must be configured")
            else:
                parsed_public_url = urlparse(self.public_app_url)
                public_origin = f"{parsed_public_url.scheme}://{parsed_public_url.netloc}"
                if (
                    parsed_public_url.scheme != "https"
                    or not parsed_public_url.hostname
                    or parsed_public_url.path not in {"", "/"}
                    or parsed_public_url.params
                    or parsed_public_url.query
                    or parsed_public_url.fragment
                ):
                    errors.append("PUBLIC_APP_URL must be an HTTPS origin without a path")
                elif public_origin not in self.cors_origins:
                    errors.append("PUBLIC_APP_URL must be included in CORS_ORIGINS")
            if not self.privacy_contact_email:
                errors.append("NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL must be configured")
            if not self.trusted_hosts:
                errors.append("TRUSTED_HOSTS must not be empty")
            elif any(
                host == "*"
                or "://" in host
                or "/" in host
                or host in {"localhost", "127.0.0.1", "testserver"}
                for host in self.trusted_hosts
            ):
                errors.append("TRUSTED_HOSTS must contain production hostnames without schemes")
            elif self.public_app_url:
                public_host = urlparse(self.public_app_url).hostname
                if public_host and public_host not in self.trusted_hosts:
                    errors.append("TRUSTED_HOSTS must include the PUBLIC_APP_URL hostname")
            if self.login_rate_limit_ip_attempts < self.login_rate_limit_attempts:
                errors.append(
                    "LOGIN_RATE_LIMIT_IP_ATTEMPTS must be at least LOGIN_RATE_LIMIT_ATTEMPTS"
                )
            advanced_ai_enabled = any(
                (
                    self.ai_topic_clustering_enabled,
                    self.ai_video_classification_enabled,
                    self.ai_recommendation_phrasing_enabled,
                )
            )
            if advanced_ai_enabled and not (
                self.advanced_derived_intelligence_enabled
                and self.advanced_derived_metrics
                and self.policy_amendment_accepted_at is not None
            ):
                errors.append(
                    "AI feature flags require derived-intelligence enablement and "
                    "recorded policy approval"
                )
            oauth_parts = (
                self.google_client_id,
                self.google_client_secret,
                self.oauth_token_encryption_key,
            )
            if any(oauth_parts) and not all(oauth_parts):
                errors.append(
                    "OAuth requires client ID, client secret, and TOKEN_ENCRYPTION_KEY together"
                )
            if self.youtube_oauth_configured and not self.google_redirect_uri.startswith(
                "https://"
            ):
                errors.append("YOUTUBE_OAUTH_REDIRECT_URI must use HTTPS")
            if bool(self.bootstrap_admin_email) != bool(self.bootstrap_admin_password):
                errors.append(
                    "BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD must be set together"
                )
            if self.bootstrap_admin_password and len(self.bootstrap_admin_password) < 12:
                errors.append("BOOTSTRAP_ADMIN_PASSWORD must contain at least 12 characters")
            if bool(self.smtp_host) != bool(self.smtp_from_address):
                errors.append("SMTP_HOST and SMTP_FROM_ADDRESS must be set together")
            if bool(self.smtp_username) != bool(self.smtp_password):
                errors.append("SMTP_USERNAME and SMTP_PASSWORD must be set together")
            if self.smtp_configured and not self.smtp_use_tls:
                errors.append("SMTP_USE_TLS must be true when SMTP delivery is configured")
            if (self.smtp_username or self.smtp_password) and not self.smtp_configured:
                errors.append("SMTP authentication requires SMTP_HOST and SMTP_FROM_ADDRESS")
            if errors:
                raise ValueError("unsafe production configuration: " + "; ".join(errors))
        if self.advanced_derived_metrics and self.policy_amendment_accepted_at is None:
            raise ValueError("advanced derived metrics require policy amendment acceptance")
        return self

    @property
    def youtube_oauth_configured(self) -> bool:
        return bool(
            self.google_client_id and self.google_client_secret and self.oauth_token_encryption_key
        )

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_from_address)

    @property
    def live_youtube_derivation_permitted(self) -> bool:
        """DEMO_MODE never grants permission for calculations over live API data."""
        return youtube_derived_analytics_approved(self)

    @property
    def live_public_derivation_permitted(self) -> bool:
        """Backward-compatible alias; the gate applies to all YouTube API Data."""
        return self.live_youtube_derivation_permitted


@lru_cache
def get_settings() -> Settings:
    return Settings()
