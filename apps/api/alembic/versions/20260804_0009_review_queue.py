"""Add the audited administrative review queue.

Revision ID: 20260804_0009
Revises: 20260804_0008
Create Date: 2026-08-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260804_0009"
down_revision: str | None = "20260804_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "review_items",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("item_type", sa.String(length=64), nullable=False),
        sa.Column("source_key", sa.String(length=200), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("channel_id", sa.String(length=36)),
        sa.Column("video_id", sa.String(length=36)),
        sa.Column("program_id", sa.String(length=36)),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("confidence", sa.Float()),
        sa.Column("suggested_action", sa.Text(), nullable=False),
        sa.Column("proposed_changes", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("reviewer_id", sa.String(length=36)),
        sa.Column("reviewer_note", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["channel_id"], ["channels.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["video_id"], ["videos.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["program_id"], ["programs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id", "item_type", "source_key", name="uq_review_item_source"
        ),
    )
    for column in [
        "organization_id",
        "item_type",
        "channel_id",
        "video_id",
        "program_id",
        "status",
        "reviewer_id",
        "created_at",
    ]:
        op.create_index(f"ix_review_items_{column}", "review_items", [column])
    op.create_index(
        "ix_review_items_org_status_time",
        "review_items",
        ["organization_id", "status", "created_at"],
    )

    op.create_table(
        "review_item_history",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("review_item_id", sa.String(length=36), nullable=False),
        sa.Column("from_status", sa.String(length=24)),
        sa.Column("to_status", sa.String(length=24), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36)),
        sa.Column("note", sa.Text()),
        sa.Column("edited_proposal", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["review_item_id"], ["review_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_review_item_history_review_item_id", "review_item_history", ["review_item_id"]
    )
    op.create_index(
        "ix_review_item_history_actor_user_id", "review_item_history", ["actor_user_id"]
    )
    op.create_index("ix_review_item_history_created_at", "review_item_history", ["created_at"])
    op.create_index(
        "ix_review_item_history_item_time",
        "review_item_history",
        ["review_item_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_table("review_item_history")
    op.drop_table("review_items")
