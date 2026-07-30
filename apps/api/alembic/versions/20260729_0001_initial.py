"""Initial normalized GNN Editorial Intelligence schema.

Revision ID: 20260729_0001
Revises:
Create Date: 2026-07-29
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260729_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PROVENANCE_VALUES = (
    "YouTube Public Data API",
    "GNN Authorized YouTube Analytics",
    "GNN Editorial Intelligence Derived Metric",
    "Manual Editorial Input",
    "Synthetic Demo Data",
    "External Trend Source",
)


def _enum(*values: str, name: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False)


def upgrade() -> None:
    """Create the original greenfield schema in dependency order."""
    op.create_table(
        "organizations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("reporting_schedule", sa.JSON(), nullable=False),
        sa.Column("branding", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index(
        "ix_organizations_created_at",
        "organizations",
        ["created_at"],
        unique=False,
    )

    op.create_table(
        "quota_usage",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("usage_date", sa.Date(), nullable=False),
        sa.Column("endpoint", sa.String(length=120), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "usage_date",
            "endpoint",
            name="uq_quota_date_endpoint",
        ),
    )
    op.create_index(
        "ix_quota_usage_created_at",
        "quota_usage",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_quota_usage_date",
        "quota_usage",
        ["usage_date"],
        unique=False,
    )

    op.create_table(
        "service_heartbeats",
        sa.Column("service_name", sa.String(length=80), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("service_name"),
    )

    op.create_table(
        "channels",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("youtube_channel_id", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("handle", sa.String(length=120), nullable=True),
        sa.Column("thumbnail_url", sa.String(length=2048), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("uploads_playlist_id", sa.String(length=128), nullable=True),
        sa.Column("country", sa.String(length=8), nullable=True),
        sa.Column("default_language", sa.String(length=24), nullable=True),
        sa.Column(
            "kind",
            _enum("competitor", "owned", name="channel_kind"),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "priority",
            _enum("high", "standard", "low", name="priority_tier"),
            nullable=False,
        ),
        sa.Column("collection_frequency_minutes", sa.Integer(), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "last_successfully_refreshed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "freshness_status",
            _enum(
                "fresh",
                "stale",
                "never_collected",
                "degraded",
                name="freshness_status",
            ),
            nullable=False,
        ),
        sa.Column("collector_cursor", sa.String(length=512), nullable=True),
        sa.Column("synthetic", sa.Boolean(), nullable=False),
        sa.Column(
            "provenance",
            _enum(*PROVENANCE_VALUES, name="provenance"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "youtube_channel_id",
            name="uq_channel_org_youtube",
        ),
    )
    op.create_index(
        "ix_channels_created_at",
        "channels",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_channels_org_kind_active",
        "channels",
        ["organization_id", "kind", "is_active"],
        unique=False,
    )
    op.create_index(
        "ix_channels_organization_id",
        "channels",
        ["organization_id"],
        unique=False,
    )

    op.create_table(
        "model_versions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("version", sa.String(length=80), nullable=False),
        sa.Column("model_type", sa.String(length=80), nullable=False),
        sa.Column(
            "training_period_start",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "training_period_end",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column("feature_version", sa.String(length=80), nullable=False),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column("evaluation_metrics", sa.JSON(), nullable=False),
        sa.Column("dataset_hash", sa.String(length=64), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("rollback_model_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["rollback_model_id"],
            ["model_versions.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "name",
            "version",
            name="uq_model_name_version",
        ),
    )
    op.create_index(
        "ix_model_versions_created_at",
        "model_versions",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_model_versions_org_active",
        "model_versions",
        ["organization_id", "is_active"],
        unique=False,
    )

    op.create_table(
        "oauth_credentials",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=80), nullable=False),
        sa.Column("encrypted_token_payload", sa.Text(), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "last_refreshed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "provider",
            name="uq_oauth_org_provider",
        ),
    )
    op.create_index(
        "ix_oauth_credentials_created_at",
        "oauth_credentials",
        ["created_at"],
        unique=False,
    )

    op.create_table(
        "reports",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("report_type", sa.String(length=40), nullable=False),
        sa.Column("coverage_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("coverage_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("html_location", sa.String(length=1024), nullable=True),
        sa.Column("pdf_location", sa.String(length=1024), nullable=True),
        sa.Column("html_content", sa.Text(), nullable=False),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("data_freshness", sa.JSON(), nullable=False),
        sa.Column(
            "status",
            _enum("generating", "ready", "failed", name="report_status"),
            nullable=False,
        ),
        sa.Column("recipients", sa.JSON(), nullable=False),
        sa.Column(
            "delivery_status",
            _enum(
                "not_requested",
                "pending",
                "delivered",
                "failed",
                name="delivery_status",
            ),
            nullable=False,
        ),
        sa.Column("version", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_reports_created_at",
        "reports",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_reports_org_generated",
        "reports",
        ["organization_id", "generated_at"],
        unique=False,
    )
    op.create_index(
        "ix_reports_org_window",
        "reports",
        ["organization_id", "coverage_start", "coverage_end"],
        unique=False,
    )

    op.create_table(
        "topics",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("canonical_label", sa.String(length=240), nullable=False),
        sa.Column("alternate_labels", sa.JSON(), nullable=False),
        sa.Column("parent_topic_id", sa.String(length=36), nullable=True),
        sa.Column("named_entities", sa.JSON(), nullable=False),
        sa.Column("language", sa.String(length=24), nullable=False),
        sa.Column("active_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("active_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["parent_topic_id"],
            ["topics.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "canonical_label",
            name="uq_topic_org_label",
        ),
    )
    op.create_index(
        "ix_topics_created_at",
        "topics",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_topics_org_active",
        "topics",
        ["organization_id", "active_from", "active_until"],
        unique=False,
    )
    op.create_index(
        "ix_topics_organization_id",
        "topics",
        ["organization_id"],
        unique=False,
    )

    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(length=512), nullable=False),
        sa.Column(
            "role",
            _enum(
                "administrator",
                "executive",
                "editor",
                "analyst",
                "viewer",
                name="user_role",
            ),
            nullable=False,
        ),
        sa.Column(
            "authentication_provider",
            sa.String(length=40),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "email",
            name="uq_user_org_email",
        ),
    )
    op.create_index(
        "ix_users_created_at",
        "users",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_users_email",
        "users",
        ["email"],
        unique=False,
    )
    op.create_index(
        "ix_users_organization_id",
        "users",
        ["organization_id"],
        unique=False,
    )

    op.create_table(
        "app_settings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("key", sa.String(length=120), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("is_sensitive", sa.Boolean(), nullable=False),
        sa.Column("updated_by_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "key",
            name="uq_setting_org_key",
        ),
    )
    op.create_index(
        "ix_app_settings_created_at",
        "app_settings",
        ["created_at"],
        unique=False,
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36), nullable=True),
        sa.Column("action", sa.String(length=160), nullable=False),
        sa.Column("object_type", sa.String(length=80), nullable=False),
        sa.Column("object_id", sa.String(length=80), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("correlation_id", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_audit_logs_org_created",
        "audit_logs",
        ["organization_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "channel_statistic_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("channel_id", sa.String(length=36), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "observation_window_start",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column("subscriber_count", sa.Integer(), nullable=True),
        sa.Column("total_view_count", sa.Integer(), nullable=True),
        sa.Column("total_video_count", sa.Integer(), nullable=True),
        sa.Column(
            "source",
            _enum(*PROVENANCE_VALUES, name="channel_snapshot_provenance"),
            nullable=False,
        ),
        sa.Column("is_derived", sa.Boolean(), nullable=False),
        sa.Column("collector_version", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(
            ["channel_id"],
            ["channels.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "channel_id",
            "observation_window_start",
            "source",
            name="uq_channel_snapshot_window_source",
        ),
    )
    op.create_index(
        "ix_channel_snapshots_channel_observed",
        "channel_statistic_snapshots",
        ["channel_id", "observed_at"],
        unique=False,
    )
    op.create_index(
        "ix_channel_statistic_snapshots_observed_at",
        "channel_statistic_snapshots",
        ["observed_at"],
        unique=False,
    )

    op.create_table(
        "collection_jobs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("channel_id", sa.String(length=36), nullable=True),
        sa.Column("job_type", sa.String(length=80), nullable=False),
        sa.Column("idempotency_key", sa.String(length=200), nullable=False),
        sa.Column(
            "status",
            _enum(
                "pending",
                "running",
                "succeeded",
                "failed",
                "deferred",
                "dead_letter",
                name="job_status",
            ),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("endpoint_usage", sa.JSON(), nullable=False),
        sa.Column("quota_consumed", sa.Integer(), nullable=False),
        sa.Column("records_created", sa.Integer(), nullable=False),
        sa.Column("records_updated", sa.Integer(), nullable=False),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column("worker", sa.String(length=160), nullable=True),
        sa.Column("correlation_id", sa.String(length=64), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["channel_id"],
            ["channels.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "idempotency_key",
            name="uq_job_org_idempotency",
        ),
    )
    op.create_index(
        "ix_collection_jobs_correlation_id",
        "collection_jobs",
        ["correlation_id"],
        unique=False,
    )
    op.create_index(
        "ix_collection_jobs_created_at",
        "collection_jobs",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_jobs_org_started",
        "collection_jobs",
        ["organization_id", "started_at"],
        unique=False,
    )
    op.create_index(
        "ix_jobs_status_created",
        "collection_jobs",
        ["status", "created_at"],
        unique=False,
    )

    op.create_table(
        "editorial_notes",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("object_type", sa.String(length=80), nullable=False),
        sa.Column("object_id", sa.String(length=80), nullable=False),
        sa.Column("author_user_id", sa.String(length=36), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("mentioned_user_ids", sa.JSON(), nullable=False),
        sa.Column("action_owner_id", sa.String(length=36), nullable=True),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["action_owner_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["author_user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_editorial_notes_created_at",
        "editorial_notes",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_editorial_notes_object",
        "editorial_notes",
        ["object_type", "object_id"],
        unique=False,
    )

    op.create_table(
        "videos",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("channel_id", sa.String(length=36), nullable=False),
        sa.Column("youtube_video_id", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("category_id", sa.String(length=32), nullable=True),
        sa.Column("category_label", sa.String(length=120), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("thumbnails", sa.JSON(), nullable=False),
        sa.Column(
            "video_type",
            _enum(
                "standard",
                "short",
                "livestream",
                "premiere",
                name="video_type",
            ),
            nullable=False,
        ),
        sa.Column("live_status", sa.String(length=32), nullable=True),
        sa.Column("language", sa.String(length=24), nullable=True),
        sa.Column(
            "availability_status",
            _enum(
                "available",
                "unavailable",
                "deleted",
                "private",
                name="availability_status",
            ),
            nullable=False,
        ),
        sa.Column("first_discovered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "last_metadata_refresh_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column("metadata_hash", sa.String(length=64), nullable=False),
        sa.Column("source_audit", sa.JSON(), nullable=False),
        sa.Column(
            "compliance_refresh_due_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column("synthetic", sa.Boolean(), nullable=False),
        sa.Column(
            "provenance",
            _enum(*PROVENANCE_VALUES, name="video_provenance"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["channel_id"],
            ["channels.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "channel_id",
            "youtube_video_id",
            name="uq_video_channel_youtube",
        ),
    )
    op.create_index(
        "ix_videos_availability_published",
        "videos",
        ["availability_status", "published_at"],
        unique=False,
    )
    op.create_index(
        "ix_videos_channel_id",
        "videos",
        ["channel_id"],
        unique=False,
    )
    op.create_index(
        "ix_videos_channel_published",
        "videos",
        ["channel_id", "published_at"],
        unique=False,
    )
    op.create_index(
        "ix_videos_compliance_refresh_due_at",
        "videos",
        ["compliance_refresh_due_at"],
        unique=False,
    )
    op.create_index(
        "ix_videos_created_at",
        "videos",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_videos_youtube_video_id",
        "videos",
        ["youtube_video_id"],
        unique=False,
    )

    op.create_table(
        "alerts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("alert_type", sa.String(length=80), nullable=False),
        sa.Column(
            "severity",
            _enum("info", "warning", "critical", name="alert_severity"),
            nullable=False,
        ),
        sa.Column("channel_id", sa.String(length=36), nullable=True),
        sa.Column("video_id", sa.String(length=36), nullable=True),
        sa.Column("trigger_value", sa.String(length=200), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("recommended_action", sa.Text(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("assigned_user_id", sa.String(length=36), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["assigned_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["channel_id"],
            ["channels.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["video_id"],
            ["videos.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "fingerprint",
            name="uq_alert_org_fingerprint",
        ),
    )
    op.create_index(
        "ix_alerts_created_at",
        "alerts",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_alerts_org_resolved_created",
        "alerts",
        ["organization_id", "resolved_at", "created_at"],
        unique=False,
    )

    op.create_table(
        "derived_video_metrics",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("video_id", sa.String(length=36), nullable=False),
        sa.Column("calculated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("video_age_hours", sa.Float(), nullable=False),
        sa.Column("lifetime_views_per_hour", sa.Float(), nullable=False),
        sa.Column("recent_view_velocity", sa.Float(), nullable=True),
        sa.Column("view_acceleration", sa.Float(), nullable=True),
        sa.Column("public_engagement_rate", sa.Float(), nullable=True),
        sa.Column("performance_percentile", sa.Float(), nullable=True),
        sa.Column("expected_views", sa.Float(), nullable=True),
        sa.Column("actual_vs_expected_ratio", sa.Float(), nullable=True),
        sa.Column("outlier_score", sa.Float(), nullable=True),
        sa.Column(
            "momentum_status",
            _enum(
                "emerging",
                "accelerating",
                "breakout",
                "stable",
                "slowing",
                "underperforming",
                "insufficient_data",
                name="momentum_status",
            ),
            nullable=False,
        ),
        sa.Column("confidence", sa.String(length=16), nullable=False),
        sa.Column("model_version", sa.String(length=40), nullable=False),
        sa.Column("feature_version", sa.String(length=40), nullable=False),
        sa.Column("explanation", sa.JSON(), nullable=False),
        sa.Column(
            "compliance_classification",
            sa.String(length=80),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["video_id"],
            ["videos.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "video_id",
            "calculated_at",
            "model_version",
            name="uq_metric_video_version_time",
        ),
    )
    op.create_index(
        "ix_derived_metrics_momentum",
        "derived_video_metrics",
        ["momentum_status", "calculated_at"],
        unique=False,
    )
    op.create_index(
        "ix_derived_metrics_video_calculated",
        "derived_video_metrics",
        ["video_id", "calculated_at"],
        unique=False,
    )

    op.create_table(
        "owned_analytics_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("video_id", sa.String(length=36), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("metric_scope", sa.String(length=120), nullable=False),
        sa.Column("impressions", sa.Integer(), nullable=True),
        sa.Column(
            "impression_click_through_rate",
            sa.Float(),
            nullable=True,
        ),
        sa.Column("watch_time_minutes", sa.Float(), nullable=True),
        sa.Column(
            "average_view_duration_seconds",
            sa.Float(),
            nullable=True,
        ),
        sa.Column("average_percentage_viewed", sa.Float(), nullable=True),
        sa.Column("subscribers_gained", sa.Integer(), nullable=True),
        sa.Column("subscribers_lost", sa.Integer(), nullable=True),
        sa.Column("dimensions", sa.JSON(), nullable=False),
        sa.Column(
            "source",
            _enum(*PROVENANCE_VALUES, name="owned_analytics_provenance"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["video_id"],
            ["videos.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "video_id",
            "observed_at",
            "metric_scope",
            name="uq_owned_analytics_video_observed_scope",
        ),
    )
    op.create_index(
        "ix_owned_analytics_video_observed",
        "owned_analytics_snapshots",
        ["video_id", "observed_at"],
        unique=False,
    )

    op.create_table(
        "recommendations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("target_channel_id", sa.String(length=36), nullable=True),
        sa.Column("topic_id", sa.String(length=36), nullable=True),
        sa.Column("recommendation_type", sa.String(length=80), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("suggested_action", sa.Text(), nullable=False),
        sa.Column("suggested_titles", sa.JSON(), nullable=False),
        sa.Column("thumbnail_direction", sa.Text(), nullable=False),
        sa.Column(
            "format_recommendation",
            sa.String(length=80),
            nullable=False,
        ),
        sa.Column(
            "suggested_publication_window",
            sa.String(length=200),
            nullable=False,
        ),
        sa.Column("confidence", sa.String(length=16), nullable=False),
        sa.Column("expected_range", sa.String(length=200), nullable=False),
        sa.Column("model_version", sa.String(length=40), nullable=False),
        sa.Column(
            "status",
            _enum(
                "recommended",
                "accepted",
                "in_production",
                "published",
                "measuring",
                "completed",
                "rejected",
                "expired",
                name="recommendation_status",
            ),
            nullable=False,
        ),
        sa.Column("assigned_user_id", sa.String(length=36), nullable=True),
        sa.Column("linked_video_id", sa.String(length=36), nullable=True),
        sa.Column("human_notes", sa.Text(), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["assigned_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["linked_video_id"],
            ["videos.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["target_channel_id"],
            ["channels.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["topic_id"],
            ["topics.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_recommendations_created_at",
        "recommendations",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_recommendations_org_status_generated",
        "recommendations",
        ["organization_id", "status", "generated_at"],
        unique=False,
    )

    op.create_table(
        "thumbnail_analyses",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("video_id", sa.String(length=36), nullable=False),
        sa.Column("image_hash", sa.String(length=64), nullable=False),
        sa.Column("ocr_text", sa.Text(), nullable=True),
        sa.Column("ocr_confidence", sa.Float(), nullable=True),
        sa.Column("word_count", sa.Integer(), nullable=True),
        sa.Column("layout_features", sa.JSON(), nullable=False),
        sa.Column("face_count", sa.Integer(), nullable=True),
        sa.Column("visual_embedding", sa.JSON(), nullable=True),
        sa.Column("composition_measurements", sa.JSON(), nullable=False),
        sa.Column("model_version", sa.String(length=80), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "raw_image_retention_expires_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "provenance",
            _enum(*PROVENANCE_VALUES, name="thumbnail_analysis_provenance"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["video_id"],
            ["videos.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "video_id",
            "image_hash",
            "model_version",
            name="uq_thumbnail_image_model",
        ),
    )
    op.create_index(
        "ix_thumbnail_analyses_video_processed",
        "thumbnail_analyses",
        ["video_id", "processed_at"],
        unique=False,
    )

    op.create_table(
        "video_statistic_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("video_id", sa.String(length=36), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "observation_window_start",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column("view_count", sa.Integer(), nullable=True),
        sa.Column("like_count", sa.Integer(), nullable=True),
        sa.Column("comment_count", sa.Integer(), nullable=True),
        sa.Column("concurrent_viewer_count", sa.Integer(), nullable=True),
        sa.Column(
            "source",
            _enum(*PROVENANCE_VALUES, name="video_snapshot_provenance"),
            nullable=False,
        ),
        sa.Column("collection_job_id", sa.String(length=36), nullable=True),
        sa.Column("validity_status", sa.String(length=32), nullable=False),
        sa.Column("estimated", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["collection_job_id"],
            ["collection_jobs.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["video_id"],
            ["videos.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "video_id",
            "observation_window_start",
            "source",
            name="uq_video_snapshot_window_source",
        ),
    )
    op.create_index(
        "ix_video_snapshots_video_observed",
        "video_statistic_snapshots",
        ["video_id", "observed_at"],
        unique=False,
    )
    op.create_index(
        "ix_video_statistic_snapshots_collection_job_id",
        "video_statistic_snapshots",
        ["collection_job_id"],
        unique=False,
    )
    op.create_index(
        "ix_video_statistic_snapshots_observed_at",
        "video_statistic_snapshots",
        ["observed_at"],
        unique=False,
    )

    op.create_table(
        "video_topics",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("video_id", sa.String(length=36), nullable=False),
        sa.Column("topic_id", sa.String(length=36), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("detection_method", sa.String(length=80), nullable=False),
        sa.Column("editorially_confirmed", sa.Boolean(), nullable=False),
        sa.Column("tag_origin", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(
            ["topic_id"],
            ["topics.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["video_id"],
            ["videos.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "video_id",
            "topic_id",
            name="uq_video_topic",
        ),
    )
    op.create_index(
        "ix_video_topics_topic_confidence",
        "video_topics",
        ["topic_id", "confidence"],
        unique=False,
    )

    op.create_table(
        "recommendation_outcomes",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("recommendation_id", sa.String(length=36), nullable=False),
        sa.Column("published_video_id", sa.String(length=36), nullable=True),
        sa.Column("adopted_elements", sa.JSON(), nullable=False),
        sa.Column("outcomes_by_window", sa.JSON(), nullable=False),
        sa.Column("expected_vs_actual", sa.JSON(), nullable=False),
        sa.Column("human_assessment", sa.Text(), nullable=True),
        sa.Column("learning_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["published_video_id"],
            ["videos.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["recommendation_id"],
            ["recommendations.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("recommendation_id"),
    )
    op.create_index(
        "ix_recommendation_outcomes_created_at",
        "recommendation_outcomes",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    """Drop the original greenfield schema in reverse dependency order."""
    op.drop_index(
        "ix_recommendation_outcomes_created_at",
        table_name="recommendation_outcomes",
    )
    op.drop_table("recommendation_outcomes")

    op.drop_index(
        "ix_video_topics_topic_confidence",
        table_name="video_topics",
    )
    op.drop_table("video_topics")

    op.drop_index(
        "ix_video_statistic_snapshots_observed_at",
        table_name="video_statistic_snapshots",
    )
    op.drop_index(
        "ix_video_statistic_snapshots_collection_job_id",
        table_name="video_statistic_snapshots",
    )
    op.drop_index(
        "ix_video_snapshots_video_observed",
        table_name="video_statistic_snapshots",
    )
    op.drop_table("video_statistic_snapshots")

    op.drop_index(
        "ix_thumbnail_analyses_video_processed",
        table_name="thumbnail_analyses",
    )
    op.drop_table("thumbnail_analyses")

    op.drop_index(
        "ix_recommendations_org_status_generated",
        table_name="recommendations",
    )
    op.drop_index(
        "ix_recommendations_created_at",
        table_name="recommendations",
    )
    op.drop_table("recommendations")

    op.drop_index(
        "ix_owned_analytics_video_observed",
        table_name="owned_analytics_snapshots",
    )
    op.drop_table("owned_analytics_snapshots")

    op.drop_index(
        "ix_derived_metrics_video_calculated",
        table_name="derived_video_metrics",
    )
    op.drop_index(
        "ix_derived_metrics_momentum",
        table_name="derived_video_metrics",
    )
    op.drop_table("derived_video_metrics")

    op.drop_index(
        "ix_alerts_org_resolved_created",
        table_name="alerts",
    )
    op.drop_index("ix_alerts_created_at", table_name="alerts")
    op.drop_table("alerts")

    op.drop_index("ix_videos_youtube_video_id", table_name="videos")
    op.drop_index("ix_videos_created_at", table_name="videos")
    op.drop_index(
        "ix_videos_compliance_refresh_due_at",
        table_name="videos",
    )
    op.drop_index("ix_videos_channel_published", table_name="videos")
    op.drop_index("ix_videos_channel_id", table_name="videos")
    op.drop_index("ix_videos_availability_published", table_name="videos")
    op.drop_table("videos")

    op.drop_index("ix_editorial_notes_object", table_name="editorial_notes")
    op.drop_index(
        "ix_editorial_notes_created_at",
        table_name="editorial_notes",
    )
    op.drop_table("editorial_notes")

    op.drop_index("ix_jobs_status_created", table_name="collection_jobs")
    op.drop_index("ix_jobs_org_started", table_name="collection_jobs")
    op.drop_index(
        "ix_collection_jobs_created_at",
        table_name="collection_jobs",
    )
    op.drop_index(
        "ix_collection_jobs_correlation_id",
        table_name="collection_jobs",
    )
    op.drop_table("collection_jobs")

    op.drop_index(
        "ix_channel_statistic_snapshots_observed_at",
        table_name="channel_statistic_snapshots",
    )
    op.drop_index(
        "ix_channel_snapshots_channel_observed",
        table_name="channel_statistic_snapshots",
    )
    op.drop_table("channel_statistic_snapshots")

    op.drop_index("ix_audit_logs_org_created", table_name="audit_logs")
    op.drop_table("audit_logs")

    op.drop_index(
        "ix_app_settings_created_at",
        table_name="app_settings",
    )
    op.drop_table("app_settings")

    op.drop_index("ix_users_organization_id", table_name="users")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_index("ix_users_created_at", table_name="users")
    op.drop_table("users")

    op.drop_index("ix_topics_organization_id", table_name="topics")
    op.drop_index("ix_topics_org_active", table_name="topics")
    op.drop_index("ix_topics_created_at", table_name="topics")
    op.drop_table("topics")

    op.drop_index("ix_reports_org_window", table_name="reports")
    op.drop_index("ix_reports_org_generated", table_name="reports")
    op.drop_index("ix_reports_created_at", table_name="reports")
    op.drop_table("reports")

    op.drop_index(
        "ix_oauth_credentials_created_at",
        table_name="oauth_credentials",
    )
    op.drop_table("oauth_credentials")

    op.drop_index(
        "ix_model_versions_org_active",
        table_name="model_versions",
    )
    op.drop_index(
        "ix_model_versions_created_at",
        table_name="model_versions",
    )
    op.drop_table("model_versions")

    op.drop_index("ix_channels_organization_id", table_name="channels")
    op.drop_index("ix_channels_org_kind_active", table_name="channels")
    op.drop_index("ix_channels_created_at", table_name="channels")
    op.drop_table("channels")

    op.drop_table("service_heartbeats")

    op.drop_index("ix_quota_usage_date", table_name="quota_usage")
    op.drop_index(
        "ix_quota_usage_created_at",
        table_name="quota_usage",
    )
    op.drop_table("quota_usage")

    op.drop_index(
        "ix_organizations_created_at",
        table_name="organizations",
    )
    op.drop_table("organizations")
