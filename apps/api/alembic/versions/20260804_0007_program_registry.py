"""Add the editable program registry and effective-dated schedules.

Revision ID: 20260804_0007
Revises: 20260804_0006
Create Date: 2026-08-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260804_0007"
down_revision: str | None = "20260804_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "programs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("channel_id", sa.String(length=36), nullable=False),
        sa.Column("canonical_name", sa.String(length=240), nullable=False),
        sa.Column("normalized_name", sa.String(length=240), nullable=False),
        sa.Column("official_youtube_playlist_id", sa.String(length=128)),
        sa.Column("official_youtube_playlist_url", sa.String(length=2048)),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("notes", sa.Text()),
        sa.Column("created_by_id", sa.String(length=36)),
        sa.Column("updated_by_id", sa.String(length=36)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["channel_id"], ["channels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "channel_id", "normalized_name", name="uq_program_channel_normalized_name"
        ),
    )
    op.create_index("ix_programs_organization_id", "programs", ["organization_id"])
    op.create_index("ix_programs_channel_id", "programs", ["channel_id"])
    op.create_index("ix_programs_is_active", "programs", ["is_active"])
    op.create_index("ix_programs_created_by_id", "programs", ["created_by_id"])
    op.create_index("ix_programs_updated_by_id", "programs", ["updated_by_id"])
    op.create_index(
        "ix_programs_org_active_name",
        "programs",
        ["organization_id", "is_active", "canonical_name"],
    )
    op.create_index("ix_programs_created_at", "programs", ["created_at"])

    op.create_table(
        "program_aliases",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("program_id", sa.String(length=36), nullable=False),
        sa.Column("alias", sa.String(length=240), nullable=False),
        sa.Column("normalized_alias", sa.String(length=240), nullable=False),
        sa.Column("language", sa.String(length=24)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["program_id"], ["programs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("program_id", "normalized_alias", name="uq_program_alias_normalized"),
    )
    op.create_index("ix_program_aliases_program_id", "program_aliases", ["program_id"])
    op.create_index("ix_program_aliases_normalized", "program_aliases", ["normalized_alias"])
    op.create_index("ix_program_aliases_created_at", "program_aliases", ["created_at"])

    op.create_table(
        "program_hosts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("program_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("normalized_name", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["program_id"], ["programs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("program_id", "normalized_name", name="uq_program_host_normalized"),
    )
    op.create_index("ix_program_hosts_program_id", "program_hosts", ["program_id"])
    op.create_index("ix_program_hosts_created_at", "program_hosts", ["created_at"])

    op.create_table(
        "program_schedules",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("program_id", sa.String(length=36), nullable=False),
        sa.Column("broadcast_time", sa.Time(), nullable=False),
        sa.Column("broadcast_days", sa.JSON(), nullable=False),
        sa.Column("effective_start", sa.Date()),
        sa.Column("effective_end", sa.Date()),
        sa.Column("expected_upload_start", sa.Time()),
        sa.Column("expected_upload_end", sa.Time()),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["program_id"], ["programs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_program_schedules_program_id", "program_schedules", ["program_id"])
    op.create_index("ix_program_schedules_time", "program_schedules", ["broadcast_time"])
    op.create_index(
        "ix_program_schedules_program_dates",
        "program_schedules",
        ["program_id", "effective_start"],
    )
    op.create_index("ix_program_schedules_created_at", "program_schedules", ["created_at"])


def downgrade() -> None:
    op.drop_table("program_schedules")
    op.drop_table("program_hosts")
    op.drop_table("program_aliases")
    op.drop_table("programs")
