"""Harden large counters and make sign-in email globally unambiguous.

Revision ID: 20260730_0002
Revises: 20260729_0001
Create Date: 2026-07-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260730_0002"
down_revision: str | None = "20260729_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BIG_COUNTER_COLUMNS: dict[str, tuple[str, ...]] = {
    "channel_statistic_snapshots": (
        "subscriber_count",
        "total_view_count",
        "total_video_count",
    ),
    "video_statistic_snapshots": (
        "view_count",
        "like_count",
        "comment_count",
        "concurrent_viewer_count",
    ),
    "owned_analytics_snapshots": (
        "impressions",
        "subscribers_gained",
        "subscribers_lost",
    ),
}


def _constraint_names(table_name: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    return {
        str(item["name"])
        for item in inspector.get_unique_constraints(table_name)
        if item.get("name")
    }


def _integer_columns_requiring_upgrade(
    table_name: str,
    column_names: tuple[str, ...],
) -> list[str]:
    inspector = sa.inspect(op.get_bind())
    columns = {str(item["name"]): item["type"] for item in inspector.get_columns(table_name)}
    return [
        name
        for name in column_names
        if name in columns and not isinstance(columns[name], sa.BigInteger)
    ]


def upgrade() -> None:
    bind = op.get_bind()
    duplicate = bind.execute(
        sa.text(
            "SELECT email, COUNT(*) AS duplicate_count "
            "FROM users GROUP BY email HAVING COUNT(*) > 1 LIMIT 1"
        )
    ).first()
    if duplicate is not None:
        raise RuntimeError(
            "Cannot make login emails globally unique: duplicate user emails exist. "
            "Rename duplicates to unique sign-in addresses, then rerun the migration."
        )

    constraints = _constraint_names("users")
    if "uq_user_org_email" in constraints or "uq_users_email" not in constraints:
        with op.batch_alter_table("users") as batch:
            if "uq_user_org_email" in constraints:
                batch.drop_constraint("uq_user_org_email", type_="unique")
            if "uq_users_email" not in constraints:
                batch.create_unique_constraint("uq_users_email", ["email"])

    for table_name, column_names in BIG_COUNTER_COLUMNS.items():
        pending = _integer_columns_requiring_upgrade(table_name, column_names)
        if not pending:
            continue
        with op.batch_alter_table(table_name) as batch:
            for column_name in pending:
                batch.alter_column(
                    column_name,
                    existing_type=sa.Integer(),
                    type_=sa.BigInteger(),
                    existing_nullable=True,
                )


def downgrade() -> None:
    constraints = _constraint_names("users")
    with op.batch_alter_table("users") as batch:
        if "uq_users_email" in constraints:
            batch.drop_constraint("uq_users_email", type_="unique")
        if "uq_user_org_email" not in constraints:
            batch.create_unique_constraint(
                "uq_user_org_email",
                ["organization_id", "email"],
            )

    for table_name, column_names in BIG_COUNTER_COLUMNS.items():
        with op.batch_alter_table(table_name) as batch:
            for column_name in column_names:
                batch.alter_column(
                    column_name,
                    existing_type=sa.BigInteger(),
                    type_=sa.Integer(),
                    existing_nullable=True,
                )
