"""Add session revocation, OAuth review dates, and bounded alert cooldowns.

Revision ID: 20260730_0003
Revises: 20260730_0002
Create Date: 2026-07-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260730_0003"
down_revision: str | None = "20260730_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "session_version",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.add_column(
        "oauth_credentials",
        sa.Column("authorized_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        sa.text(
            "UPDATE oauth_credentials SET authorized_at = created_at WHERE authorized_at IS NULL"
        )
    )
    with op.batch_alter_table("oauth_credentials") as batch:
        batch.alter_column(
            "authorized_at",
            existing_type=sa.DateTime(timezone=True),
            nullable=False,
        )
    with op.batch_alter_table("alerts") as batch:
        batch.drop_constraint("uq_alert_org_fingerprint", type_="unique")
        batch.create_index(
            "ix_alerts_org_fingerprint_created",
            ["organization_id", "fingerprint", "created_at"],
            unique=False,
        )


def downgrade() -> None:
    duplicate_alert = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT organization_id, fingerprint, COUNT(*) AS duplicate_count "
                "FROM alerts "
                "GROUP BY organization_id, fingerprint "
                "HAVING COUNT(*) > 1 "
                "LIMIT 1"
            )
        )
        .first()
    )
    if duplicate_alert is not None:
        raise RuntimeError(
            "Cannot restore permanent alert uniqueness while cooldown-era duplicate "
            "fingerprints exist. Archive or consolidate those alerts before downgrading."
        )
    with op.batch_alter_table("alerts") as batch:
        batch.drop_index("ix_alerts_org_fingerprint_created")
        batch.create_unique_constraint(
            "uq_alert_org_fingerprint",
            ["organization_id", "fingerprint"],
        )
    with op.batch_alter_table("oauth_credentials") as batch:
        batch.drop_column("authorized_at")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("session_version")
