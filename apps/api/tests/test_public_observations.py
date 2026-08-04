from __future__ import annotations

import csv
from datetime import UTC, datetime, timedelta
from io import StringIO

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import (
    ChannelKind,
    FreshnessStatus,
    JobStatus,
    PriorityTier,
    Provenance,
    Role,
    VideoType,
)
from app.models import (
    Channel,
    ChannelStatisticSnapshot,
    CollectionJob,
    Video,
    VideoStatisticSnapshot,
)

from .conftest import AppHarness, create_organization, create_user, login


def _add_snapshot(
    session: Session,
    *,
    video: Video,
    observed_at: datetime,
    views: int | None,
    likes: int | None,
    comments: int | None,
    validity_status: str = "valid",
) -> None:
    session.add(
        VideoStatisticSnapshot(
            video_id=video.id,
            observed_at=observed_at,
            observation_window_start=observed_at.replace(second=0, microsecond=0),
            view_count=views,
            like_count=likes,
            comment_count=comments,
            source=Provenance.YOUTUBE_PUBLIC,
            validity_status=validity_status,
        )
    )


def _seed_public_observations(harness: AppHarness) -> dict[str, str]:
    now = datetime.now(UTC).replace(second=0, microsecond=0)
    with harness.session() as session:
        organization = create_organization(session)
        create_user(
            session,
            organization,
            email="public-observations@example.test",
            role=Role.EDITOR,
        )
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_PUBLIC_OBSERVATIONS",
            name="Public Observations",
            kind=ChannelKind.COMPETITOR,
            priority=PriorityTier.HIGH,
            collection_frequency_minutes=60,
            last_successfully_refreshed_at=now,
            freshness_status=FreshnessStatus.FRESH,
            synthetic=False,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.flush()

        definitions = {
            "positive": [
                (now - timedelta(hours=1), 100, 10, 5),
                (now, 220, 18, 7),
            ],
            "correction": [
                (now - timedelta(hours=1), 500, 50, 10),
                (now, 450, 45, 8),
            ],
            "insufficient": [
                (now, 1_000, None, 0),
            ],
            "three": [
                (now - timedelta(hours=3), 0, 5, 1),
                (now - timedelta(hours=1), 100, 20, 2),
                (now, 300, 30, 3),
            ],
        }
        videos: dict[str, Video] = {}
        for index, (key, snapshots) in enumerate(definitions.items()):
            video = Video(
                channel_id=channel.id,
                youtube_video_id=f"public-{key}",
                title=f"Public {key}",
                description="Stored public observation test",
                tags=[],
                published_at=now - timedelta(days=index + 1),
                duration_seconds=60 + index,
                thumbnails={},
                video_type=VideoType.STANDARD,
                first_discovered_at=now - timedelta(hours=4),
                last_metadata_refresh_at=now,
                metadata_hash=key.ljust(64, "p"),
                source_audit={},
                synthetic=False,
                provenance=Provenance.YOUTUBE_PUBLIC,
            )
            session.add(video)
            session.flush()
            videos[key] = video
            for observed_at, views, likes, comments in snapshots:
                _add_snapshot(
                    session,
                    video=video,
                    observed_at=observed_at,
                    views=views,
                    likes=likes,
                    comments=comments,
                )

        _add_snapshot(
            session,
            video=videos["positive"],
            observed_at=now + timedelta(minutes=1),
            views=999_999,
            likes=999_999,
            comments=999_999,
            validity_status="invalid",
        )
        session.add(
            ChannelStatisticSnapshot(
                channel_id=channel.id,
                observed_at=now,
                observation_window_start=now,
                subscriber_count=1,
                total_view_count=1,
                total_video_count=4,
                source=Provenance.YOUTUBE_PUBLIC,
            )
        )
        session.add(
            CollectionJob(
                organization_id=organization.id,
                channel_id=channel.id,
                job_type="collect_channel",
                idempotency_key="public-observation-success",
                status=JobStatus.SUCCEEDED,
                started_at=now - timedelta(minutes=2),
                finished_at=now,
                correlation_id="public-observation-success",
            )
        )
        session.commit()
        identifiers = {
            "channel": channel.id,
            **{key: video.id for key, video in videos.items()},
        }
    login(harness.client, "public-observations@example.test")
    return identifiers


def test_raw_observation_arithmetic_and_insufficient_state(
    harness: AppHarness,
) -> None:
    identifiers = _seed_public_observations(harness)

    response = harness.client.get("/api/videos", params={"sort": "-published_at"})
    assert response.status_code == 200, response.text
    items = {item["id"]: item for item in response.json()["items"]}

    positive = items[identifiers["positive"]]
    assert (positive["views"], positive["likes"], positive["comments"]) == (220, 18, 7)
    assert positive["views_gained"] == 120
    assert positive["likes_change"] == 8
    assert positive["comments_change"] == 2
    assert positive["sustained_pace_1h"] == pytest.approx(120)
    assert positive["recent_pace_15m"] is None
    assert positive["observation_metrics"]["recent_pace_15m"]["status"] == "provisional"
    assert positive["observation_metrics"]["sustained_pace_1h"]["status"] == "available"
    assert positive["observation_count"] == 2
    assert positive["observation_state"] == "available"
    assert positive["observation_interval"]["hours"] == pytest.approx(1)
    assert positive["public_observations"]["source_corrections"] == {
        "views": False,
        "likes": False,
        "comments": False,
    }

    correction = items[identifiers["correction"]]
    assert correction["views_gained"] == -50
    assert correction["likes_change"] == -5
    assert correction["comments_change"] == -2
    assert correction["sustained_pace_1h"] == pytest.approx(-50)
    assert correction["observation_metrics"]["sustained_pace_1h"]["status"] == "source_correction"
    assert correction["public_observations"]["source_corrections"] == {
        "views": True,
        "likes": True,
        "comments": True,
    }
    assert correction["public_observations"]["change_classification"] == {
        "views": "source_correction",
        "likes": "source_correction",
        "comments": "source_correction",
    }

    insufficient = items[identifiers["insufficient"]]
    assert insufficient["views"] == 1_000
    assert insufficient["views_gained"] is None
    assert insufficient["sustained_pace_1h"] is None
    assert insufficient["observation_count"] == 1
    assert insufficient["observation_state"] == "insufficient_observations"
    assert (
        insufficient["public_observations"]["message"]
        == "Insufficient observations — collect this video again to measure change."
    )

    three = items[identifiers["three"]]
    assert three["observation_count"] == 3
    assert three["views_gained"] == 200
    assert three["observation_interval"]["hours"] == pytest.approx(1)
    assert three["sustained_pace_1h"] == pytest.approx(200)


@pytest.mark.parametrize(
    ("sort", "expected"),
    [
        ("-likes", ["correction", "three", "positive", "insufficient"]),
        ("likes", ["positive", "three", "correction", "insufficient"]),
        ("-comments", ["correction", "positive", "three", "insufficient"]),
        ("comments", ["insufficient", "three", "positive", "correction"]),
        ("-views_gained", ["three", "positive", "correction", "insufficient"]),
        ("views_gained", ["correction", "positive", "three", "insufficient"]),
        ("-sustained_pace_1h", ["three", "positive", "correction", "insufficient"]),
        ("sustained_pace_1h", ["correction", "positive", "three", "insufficient"]),
    ],
)
def test_raw_observation_sorts_are_server_side_and_nulls_last(
    harness: AppHarness,
    sort: str,
    expected: list[str],
) -> None:
    identifiers = _seed_public_observations(harness)
    response = harness.client.get("/api/videos", params={"sort": sort})
    assert response.status_code == 200, response.text
    assert [item["id"] for item in response.json()["items"]] == [
        identifiers[key] for key in expected
    ]


def test_recent_15m_sort_uses_nearest_stored_window_in_sqlite(
    harness: AppHarness,
) -> None:
    identifiers = _seed_public_observations(harness)
    prior_views = {"positive": 190, "correction": 460, "three": 250}
    with harness.session() as session:
        for key, views in prior_views.items():
            video = session.get(Video, identifiers[key])
            assert video is not None
            latest_at = session.scalar(
                select(VideoStatisticSnapshot.observed_at)
                .where(
                    VideoStatisticSnapshot.video_id == video.id,
                    VideoStatisticSnapshot.validity_status == "valid",
                )
                .order_by(VideoStatisticSnapshot.observed_at.desc())
                .limit(1)
            )
            assert latest_at is not None
            _add_snapshot(
                session,
                video=video,
                observed_at=latest_at - timedelta(minutes=15),
                views=views,
                likes=None,
                comments=None,
            )
        session.commit()

    response = harness.client.get("/api/videos", params={"sort": "-recent_pace_15m"})
    assert response.status_code == 200, response.text
    assert [item["id"] for item in response.json()["items"]] == [
        identifiers["three"],
        identifiers["positive"],
        identifiers["correction"],
        identifiers["insufficient"],
    ]


def test_csv_includes_observation_windows_checkpoints_and_calculation_label(
    harness: AppHarness,
) -> None:
    identifiers = _seed_public_observations(harness)
    response = harness.client.get(
        "/api/videos/export.csv",
        params={"q": "Public positive", "sort": "-sustained_pace_1h"},
    )
    assert response.status_code == 200, response.text
    rows = list(csv.DictReader(StringIO(response.text)))
    assert len(rows) == 1
    assert rows[0]["video_id"] == identifiers["positive"]
    assert rows[0]["sustained_pace_1h"] == "120.0"
    assert rows[0]["sustained_pace_1h_status"] == "available"
    assert rows[0]["video_age_bucket"]
    assert (
        rows[0]["calculation_basis"]
        == "Calculated from stored observations; not provided by YouTube."
    )


def test_raw_change_cursor_is_stable_across_a_new_observation(
    harness: AppHarness,
) -> None:
    identifiers = _seed_public_observations(harness)
    first = harness.client.get(
        "/api/videos",
        params={"sort": "-views_gained", "limit": 2},
    )
    assert first.status_code == 200, first.text
    first_page = first.json()
    assert [item["id"] for item in first_page["items"]] == [
        identifiers["three"],
        identifiers["positive"],
    ]
    anchor = datetime.fromisoformat(first_page["pagination_snapshot_at"])
    first_database_collection = first_page["data_last_collected"]
    latest_database_collection = datetime.now(UTC)
    assert latest_database_collection > anchor

    with harness.session() as session:
        correction = session.get(Video, identifiers["correction"])
        assert correction is not None
        _add_snapshot(
            session,
            video=correction,
            observed_at=anchor + timedelta(minutes=2),
            views=5_000,
            likes=500,
            comments=50,
        )
        channel = session.get(Channel, identifiers["channel"])
        assert channel is not None
        session.add(
            CollectionJob(
                organization_id=channel.organization_id,
                channel_id=identifiers["channel"],
                job_type="collect_channel",
                idempotency_key="post-cursor-success",
                status=JobStatus.SUCCEEDED,
                started_at=latest_database_collection - timedelta(seconds=1),
                finished_at=latest_database_collection,
                correlation_id="post-cursor-success",
            )
        )
        session.commit()

    second = harness.client.get(
        "/api/videos",
        params={
            "sort": "-views_gained",
            "limit": 2,
            "cursor": first_page["next_cursor"],
        },
    )
    assert second.status_code == 200, second.text
    second_page = second.json()
    assert [item["id"] for item in second_page["items"]] == [
        identifiers["correction"],
        identifiers["insufficient"],
    ]
    correction_item = second_page["items"][0]
    assert correction_item["views_gained"] == -50
    assert correction_item["views"] == 450
    assert second_page["data_last_collected"] != first_database_collection
    assert second_page["data_last_collected"] == latest_database_collection.isoformat()
    assert {item["id"] for item in first_page["items"]}.isdisjoint(
        item["id"] for item in second_page["items"]
    )


def test_detail_and_timeline_use_valid_deterministic_raw_snapshots(
    harness: AppHarness,
) -> None:
    identifiers = _seed_public_observations(harness)

    detail = harness.client.get(f"/api/videos/{identifiers['positive']}")
    assert detail.status_code == 200, detail.text
    payload = detail.json()
    assert payload["first_collected_at"]
    assert payload["last_successfully_refreshed_at"]
    assert payload["observation_count"] == 2
    assert payload["observation_interval"]["hours"] == pytest.approx(1)
    assert [item["views"] for item in payload["timeline"]] == [100, 220]
    assert [item["likes"] for item in payload["timeline"]] == [10, 18]
    assert [item["comments"] for item in payload["timeline"]] == [5, 7]

    timeline = harness.client.get(f"/api/videos/{identifiers['positive']}/timeline")
    assert timeline.status_code == 200, timeline.text
    assert [item["view_count"] for item in timeline.json()] == [100, 220]
    assert all(item["validity_status"] == "valid" for item in timeline.json())


def _seed_collection_state(
    harness: AppHarness,
    *,
    expected_state: str,
) -> None:
    now = datetime.now(UTC).replace(microsecond=0)
    with harness.session() as session:
        organization = create_organization(session)
        create_user(
            session,
            organization,
            email=f"collection-{expected_state}@example.test",
            role=Role.EDITOR,
        )
        observed_at = {
            "fresh": now - timedelta(minutes=30),
            "delayed": now - timedelta(minutes=90),
            "stale": now - timedelta(hours=3),
            "collection_failed": now - timedelta(minutes=30),
        }[expected_state]
        stored_status = {
            "fresh": FreshnessStatus.FRESH,
            "delayed": FreshnessStatus.FRESH,
            "stale": FreshnessStatus.FRESH,
            "collection_failed": FreshnessStatus.DEGRADED,
        }[expected_state]
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id=f"UC_{expected_state.upper()}",
            name=f"Collection {expected_state}",
            kind=ChannelKind.COMPETITOR,
            priority=PriorityTier.STANDARD,
            collection_frequency_minutes=60,
            last_successfully_refreshed_at=observed_at,
            freshness_status=stored_status,
            synthetic=False,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.flush()
        session.add(
            ChannelStatisticSnapshot(
                channel_id=channel.id,
                observed_at=observed_at,
                observation_window_start=observed_at.replace(second=0, microsecond=0),
                subscriber_count=1,
                total_view_count=1,
                total_video_count=1,
                source=Provenance.YOUTUBE_PUBLIC,
            )
        )
        successful_at = now - timedelta(minutes=20)
        session.add(
            CollectionJob(
                organization_id=organization.id,
                channel_id=channel.id,
                job_type="collect_channel",
                idempotency_key=f"{expected_state}-success",
                status=JobStatus.SUCCEEDED,
                started_at=successful_at - timedelta(minutes=1),
                finished_at=successful_at,
                correlation_id=f"{expected_state}-success",
            )
        )
        if expected_state == "collection_failed":
            failed_at = now - timedelta(minutes=5)
            session.add(
                CollectionJob(
                    organization_id=organization.id,
                    channel_id=channel.id,
                    job_type="collect_channel",
                    idempotency_key="collection-failed-latest",
                    status=JobStatus.FAILED,
                    started_at=failed_at - timedelta(minutes=1),
                    finished_at=failed_at,
                    correlation_id="collection-failed-latest",
                    error_summary="provider_request_failed",
                )
            )
        session.commit()
    login(harness.client, f"collection-{expected_state}@example.test")


@pytest.mark.parametrize(
    "expected_state",
    ["fresh", "delayed", "stale", "collection_failed"],
)
def test_database_collection_status_uses_schedule_health_and_karachi_timezone(
    harness: AppHarness,
    expected_state: str,
) -> None:
    _seed_collection_state(harness, expected_state=expected_state)

    response = harness.client.get("/api/videos")
    assert response.status_code == 200, response.text
    payload = response.json()
    status = payload["collection_status"]
    expected_freshness = "fresh" if expected_state == "collection_failed" else expected_state
    assert status["state"] == expected_freshness
    assert payload["data_last_collected"] == status["database_collected_at"]
    assert status["database_collected_at_local"].endswith("+05:00")
    assert status["timezone"] == "Asia/Karachi"
    assert status["age_seconds"] >= 0
    assert status["schedule_basis"]["source"] == "channel.collection_frequency_minutes"
    assert status["schedule_basis"]["configured_intervals_minutes"] == [60]
    assert status["schedule_basis"]["active_channel_count"] == 1
    assert status["schedule_basis"]["failed_channel_count"] == (
        1 if expected_state == "collection_failed" else 0
    )
    assert status["schedule_basis"]["fresh_channel_count"] == (
        1 if expected_freshness == "fresh" else 0
    )
    assert status["schedule_basis"]["delayed_channel_count"] == (
        1 if expected_freshness == "delayed" else 0
    )
    assert status["schedule_basis"]["overdue_channel_count"] == (
        1 if expected_freshness == "stale" else 0
    )
    assert status["schedule_basis"]["delayed_multiplier"] == 1.25
    assert status["schedule_basis"]["stale_multiplier"] == 2
    assert status["schedule_basis"]["uses_hardcoded_age_thresholds"] is False
    assert status["latest_system_activity_at"] is not None
    assert status["latest_successful_collection_at"] is not None
    assert status["latest_video_statistics_at"] is None
    assert status["channels"][0]["state"] == (
        "overdue" if expected_freshness == "stale" else expected_freshness
    )
    assert status["health_path"] == "/system/health"
    assert status["is_real_time"] is False


def test_configured_freshness_multipliers_drive_row_and_collection_status(
    harness: AppHarness,
) -> None:
    identifiers = _seed_public_observations(harness)
    harness.settings.freshness_delayed_multiplier = 2.0
    harness.settings.freshness_stale_multiplier = 3.0
    observed_at = datetime.now(UTC).replace(second=0, microsecond=0) - timedelta(minutes=90)
    with harness.session() as session:
        latest = session.scalar(
            select(VideoStatisticSnapshot)
            .where(
                VideoStatisticSnapshot.video_id == identifiers["positive"],
                VideoStatisticSnapshot.validity_status == "valid",
            )
            .order_by(
                VideoStatisticSnapshot.observed_at.desc(),
                VideoStatisticSnapshot.id.desc(),
            )
        )
        assert latest is not None
        latest.observed_at = observed_at
        latest.observation_window_start = observed_at
        channel_snapshot = session.scalar(
            select(ChannelStatisticSnapshot).where(
                ChannelStatisticSnapshot.channel_id == identifiers["channel"]
            )
        )
        assert channel_snapshot is not None
        channel_snapshot.observed_at = observed_at
        channel_snapshot.observation_window_start = observed_at
        session.commit()

    response = harness.client.get(
        "/api/videos",
        params={"q": "Public positive"},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["items"][0]["freshness"]["state"] == "fresh"
    assert payload["collection_status"]["state"] == "fresh"
    assert payload["collection_status"]["schedule_basis"]["delayed_multiplier"] == 2
    assert payload["collection_status"]["schedule_basis"]["stale_multiplier"] == 3
