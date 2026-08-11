from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from app.enums import FreshnessStatus, MomentumStatus, Provenance, Role
from app.local_worker import run_local_worker_cycle
from app.models import (
    Channel,
    ChannelStatisticSnapshot,
    DerivedVideoMetric,
    EditorialNote,
    Program,
    Report,
    ReviewItem,
    ServiceHeartbeat,
    ThumbnailAnalysis,
    Topic,
    Video,
    VideoPlaylistMembership,
    VideoProgramMatch,
    VideoStatisticSnapshot,
    VideoTopic,
    VideoUploadClassification,
)
from app.schemas import ManualImportRow
from app.services.collection import import_manual_rows
from app.services.retention import (
    PUBLIC_CHANNEL_REDACTED_NAME,
    PUBLIC_VIDEO_REDACTED_TITLE,
    YouTubeDataClass,
    classify_video_data,
    enforce_youtube_retention,
)

from .conftest import AppHarness, create_organization, create_user


def _video(
    channel: Channel,
    *,
    youtube_id: str,
    title: str,
    observed_at: datetime,
    provenance: Provenance = Provenance.YOUTUBE_PUBLIC,
    source_audit: dict[str, object] | None = None,
) -> Video:
    return Video(
        channel_id=channel.id,
        youtube_video_id=youtube_id,
        title=title,
        description=f"{title} description",
        tags=["copied-tag"],
        published_at=observed_at - timedelta(days=10),
        duration_seconds=120,
        thumbnails={"default": {"url": "https://example.test/thumb.jpg"}},
        last_metadata_refresh_at=observed_at,
        metadata_hash=youtube_id[0] * 64,
        source_audit=source_audit or {"youtube_lifecycle": {"live_broadcast_content": "none"}},
        provenance=provenance,
    )


def test_retention_dry_run_and_execution_cover_public_copies_but_preserve_user_data(
    harness: AppHarness,
) -> None:
    now = datetime(2026, 8, 11, 12, tzinfo=UTC)
    old = now - timedelta(days=8)
    recent = now - timedelta(days=2)
    harness.settings.metadata_retention_days = 5
    harness.settings.public_statistics_retention_days = 5
    assert harness.settings.youtube_derived_analytics_external_approval is False

    with harness.session() as session:
        organization = create_organization(session, slug="complete-retention")
        editor = create_user(
            session,
            organization,
            email="retention-editor@example.test",
            role=Role.EDITOR,
        )
        stale_channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC1234567890123456789012",
            name="Copied stale channel name",
            uploads_playlist_id="UU1234567890123456789012",
            collector_cursor="copied-page-token",
            handle="@copied",
            last_successfully_refreshed_at=old,
            freshness_status=FreshnessStatus.FRESH,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        fresh_channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="FRESH_PUBLIC_CHANNEL",
            name="Fresh public channel",
            last_successfully_refreshed_at=recent,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        manual_channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="NEWSROOM_ONLY_CHANNEL",
            name="Independent newsroom channel",
            last_successfully_refreshed_at=old,
            provenance=Provenance.MANUAL,
        )
        session.add_all([stale_channel, fresh_channel, manual_channel])
        session.flush()
        stale_video = _video(
            stale_channel,
            youtube_id="AbCdEfGhI12",
            title="Old copied video",
            observed_at=old,
        )
        fresh_video = _video(
            fresh_channel,
            youtube_id="fresh-video",
            title="Fresh copied video",
            observed_at=recent,
        )
        newsroom_video = _video(
            manual_channel,
            youtube_id="newsroom-record",
            title="Independent rundown note",
            observed_at=old,
            provenance=Provenance.MANUAL,
            source_audit={"independent_newsroom_data": True},
        )
        session.add_all([stale_video, fresh_video, newsroom_video])
        session.flush()
        program = Program(
            organization_id=organization.id,
            channel_id=stale_channel.id,
            canonical_name="Manually maintained program",
            normalized_name="manually maintained program",
        )
        session.add(program)
        session.flush()
        old_window = old.replace(second=0, microsecond=0)
        recent_window = recent.replace(second=0, microsecond=0)
        session.add_all(
            [
                VideoStatisticSnapshot(
                    video_id=stale_video.id,
                    observed_at=old,
                    observation_window_start=old_window,
                    view_count=10,
                    source=Provenance.YOUTUBE_PUBLIC,
                ),
                VideoStatisticSnapshot(
                    video_id=fresh_video.id,
                    observed_at=recent,
                    observation_window_start=recent_window,
                    view_count=20,
                    source=Provenance.YOUTUBE_PUBLIC,
                ),
                VideoStatisticSnapshot(
                    video_id=newsroom_video.id,
                    observed_at=old,
                    observation_window_start=old_window,
                    view_count=30,
                    source=Provenance.MANUAL,
                ),
                ChannelStatisticSnapshot(
                    channel_id=stale_channel.id,
                    observed_at=old,
                    observation_window_start=old_window,
                    subscriber_count=100,
                    source=Provenance.YOUTUBE_PUBLIC,
                ),
                VideoPlaylistMembership(
                    video_id=stale_video.id,
                    playlist_id="PL_COPIED",
                    source="youtube_api",
                    observed_at=old,
                ),
                VideoProgramMatch(
                    video_id=stale_video.id,
                    program_id=program.id,
                    method="exact_alias",
                    confidence=1,
                    evidence={"title": "Old copied video"},
                    review_status="auto_accepted",
                    matched_at=old,
                ),
                VideoUploadClassification(
                    video_id=stale_video.id,
                    program_id=program.id,
                    classification="clip_chunk",
                    method="approved_title_rule",
                    confidence=1,
                    evidence={"title": "Old copied video"},
                    review_status="auto_accepted",
                    classified_at=old,
                ),
                ThumbnailAnalysis(
                    video_id=stale_video.id,
                    image_hash="a" * 64,
                    model_version="legacy-v1",
                    processed_at=old,
                ),
                DerivedVideoMetric(
                    video_id=stale_video.id,
                    calculated_at=old,
                    video_age_hours=10,
                    lifetime_views_per_hour=1,
                    momentum_status=MomentumStatus.STABLE,
                    confidence="low",
                ),
            ]
        )
        topic = Topic(organization_id=organization.id, canonical_label="copied tag")
        session.add(topic)
        session.flush()
        session.add(
            VideoTopic(
                video_id=stale_video.id,
                topic_id=topic.id,
                confidence=1,
                detection_method="provider_tag_exact",
                tag_origin="gnn_derived",
            )
        )
        session.add(
            ReviewItem(
                organization_id=organization.id,
                item_type="classification_review",
                source_key="retention:auto-review",
                source="deterministic_evidence",
                channel_id=stale_channel.id,
                video_id=stale_video.id,
                evidence={"title": "Old copied video"},
                suggested_action="Review copied evidence.",
            )
        )
        note = EditorialNote(
            organization_id=organization.id,
            object_type="video",
            object_id=stale_video.id,
            author_user_id=editor.id,
            note="Independent editor note must remain.",
        )
        session.add(note)
        session.commit()
        ids = {
            "organization": organization.id,
            "stale_channel": stale_channel.id,
            "stale_video": stale_video.id,
            "fresh_video": fresh_video.id,
            "newsroom_video": newsroom_video.id,
            "program": program.id,
            "note": note.id,
        }

    with harness.session() as session:
        plan = enforce_youtube_retention(
            session,
            harness.settings,
            now=now,
            dry_run=True,
            organization_id=ids["organization"],
        )
        assert plan.affected_counts["public_snapshots_deleted"] == 2
        assert plan.affected_counts["public_metadata_redacted"] == 2
        session.rollback()
    with harness.session() as session:
        assert session.get(Video, ids["stale_video"]).title == "Old copied video"  # type: ignore[union-attr]

    with harness.session() as session:
        result = enforce_youtube_retention(
            session,
            harness.settings,
            now=now,
            dry_run=False,
            organization_id=ids["organization"],
        )
        session.commit()
        assert result.affected_counts["automatic_review_items_deleted"] == 1

    with harness.session() as session:
        loaded_stale_video = session.get(Video, ids["stale_video"])
        loaded_fresh_video = session.get(Video, ids["fresh_video"])
        loaded_newsroom_video = session.get(Video, ids["newsroom_video"])
        loaded_stale_channel = session.get(Channel, ids["stale_channel"])
        assert (
            loaded_stale_video is not None
            and loaded_stale_video.title == PUBLIC_VIDEO_REDACTED_TITLE
        )
        assert loaded_stale_video.description == ""
        assert loaded_stale_video.duration_seconds is None
        assert loaded_stale_video.source_audit["retention_action"] == "public_metadata_redacted"
        assert loaded_fresh_video is not None and loaded_fresh_video.title == "Fresh copied video"
        assert (
            loaded_newsroom_video is not None
            and loaded_newsroom_video.title == "Independent rundown note"
        )
        assert classify_video_data(loaded_newsroom_video) == YouTubeDataClass.INDEPENDENT_USER
        assert (
            loaded_stale_channel is not None
            and loaded_stale_channel.name == PUBLIC_CHANNEL_REDACTED_NAME
        )
        assert loaded_stale_channel.uploads_playlist_id is None
        assert loaded_stale_channel.collector_cursor is None
        assert session.get(Program, ids["program"]) is not None
        assert session.get(EditorialNote, ids["note"]) is not None
        assert (
            session.scalar(
                select(VideoStatisticSnapshot).where(
                    VideoStatisticSnapshot.video_id == ids["stale_video"]
                )
            )
            is None
        )
        assert (
            session.scalar(
                select(VideoStatisticSnapshot).where(
                    VideoStatisticSnapshot.video_id == ids["fresh_video"]
                )
            )
            is not None
        )
        assert (
            session.scalar(
                select(VideoStatisticSnapshot).where(
                    VideoStatisticSnapshot.video_id == ids["newsroom_video"]
                )
            )
            is not None
        )
        assert (
            session.scalar(
                select(VideoPlaylistMembership).where(
                    VideoPlaylistMembership.video_id == ids["stale_video"]
                )
            )
            is None
        )
        assert (
            session.scalar(
                select(VideoProgramMatch).where(VideoProgramMatch.video_id == ids["stale_video"])
            )
            is None
        )
        assert (
            session.scalar(
                select(VideoUploadClassification).where(
                    VideoUploadClassification.video_id == ids["stale_video"]
                )
            )
            is None
        )


def test_manual_imported_youtube_rows_inherit_public_retention(harness: AppHarness) -> None:
    now = datetime(2026, 8, 11, 13, tzinfo=UTC)
    old = now - timedelta(days=31)
    with harness.session() as session:
        organization = create_organization(session, slug="manual-import-retention")
        session.commit()
        asyncio.run(
            import_manual_rows(
                session,
                settings=harness.settings,
                organization_id=organization.id,
                rows=[
                    ManualImportRow(
                        youtube_video_id="manual-import-video",
                        channel_youtube_id="manual-import-channel",
                        channel_name="Copied import channel",
                        title="Copied import title",
                        published_at=old,
                        view_count=100,
                    )
                ],
                idempotency_key="manual-import-retention-key",
                correlation_id="manual-import-retention-correlation",
            )
        )
        video = session.scalar(select(Video))
        channel = session.scalar(select(Channel))
        snapshot = session.scalar(select(VideoStatisticSnapshot))
        assert video is not None and channel is not None and snapshot is not None
        assert video.source_audit["retention_data_class"] == "public_youtube_api_copy"
        assert classify_video_data(video) == YouTubeDataClass.PUBLIC_API
        video.last_metadata_refresh_at = old
        video.first_discovered_at = old
        channel.last_successfully_refreshed_at = old
        channel.first_seen_at = old
        snapshot.observed_at = old
        snapshot.observation_window_start = old.replace(second=0, microsecond=0)
        session.commit()
        organization_id = organization.id
        video_id = video.id

    with harness.session() as session:
        enforce_youtube_retention(
            session,
            harness.settings,
            now=now,
            dry_run=False,
            organization_id=organization_id,
        )
        session.commit()
    with harness.session() as session:
        video = session.get(Video, video_id)
        assert video is not None and video.title == PUBLIC_VIDEO_REDACTED_TITLE
        assert (
            session.scalar(
                select(VideoStatisticSnapshot).where(VideoStatisticSnapshot.video_id == video_id)
            )
            is None
        )


def test_stale_report_database_and_filesystem_copies_are_redacted(
    harness: AppHarness,
    tmp_path: Path,
) -> None:
    now = datetime(2026, 8, 11, 14, tzinfo=UTC)
    report_root = tmp_path / "reports"
    settings = harness.settings.model_copy(update={"report_storage_path": str(report_root)})
    with harness.session() as session:
        organization = create_organization(session, slug="report-retention")
        report = Report(
            organization_id=organization.id,
            report_type="daily",
            coverage_start=now - timedelta(days=40),
            coverage_end=now - timedelta(days=39),
            generated_at=now - timedelta(days=35),
            html_content="<html>Old copied YouTube title</html>",
            content={
                "video_table": [
                    {
                        "youtube_video_id": "AbCdEfGhI12",
                        "title": "Old copied YouTube title",
                        "provenance": Provenance.YOUTUBE_PUBLIC.value,
                        "collection_timestamp": (now - timedelta(days=35)).isoformat(),
                    }
                ]
            },
            data_freshness={"oldest_channel_refresh": (now - timedelta(days=35)).isoformat()},
        )
        session.add(report)
        session.flush()
        report_dir = report_root / organization.id / report.id
        report_dir.mkdir(parents=True)
        html_path = report_dir / "report.html"
        csv_path = report_dir / "evidence.csv"
        html_path.write_text(report.html_content, encoding="utf-8")
        csv_path.write_text("title\nOld copied YouTube title\n", encoding="utf-8")
        report.html_location = str(html_path)
        report.content = {
            **report.content,
            "artifacts": {
                "html": str(html_path),
                "csv": str(csv_path),
                "storage": "local_filesystem",
            },
        }
        session.commit()
        report_id = report.id
        organization_id = organization.id

    with harness.session() as session:
        result = enforce_youtube_retention(
            session,
            settings,
            now=now,
            dry_run=False,
            organization_id=organization_id,
        )
        session.commit()
        assert result.affected_counts["reports_redacted"] == 1
        assert result.affected_counts["artifact_files_deleted"] == 2
        assert result.affected_counts.get("artifact_files_unmanaged", 0) == 0
    assert not html_path.exists()
    assert not csv_path.exists()
    with harness.session() as session:
        loaded_report = session.get(Report, report_id)
        assert loaded_report is not None
        assert loaded_report.content["retention"]["status"] == "redacted"
        assert "Old copied YouTube title" not in loaded_report.html_content
        assert loaded_report.html_location is None


def test_database_backed_scheduler_runs_retention_without_celery(harness: AppHarness) -> None:
    now = datetime(2026, 8, 11, 15, tzinfo=UTC)
    old = now - timedelta(days=31)
    with harness.session() as session:
        organization = create_organization(session, slug="local-retention-scheduler")
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="LOCAL_RETENTION_CHANNEL",
            name="Old scheduler channel",
            is_active=False,
            last_successfully_refreshed_at=old,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.flush()
        video = _video(
            channel,
            youtube_id="local-video",
            title="Old scheduler video",
            observed_at=old,
        )
        session.add(video)
        session.commit()
        video_id = video.id

    result = run_local_worker_cycle(
        harness.database,
        settings=harness.settings,
        owner_token="local-retention-worker",
        with_scheduler=True,
        max_jobs=1,
        now=now,
    )
    retention_result = result["retention"]
    assert isinstance(retention_result, dict)
    assert retention_result["status"] == "executed"
    with harness.session() as session:
        loaded_video = session.get(Video, video_id)
        assert loaded_video is not None and loaded_video.title == PUBLIC_VIDEO_REDACTED_TITLE
        heartbeat = session.get(ServiceHeartbeat, "retention")
        assert heartbeat is not None
        assert heartbeat.details["mode"] == "database-worker-retention"
