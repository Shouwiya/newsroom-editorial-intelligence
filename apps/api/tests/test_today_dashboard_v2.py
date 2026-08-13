from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.enums import FreshnessStatus, Provenance, Role
from app.models import Channel, Video, VideoStatisticSnapshot
from app.providers.youtube import YouTubeOfficialProvider
from tests.conftest import AppHarness, create_organization, create_user, login


def _channel(
    *,
    organization_id: str,
    suffix: str,
    refreshed_at: datetime,
) -> Channel:
    return Channel(
        organization_id=organization_id,
        youtube_channel_id=f"UC_TODAY_{suffix}",
        name=f"Today Channel {suffix}",
        handle=f"@today{suffix.lower()}",
        uploads_playlist_id=f"UU_TODAY_{suffix}",
        last_successfully_refreshed_at=refreshed_at,
        last_uploads_discovered_at=refreshed_at,
        last_channel_statistics_refreshed_at=refreshed_at,
        freshness_status=FreshnessStatus.FRESH,
        provenance=Provenance.YOUTUBE_PUBLIC,
    )


def _video(*, channel_id: str, index: int, published_at: datetime) -> Video:
    return Video(
        channel_id=channel_id,
        youtube_video_id=f"today-video-{index:03d}",
        title=f"Stored upload {index:03d}",
        description="Stored public evidence",
        published_at=published_at,
        duration_seconds=180,
        thumbnails={"medium": {"url": f"https://img.example/{index}.jpg"}},
        metadata_hash=f"hash-{index:03d}",
        source_audit={"source": "test"},
        provenance=Provenance.YOUTUBE_PUBLIC,
    )


def _snapshot(
    *,
    video_id: str,
    observed_at: datetime,
    views: int,
    offset: int,
) -> VideoStatisticSnapshot:
    return VideoStatisticSnapshot(
        video_id=video_id,
        observed_at=observed_at,
        observation_window_start=observed_at - timedelta(minutes=15),
        view_count=views,
        like_count=views // 10,
        comment_count=views // 100,
        source=Provenance.YOUTUBE_PUBLIC,
        validity_status="valid",
        estimated=False,
        id=f"snapshot-{video_id}-{offset}",
    )


def _seed_dashboard(
    harness: AppHarness,
    *,
    now: datetime,
    video_count: int,
) -> tuple[str, str]:
    with harness.session() as session:
        organization = create_organization(session, slug="today-v2")
        create_user(
            session,
            organization,
            email="today-v2@example.com",
            role=Role.ADMINISTRATOR,
        )
        channel = _channel(
            organization_id=organization.id,
            suffix="PRIMARY",
            refreshed_at=now - timedelta(minutes=2),
        )
        session.add(channel)
        session.flush()
        for index in range(video_count):
            published_at = now - timedelta(hours=20) + timedelta(minutes=index * 5)
            video = _video(channel_id=channel.id, index=index, published_at=published_at)
            session.add(video)
            session.flush()
            if index == video_count - 1:
                continue
            first_observation = published_at + timedelta(minutes=10)
            session.add(
                _snapshot(
                    video_id=video.id,
                    observed_at=first_observation,
                    views=100 + index,
                    offset=1,
                )
            )
            if index != video_count - 2:
                session.add(
                    _snapshot(
                        video_id=video.id,
                        observed_at=first_observation + timedelta(minutes=15),
                        views=110 + index,
                        offset=2,
                    )
                )

        foreign = create_organization(session, slug="today-v2-foreign")
        foreign_channel = _channel(
            organization_id=foreign.id,
            suffix="FOREIGN",
            refreshed_at=now,
        )
        session.add(foreign_channel)
        session.flush()
        session.add(
            _video(
                channel_id=foreign_channel.id,
                index=999,
                published_at=now - timedelta(hours=1),
            )
        )
        session.commit()
        return organization.id, channel.id


def test_today_v2_uses_complete_scope_and_bounded_evidence_without_provider_calls(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(UTC).replace(microsecond=0)
    _organization_id, channel_id = _seed_dashboard(harness, now=now, video_count=105)
    login(harness.client, "today-v2@example.com")

    def fail_provider(*_args: object, **_kwargs: object) -> None:
        pytest.fail("Today dashboard reads must not construct a YouTube provider.")

    monkeypatch.setattr(YouTubeOfficialProvider, "__init__", fail_provider)
    response = harness.client.get("/api/dashboard/today-v2", params={"window": "24h"})

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["contract_version"] == "today-raw-v2"
    assert payload["derived_analytics_enabled"] is False
    assert payload["summary"]["channels_included"] == 1
    assert payload["summary"]["uploads_observed"] == 105
    assert payload["summary"]["views_added"] == 1030
    assert payload["summary"]["videos_with_comparable_observations"] == 103
    assert payload["summary"]["observation_coverage_percent"] == 98.1
    assert payload["evidence"]["sample_size"] == 50
    assert payload["evidence"]["sample_limit"] == 50
    assert payload["evidence"]["total_matching_count"] == 105
    assert payload["evidence"]["truncated"] is True
    assert sum(bucket["upload_count"] for bucket in payload["chart"]["buckets"]) == 105
    assert sum(bucket["views_added"] or 0 for bucket in payload["chart"]["buckets"]) == 1030
    assert payload["data_quality"]["missing_observations"] == 1
    assert payload["data_quality"]["insufficient_observations"] == 1
    assert payload["data_quality"]["valid_observation_count"] == 207
    assert payload["scope"]["channel_options"][0]["id"] == channel_id
    serialized = str(payload).lower()
    for prohibited in ("momentum", "percentile", "topic", "recommendation", "ranking"):
        assert prohibited not in serialized


def test_today_v2_honors_configuration_timezone_freshness_and_tenant_scope(
    harness: AppHarness,
) -> None:
    harness.settings.timezone = "UTC"
    now = datetime.now(UTC).replace(microsecond=0)
    organization_id, channel_id = _seed_dashboard(harness, now=now, video_count=2)
    with harness.session() as session:
        primary = session.get(Channel, channel_id)
        assert primary is not None
        primary.last_successfully_refreshed_at = now - timedelta(hours=3)
        primary.last_channel_statistics_refreshed_at = now - timedelta(hours=3)
        primary.last_uploads_discovered_at = now - timedelta(hours=3)
        stale = _channel(
            organization_id=organization_id,
            suffix="STALE",
            refreshed_at=now - timedelta(hours=4),
        )
        session.add(stale)
        session.commit()

    login(harness.client, "today-v2@example.com")
    response = harness.client.get(
        "/api/dashboard/today-v2",
        params={"window": "6h", "freshness": "attention"},
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["scope"]["window"]["timezone"] == "UTC"
    assert payload["scope"]["window"]["label"] == "Last 6 hours"
    assert payload["scope"]["freshness"] == "attention"
    assert payload["summary"]["channels_included"] == 2
    assert payload["summary"]["uploads_observed"] == 0
    assert payload["summary"]["attention_channels"] == 2
    assert len(payload["data_quality"]["stale_channels"]) == 2
    assert all(bucket["view_movement"] is None for bucket in payload["chart"]["buckets"])
    assert all(bucket["upload_count"] == 0 for bucket in payload["chart"]["buckets"])


def test_today_v2_channel_filter_fails_closed_across_tenants(harness: AppHarness) -> None:
    now = datetime.now(UTC).replace(microsecond=0)
    _organization_id, own_channel_id = _seed_dashboard(harness, now=now, video_count=3)
    with harness.session() as session:
        foreign_channel_id = session.scalar(
            Channel.__table__.select()
            .with_only_columns(Channel.id)
            .where(Channel.youtube_channel_id == "UC_TODAY_FOREIGN")
        )
    assert foreign_channel_id is not None
    login(harness.client, "today-v2@example.com")

    own = harness.client.get(
        "/api/dashboard/today-v2",
        params={"channel_id": own_channel_id},
    )
    foreign = harness.client.get(
        "/api/dashboard/today-v2",
        params={"channel_id": foreign_channel_id},
    )

    assert own.status_code == 200
    assert own.json()["summary"]["uploads_observed"] == 3
    assert foreign.status_code == 404
    assert foreign.json()["detail"] == "The selected monitored channel was not found."


def test_today_v2_supports_shift_friendly_twelve_hour_window(harness: AppHarness) -> None:
    now = datetime.now(UTC).replace(microsecond=0)
    _seed_dashboard(harness, now=now, video_count=2)
    login(harness.client, "today-v2@example.com")

    response = harness.client.get("/api/dashboard/today-v2", params={"window": "12h"})

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["scope"]["window"]["key"] == "12h"
    assert payload["scope"]["window"]["label"] == "Last 12 hours"
    assert len(payload["chart"]["buckets"]) == 12
