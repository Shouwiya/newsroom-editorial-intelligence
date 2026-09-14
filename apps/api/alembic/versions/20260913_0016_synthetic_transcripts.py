"""Add isolated synthetic transcript storage (no ingestion or live-data changes)."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260913_0016"
down_revision: str | None = "20260822_0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "transcripts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "video_id",
            sa.String(36),
            sa.ForeignKey("videos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("language", sa.String(24), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("indexing_status", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("video_id", name="uq_transcript_video"),
        sa.CheckConstraint("source_type = 'synthetic'", name="ck_transcript_source"),
        sa.CheckConstraint("indexing_status = 'not_indexed'", name="ck_transcript_indexing"),
        sa.CheckConstraint("revision >= 1", name="ck_transcript_revision"),
    )
    op.create_index("ix_transcripts_created_at", "transcripts", ["created_at"])
    op.create_table(
        "transcript_segments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "transcript_id",
            sa.String(36),
            sa.ForeignKey("transcripts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("start_ms", sa.Integer(), nullable=False),
        sa.Column("end_ms", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.UniqueConstraint("transcript_id", "sequence", name="uq_transcript_segment_sequence"),
        sa.CheckConstraint("sequence >= 0", name="ck_transcript_segment_sequence"),
        sa.CheckConstraint(
            "start_ms >= 0 AND end_ms > start_ms", name="ck_transcript_segment_time"
        ),
    )


def downgrade() -> None:
    op.drop_table("transcript_segments")
    op.drop_table("transcripts")
