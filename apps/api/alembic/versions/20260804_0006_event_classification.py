"""Separate video event type, lifecycle state, and review provenance.

Revision ID: 20260804_0006
Revises: 20260731_0005
Create Date: 2026-08-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260804_0006"
down_revision: str | None = "20260731_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


LEGACY_VIDEO_TYPE = sa.Enum(
    "standard",
    "short",
    "livestream",
    "premiere",
    name="video_type",
    native_enum=False,
)
VIDEO_TYPE = sa.Enum(
    "standard",
    "short",
    "livestream",
    "premiere",
    "live_event_unconfirmed",
    name="video_type",
    native_enum=False,
)
EVENT_STATE = sa.Enum(
    "not_applicable",
    "upcoming",
    "in_progress",
    "completed",
    name="event_state",
    native_enum=False,
)
EVENT_TYPE_SOURCE = sa.Enum(
    "api_confirmed",
    "admin_confirmed",
    "inferred",
    "unconfirmed",
    name="event_type_source",
    native_enum=False,
)


def upgrade() -> None:
    with op.batch_alter_table("videos") as batch:
        batch.alter_column(
            "video_type",
            existing_type=LEGACY_VIDEO_TYPE,
            type_=VIDEO_TYPE,
            existing_nullable=False,
        )
        batch.add_column(
            sa.Column(
                "event_state",
                EVENT_STATE,
                server_default="not_applicable",
                nullable=False,
            )
        )
        batch.add_column(
            sa.Column(
                "event_type_source",
                EVENT_TYPE_SOURCE,
                server_default="unconfirmed",
                nullable=False,
            )
        )
        batch.add_column(
            sa.Column(
                "event_type_review_required",
                sa.Boolean(),
                server_default=sa.false(),
                nullable=False,
            )
        )
        batch.add_column(sa.Column("event_type_established_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("event_type_confirmed_by_id", sa.String(length=36)))
        batch.add_column(sa.Column("event_type_confirmed_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("event_type_confirmation_note", sa.Text()))
        batch.create_foreign_key(
            "fk_videos_event_type_confirmed_by_id_users",
            "users",
            ["event_type_confirmed_by_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index("ix_videos_event_state", ["event_state"], unique=False)
        batch.create_index(
            "ix_videos_event_type_source",
            ["event_type_source"],
            unique=False,
        )
        batch.create_index(
            "ix_videos_event_type_review_required",
            ["event_type_review_required"],
            unique=False,
        )
        batch.create_index(
            "ix_videos_event_type_confirmed_by_id",
            ["event_type_confirmed_by_id"],
            unique=False,
        )

    op.execute(
        sa.text(
            "UPDATE videos SET "
            "event_state = CASE live_status "
            "WHEN 'upcoming' THEN 'upcoming' "
            "WHEN 'live' THEN 'in_progress' "
            "WHEN 'completed' THEN 'completed' "
            "ELSE 'not_applicable' END, "
            "event_type_source = CASE video_type "
            "WHEN 'short' THEN 'inferred' "
            "WHEN 'livestream' THEN 'unconfirmed' "
            "WHEN 'premiere' THEN 'unconfirmed' "
            "ELSE 'api_confirmed' END, "
            "event_type_review_required = CASE "
            "WHEN video_type IN ('livestream', 'premiere') THEN 1 ELSE 0 END, "
            "event_type_established_at = COALESCE("
            "last_metadata_refresh_at, updated_at, created_at)"
        )
    )
    op.execute(
        sa.text(
            "UPDATE videos SET video_type = 'live_event_unconfirmed' "
            "WHERE video_type = 'livestream'"
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE videos SET video_type = 'livestream' "
            "WHERE video_type = 'live_event_unconfirmed'"
        )
    )
    with op.batch_alter_table("videos") as batch:
        batch.drop_index("ix_videos_event_type_confirmed_by_id")
        batch.drop_index("ix_videos_event_type_review_required")
        batch.drop_index("ix_videos_event_type_source")
        batch.drop_index("ix_videos_event_state")
        batch.drop_constraint(
            "fk_videos_event_type_confirmed_by_id_users",
            type_="foreignkey",
        )
        batch.drop_column("event_type_confirmation_note")
        batch.drop_column("event_type_confirmed_at")
        batch.drop_column("event_type_confirmed_by_id")
        batch.drop_column("event_type_established_at")
        batch.drop_column("event_type_review_required")
        batch.drop_column("event_type_source")
        batch.drop_column("event_state")
        batch.alter_column(
            "video_type",
            existing_type=VIDEO_TYPE,
            type_=LEGACY_VIDEO_TYPE,
            existing_nullable=False,
        )
