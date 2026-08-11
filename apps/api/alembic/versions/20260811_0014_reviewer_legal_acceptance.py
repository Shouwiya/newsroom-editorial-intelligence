"""Add versioned legal acceptance and temporary account expiry.

Revision ID: 20260811_0014
Revises: 20260804_0013
Create Date: 2026-08-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260811_0014"
down_revision: str | None = "20260804_0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("privacy_policy_accepted_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("privacy_policy_version", sa.String(length=32)))
        batch.add_column(sa.Column("terms_accepted_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("terms_version", sa.String(length=32)))
        batch.add_column(sa.Column("access_expires_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("access_expires_at")
        batch.drop_column("terms_version")
        batch.drop_column("terms_accepted_at")
        batch.drop_column("privacy_policy_version")
        batch.drop_column("privacy_policy_accepted_at")
