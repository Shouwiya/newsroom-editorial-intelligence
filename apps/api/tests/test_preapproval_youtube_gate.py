from __future__ import annotations

import csv
from datetime import UTC, datetime, timedelta
from io import StringIO

from sqlalchemy import func, select

from app.config import Settings
from app.enums import EventState, EventTypeSource, JobStatus, Provenance, Role, VideoType
from app.models import (
    Alert,
    Channel,
    CollectionJob,
    DerivedVideoMetric,
    ReviewItem,
    Video,
    VideoProgramMatch,
    VideoTopic,
    VideoUploadClassification,
)
from app.providers.base import ChannelData, CollectionBatch, VideoData
from app.services.collection import _apply_batch, due_public_video_refresh_ids
from app.services.reports import generate_report, report_csv

from .conftest import AppHarness, create_organization, create_user, login


def test_external_approval_gate_defaults_false_and_internal_controls_cannot_enable_it() -> None:
    defaults = Settings(_env_file=None, environment="test", redis_url="")
    assert defaults.youtube_derived_analytics_external_approval is False
    assert defaults.live_youtube_derivation_permitted is False

    internal_only = Settings(
        _env_file=None,
        environment="test",
        redis_url="",
        advanced_derived_metrics=True,
        policy_amendment_accepted_at=datetime.now(UTC),
    )
    assert internal_only.live_youtube_derivation_permitted is False


def test_preapproval_collection_and_all_read_paths_remain_raw_only(
    harness: AppHarness,
    monkeypatch,
) -> None:
    now = datetime.now(UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="preapproval-raw-only")
        create_user(
            session,
            organization,
            email="preapproval-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_PREAPPROVAL_RAW",
            name="Raw Public Channel",
            uploads_playlist_id="UU_PREAPPROVAL_RAW",
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.flush()
        job = CollectionJob(
            organization_id=organization.id,
            channel_id=channel.id,
            job_type="collect_channel",
            idempotency_key="preapproval-raw-only",
            status=JobStatus.RUNNING,
            correlation_id="preapproval-test",
        )
        session.add(job)
        session.flush()

        def forbidden(*_args, **_kwargs):
            raise AssertionError("derived collection operation ran before approval")

        monkeypatch.setattr("app.services.collection.apply_automatic_match", forbidden)
        monkeypatch.setattr("app.services.collection.apply_automatic_classification", forbidden)

        batch = CollectionBatch(
            provider_name="youtube_official",
            provenance=Provenance.YOUTUBE_PUBLIC,
            channel=ChannelData(
                youtube_channel_id=channel.youtube_channel_id,
                name=channel.name,
                uploads_playlist_id=channel.uploads_playlist_id,
                observed_at=now,
                subscriber_count=1_000,
                total_view_count=50_000,
                total_video_count=100,
            ),
            videos=[
                VideoData(
                    youtube_video_id="raw-lifecycle-video",
                    title="Raw searchable headline",
                    description="Raw YouTube description",
                    published_at=now - timedelta(hours=2),
                    observed_at=now,
                    view_count=1_200,
                    like_count=45,
                    comment_count=9,
                    duration_seconds=600,
                    tags=["news"],
                    video_type=VideoType.SHORT,
                    live_status="live",
                    event_state=EventState.IN_PROGRESS,
                    event_type_source=EventTypeSource.INFERRED,
                    raw_audit={
                        "collector": "test",
                        "youtube_lifecycle": {
                            "live_broadcast_content": "live",
                            "actualStartTime": (now - timedelta(minutes=30)).isoformat(),
                        },
                    },
                )
            ],
            next_cursor="video:raw-lifecycle-video",
            collected_at=now,
        )
        created, updated, snapshots = _apply_batch(
            session,
            settings=harness.settings,
            channel=channel,
            batch=batch,
            job=job,
        )
        session.commit()
        organization_id = organization.id
        assert (created, updated, snapshots) == (1, 0, 1)
        video = session.scalar(select(Video).where(Video.youtube_video_id == "raw-lifecycle-video"))
        assert video is not None
        video_id = video.id
        assert video.video_type == VideoType.STANDARD
        assert video.event_type_source == EventTypeSource.UNCONFIRMED
        assert video.event_type_established_at is None
        assert "format_classification" not in video.source_audit
        assert (
            due_public_video_refresh_ids(
                session,
                settings=harness.settings,
                channel=channel,
                now=now,
            )
            == []
        )
        for model in (
            VideoProgramMatch,
            VideoUploadClassification,
            VideoTopic,
            DerivedVideoMetric,
            Alert,
            ReviewItem,
        ):
            assert session.scalar(select(func.count()).select_from(model)) == 0

    csrf = login(harness.client, "preapproval-admin@example.test")
    response = harness.client.get("/api/videos", params={"q": "Raw searchable"})
    assert response.status_code == 200, response.text
    item = response.json()["items"][0]
    assert "sort_capabilities" not in response.json()
    assert item["id"] == video_id
    assert item["views"] == 1_200
    assert item["likes"] == 45
    assert item["comments"] == 9
    assert item["event_state"] == "in_progress"
    assert item["youtube_lifecycle"]["live_broadcast_content"] == "live"
    prohibited = {
        "format",
        "event_type",
        "event_type_source",
        "event_type_review_required",
        "topic",
        "topic_id",
        "recent_velocity",
        "acceleration",
        "relative_performance",
        "performance_percentile",
        "momentum",
        "comparables",
        "topic_context",
        "title_analysis",
        "thumbnail_analysis",
        "performance_explanation",
        "model_explanation",
        "recommendation_opportunities",
    }
    assert prohibited.isdisjoint(item)
    detail = harness.client.get(f"/api/videos/{video_id}")
    assert detail.status_code == 200, detail.text
    assert prohibited.isdisjoint(detail.json())

    for parameter, value in (
        ("format", "short"),
        ("event_type", "livestream"),
        ("event_type_source", "inferred"),
        ("topic", "news"),
        ("momentum", "breakout"),
    ):
        blocked = harness.client.get("/api/videos", params={parameter: value})
        assert blocked.status_code == 409, (parameter, blocked.text)

    exported = harness.client.get("/api/videos/export.csv")
    assert exported.status_code == 200, exported.text
    headers = next(csv.reader(StringIO(exported.text)))
    assert "views" in headers
    assert "live_broadcast_content" in headers
    assert prohibited.isdisjoint(headers)

    candidates = harness.client.get("/api/programs/candidates")
    assert candidates.status_code == 409, candidates.text
    synced = harness.client.post(
        "/api/review-items/sync",
        headers={"X-CSRF-Token": csrf},
    )
    assert synced.status_code == 409, synced.text
    with harness.session() as session:
        assert session.scalar(select(func.count()).select_from(ReviewItem)) == 0

        report = generate_report(
            session,
            settings=harness.settings,
            organization_id=organization_id,
            report_type="daily",
        )
        session.commit()
        assert report.content["report_mode"] == "pre_approval_raw_only"
        assert report.content["methodology"]["requires_live_youtube_policy"] is False
        assert "program_groups" not in report.content
        assert "competitor_scoreboard" not in report.content
        assert "top_videos" not in report.content
        raw_row = report.content["video_table"][0]
        assert raw_row["current_views"] == 1_200
        assert raw_row["live_broadcast_content"] == "live"
        assert prohibited.isdisjoint(raw_row)
        report_export = report_csv(report, session=session, settings=harness.settings)
        report_headers = next(csv.reader(StringIO(report_export)))
        assert "current_views" in report_headers
        assert "live_broadcast_content" in report_headers
        assert prohibited.isdisjoint(report_headers)


def test_preapproval_derived_only_routes_fail_closed(harness: AppHarness) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="preapproval-routes")
        create_user(
            session,
            organization,
            email="preapproval-viewer@example.test",
            role=Role.VIEWER,
        )
        session.commit()
    login(harness.client, "preapproval-viewer@example.test")

    for path in (
        "/api/topics",
        "/api/recommendations",
        "/api/alerts",
        "/api/review-items",
        "/api/models",
    ):
        response = harness.client.get(path)
        assert response.status_code == 409, (path, response.text)
        assert response.json()["error"]["code"] == "youtube_derived_analytics_not_approved"
