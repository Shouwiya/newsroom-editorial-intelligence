from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.ai_beta_web import beta_settings, prepare
from app.db import Database
from app.models import Channel, Organization, Transcript, Video
from app.services.beta_program_dataset import DATASET, seed_program_dataset, stored_program_report


def test_persisted_dataset_and_report_follow_stored_observations(tmp_path):
    root = tmp_path / "beta"
    prepare(root)
    db = Database(beta_settings(root).database_url)
    now = datetime(2026, 9, 16, 12, tzinfo=UTC)
    try:
        with db.session() as session, session.begin():
            org = session.scalars(select(Organization)).one()
            transcript_ids = list(session.scalars(select(Transcript.id).order_by(Transcript.id)))
            seed_program_dataset(session, org.id, now=now)
            count = session.scalar(select(func.count(Video.id)))
            assert count > 500
            seed_program_dataset(session, org.id, now=now + timedelta(days=1))
            assert session.scalar(select(func.count(Video.id))) == count
            assert (
                list(session.scalars(select(Transcript.id).order_by(Transcript.id)))
                == transcript_ids
            )
            report = stored_program_report(session, org.id)
            assert len(report["available_dates"]) >= 7
            evidence = [
                row
                for slot in report["slots"]
                for col in slot["columns"]
                for row in col["clips"] + col["full"] + col["review"]
            ]
            assert evidence
            target = next(
                row for row in evidence if row["included"] and row["classification"] == "clip"
            )
            stored_video = session.get(Video, target["id"])
            assert stored_video.source_audit["dataset"] == DATASET
            assert target["views"] == target["history"][-1]["views"]
            # Choose the exact observed point used by the report, not a future checkpoint.
            point = next(
                s
                for s in stored_video.snapshots
                if s.observed_at.replace(tzinfo=UTC).isoformat() == target["observed_at"]
            )
            point.view_count += 123
            session.flush()
            refreshed = stored_program_report(session, org.id)
            changed = next(
                row
                for slot in refreshed["slots"]
                for col in slot["columns"]
                for row in col["clips"]
                if row["id"] == target["id"]
            )
            assert changed["views"] == target["views"] + 123
            assert all(v.synthetic for v in session.scalars(select(Video)))
            simulated = [
                v
                for v in session.scalars(select(Video))
                if v.source_audit.get("dataset") == DATASET
            ]
            assert len({v.source_audit["curve"] for v in simulated}) == 4
            assert any(not v.snapshots for v in simulated)
            for video in simulated:
                assert video.published_at.replace(tzinfo=UTC) <= now
                points = sorted(video.snapshots, key=lambda s: s.observed_at)
                assert all(p.observed_at.replace(tzinfo=UTC) <= now for p in points)
                assert [p.view_count for p in points] == sorted(p.view_count for p in points)
            assert stored_program_report(session, "other")["slots"][0]["columns"] == []
    finally:
        db.engine.dispose()


def test_seed_rejects_real_channels_before_writing(tmp_path):
    root = tmp_path / "beta"
    prepare(root)
    db = Database(beta_settings(root).database_url)
    try:
        with db.session() as session, session.begin():
            org = session.scalars(select(Organization)).one()
            session.scalars(select(Channel)).first().synthetic = False
            session.flush()
            with pytest.raises(ValueError, match="synthetic"):
                seed_program_dataset(session, org.id, now=datetime.now(UTC))
            assert session.scalar(select(func.count(Video.id))) == 100
    finally:
        db.engine.dispose()
