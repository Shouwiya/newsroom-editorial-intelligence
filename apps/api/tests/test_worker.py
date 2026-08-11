from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

from pytest import MonkeyPatch
from sqlalchemy import select

from app import worker
from app.enums import (
    ChannelKind,
    FreshnessStatus,
    JobStatus,
    MomentumStatus,
    Provenance,
    RecommendationStatus,
    Role,
)
from app.models import (
    Alert,
    AppSetting,
    Channel,
    ChannelStatisticSnapshot,
    CollectionJob,
    DerivedVideoMetric,
    Organization,
    OwnedAnalyticsSnapshot,
    QuotaUsage,
    Recommendation,
    RecommendationOutcome,
    Report,
    Video,
    VideoStatisticSnapshot,
)
from app.services.retention import (
    PUBLIC_CHANNEL_REDACTED_NAME,
    PUBLIC_VIDEO_REDACTED_TITLE,
)

from .conftest import AppHarness, create_user, login


def _approve_youtube_derivation(
    harness: AppHarness,
    *,
    organization_ids: list[int],
) -> None:
    approved_at = datetime.now(UTC)
    harness.settings.youtube_derived_analytics_external_approval = True
    harness.settings.advanced_derived_metrics = True
    harness.settings.policy_amendment_accepted_at = approved_at
    with harness.session() as session:
        session.add_all(
            [
                AppSetting(
                    organization_id=organization_id,
                    key="policy_amendment_accepted_at",
                    value=approved_at.isoformat(),
                )
                for organization_id in organization_ids
            ]
        )
        session.commit()


def test_outcome_windows_require_nearby_valid_snapshots_and_preserve_estimation(
    harness: AppHarness,
    monkeypatch: MonkeyPatch,
) -> None:
    now = datetime.now(UTC).replace(second=0, microsecond=0)
    published_at = now - timedelta(days=8)
    with harness.session() as session:
        organization = Organization(name="Outcome Test Organization", slug="outcome-test")
        session.add(organization)
        session.flush()
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="OWNED_OUTCOME_CHANNEL",
            name="Owned Outcome Channel",
            kind=ChannelKind.OWNED,
            provenance=Provenance.MANUAL,
        )
        session.add(channel)
        session.flush()
        video = Video(
            channel_id=channel.id,
            youtube_video_id="outcome-video",
            title="Outcome test video",
            description="",
            published_at=published_at,
            metadata_hash="b" * 64,
            provenance=Provenance.MANUAL,
        )
        session.add(video)
        session.flush()
        session.add_all(
            [
                VideoStatisticSnapshot(
                    video_id=video.id,
                    observed_at=published_at + timedelta(hours=1),
                    observation_window_start=published_at + timedelta(hours=1),
                    view_count=100,
                    source=Provenance.MANUAL,
                    validity_status="valid",
                    estimated=False,
                ),
                VideoStatisticSnapshot(
                    video_id=video.id,
                    observed_at=published_at + timedelta(hours=6),
                    observation_window_start=published_at + timedelta(hours=6),
                    view_count=9_999,
                    source=Provenance.YOUTUBE_PUBLIC,
                    validity_status="valid",
                    estimated=False,
                ),
                VideoStatisticSnapshot(
                    video_id=video.id,
                    observed_at=published_at + timedelta(hours=6),
                    observation_window_start=published_at + timedelta(hours=6),
                    view_count=600,
                    source=Provenance.MANUAL,
                    validity_status="valid",
                    estimated=True,
                ),
                VideoStatisticSnapshot(
                    video_id=video.id,
                    observed_at=published_at + timedelta(hours=24),
                    observation_window_start=published_at + timedelta(hours=24),
                    view_count=2_400,
                    source=Provenance.MANUAL,
                    validity_status="unavailable",
                    estimated=False,
                ),
            ]
        )
        recommendation = Recommendation(
            organization_id=organization.id,
            recommendation_type="outcome_test",
            valid_until=published_at + timedelta(hours=1),
            evidence={},
            suggested_action="Measure the linked upload.",
            suggested_titles=[],
            thumbnail_direction="No direction for this test.",
            format_recommendation="standard",
            suggested_publication_window="Test window",
            confidence="low",
            expected_range="No estimate",
            status=RecommendationStatus.PUBLISHED,
            linked_video_id=video.id,
        )
        session.add(recommendation)
        session.flush()
        session.add(
            RecommendationOutcome(
                recommendation_id=recommendation.id,
                published_video_id=video.id,
            )
        )
        session.commit()
        recommendation_id = recommendation.id
        organization_id = organization.id

    _approve_youtube_derivation(harness, organization_ids=[organization_id])

    monkeypatch.setattr(worker, "_database", lambda: harness.database)
    monkeypatch.setattr(worker, "settings", harness.settings)
    result = worker.evaluate_workflows.run()

    with harness.session() as session:
        recommendation = session.get(Recommendation, recommendation_id)
        outcome = session.scalar(
            select(RecommendationOutcome).where(
                RecommendationOutcome.recommendation_id == recommendation_id
            )
        )
        assert recommendation is not None
        assert outcome is not None
        assert result["outcome_windows_measured"] == 1
        assert set(outcome.outcomes_by_window) == {"6h"}
        assert outcome.outcomes_by_window["6h"] == {
            "view_count": 600,
            "observed_at": (published_at + timedelta(hours=6)).isoformat(),
            "target_age_hours": 6,
            "observed_age_hours": 6.0,
            "estimated": True,
            "source": Provenance.MANUAL.value,
        }
        assert recommendation.status == RecommendationStatus.MEASURING


def test_quota_alerts_cover_every_tenant_with_scoped_cooldowns(
    harness: AppHarness,
    monkeypatch: MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    with harness.session() as session:
        organizations = [
            Organization(name="Quota Tenant One", slug="quota-tenant-one"),
            Organization(name="Quota Tenant Two", slug="quota-tenant-two"),
        ]
        session.add_all(organizations)
        session.flush()
        organization_ids = [organization.id for organization in organizations]
        quota_date = worker.QuotaService(session, harness.settings).quota_date(now)
        session.add(
            QuotaUsage(
                usage_date=quota_date,
                endpoint="channels.list",
                units=8,
                request_count=8,
            )
        )
        session.commit()

    _approve_youtube_derivation(harness, organization_ids=organization_ids)

    monkeypatch.setattr(worker, "_database", lambda: harness.database)
    monkeypatch.setattr(worker, "settings", harness.settings)

    first = worker.evaluate_workflows.run()
    second = worker.evaluate_workflows.run()

    assert first["alerts_created"] == 2
    assert second["alerts_created"] == 0
    with harness.session() as session:
        alerts = session.scalars(
            select(Alert)
            .where(Alert.alert_type == "quota_threshold")
            .order_by(Alert.organization_id)
        ).all()
        assert {alert.organization_id for alert in alerts} == set(organization_ids)
        assert len({alert.fingerprint for alert in alerts}) == 2
        for alert in alerts:
            assert (
                alert.fingerprint
                == hashlib.sha256(
                    f"quota:{alert.organization_id}:{quota_date}:warning".encode()
                ).hexdigest()
            )

        first_tenant_alert = next(
            alert for alert in alerts if alert.organization_id == organization_ids[0]
        )
        first_tenant_alert.created_at = now - timedelta(
            minutes=harness.settings.alert_cooldown_minutes + 1
        )
        session.commit()

    third = worker.evaluate_workflows.run()

    assert third["alerts_created"] == 1
    with harness.session() as session:
        alerts = session.scalars(
            select(Alert)
            .where(Alert.alert_type == "quota_threshold")
            .order_by(Alert.organization_id, Alert.created_at)
        ).all()
        assert len(alerts) == 3
        assert sum(alert.organization_id == organization_ids[0] for alert in alerts) == 2
        assert sum(alert.organization_id == organization_ids[1] for alert in alerts) == 1


def test_retention_redacts_expired_public_metadata_and_source_specific_snapshots(
    harness: AppHarness,
    monkeypatch: MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    with harness.session() as session:
        organization = Organization(name="Retention Test Organization", slug="retention-test")
        session.add(organization)
        session.flush()
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="PUBLIC_RETENTION_CHANNEL",
            name="Public retention channel",
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.flush()
        video = Video(
            channel_id=channel.id,
            youtube_video_id="retention-video",
            title="Metadata that must expire",
            description="Old public description",
            tags=["old"],
            thumbnails={"default": {"url": "https://example.test/old.jpg"}},
            published_at=now - timedelta(days=800),
            last_metadata_refresh_at=now - timedelta(days=31),
            metadata_hash="c" * 64,
            compliance_refresh_due_at=now - timedelta(days=1),
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(video)
        session.flush()
        session.add_all(
            [
                VideoStatisticSnapshot(
                    video_id=video.id,
                    observed_at=now - timedelta(days=31),
                    observation_window_start=now - timedelta(days=31),
                    view_count=100,
                    source=Provenance.YOUTUBE_PUBLIC,
                ),
                VideoStatisticSnapshot(
                    video_id=video.id,
                    observed_at=now - timedelta(days=731),
                    observation_window_start=now - timedelta(days=731),
                    view_count=50,
                    source=Provenance.GNN_AUTHORIZED,
                ),
            ]
        )
        session.commit()
        video_id = video.id
        channel_id = channel.id

    monkeypatch.setattr(worker, "_database", lambda: harness.database)
    monkeypatch.setattr(worker, "settings", harness.settings)
    result = worker.enforce_retention.run()

    with harness.session() as session:
        video = session.get(Video, video_id)
        channel = session.get(Channel, channel_id)
        assert video is not None
        assert channel is not None
        assert video.title == PUBLIC_VIDEO_REDACTED_TITLE
        assert video.description == ""
        assert video.tags == []
        assert video.thumbnails == {}
        assert channel.freshness_status == FreshnessStatus.STALE
        assert session.scalar(select(VideoStatisticSnapshot)) is None
    assert result == {
        "public_snapshots_deleted": 1,
        "owned_snapshots_deleted": 1,
        "public_metadata_redacted": 1,
    }


def test_retention_honors_tenant_overrides_and_expires_owned_analytics(
    harness: AppHarness,
    monkeypatch: MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    with harness.session() as session:
        short_org = Organization(name="Short Retention", slug="short-retention")
        fallback_org = Organization(name="Fallback Retention", slug="fallback-retention")
        session.add_all([short_org, fallback_org])
        session.flush()
        session.add_all(
            [
                AppSetting(
                    organization_id=short_org.id,
                    key="public_statistics_retention_days",
                    value=5,
                ),
                AppSetting(
                    organization_id=short_org.id,
                    key="owned_statistics_retention_days",
                    value=30,
                ),
                AppSetting(
                    organization_id=short_org.id,
                    key="metadata_retention_days",
                    value=5,
                ),
                AppSetting(
                    organization_id=fallback_org.id,
                    key="public_statistics_retention_days",
                    value=0,
                ),
                AppSetting(
                    organization_id=fallback_org.id,
                    key="owned_statistics_retention_days",
                    value="30",
                ),
                AppSetting(
                    organization_id=fallback_org.id,
                    key="metadata_retention_days",
                    value=True,
                ),
            ]
        )
        video_ids: dict[str, str] = {}
        channel_ids: dict[str, str] = {}
        for label, organization in (
            ("short", short_org),
            ("fallback", fallback_org),
        ):
            channel = Channel(
                organization_id=organization.id,
                youtube_channel_id=f"{label.upper()}_RETENTION_CHANNEL",
                name=f"{label.title()} retention channel",
                provenance=Provenance.YOUTUBE_PUBLIC,
            )
            session.add(channel)
            session.flush()
            video = Video(
                channel_id=channel.id,
                youtube_video_id=f"{label}-retention-video",
                title=f"{label.title()} metadata",
                description=f"{label.title()} description",
                tags=[label],
                thumbnails={"default": {"url": f"https://example.test/{label}.jpg"}},
                published_at=now - timedelta(days=100),
                last_metadata_refresh_at=now - timedelta(days=10),
                metadata_hash=label[0] * 64,
                compliance_refresh_due_at=now - timedelta(days=1),
                provenance=Provenance.YOUTUBE_PUBLIC,
            )
            session.add(video)
            session.flush()
            session.add_all(
                [
                    VideoStatisticSnapshot(
                        video_id=video.id,
                        observed_at=now - timedelta(days=10),
                        observation_window_start=now - timedelta(days=10),
                        view_count=100,
                        source=Provenance.YOUTUBE_PUBLIC,
                    ),
                    VideoStatisticSnapshot(
                        video_id=video.id,
                        observed_at=now - timedelta(days=40),
                        observation_window_start=now - timedelta(days=40),
                        view_count=50,
                        source=Provenance.GNN_AUTHORIZED,
                    ),
                    OwnedAnalyticsSnapshot(
                        organization_id=organization.id,
                        video_id=video.id,
                        observed_at=now - timedelta(days=40),
                        metric_scope="channel_owned_video_daily",
                        impressions=1_000,
                    ),
                ]
            )
            video_ids[label] = video.id
            channel_ids[label] = channel.id
        session.commit()

    monkeypatch.setattr(worker, "_database", lambda: harness.database)
    monkeypatch.setattr(worker, "settings", harness.settings)
    result = worker.enforce_retention.run()

    with harness.session() as session:
        short_video = session.get(Video, video_ids["short"])
        fallback_video = session.get(Video, video_ids["fallback"])
        short_channel = session.get(Channel, channel_ids["short"])
        fallback_channel = session.get(Channel, channel_ids["fallback"])
        assert short_video is not None
        assert fallback_video is not None
        assert short_channel is not None
        assert fallback_channel is not None
        assert short_video.title == PUBLIC_VIDEO_REDACTED_TITLE
        assert short_video.source_audit["retention_days"] == 5
        assert short_channel.freshness_status == FreshnessStatus.STALE
        assert fallback_video.title == "Fallback metadata"
        assert fallback_video.description == "Fallback description"
        assert fallback_channel.freshness_status == FreshnessStatus.NEVER_COLLECTED
        assert (
            session.scalars(
                select(VideoStatisticSnapshot).where(
                    VideoStatisticSnapshot.video_id == video_ids["short"]
                )
            ).all()
            == []
        )
        assert (
            len(
                session.scalars(
                    select(VideoStatisticSnapshot).where(
                        VideoStatisticSnapshot.video_id == video_ids["fallback"]
                    )
                ).all()
            )
            == 2
        )
        assert (
            session.scalar(
                select(OwnedAnalyticsSnapshot).where(
                    OwnedAnalyticsSnapshot.video_id == video_ids["short"]
                )
            )
            is None
        )
        assert (
            session.scalar(
                select(OwnedAnalyticsSnapshot).where(
                    OwnedAnalyticsSnapshot.video_id == video_ids["fallback"]
                )
            )
            is not None
        )
    assert result == {
        "public_snapshots_deleted": 1,
        "owned_snapshots_deleted": 2,
        "public_metadata_redacted": 1,
    }


def test_retention_covers_channel_data_and_public_derived_metrics_per_tenant(
    harness: AppHarness,
    monkeypatch: MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    with harness.session() as session:
        short_org = Organization(name="Short Channel Retention", slug="short-channel-retention")
        fallback_org = Organization(
            name="Fallback Channel Retention",
            slug="fallback-channel-retention",
        )
        session.add_all([short_org, fallback_org])
        session.flush()
        session.add_all(
            [
                AppSetting(
                    organization_id=short_org.id,
                    key="public_statistics_retention_days",
                    value=5,
                ),
                AppSetting(
                    organization_id=short_org.id,
                    key="owned_statistics_retention_days",
                    value=30,
                ),
                AppSetting(
                    organization_id=short_org.id,
                    key="metadata_retention_days",
                    value=5,
                ),
            ]
        )
        channel_ids: dict[str, str] = {}
        video_ids: dict[str, str] = {}
        metric_ids: dict[str, str] = {}
        snapshot_ids: dict[str, dict[str, str]] = {}
        for label, organization in (("short", short_org), ("fallback", fallback_org)):
            channel = Channel(
                organization_id=organization.id,
                youtube_channel_id=f"{label.upper()}_PUBLIC_CHANNEL",
                name=f"{label.title()} configured channel",
                handle=f"@{label}",
                thumbnail_url=f"https://example.test/{label}.jpg",
                description=f"{label.title()} public description",
                uploads_playlist_id=f"UU_{label.upper()}",
                country="PK",
                default_language="en",
                first_seen_at=now - timedelta(days=10),
                last_successfully_refreshed_at=now - timedelta(days=10),
                provenance=Provenance.YOUTUBE_PUBLIC,
            )
            session.add(channel)
            session.flush()
            video = Video(
                channel_id=channel.id,
                youtube_video_id=f"{label}-derived-video",
                title=f"{label.title()} derived video",
                description="Current metadata",
                published_at=now - timedelta(days=60),
                last_metadata_refresh_at=now,
                metadata_hash=label[0] * 64,
                provenance=Provenance.YOUTUBE_PUBLIC,
            )
            session.add(video)
            session.flush()
            public_snapshot = ChannelStatisticSnapshot(
                channel_id=channel.id,
                observed_at=now - timedelta(days=10),
                observation_window_start=now - timedelta(days=10),
                total_view_count=1_000,
                source=Provenance.YOUTUBE_PUBLIC,
            )
            owned_snapshot = ChannelStatisticSnapshot(
                channel_id=channel.id,
                observed_at=now - timedelta(days=40),
                observation_window_start=now - timedelta(days=40),
                total_view_count=900,
                source=Provenance.GNN_AUTHORIZED,
            )
            metric = DerivedVideoMetric(
                video_id=video.id,
                calculated_at=now - timedelta(days=10),
                video_age_hours=1_200,
                lifetime_views_per_hour=10,
                momentum_status=MomentumStatus.STABLE,
                confidence="medium",
            )
            session.add_all([public_snapshot, owned_snapshot, metric])
            session.flush()
            channel_ids[label] = channel.id
            video_ids[label] = video.id
            metric_ids[label] = metric.id
            snapshot_ids[label] = {
                "public": public_snapshot.id,
                "owned": owned_snapshot.id,
            }
        session.commit()

    monkeypatch.setattr(worker, "_database", lambda: harness.database)
    monkeypatch.setattr(worker, "settings", harness.settings)
    result = worker.enforce_retention.run()

    with harness.session() as session:
        short_channel = session.get(Channel, channel_ids["short"])
        fallback_channel = session.get(Channel, channel_ids["fallback"])
        assert short_channel is not None
        assert fallback_channel is not None
        assert short_channel.name == PUBLIC_CHANNEL_REDACTED_NAME
        assert short_channel.youtube_channel_id == "SHORT_PUBLIC_CHANNEL"
        assert short_channel.uploads_playlist_id is None
        assert short_channel.handle is None
        assert short_channel.thumbnail_url is None
        assert short_channel.description is None
        assert short_channel.country is None
        assert short_channel.default_language is None
        assert short_channel.freshness_status == FreshnessStatus.STALE
        assert fallback_channel.handle == "@fallback"
        assert fallback_channel.thumbnail_url == "https://example.test/fallback.jpg"
        assert fallback_channel.description == "Fallback public description"
        assert fallback_channel.country == "PK"
        assert fallback_channel.default_language == "en"
        assert fallback_channel.freshness_status == FreshnessStatus.NEVER_COLLECTED

        assert session.get(DerivedVideoMetric, metric_ids["short"]) is None
        assert session.get(DerivedVideoMetric, metric_ids["fallback"]) is not None
        assert (
            session.get(
                ChannelStatisticSnapshot,
                snapshot_ids["short"]["public"],
            )
            is None
        )
        assert (
            session.get(
                ChannelStatisticSnapshot,
                snapshot_ids["short"]["owned"],
            )
            is None
        )
        assert (
            session.get(
                ChannelStatisticSnapshot,
                snapshot_ids["fallback"]["public"],
            )
            is not None
        )
        assert (
            session.get(
                ChannelStatisticSnapshot,
                snapshot_ids["fallback"]["owned"],
            )
            is not None
        )
        assert session.get(Video, video_ids["short"]) is not None
        assert session.get(Video, video_ids["fallback"]) is not None
    assert result == {
        "public_snapshots_deleted": 1,
        "owned_snapshots_deleted": 1,
        "public_metadata_redacted": 1,
    }


def test_settings_returns_resolved_retention_overrides(harness: AppHarness) -> None:
    with harness.session() as session:
        organization = Organization(name="Settings Retention", slug="settings-retention")
        session.add(organization)
        session.flush()
        create_user(
            session,
            organization,
            email="retention-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        session.add_all(
            [
                AppSetting(
                    organization_id=organization.id,
                    key="public_statistics_retention_days",
                    value=7,
                ),
                AppSetting(
                    organization_id=organization.id,
                    key="owned_statistics_retention_days",
                    value=365,
                ),
                AppSetting(
                    organization_id=organization.id,
                    key="metadata_retention_days",
                    value=9,
                ),
            ]
        )
        session.commit()

    login(harness.client, "retention-admin@example.test")
    response = harness.client.get("/api/settings")

    assert response.status_code == 200, response.text
    compliance = response.json()["compliance"]
    assert compliance["retention_days"] == 7
    assert compliance["public_statistics_retention_days"] == 7
    assert compliance["owned_statistics_retention_days"] == 365
    assert compliance["metadata_retention_days"] == 9


def test_stale_running_jobs_are_recovered_for_operator_retry(
    harness: AppHarness,
    monkeypatch: MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    with harness.session() as session:
        organization = Organization(name="Stale Job Organization", slug="stale-job")
        session.add(organization)
        session.flush()
        job = CollectionJob(
            organization_id=organization.id,
            job_type="collect_channel",
            idempotency_key="stale-job-key",
            status=JobStatus.RUNNING,
            started_at=now - timedelta(minutes=31),
            attempts=1,
            correlation_id="stale-job-correlation",
        )
        session.add(job)
        session.commit()
        job_id = job.id

    monkeypatch.setattr(worker, "_database", lambda: harness.database)
    monkeypatch.setattr(worker, "settings", harness.settings)
    result = worker.reap_stale_jobs.run()

    with harness.session() as session:
        job = session.get(CollectionJob, job_id)
        assert job is not None
        assert job.status == JobStatus.FAILED
        assert job.error_summary == "worker_lost_or_timed_out"
        assert job.result["recovered_by"] == "gnn.reap_stale_jobs"
    assert result == {"stale_jobs_recovered": 1}


def test_daily_report_scheduler_consumes_org_settings_and_is_idempotent(
    harness: AppHarness,
    monkeypatch: MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    with harness.session() as session:
        organization = Organization(
            name="Scheduled Report Organization",
            slug="scheduled-report",
            timezone="UTC",
        )
        session.add(organization)
        session.flush()
        session.add_all(
            [
                AppSetting(
                    organization_id=organization.id,
                    key="daily_report_hour",
                    value=now.hour,
                ),
                AppSetting(
                    organization_id=organization.id,
                    key="daily_report_minute",
                    value=now.minute,
                ),
                AppSetting(
                    organization_id=organization.id,
                    key="report_frequency",
                    value="daily",
                ),
            ]
        )
        session.commit()

    monkeypatch.setattr(worker, "_database", lambda: harness.database)
    monkeypatch.setattr(worker, "settings", harness.settings)
    first = worker.generate_daily_reports.run()
    second = worker.generate_daily_reports.run()

    assert first == {"generated": 1, "skipped": 0}
    assert second == {"generated": 0, "skipped": 1}


def test_report_scheduler_generates_configured_daily_and_48_hour_reports(
    harness: AppHarness,
    monkeypatch: MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    with harness.session() as session:
        organization = Organization(
            name="Dual Cadence Report Organization",
            slug="dual-cadence-report",
            timezone="UTC",
        )
        session.add(organization)
        session.flush()
        session.add_all(
            [
                AppSetting(
                    organization_id=organization.id,
                    key="daily_report_hour",
                    value=now.hour,
                ),
                AppSetting(
                    organization_id=organization.id,
                    key="daily_report_minute",
                    value=now.minute,
                ),
                AppSetting(
                    organization_id=organization.id,
                    key="report_frequency",
                    value="daily_and_48_hour",
                ),
            ]
        )
        session.commit()
        organization_id = organization.id

    monkeypatch.setattr(worker, "_database", lambda: harness.database)
    monkeypatch.setattr(worker, "settings", harness.settings)
    first = worker.generate_daily_reports.run()
    second = worker.generate_daily_reports.run()

    assert first == {"generated": 2, "skipped": 0}
    assert second == {"generated": 0, "skipped": 2}
    with harness.session() as session:
        reports = session.scalars(
            select(Report).where(Report.organization_id == organization_id)
        ).all()
        assert {report.report_type for report in reports} == {"daily", "48_hour"}
