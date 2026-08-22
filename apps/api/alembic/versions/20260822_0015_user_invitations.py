"""Add secure organization-bound user invitations.

Revision ID: 20260822_0015
Revises: 20260811_0014
Create Date: 2026-08-22
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260822_0015"
down_revision: str | None = "20260811_0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_invitations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("role", sa.String(length=14), nullable=False),
        sa.Column("token_digest", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("invited_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("accepted_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "role IN ('platform_admin', 'administrator', 'executive', "
            "'editor', 'analyst', 'viewer')",
            name="ck_user_invitations_role",
        ),
        sa.ForeignKeyConstraint(["accepted_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["invited_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("accepted_user_id", name="uq_user_invitations_accepted_user"),
        sa.UniqueConstraint("token_digest", name="uq_user_invitations_token_digest"),
    )
    op.create_index(
        "ix_user_invitations_created_at",
        "user_invitations",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_user_invitations_organization_id",
        "user_invitations",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        "ix_user_invitations_org_created",
        "user_invitations",
        ["organization_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_user_invitations_org_email",
        "user_invitations",
        ["organization_id", "email"],
        unique=False,
    )
    op.create_index(
        "uq_user_invitations_org_pending_email",
        "user_invitations",
        ["organization_id", "email"],
        unique=True,
        sqlite_where=sa.text("accepted_at IS NULL AND revoked_at IS NULL"),
        postgresql_where=sa.text("accepted_at IS NULL AND revoked_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_user_invitations_org_pending_email", table_name="user_invitations")
    op.drop_index("ix_user_invitations_org_email", table_name="user_invitations")
    op.drop_index("ix_user_invitations_org_created", table_name="user_invitations")
    op.drop_index("ix_user_invitations_organization_id", table_name="user_invitations")
    op.drop_index("ix_user_invitations_created_at", table_name="user_invitations")
    op.drop_table("user_invitations")
