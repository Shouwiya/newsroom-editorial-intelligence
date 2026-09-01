from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.enums import AvailabilityStatus, EventState, JobStatus, Provenance, Role
from app.local_worker import run_local_worker_cycle
from app.models import (
    AppSetting,
    Channel,
    CollectionJob,
    DerivedVideoMetric,
    Video,
    VideoStatisticSnapshot,
)
from app.presentation import present_video
from app.providers.base import ChannelData, CollectionBatch, VideoData
from app.services.collection import collect_channel, due_public_video_refresh_ids
from app.video_classification import VIDEO_FORMAT_CLASSIFICATION_VERSION

from .conftest import AppHarness, create_organization, create_user, login


class StaticProvider:
    name = "static_manual"
    provenance = Provenance.MANUAL

    def __init__(
        self,
        observed_at: datetime,
        *,
        title: str = "Verified manual record",
        view_count: int = 1_000,
        resolved_channel_id: str | None = None,
    ) -> None:
        self.observed_at = observed_at
        self.title = title
        self.view_count = view_count
        self.resolved_channel_id = resolved_channel_id

    async def collect(
        self,
        *,
        youtube_channel_id: str,
        uploads_playlist_id: str | None,
        cursor: str | None,
        refresh_video_ids: list[str] | None = None,
    ) -> CollectionBatch:
        del uploads_playlist_id, cursor, refresh_video_ids
        return CollectionBatch(
            provider_name=self.name,
            provenance=self.provenance,
            channel=ChannelData(
                youtube_channel_id=self.resolved_channel_id or youtube_channel_id,
                name="Manual Test Channel",
                uploads_playlist_id=None,
                observed_at=self.observed_at,
                subscriber_count=None,
                total_view_count=None,
                total_video_count=None,
            ),
            videos=[
                VideoData(
                    youtube_video_id="manual-video-1",
                    title=self.title,
                    description="Test fixture",
                    published_at=self.observed_at - timedelta(hours=2),
                    observed_at=self.observed_at,
                    view_count=self.view_count,
                    like_count=40,
                    comment_count=10,
                    duration_seconds=300,
                    tags=["policy"],
                )
            ],
            next_cursor=None,
            endpoint_usage={"manual.import": 1},
        )


class FlakyProvider(StaticProvider):
    def __init__(self, observed_at: datetime) -> None:
        super().__init__(observed_at)
        self.calls = 0

    async def collect(
        self,
        *,
        youtube_channel_id: str,
        uploads_playlist_id: str | None,
        cursor: str | None,
        refresh_video_ids: list[str] | None = None,
    ) -> CollectionBatch:
        self.calls += 1
        if self.calls == 1:
            raise OSError("transient provider failure")
        return await super().collect(
            youtube_channel_id=youtube_channel_id,
            uploads_playlist_id=uploads_playlist_id,
            cursor=cursor,
            refresh_video_ids=refresh_video_ids,
        )


class StaticPublicProvider(StaticProvider):
    name = "static_youtube"
    provenance = Provenance.YOUTUBE_PUBLIC


class MissingPublicProvider(StaticPublicProvider):
    async def collect(
        self,
        *,
        youtube_channel_id: str,
        uploads_playlist_id: str | None,
        cursor: str | None,
        refresh_video_ids: list[str] | None = None,
    ) -> CollectionBatch:
        del uploads_playlist_id, cursor, refresh_video_ids
        return CollectionBatch(
            provider_name=self.name,
            provenance=self.provenance,
            channel=ChannelData(
                youtube_channel_id=self.resolved_channel_id or youtube_channel_id,
                name="Official channel",
                uploads_playlist_id="UU_OFFICIAL",
                observed_at=self.observed_at,
                subscriber_count=None,
                total_view_count=None,
                total_video_count=None,
            ),
            videos=[
                VideoData(
                    youtube_video_id="manual-video-1",
                    title="Unavailable video",
                    description="",
                    published_at=self.observed_at,
                    observed_at=self.observed_at,
                    view_count=None,
                    like_count=None,
                    comment_count=None,
                    duration_seconds=None,
                    availability_status=AvailabilityStatus.UNAVAILABLE,
                    raw_audit={
                        "collector": "test",
                        "reason": "missing from official API",
                    },
                )
            ],
            next_cursor="video:manual-video-1",
            endpoint_usage={"videos.list": 1},
        )


class BoundaryRecoveryProbeProvider:
    name = "boundary_recovery_probe"
    provenance = Provenance.YOUTUBE_PUBLIC

    def __init__(self, observed_at: datetime) -> None:
        self.observed_at = observed_at
        self.missing_boundary_published_at: datetime | None = None

    async def collect(
        self,
        *,
        youtube_channel_id: str,
        uploads_playlist_id: str | None,
        cursor: str | None,
        refresh_video_ids: list[str] | None = None,
        discover_uploads: bool = True,
        refresh_channel_statistics: bool = True,
        channel_context: ChannelData | None = None,
        initial_lookback_hours: int | None = None,
        missing_boundary_published_at: datetime | None = None,
    ) -> CollectionBatch:
        del refresh_video_ids, initial_lookback_hours
        self.missing_boundary_published_at = missing_boundary_published_at
        assert channel_context is not None
        return CollectionBatch(
            provider_name=self.name,
            provenance=self.provenance,
            channel=channel_context,
            videos=[],
            next_cursor="video:recovered-high-water",
            collected_at=self.observed_at,
            uploads_discovered=discover_uploads,
            channel_statistics_refreshed=refresh_channel_statistics,
            endpoint_usage={},
            quota_consumed=0,
        )


def test_collection_is_idempotent_for_job_video_and_snapshot(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        organization = create_organization(session)
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="MANUAL_CHANNEL",
            name="Manual Test Channel",
            provenance=Provenance.MANUAL,
        )
        session.add(channel)
        session.commit()
        observed_at = datetime(2026, 7, 29, 9, tzinfo=UTC)
        provider = StaticProvider(observed_at)

        first = asyncio.run(
            collect_channel(
                session,
                settings=harness.settings,
                channel=channel,
                provider=provider,
                idempotency_key="same-collection-key",
                correlation_id="00000000-0000-0000-0000-000000000001",
            )
        )
        second = asyncio.run(
            collect_channel(
                session,
                settings=harness.settings,
                channel=channel,
                provider=provider,
                idempotency_key="same-collection-key",
                correlation_id="00000000-0000-0000-0000-000000000002",
            )
        )
        assert first.id == second.id
        assert session.scalar(select(func.count(CollectionJob.id))) == 1
        assert session.scalar(select(func.count(Video.id))) == 1
        assert session.scalar(select(func.count(VideoStatisticSnapshot.id))) == 1


def test_failed_idempotency_key_can_retry_and_succeed(harness: AppHarness) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="retry-org")
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="RETRY_CHANNEL",
            name="Retry Channel",
            provenance=Provenance.MANUAL,
        )
        session.add(channel)
        session.commit()
        provider = FlakyProvider(datetime(2026, 7, 29, 9, tzinfo=UTC))

        with pytest.raises(OSError):
            asyncio.run(
                collect_channel(
                    session,
                    settings=harness.settings,
                    channel=channel,
                    provider=provider,
                    idempotency_key="retry-same-key",
                    correlation_id="00000000-0000-0000-0000-000000000003",
                )
            )
        recovered = asyncio.run(
            collect_channel(
                session,
                settings=harness.settings,
                channel=channel,
                provider=provider,
                idempotency_key="retry-same-key",
                correlation_id="00000000-0000-0000-0000-000000000004",
            )
        )
        assert recovered.status.value == "succeeded"
        assert recovered.attempts == 2


def test_repeat_collection_normalizes_sqlite_snapshot_timezones(
    harness: AppHarness,
) -> None:
    first_observation = datetime(2026, 7, 29, 9, tzinfo=UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="repeat-collection-org")
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="REPEAT_CHANNEL",
            name="Repeat Channel",
            provenance=Provenance.MANUAL,
        )
        session.add(channel)
        session.commit()
        channel_id = channel.id
        first = asyncio.run(
            collect_channel(
                session,
                settings=harness.settings,
                channel=channel,
                provider=StaticProvider(first_observation),
                idempotency_key="repeat-collection-first",
                correlation_id="00000000-0000-0000-0000-000000000005",
            )
        )
        assert first.status.value == "succeeded"

    with harness.session() as session:
        channel = session.get(Channel, channel_id)
        assert channel is not None
        second = asyncio.run(
            collect_channel(
                session,
                settings=harness.settings,
                channel=channel,
                provider=StaticProvider(first_observation + timedelta(hours=1)),
                idempotency_key="repeat-collection-second",
                correlation_id="00000000-0000-0000-0000-000000000006",
            )
        )
        assert second.status.value == "succeeded"
        assert session.scalar(select(func.count(VideoStatisticSnapshot.id))) == 2
        assert session.scalar(select(func.count(DerivedVideoMetric.id))) == 0


def test_manual_import_cannot_reclassify_or_derive_from_public_observations(
    harness: AppHarness,
) -> None:
    first_observation = datetime(2026, 7, 29, 9, tzinfo=UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="mixed-provenance-org")
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="MIXED_SOURCE_CHANNEL",
            name="Official channel",
            uploads_playlist_id="UU_OFFICIAL",
            collector_cursor="video:official-high-water",
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.commit()

        asyncio.run(
            collect_channel(
                session,
                settings=harness.settings,
                channel=channel,
                provider=StaticPublicProvider(
                    first_observation,
                    title="Official API metadata",
                ),
                idempotency_key="mixed-public-first",
                correlation_id="00000000-0000-0000-0000-000000000007",
            )
        )
        channel.collector_cursor = "video:official-high-water"
        channel.uploads_playlist_id = "UU_OFFICIAL"
        session.commit()
        asyncio.run(
            collect_channel(
                session,
                settings=harness.settings,
                channel=channel,
                provider=StaticProvider(
                    first_observation + timedelta(hours=1),
                    title="Conflicting manual metadata",
                    view_count=999_999,
                ),
                idempotency_key="mixed-manual-second",
                correlation_id="00000000-0000-0000-0000-000000000008",
            )
        )

        video = session.scalar(select(Video))
        assert video is not None
        assert video.title == "Official API metadata"
        assert video.provenance == Provenance.YOUTUBE_PUBLIC
        assert channel.provenance == Provenance.YOUTUBE_PUBLIC
        assert channel.collector_cursor == "video:official-high-water"
        assert channel.uploads_playlist_id == "UU_OFFICIAL"
        assert {snapshot.source for snapshot in video.snapshots} == {
            Provenance.YOUTUBE_PUBLIC,
            Provenance.MANUAL,
        }
        assert session.scalar(select(func.count(DerivedVideoMetric.id))) == 0
        presented = present_video(session, video, harness.settings, channel=channel)
        assert presented["views"] == 1_000
        assert presented["provenance"]["source"] == Provenance.YOUTUBE_PUBLIC.value


def test_official_collection_persists_resolved_canonical_channel_id(
    harness: AppHarness,
) -> None:
    observed_at = datetime(2026, 7, 29, 9, tzinfo=UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="canonical-channel")
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="@news-handle",
            name="Unresolved handle",
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.commit()

        job = asyncio.run(
            collect_channel(
                session,
                settings=harness.settings,
                channel=channel,
                provider=StaticPublicProvider(
                    observed_at,
                    resolved_channel_id="UC_CANONICAL_NEWS",
                ),
                idempotency_key="canonical-channel-collection",
                correlation_id="canonical-channel-correlation",
            )
        )

        assert job.status.value == "succeeded"
        assert channel.youtube_channel_id == "UC_CANONICAL_NEWS"


def test_official_unavailability_requires_two_consecutive_observations(
    harness: AppHarness,
) -> None:
    first_observation = datetime(2026, 7, 29, 9, tzinfo=UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="availability-confirmation")
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_AVAILABILITY",
            name="Availability channel",
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.commit()
        asyncio.run(
            collect_channel(
                session,
                settings=harness.settings,
                channel=channel,
                provider=StaticPublicProvider(first_observation),
                idempotency_key="availability-present",
                correlation_id="availability-present-correlation",
            )
        )
        first_missing = MissingPublicProvider(first_observation + timedelta(hours=1))
        asyncio.run(
            collect_channel(
                session,
                settings=harness.settings,
                channel=channel,
                provider=first_missing,
                idempotency_key="availability-missing-first",
                correlation_id="availability-missing-first-correlation",
            )
        )
        video = session.scalar(select(Video))
        assert video is not None
        assert video.availability_status == AvailabilityStatus.AVAILABLE
        assert video.source_audit["consecutive_availability_misses"] == 1

        asyncio.run(
            collect_channel(
                session,
                settings=harness.settings,
                channel=channel,
                provider=MissingPublicProvider(first_observation + timedelta(hours=2)),
                idempotency_key="availability-missing-second",
                correlation_id="availability-missing-second-correlation",
            )
        )
        session.refresh(video)
        assert video.availability_status == AvailabilityStatus.UNAVAILABLE
        assert video.source_audit["consecutive_availability_misses"] == 2
        assert video.source_audit["classification"] == "confirmed_unavailable"


def test_collection_supplies_timestamp_only_for_confirmed_unavailable_cursor_boundary(
    harness: AppHarness,
) -> None:
    observed_at = datetime(2026, 7, 29, 12, tzinfo=UTC)
    boundary_published_at = observed_at - timedelta(days=2)
    with harness.session() as session:
        organization = create_organization(session, slug="missing-cursor-boundary")
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_MISSING_CURSOR_BOUNDARY",
            uploads_playlist_id="UU_MISSING_CURSOR_BOUNDARY",
            name="Missing cursor boundary",
            collector_cursor="pending:missing-boundary:recovered-high-water:40",
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.flush()
        session.add(
            Video(
                channel_id=channel.id,
                youtube_video_id="missing-boundary",
                title="Confirmed unavailable boundary",
                published_at=boundary_published_at,
                metadata_hash="missing-boundary".ljust(64, "0"),
                source_audit={"classification": "confirmed_unavailable"},
                availability_status=AvailabilityStatus.UNAVAILABLE,
                provenance=Provenance.YOUTUBE_PUBLIC,
            )
        )
        session.commit()
        provider = BoundaryRecoveryProbeProvider(observed_at)

        job = asyncio.run(
            collect_channel(
                session,
                settings=harness.settings,
                channel=channel,
                provider=provider,
                idempotency_key="recover-missing-cursor-boundary",
                correlation_id="recover-missing-cursor-boundary-correlation",
            )
        )

        assert job.status == JobStatus.SUCCEEDED
        assert provider.missing_boundary_published_at is not None
        assert provider.missing_boundary_published_at.replace(tzinfo=UTC) == boundary_published_at
        assert channel.collector_cursor == "video:recovered-high-water"


def test_public_refresh_scheduler_uses_video_age_tiers(
    harness: AppHarness,
) -> None:
    now = datetime(2026, 7, 29, 12, tzinfo=UTC)
    cases = [
        ("new-due", 2, 16),
        ("same-day-not-due", 10, 20),
        ("day-two-due", 30, 121),
        ("week-not-due", 72, 300),
        ("older-due", 24 * 15, 1_441),
    ]
    with harness.session() as session:
        organization = create_organization(session, slug="refresh-tiers")
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="PUBLIC_REFRESH_TIERS",
            name="Public refresh tiers",
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.flush()
        for video_id, age_hours, minutes_since_snapshot in cases:
            video = Video(
                channel_id=channel.id,
                youtube_video_id=video_id,
                title=video_id,
                published_at=now - timedelta(hours=age_hours),
                metadata_hash=video_id.ljust(64, "0"),
                source_audit={
                    "format_classification": {"version": VIDEO_FORMAT_CLASSIFICATION_VERSION}
                },
                provenance=Provenance.YOUTUBE_PUBLIC,
            )
            session.add(video)
            session.flush()
            observed_at = now - timedelta(minutes=minutes_since_snapshot)
            session.add(
                VideoStatisticSnapshot(
                    video_id=video.id,
                    observed_at=observed_at,
                    observation_window_start=observed_at.replace(second=0, microsecond=0),
                    view_count=100,
                    source=Provenance.YOUTUBE_PUBLIC,
                )
            )
        session.commit()

        due_ids = due_public_video_refresh_ids(
            session,
            settings=harness.settings,
            channel=channel,
            now=now,
        )

    assert due_ids == ["new-due", "day-two-due"]


def test_public_refresh_scheduler_prioritizes_classification_backfill(
    harness: AppHarness,
) -> None:
    now = datetime(2026, 7, 31, 8, tzinfo=UTC)
    harness.settings.youtube_derived_analytics_external_approval = True
    harness.settings.advanced_derived_metrics = True
    harness.settings.policy_amendment_accepted_at = now
    with harness.session() as session:
        organization = create_organization(session, slug="classification-backfill")
        session.add(
            AppSetting(
                organization_id=organization.id,
                key="policy_amendment_accepted_at",
                value=now.isoformat(),
            )
        )
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_CLASSIFICATION_BACKFILL",
            name="Classification backfill",
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.flush()
        stale = Video(
            channel_id=channel.id,
            youtube_video_id="stale-classification",
            title="Previously collected video",
            description="",
            tags=[],
            published_at=now - timedelta(days=1),
            duration_seconds=120,
            thumbnails={},
            metadata_hash="a" * 64,
            source_audit={"collector": "YouTubeOfficialProvider/v1"},
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        current = Video(
            channel_id=channel.id,
            youtube_video_id="current-classification",
            title="Current classification",
            description="",
            tags=[],
            published_at=now - timedelta(days=1),
            duration_seconds=120,
            thumbnails={},
            metadata_hash="b" * 64,
            source_audit={
                "format_classification": {"version": VIDEO_FORMAT_CLASSIFICATION_VERSION}
            },
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add_all([stale, current])
        session.flush()
        for video in (stale, current):
            session.add(
                VideoStatisticSnapshot(
                    video_id=video.id,
                    observed_at=now,
                    observation_window_start=now.replace(second=0, microsecond=0),
                    view_count=100,
                    source=Provenance.YOUTUBE_PUBLIC,
                )
            )
        session.commit()

        due_ids = due_public_video_refresh_ids(
            session,
            settings=harness.settings,
            channel=channel,
            now=now,
        )

    assert due_ids == ["stale-classification"]


def test_public_refresh_scheduler_keeps_active_lifecycle_events_due(
    harness: AppHarness,
) -> None:
    now = datetime(2026, 7, 30, 12, tzinfo=UTC)
    bounded_settings = harness.settings.model_copy(update={"max_refresh_videos_per_cycle": 50})
    with harness.session() as session:
        organization = create_organization(session, slug="refresh-long-tail")
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_REFRESH_LONG_TAIL",
            name="Refresh long tail",
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.flush()
        for index in range(200):
            video = Video(
                channel_id=channel.id,
                youtube_video_id=f"recently-observed-{index:03d}",
                title=f"Recently observed {index}",
                description="",
                tags=[],
                published_at=now - timedelta(days=30, minutes=-index),
                duration_seconds=60,
                thumbnails={},
                metadata_hash=f"{index:064x}"[-64:],
                source_audit={
                    "format_classification": {"version": VIDEO_FORMAT_CLASSIFICATION_VERSION}
                },
                provenance=Provenance.YOUTUBE_PUBLIC,
            )
            session.add(video)
            session.flush()
            session.add(
                VideoStatisticSnapshot(
                    video_id=video.id,
                    observed_at=now,
                    observation_window_start=now.replace(second=0, microsecond=0),
                    view_count=100,
                    source=Provenance.YOUTUBE_PUBLIC,
                )
            )
        oldest = Video(
            channel_id=channel.id,
            youtube_video_id="overdue-oldest-record",
            title="Overdue oldest record",
            description="",
            tags=[],
            published_at=now - timedelta(days=365),
            event_state=EventState.UPCOMING,
            duration_seconds=60,
            thumbnails={},
            metadata_hash="f" * 64,
            source_audit={
                "format_classification": {"version": VIDEO_FORMAT_CLASSIFICATION_VERSION}
            },
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(oldest)
        session.flush()
        old_observation = now - timedelta(days=2)
        session.add(
            VideoStatisticSnapshot(
                video_id=oldest.id,
                observed_at=old_observation,
                observation_window_start=old_observation.replace(
                    second=0,
                    microsecond=0,
                ),
                view_count=100,
                source=Provenance.YOUTUBE_PUBLIC,
            )
        )
        session.commit()

        due_ids = due_public_video_refresh_ids(
            session,
            settings=bounded_settings,
            channel=channel,
            now=now,
        )

    assert due_ids == ["overdue-oldest-record"]


def test_demo_onboarding_channels_remain_explicitly_synthetic(
    harness: AppHarness,
) -> None:
    harness.settings.demo_mode = True
    with harness.session() as session:
        organization = create_organization(session, slug="demo-onboarding")
        create_user(
            session,
            organization,
            email="demo-onboarding-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        session.commit()

    csrf = login(harness.client, "demo-onboarding-admin@example.test")
    created = harness.client.post(
        "/api/channels",
        json={
            "channel_reference": "DEMO_ONBOARDING_CHANNEL",
            "name": "Synthetic onboarding competitor",
            "kind": "competitor",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert created.status_code == 201, created.text
    channel = created.json()
    assert channel["synthetic"] is True
    assert channel["provenance"] == Provenance.DEMO.value

    refreshed = harness.client.post(
        f"/api/channels/{channel['id']}/refresh",
        json={},
        headers={"X-CSRF-Token": csrf},
    )
    assert refreshed.status_code == 202, refreshed.text
    job_id = refreshed.json()["id"]
    worker_result = run_local_worker_cycle(
        harness.database,
        settings=harness.settings,
        owner_token="test-demo-onboarding-worker",
        max_jobs=1,
    )
    assert worker_result["succeeded"] == 1
    with harness.session() as session:
        completed_job = session.get(CollectionJob, job_id)
        assert completed_job is not None
        assert completed_job.status == JobStatus.SUCCEEDED
        videos = session.scalars(select(Video).where(Video.channel_id == channel["id"])).all()
        assert videos
        assert all(video.synthetic for video in videos)
        assert {video.provenance for video in videos} == {Provenance.DEMO}
