"""Store optional newsroom-supplied episode duration hints; no reclassification."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261027_0017"
down_revision: str | None = "20260913_0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "programs", sa.Column("typical_duration_min_minutes", sa.Integer(), nullable=True)
    )
    op.add_column(
        "programs", sa.Column("typical_duration_max_minutes", sa.Integer(), nullable=True)
    )


def downgrade() -> None:
    with op.batch_alter_table("programs") as batch:
        batch.drop_column("typical_duration_max_minutes")
        batch.drop_column("typical_duration_min_minutes")
