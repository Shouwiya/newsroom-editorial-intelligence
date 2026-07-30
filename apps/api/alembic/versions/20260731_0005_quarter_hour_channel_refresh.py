"""Align monitored channel refresh cadence to Karachi quarter-hours.

Revision ID: 20260731_0005
Revises: 20260730_0004
Create Date: 2026-07-31
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260731_0005"
down_revision: str | None = "20260730_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE channels SET collection_frequency_minutes = 15 "
            "WHERE collection_frequency_minutes <> 15"
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE channels SET collection_frequency_minutes = 45 "
            "WHERE collection_frequency_minutes = 15"
        )
    )
