"""Add deterministic video-to-program matching evidence.

Revision ID: 20260804_0008
Revises: 20260804_0007
Create Date: 2026-08-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260804_0008"
down_revision: str | None = "20260804_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "program_match_rules",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("program_id", sa.String(length=36), nullable=False),
        sa.Column("rule_type", sa.String(length=24), nullable=False),
        sa.Column("pattern", sa.String(length=500), nullable=False),
        sa.Column("normalized_pattern", sa.String(length=500), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_by_id", sa.String(length=36)),
        *_timestamps(),
        sa.ForeignKeyConstraint(["program_id"], ["programs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "program_id", "rule_type", "normalized_pattern", name="uq_program_match_rule"
        ),
    )
    op.create_index("ix_program_match_rules_program_id", "program_match_rules", ["program_id"])
    op.create_index(
        "ix_program_match_rules_created_by_id", "program_match_rules", ["created_by_id"]
    )
    op.create_index("ix_program_match_rules_created_at", "program_match_rules", ["created_at"])
    op.create_index(
        "ix_program_match_rules_program_active",
        "program_match_rules",
        ["program_id", "is_active"],
    )

    op.create_table(
        "video_playlist_memberships",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("video_id", sa.String(length=36), nullable=False),
        sa.Column("playlist_id", sa.String(length=128), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recorded_by_id", sa.String(length=36)),
        *_timestamps(),
        sa.ForeignKeyConstraint(["video_id"], ["videos.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["recorded_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("video_id", "playlist_id", name="uq_video_playlist_membership"),
    )
    op.create_index(
        "ix_video_playlist_memberships_video_id", "video_playlist_memberships", ["video_id"]
    )
    op.create_index(
        "ix_video_playlist_memberships_recorded_by_id",
        "video_playlist_memberships",
        ["recorded_by_id"],
    )
    op.create_index(
        "ix_video_playlist_memberships_created_at", "video_playlist_memberships", ["created_at"]
    )
    op.create_index(
        "ix_video_playlist_memberships_playlist_active",
        "video_playlist_memberships",
        ["playlist_id", "is_active"],
    )

    op.create_table(
        "video_program_matches",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("video_id", sa.String(length=36), nullable=False),
        sa.Column("program_id", sa.String(length=36)),
        sa.Column("method", sa.String(length=40), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("review_status", sa.String(length=32), nullable=False),
        sa.Column("matched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_by_id", sa.String(length=36)),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("reviewer_note", sa.Text()),
        *_timestamps(),
        sa.ForeignKeyConstraint(["video_id"], ["videos.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["program_id"], ["programs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reviewed_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("video_id", name="uq_video_program_match_video"),
    )
    op.create_index("ix_video_program_matches_video_id", "video_program_matches", ["video_id"])
    op.create_index("ix_video_program_matches_program_id", "video_program_matches", ["program_id"])
    op.create_index(
        "ix_video_program_matches_reviewed_by_id", "video_program_matches", ["reviewed_by_id"]
    )
    op.create_index(
        "ix_video_program_matches_review_status", "video_program_matches", ["review_status"]
    )
    op.create_index("ix_video_program_matches_created_at", "video_program_matches", ["created_at"])
    op.create_index(
        "ix_video_program_matches_review",
        "video_program_matches",
        ["review_status", "updated_at"],
    )

    op.create_table(
        "video_program_match_history",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("video_id", sa.String(length=36), nullable=False),
        sa.Column("from_program_id", sa.String(length=36)),
        sa.Column("to_program_id", sa.String(length=36)),
        sa.Column("method", sa.String(length=40), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36)),
        sa.Column("note", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["video_id"], ["videos.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["from_program_id"], ["programs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["to_program_id"], ["programs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_video_program_match_history_video_id", "video_program_match_history", ["video_id"]
    )
    op.create_index(
        "ix_video_program_match_history_actor_user_id",
        "video_program_match_history",
        ["actor_user_id"],
    )
    op.create_index(
        "ix_video_program_match_history_video_time",
        "video_program_match_history",
        ["video_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_table("video_program_match_history")
    op.drop_table("video_program_matches")
    op.drop_table("video_playlist_memberships")
    op.drop_table("program_match_rules")
