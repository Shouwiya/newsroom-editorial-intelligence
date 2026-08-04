"""Add deterministic normalized text for multilingual video search.

Revision ID: 20260804_0013
Revises: 20260804_0012
Create Date: 2026-08-04
"""

import unicodedata
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260804_0013"
down_revision: str | None = "20260804_0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _normalize(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    characters = (
        " " if unicodedata.category(character)[0] in {"P", "S", "Z"} else character
        for character in normalized
    )
    return " ".join("".join(characters).split())


def _backfill(table: str, source: str, destination: str) -> None:
    connection = op.get_bind()
    rows = connection.execute(sa.text(f"SELECT id, {source} FROM {table}")).mappings()
    for row in rows:
        connection.execute(
            sa.text(f"UPDATE {table} SET {destination} = :value WHERE id = :id"),
            {"id": row["id"], "value": _normalize(str(row[source]))},
        )


def upgrade() -> None:
    columns = (
        ("channels", "name", "search_name_normalized"),
        ("programs", "canonical_name", "search_name_normalized"),
        ("program_aliases", "alias", "search_alias_normalized"),
        ("videos", "title", "search_title_normalized"),
    )
    for table, _source, destination in columns:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column(destination, sa.Text(), nullable=True))
    for table, source, destination in columns:
        _backfill(table, source, destination)
    for table, _source, destination in columns:
        with op.batch_alter_table(table) as batch:
            batch.alter_column(destination, existing_type=sa.Text(), nullable=False)


def downgrade() -> None:
    for table, destination in (
        ("videos", "search_title_normalized"),
        ("program_aliases", "search_alias_normalized"),
        ("programs", "search_name_normalized"),
        ("channels", "search_name_normalized"),
    ):
        with op.batch_alter_table(table) as batch:
            batch.drop_column(destination)
