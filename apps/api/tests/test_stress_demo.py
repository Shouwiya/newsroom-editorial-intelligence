from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.enums import Provenance
from app.models import Channel, Video, VideoStatisticSnapshot
from app.stress_demo import main, seed_stress

from .conftest import AppHarness


def test_stress_requires_empty_demo_and_marks_every_record(harness: AppHarness) -> None:
    with harness.session() as session:
        with pytest.raises(ValueError, match="DEMO_MODE"):
            seed_stress(session, harness.settings, 100)
        demo = harness.settings.model_copy(update={"demo_mode": True})
        with pytest.raises(ValueError, match="100 to"):
            seed_stress(session, demo, 99)
        seed_stress(session, demo, 100)
        assert session.scalar(select(func.count(Video.id))) == 100
        assert session.scalar(select(func.count(Channel.id))) == 5
        assert session.scalar(select(func.count(Video.id)).where(Video.synthetic.is_(False))) == 0
        assert (
            session.scalar(
                select(func.count(VideoStatisticSnapshot.id)).where(
                    VideoStatisticSnapshot.source != Provenance.DEMO
                )
            )
            == 0
        )
        with pytest.raises(ValueError, match="empty database"):
            seed_stress(session, demo, 100)
        assert session.scalar(select(func.count(Video.id))) == 100


def test_seed_cli_refuses_existing_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "existing.sqlite3"
    path.write_bytes(b"do-not-overwrite")
    monkeypatch.setattr("sys.argv", ["stress_demo", "--database", str(path)])
    with pytest.raises(FileExistsError):
        main()
    assert path.read_bytes() == b"do-not-overwrite"
