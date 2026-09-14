import sqlite3

import pytest

from app.ai_beta import corpus_organization


def test_demo_owner_read_is_read_only(tmp_path):
    path = tmp_path / "corpus.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE organizations (id TEXT)")
        connection.execute("INSERT INTO organizations VALUES ('synthetic-a')")
    before = path.read_bytes()
    assert corpus_organization(path) == "synthetic-a"
    assert path.read_bytes() == before
    with sqlite3.connect(path) as connection:
        connection.execute("INSERT INTO organizations VALUES ('synthetic-b')")
    with pytest.raises(ValueError, match="exactly one"):
        corpus_organization(path)


def test_demo_missing_database_is_not_created(tmp_path):
    path = tmp_path / "absent.sqlite3"
    with pytest.raises(sqlite3.OperationalError):
        corpus_organization(path)
    assert not path.exists()
