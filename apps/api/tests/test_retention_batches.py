from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.enums import Provenance
from app.models import Channel, Video, VideoStatisticSnapshot
from app.services.retention import (
    PUBLIC_VIDEO_REDACTED_TITLE,
    _retention_rows,
    enforce_youtube_retention,
    purge_authorized_youtube_data,
)

from .conftest import AppHarness, create_organization
from .test_youtube_retention import _video


@pytest.mark.parametrize("revoke", [False, True])
def test_large_retention_scope_respects_sqlite_limit_and_tenant_boundary(
    harness: AppHarness, revoke: bool
) -> None:
    now = datetime(2026, 10, 28, tzinfo=UTC)
    old = now - timedelta(days=40)
    harness.settings.owned_statistics_retention_days = 30
    with harness.session() as session:
        owner = create_organization(session, slug="batch-owner")
        other = create_organization(session, slug="batch-other")
        channels = [
            Channel(
                organization_id=org.id,
                youtube_channel_id=f"UC{index:022d}",
                name="Public channel",
                provenance=Provenance.YOUTUBE_PUBLIC,
                first_seen_at=now,
                last_successfully_refreshed_at=now,
            )
            for index, org in enumerate([owner, other])
        ]
        session.add_all(channels)
        session.flush()
        # More than two batches and more than the enforced 999-variable ceiling.
        videos = [
            _video(
                channels[0] if index < 1201 else channels[1],
                youtube_id=f"v{index:010d}",
                title="Stored public metadata",
                observed_at=old,
            )
            for index in range(1202)
        ]
        session.add_all(videos)
        session.flush()
        for video in videos:
            for source, observed in [
                (Provenance.YOUTUBE_PUBLIC, old),
                (Provenance.YOUTUBE_PUBLIC, now),
                (Provenance.GNN_AUTHORIZED, old),
            ]:
                session.add(
                    VideoStatisticSnapshot(
                        video_id=video.id,
                        observed_at=observed,
                        observation_window_start=observed,
                        source=source,
                        view_count=10,
                    )
                )
        session.commit()
        owner_id, other_video_id = owner.id, videos[-1].id
        connection = session.connection().connection.driver_connection
        assert isinstance(connection, sqlite3.Connection)
        previous = connection.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 999)
        try:

            def run(dry_run: bool):
                if revoke:
                    return purge_authorized_youtube_data(
                        session,
                        harness.settings,
                        organization_id=owner_id,
                        now=now,
                        dry_run=dry_run,
                    )
                return enforce_youtube_retention(
                    session,
                    harness.settings,
                    organization_id=owner_id,
                    now=now,
                    dry_run=dry_run,
                )

            planned = run(True)
            assert session.scalar(select(func.count()).select_from(VideoStatisticSnapshot)) == 3606
            actual = run(False)
            session.flush()
            assert actual.affected_counts == planned.affected_counts
            assert actual.affected_counts["authorized_snapshots_deleted"] == 1201
            if not revoke:
                assert actual.affected_counts["public_video_snapshots_deleted"] == 1201
                assert actual.affected_counts["public_video_metadata_redacted"] == 1201
            assert (
                session.scalar(
                    select(func.count())
                    .select_from(VideoStatisticSnapshot)
                    .where(VideoStatisticSnapshot.video_id == other_video_id)
                )
                == 3
            )
            assert session.get(Video, other_video_id).title != PUBLIC_VIDEO_REDACTED_TITLE
            expected_remaining = 2405 if revoke else 1204
            assert (
                session.scalar(select(func.count()).select_from(VideoStatisticSnapshot))
                == expected_remaining
            )
            repeated = run(False)
            assert repeated.affected_counts["authorized_snapshots_deleted"] == 0
            # The caller still controls atomicity across all batches.
            session.rollback()
            assert session.scalar(select(func.count()).select_from(VideoStatisticSnapshot)) == 3606
        finally:
            connection.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, previous)


def test_batch_reader_deduplicates_ids_and_handles_empty_scope(harness: AppHarness) -> None:
    with harness.session() as session:
        org = create_organization(session)
        channel = Channel(
            organization_id=org.id, youtube_channel_id="UC0000000000000000000000", name="Test"
        )
        session.add(channel)
        session.flush()
        assert _retention_rows(session, Channel, Channel.id, []) == []
        assert _retention_rows(session, Channel, Channel.id, [channel.id] * 1201) == [channel]
