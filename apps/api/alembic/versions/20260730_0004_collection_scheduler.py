"""Add durable collection scheduling, quota request, and circuit-breaker state.

Revision ID: 20260730_0004
Revises: 20260730_0003
Create Date: 2026-07-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260730_0004"
down_revision: str | None = "20260730_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("channels") as batch:
        batch.add_column(
            sa.Column(
                "last_uploads_discovered_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )
        batch.add_column(
            sa.Column(
                "last_channel_statistics_refreshed_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )
        batch.create_index(
            "ix_channels_last_uploads_discovered_at",
            ["last_uploads_discovered_at"],
            unique=False,
        )
        batch.create_index(
            "ix_channels_last_channel_statistics_refreshed_at",
            ["last_channel_statistics_refreshed_at"],
            unique=False,
        )

    with op.batch_alter_table("collection_jobs") as batch:
        batch.add_column(
            sa.Column("requested_by_user_id", sa.String(length=36), nullable=True)
        )
        batch.add_column(
            sa.Column(
                "request_origin",
                sa.String(length=32),
                server_default="system",
                nullable=False,
            )
        )
        batch.add_column(
            sa.Column("available_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch.add_column(
            sa.Column(
                "estimated_quota_cost",
                sa.Integer(),
                server_default=sa.text("0"),
                nullable=False,
            )
        )
        batch.create_foreign_key(
            "fk_collection_jobs_requested_by_user_id_users",
            "users",
            ["requested_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index(
            "ix_collection_jobs_requested_by_user_id",
            ["requested_by_user_id"],
            unique=False,
        )
        batch.create_index(
            "ix_collection_jobs_request_origin",
            ["request_origin"],
            unique=False,
        )
        batch.create_index(
            "ix_collection_jobs_available_at",
            ["available_at"],
            unique=False,
        )
    op.execute(
        sa.text(
            "UPDATE collection_jobs "
            "SET available_at = COALESCE(created_at, CURRENT_TIMESTAMP) "
            "WHERE available_at IS NULL"
        )
    )
    with op.batch_alter_table("collection_jobs") as batch:
        batch.alter_column(
            "available_at",
            existing_type=sa.DateTime(timezone=True),
            nullable=False,
        )

    op.create_table(
        "youtube_quota_requests",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("usage_date", sa.Date(), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("endpoint", sa.String(length=120), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False),
        sa.Column("channel_id", sa.String(length=36), nullable=True),
        sa.Column("collection_job_id", sa.String(length=36), nullable=True),
        sa.Column("requesting_user_id", sa.String(length=36), nullable=True),
        sa.Column("request_metadata", sa.JSON(), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=True),
        sa.Column("failure_code", sa.String(length=120), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["channel_id"], ["channels.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["collection_job_id"], ["collection_jobs.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["requesting_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_youtube_quota_requests_usage_time",
        "youtube_quota_requests",
        ["usage_date", "requested_at"],
        unique=False,
    )
    op.create_index(
        "ix_youtube_quota_requests_job",
        "youtube_quota_requests",
        ["collection_job_id"],
        unique=False,
    )
    op.create_index(
        "ix_youtube_quota_requests_channel_id",
        "youtube_quota_requests",
        ["channel_id"],
        unique=False,
    )
    op.create_index(
        "ix_youtube_quota_requests_requesting_user_id",
        "youtube_quota_requests",
        ["requesting_user_id"],
        unique=False,
    )

    op.create_table(
        "operational_leases",
        sa.Column("lock_key", sa.String(length=240), nullable=False),
        sa.Column("owner_token", sa.String(length=160), nullable=False),
        sa.Column("acquired_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("lock_key"),
    )
    op.create_index(
        "ix_operational_leases_expires",
        "operational_leases",
        ["expires_at"],
        unique=False,
    )

    op.create_table(
        "circuit_breaker_states",
        sa.Column("breaker_key", sa.String(length=120), nullable=False),
        sa.Column("state", sa.String(length=24), nullable=False),
        sa.Column("reason", sa.String(length=240), nullable=True),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_failure_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("breaker_key"),
    )
    op.create_index(
        "ix_circuit_breaker_states_retry_at",
        "circuit_breaker_states",
        ["retry_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_circuit_breaker_states_retry_at",
        table_name="circuit_breaker_states",
    )
    op.drop_table("circuit_breaker_states")
    op.drop_index(
        "ix_operational_leases_expires",
        table_name="operational_leases",
    )
    op.drop_table("operational_leases")
    op.drop_index(
        "ix_youtube_quota_requests_requesting_user_id",
        table_name="youtube_quota_requests",
    )
    op.drop_index(
        "ix_youtube_quota_requests_channel_id",
        table_name="youtube_quota_requests",
    )
    op.drop_index(
        "ix_youtube_quota_requests_job",
        table_name="youtube_quota_requests",
    )
    op.drop_index(
        "ix_youtube_quota_requests_usage_time",
        table_name="youtube_quota_requests",
    )
    op.drop_table("youtube_quota_requests")

    with op.batch_alter_table("collection_jobs") as batch:
        batch.drop_index("ix_collection_jobs_available_at")
        batch.drop_index("ix_collection_jobs_request_origin")
        batch.drop_index("ix_collection_jobs_requested_by_user_id")
        batch.drop_constraint(
            "fk_collection_jobs_requested_by_user_id_users",
            type_="foreignkey",
        )
        batch.drop_column("estimated_quota_cost")
        batch.drop_column("available_at")
        batch.drop_column("request_origin")
        batch.drop_column("requested_by_user_id")

    with op.batch_alter_table("channels") as batch:
        batch.drop_index("ix_channels_last_channel_statistics_refreshed_at")
        batch.drop_index("ix_channels_last_uploads_discovered_at")
        batch.drop_column("last_channel_statistics_refreshed_at")
        batch.drop_column("last_uploads_discovered_at")
