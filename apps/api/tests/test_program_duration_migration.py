"""Exercise the narrow migration against an existing disposable SQLite table."""

import runpy
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text


def test_duration_migration_preserves_existing_rows(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite:///{(tmp_path / 'migration.sqlite3').as_posix()}")
    migration = runpy.run_path(
        str(
            Path(__file__).parents[1] / "alembic" / "versions" / "20261027_0017_program_duration.py"
        )
    )
    try:
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE programs (id TEXT PRIMARY KEY, notes TEXT)"))
            connection.execute(text("INSERT INTO programs VALUES ('existing', 'Keep me')"))
            with Operations.context(MigrationContext.configure(connection)):
                migration["upgrade"]()
            row = connection.execute(text("SELECT * FROM programs")).mappings().one()
            assert row["notes"] == "Keep me"
            assert row["typical_duration_min_minutes"] is None
            assert row["typical_duration_max_minutes"] is None
            with Operations.context(MigrationContext.configure(connection)):
                migration["downgrade"]()
            assert {c["name"] for c in inspect(connection).get_columns("programs")} == {
                "id",
                "notes",
            }
            assert connection.execute(text("SELECT notes FROM programs")).scalar_one() == "Keep me"
    finally:
        engine.dispose()
