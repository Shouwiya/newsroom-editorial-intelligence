from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.ai_beta_web import beta_settings, prepare
from app.db import Database
from app.models import Video, VideoStatisticSnapshot
from app.refresh_beta_dates import refresh


def test_refresh_is_backed_up_and_preserves_observation_spacing(tmp_path):
    root = tmp_path / "beta"
    prepare(root)
    database = Database(beta_settings(root).database_url)
    try:
        with database.session() as db:
            videos = list(db.scalars(select(Video)))
            before = {v.id: v.published_at for v in videos}
            snapshots = {
                s.id: (s.observed_at, s.view_count)
                for s in db.scalars(select(VideoStatisticSnapshot))
            }
        target = datetime.now(UTC) + timedelta(days=35)
        result = refresh(root, target)
        assert result["videos_shifted"] == 100
        assert list(root.glob("before-date-refresh-*.sqlite3"))
        with database.session() as db:
            for v in db.scalars(select(Video)):
                assert v.published_at - before[v.id] == timedelta(days=35)
                assert v.source_audit["demo_date_shift_days"] == 35
            for s in db.scalars(select(VideoStatisticSnapshot)):
                assert s.observed_at - snapshots[s.id][0] == timedelta(days=35)
                assert s.view_count == snapshots[s.id][1]
        assert refresh(root, target)["videos_shifted"] == 0
    finally:
        database.engine.dispose()


def test_refuses_unmarked_or_real_records(tmp_path):
    root = tmp_path / "beta"
    with pytest.raises(ValueError, match="BETA_ONLY"):
        refresh(root, datetime.now(UTC))
    prepare(root)
    database = Database(beta_settings(root).database_url)
    try:
        with database.session() as db, db.begin():
            db.scalar(select(Video)).synthetic = False
        with pytest.raises(ValueError, match="real data"):
            refresh(root, datetime.now(UTC))
        assert not list(root.glob("before-date-refresh-*.sqlite3"))
    finally:
        database.engine.dispose()
