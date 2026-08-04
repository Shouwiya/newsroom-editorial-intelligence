"""Add the vendor-only platform administrator role.

Revision ID: 20260804_0012
Revises: 20260804_0011
Create Date: 2026-08-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260804_0012"
down_revision: str | None = "20260804_0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.alter_column(
            "role",
            existing_type=sa.String(length=13),
            type_=sa.String(length=14),
            existing_nullable=False,
        )


def downgrade() -> None:
    op.execute(sa.text("UPDATE users SET role = 'administrator' WHERE role = 'platform_admin'"))
    with op.batch_alter_table("users") as batch:
        batch.alter_column(
            "role",
            existing_type=sa.String(length=14),
            type_=sa.String(length=13),
            existing_nullable=False,
        )
