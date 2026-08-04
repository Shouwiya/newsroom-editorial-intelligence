"""Add stored-report configuration and approval workflow.

Revision ID: 20260804_0011
Revises: 20260804_0010
Create Date: 2026-08-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260804_0011"
down_revision: str | None = "20260804_0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("reports") as batch:
        batch.add_column(
            sa.Column(
                "configuration",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'{}'"),
            )
        )
        batch.add_column(
            sa.Column(
                "snapshot_schema_version",
                sa.String(length=40),
                nullable=False,
                server_default="legacy-v1",
            )
        )
        batch.add_column(sa.Column("source_report_id", sa.String(length=36)))
        batch.add_column(
            sa.Column(
                "approval_status",
                sa.String(length=24),
                nullable=False,
                server_default="draft",
            )
        )
        batch.add_column(sa.Column("approved_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("approved_by_id", sa.String(length=36)))
        batch.create_foreign_key(
            "fk_reports_source_report_id_reports",
            "reports",
            ["source_report_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_foreign_key(
            "fk_reports_approved_by_id_users",
            "users",
            ["approved_by_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index("ix_reports_source_report_id", ["source_report_id"])
        batch.create_index("ix_reports_approval_status", ["approval_status"])
        batch.create_index("ix_reports_approved_by_id", ["approved_by_id"])


def downgrade() -> None:
    with op.batch_alter_table("reports") as batch:
        batch.drop_index("ix_reports_approved_by_id")
        batch.drop_index("ix_reports_approval_status")
        batch.drop_index("ix_reports_source_report_id")
        batch.drop_constraint("fk_reports_approved_by_id_users", type_="foreignkey")
        batch.drop_constraint("fk_reports_source_report_id_reports", type_="foreignkey")
        batch.drop_column("approved_by_id")
        batch.drop_column("approved_at")
        batch.drop_column("approval_status")
        batch.drop_column("source_report_id")
        batch.drop_column("snapshot_schema_version")
        batch.drop_column("configuration")
