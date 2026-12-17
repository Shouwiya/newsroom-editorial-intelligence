from __future__ import annotations

import csv
import json
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from app import metadata_pilot as pilot
from app.upload_ml.features import Metadata

NOW = datetime(2026, 10, 29, 10, tzinfo=UTC)
CHANNEL_ID = "UC" + "a" * 22


def video(index=0, **changes):
    return {
        "id": f"v{index:010d}",
        "snippet": {
            "title": f"Khabar Hai discussion {index}",
            "publishedAt": (NOW - timedelta(days=2)).isoformat(),
        },
        "contentDetails": {"duration": "PT42M18S"},
        "statistics": {"viewCount": "0", "likeCount": None},
    } | changes


def ingest(tmp_path, rows=None, **changes):
    source = tmp_path / "source.json"
    source.write_text(json.dumps({"items": rows or [video()]}), encoding="utf-8")
    return pilot.import_export(
        tmp_path / "pilot",
        source,
        **(
            {
                "channel": "GNN",
                "channel_id": CHANNEL_ID,
                "observed_at": NOW,
                "source": "youtube_api",
                "now": NOW,
            }
            | changes
        ),
    )


def contents(tmp_path):
    with pilot.pilot_connection(tmp_path / "pilot") as db:
        return [dict(r) for r in db.execute("SELECT * FROM metadata ORDER BY video_id")]


def test_allowlist_export_reference_names_and_blank_labels(tmp_path):
    ingest(tmp_path, [video(ground_truth="clip", classification="full_program")])
    before = contents(tmp_path)
    assert before[0]["duration_seconds"] == 2538
    assert before[0]["view_count"] == 0
    assert before[0]["like_count"] is None
    out = tmp_path / "export"
    assert pilot.export_pilot(tmp_path / "pilot", out, now=NOW)["exported"] == 1
    records = json.loads((out / "metadata.json").read_text())
    features = Metadata.model_validate(records[0]["metadata"])
    assert [p.name for p in features.programs] == ["Khabar Hai", "LWDSM", "News Edge"]
    assert all(p.slot_minutes is None for p in features.programs)
    assert features.playlist == "missing"
    assert features.channel == CHANNEL_ID
    assert "ground_truth" not in (out / "metadata.json").read_text()
    assert "classification" not in (out / "metadata.json").read_text()
    with (out / "labels-to-review.csv").open(encoding="utf-8-sig", newline="") as stream:
        labels = list(csv.DictReader(stream))
    assert labels[0]["confirmed_label"] == ""
    assert labels[0]["confirmed_program"] == ""
    assert labels[0]["episode_date"] == ""
    assert len(json.loads((out / "manifest.json").read_text())["programs"]) == 5
    with pytest.raises(FileExistsError):
        pilot.export_pilot(tmp_path / "pilot", out, now=NOW)
    assert contents(tmp_path) == before


def test_missing_evidence_not_fabricated_and_csv_formula_guard(tmp_path):
    ingest(
        tmp_path,
        [
            video(
                id="-0000000001",
                snippet={"title": "=1+1", "publishedAt": None},
                contentDetails={},
                statistics={},
            )
        ],
    )
    row = contents(tmp_path)[0]
    assert row["title"] == "=1+1"
    assert row["published_at"] is None and row["duration_seconds"] is None
    assert row["view_count"] is None
    out = tmp_path / "export"
    result = pilot.export_pilot(tmp_path / "pilot", out, now=NOW)
    assert result["feature_records"] == 0
    with (out / "videos.csv").open(encoding="utf-8-sig", newline="") as stream:
        csv_row = list(csv.DictReader(stream))[0]
        assert csv_row["title"] == "'=1+1"
        assert csv_row["video_id"] == "'-0000000001"
    with (out / "labels-to-review.csv").open(encoding="utf-8-sig", newline="") as stream:
        assert list(csv.DictReader(stream))[0]["video_id"] == "'-0000000001"


def test_duplicate_idempotence_newer_observations_and_atomic_conflicts(tmp_path):
    assert ingest(tmp_path, [video(), video()])["new"] == 1
    assert ingest(tmp_path)["new"] == 0
    later = NOW + timedelta(hours=1)
    ingest(tmp_path, [video(statistics={"viewCount": "20"})], observed_at=later, now=later)
    before = contents(tmp_path)
    for rows, options in [
        ([video()], {}),  # Older observation cannot replace newer data.
        ([video(statistics={"viewCount": "21"})], {"observed_at": later, "now": later}),
        ([video(1), video(snippet={"title": "Wrong channel", "channelId": "UC" + "b" * 22})], {}),
        ([video()], {"channel": "Geo", "channel_id": "UC" + "b" * 22}),
    ]:
        with pytest.raises(ValueError):
            ingest(tmp_path, rows, **options)
        assert contents(tmp_path) == before


def test_bounded_pilot_under_real_999_sqlite_parameter_limit(tmp_path, monkeypatch):
    original = sqlite3.connect

    def limited(*args, **kwargs):
        db = original(*args, **kwargs)
        db.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 999)
        return db

    monkeypatch.setattr(pilot.sqlite3, "connect", limited)
    for ci, channel in enumerate(pilot.CHANNELS):
        result = ingest(
            tmp_path,
            [video(ci * 500 + i) for i in range(500)],
            channel=channel,
            channel_id="UC" + str(ci) * 22,
        )
        assert result["total"] == (ci + 1) * 500
    assert len(contents(tmp_path)) == 2500
    with pytest.raises(ValueError, match="cap"):
        ingest(tmp_path, [video(9999)], channel_id="UC" + "0" * 22)
    assert len(contents(tmp_path)) == 2500
    out = tmp_path / "export"
    assert pilot.export_pilot(tmp_path / "pilot", out, now=NOW)["exported"] == 2500
    with (out / "videos.csv").open(encoding="utf-8-sig", newline="") as stream:
        assert len(list(csv.DictReader(stream))) == 2500


def test_rolls_back_when_a_later_write_batch_fails(tmp_path, monkeypatch):
    ingest(tmp_path)
    monkeypatch.setattr(pilot, "SQL_BATCH_SIZE", 2)
    with pilot.pilot_connection(tmp_path / "pilot") as db, db:
        db.execute(
            "CREATE TRIGGER test_abort BEFORE INSERT ON metadata "
            "WHEN NEW.video_id = 'v0000000003' BEGIN SELECT RAISE(ABORT, 'test'); END"
        )
    before = contents(tmp_path)
    with pytest.raises(sqlite3.IntegrityError):
        ingest(tmp_path, [video(i) for i in range(1, 4)])
    assert contents(tmp_path) == before


@pytest.mark.parametrize(
    "changes",
    [
        {"source": "ytdlp"},
        {"channel": "Other"},
        {"channel_id": "not-a-channel"},
        {"observed_at": NOW - timedelta(days=30)},
        {"observed_at": NOW + timedelta(seconds=1)},
        {"observed_at": NOW.replace(tzinfo=None)},
    ],
)
def test_rejects_source_scope_and_timestamp_errors_before_creating_database(tmp_path, changes):
    with pytest.raises(ValueError):
        ingest(tmp_path, **changes)
    assert not (tmp_path / "pilot").exists()


@pytest.mark.parametrize(
    "item",
    [
        video(id="bad"),
        video(snippet={"title": " "}),
        video(snippet={"title": "Title", "publishedAt": "2026-10-28"}),
        video(contentDetails={"duration": "invalid"}),
        video(statistics={"viewCount": -1}),
        video(statistics={"viewCount": True}),
    ],
)
def test_rejects_invalid_records_before_writing(tmp_path, item):
    with pytest.raises(ValueError):
        ingest(tmp_path, [item])
    assert not (tmp_path / "pilot").exists()


def test_refuses_existing_unmarked_or_application_database(tmp_path):
    root = tmp_path / "pilot"
    root.mkdir()
    existing = root / "metadata-pilot.sqlite3"
    with sqlite3.connect(existing) as db:
        db.execute("CREATE TABLE protected (value TEXT)")
        db.execute("INSERT INTO protected VALUES ('unchanged')")
    before = existing.read_bytes()
    with pytest.raises(ValueError, match="marked"):
        ingest(tmp_path)
    (root / "METADATA_PILOT_ONLY").write_text(pilot.MARKER)
    with pytest.raises(ValueError, match="Not a metadata pilot database"):
        ingest(tmp_path)
    assert existing.read_bytes() == before


def test_expired_metadata_cannot_be_exported(tmp_path):
    ingest(tmp_path)
    with pytest.raises(ValueError, match="No unexpired"):
        pilot.export_pilot(tmp_path / "pilot", tmp_path / "export", now=NOW + timedelta(days=30))
    assert contents(tmp_path) == []
    assert not (tmp_path / "export").exists()


def test_rejects_oversized_sources_without_partial_import(tmp_path):
    with pytest.raises(ValueError, match="500 items"):
        ingest(tmp_path, [video(i) for i in range(501)])
    assert not (tmp_path / "pilot").exists()


def test_database_url_is_ignored_and_no_labels_are_read(tmp_path, monkeypatch):
    protected = tmp_path / "permanent.sqlite3"
    with sqlite3.connect(protected) as db:
        db.execute("CREATE TABLE protected (value TEXT)")
        db.execute("INSERT INTO protected VALUES ('unchanged')")
    before = protected.read_bytes()
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{protected.as_posix()}")
    ingest(tmp_path)
    output = tmp_path / "export"
    pilot.export_pilot(tmp_path / "pilot", output, now=NOW)
    # A completed labeling sheet is neither a feature source nor an import input.
    (output / "labels-to-review.csv").write_text("not readable as metadata")
    pilot.export_pilot(tmp_path / "pilot", tmp_path / "second-export", now=NOW)
    assert (output / "metadata.json").read_bytes() == (
        tmp_path / "second-export" / "metadata.json"
    ).read_bytes()
    assert protected.read_bytes() == before


def test_cli_requires_source_and_observation_time_and_exports(tmp_path, monkeypatch, capsys):
    ingest(tmp_path)
    monkeypatch.setattr(
        "sys.argv",
        ["pilot", "--root", str(tmp_path / "pilot"), "export", str(tmp_path / "cli-export")],
    )
    # CLI uses actual time. Keep fixture timestamps relative instead of freezing the PC clock.
    with pilot.pilot_connection(tmp_path / "pilot") as db, db:
        db.execute("UPDATE metadata SET observed_at = ?", (datetime.now(UTC).isoformat(),))
    pilot.main()
    assert json.loads(capsys.readouterr().out)["exported"] == 1
    monkeypatch.setattr("sys.argv", ["pilot", "import", "source.json", "--channel", "GNN"])
    with pytest.raises(SystemExit) as error:
        pilot.main()
    assert error.value.code == 2
