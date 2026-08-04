"""Add deterministic clip and full-program classification.

Revision ID: 20260804_0010
Revises: 20260804_0009
Create Date: 2026-08-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260804_0010"
down_revision: str | None = "20260804_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "upload_classification_rules",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("program_id", sa.String(length=36), nullable=False),
        sa.Column("classification", sa.String(length=24), nullable=False),
        sa.Column("evidence_type", sa.String(length=24), nullable=False),
        sa.Column("pattern", sa.String(length=500), nullable=False),
        sa.Column("normalized_pattern", sa.String(length=500), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_by_id", sa.String(length=36)),
        *_timestamps(),
        sa.ForeignKeyConstraint(["program_id"], ["programs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "program_id",
            "classification",
            "evidence_type",
            "normalized_pattern",
            name="uq_upload_classification_rule",
        ),
    )
    for column in ["program_id", "created_by_id", "created_at"]:
        op.create_index(
            f"ix_upload_classification_rules_{column}",
            "upload_classification_rules",
            [column],
        )
    op.create_index(
        "ix_upload_classification_rules_program_active",
        "upload_classification_rules",
        ["program_id", "is_active"],
    )

    op.create_table(
        "video_upload_classifications",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("video_id", sa.String(length=36), nullable=False),
        sa.Column("program_id", sa.String(length=36)),
        sa.Column("classification", sa.String(length=24), nullable=False),
        sa.Column("method", sa.String(length=40), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("review_status", sa.String(length=32), nullable=False),
        sa.Column("classified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_by_id", sa.String(length=36)),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("reviewer_note", sa.Text()),
        *_timestamps(),
        sa.ForeignKeyConstraint(["video_id"], ["videos.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["program_id"], ["programs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reviewed_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("video_id", name="uq_video_upload_classification_video"),
    )
    for column in [
        "video_id",
        "program_id",
        "classification",
        "review_status",
        "reviewed_by_id",
        "created_at",
    ]:
        op.create_index(
            f"ix_video_upload_classifications_{column}",
            "video_upload_classifications",
            [column],
        )
    op.create_index(
        "ix_video_upload_classifications_review",
        "video_upload_classifications",
        ["review_status", "updated_at"],
    )

    op.create_table(
        "video_upload_classification_history",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("video_id", sa.String(length=36), nullable=False),
        sa.Column("from_classification", sa.String(length=24)),
        sa.Column("to_classification", sa.String(length=24), nullable=False),
        sa.Column("method", sa.String(length=40), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36)),
        sa.Column("note", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["video_id"], ["videos.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ["video_id", "actor_user_id", "created_at"]:
        op.create_index(
            f"ix_video_upload_classification_history_{column}",
            "video_upload_classification_history",
            [column],
        )
    op.create_index(
        "ix_video_upload_classification_history_video_time",
        "video_upload_classification_history",
        ["video_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_table("video_upload_classification_history")
    op.drop_table("video_upload_classifications")
    op.drop_table("upload_classification_rules")
