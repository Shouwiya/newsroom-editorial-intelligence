from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select

from app.enums import FreshnessStatus, JobStatus, Provenance, Role
from app.models import (
    AppSetting,
    AuditLog,
    Channel,
    ChannelStatisticSnapshot,
    CollectionJob,
    OperationalLease,
    Program,
    ProgramAlias,
    QuotaUsage,
    ReviewItem,
    ReviewItemHistory,
    ServiceHeartbeat,
    Topic,
    Video,
    VideoStatisticSnapshot,
    VideoTopic,
    YouTubeQuotaRequest,
)
from app.services.collection_reset import (
    RESET_CONFIRMATION,
    build_collection_reset_plan,
    execute_collection_reset,
)

from .conftest import AppHarness, create_organization, create_user


def test_guarded_collection_reset_deletes_only_collection_derived_data(
    harness: AppHarness,
) -> None:
    now = datetime(2026, 8, 4, 12, tzinfo=UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="safe-reset")
        administrator = create_user(
            session,
            organization,
            email="safe-reset-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_SAFE_RESET",
            uploads_playlist_id="UU_SAFE_RESET",
            name="Safe reset channel",
            collector_cursor="video:old-high-water",
            last_successfully_refreshed_at=now,
            last_uploads_discovered_at=now,
            last_channel_statistics_refreshed_at=now,
            freshness_status=FreshnessStatus.FRESH,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.flush()
        program = Program(
            organization_id=organization.id,
            channel_id=channel.id,
            canonical_name="Permanent bulletin",
            normalized_name="permanent bulletin",
        )
        session.add(program)
        session.flush()
        session.add(
            ProgramAlias(program_id=program.id, alias="Bulletin", normalized_alias="bulletin")
        )
        session.add(
            AppSetting(
                organization_id=organization.id,
                key="automatic_channel_refresh_enabled",
                value=True,
                updated_by_id=administrator.id,
            )
        )
        session.add(
            AuditLog(
                organization_id=organization.id,
                actor_user_id=administrator.id,
                action="channel.create",
                object_type="channel",
                object_id=channel.id,
                correlation_id="safe-reset-audit",
            )
        )
        session.add(
            QuotaUsage(
                usage_date=date(2026, 8, 4),
                endpoint="videos.list",
                units=1,
                request_count=1,
            )
        )
        video = Video(
            channel_id=channel.id,
            youtube_video_id="safe-reset-video",
            title="Collected video",
            published_at=now - timedelta(hours=2),
            metadata_hash="a" * 64,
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
        session.add(
            ChannelStatisticSnapshot(
                channel_id=channel.id,
                observed_at=now,
                observation_window_start=now.replace(second=0, microsecond=0),
                subscriber_count=100,
                source=Provenance.YOUTUBE_PUBLIC,
            )
        )
        auto_review = ReviewItem(
            organization_id=organization.id,
            item_type="unresolved_program_match",
            source_key="auto:safe-reset-video",
            source="deterministic_evidence",
            channel_id=channel.id,
            video_id=video.id,
            evidence={},
            suggested_action="Review the match.",
        )
        manual_review = ReviewItem(
            organization_id=organization.id,
            item_type="editorial_note",
            source_key="manual:safe-reset-video",
            source="editorial_proposal",
            channel_id=channel.id,
            video_id=video.id,
            evidence={},
            suggested_action="Preserve this proposal.",
        )
        session.add_all([auto_review, manual_review])
        session.flush()
        session.add(
            ReviewItemHistory(
                review_item_id=auto_review.id,
                to_status="pending",
                action="source_detected",
            )
        )
        topic = Topic(
            organization_id=organization.id,
            canonical_label="Auto topic",
        )
        session.add(topic)
        session.flush()
        session.add(
            VideoTopic(
                video_id=video.id,
                topic_id=topic.id,
                confidence=0.8,
                tag_origin="gnn_derived",
                editorially_confirmed=False,
            )
        )
        job = CollectionJob(
            organization_id=organization.id,
            channel_id=channel.id,
            job_type="collect_channel",
            idempotency_key="safe-reset-job",
            status=JobStatus.SUCCEEDED,
            correlation_id="safe-reset-job",
        )
        session.add(job)
        session.flush()
        quota_request = YouTubeQuotaRequest(
            usage_date=date(2026, 8, 4),
            endpoint="videos.list",
            units=1,
            channel_id=channel.id,
            collection_job_id=job.id,
            success=True,
        )
        session.add(quota_request)
        session.add(
            OperationalLease(
                lock_key="expired-reset-lease",
                owner_token="stopped-worker",
                acquired_at=now - timedelta(minutes=2),
                heartbeat_at=now - timedelta(minutes=2),
                expires_at=now - timedelta(minutes=1),
            )
        )
        session.add(ServiceHeartbeat(service_name="worker", observed_at=now, status="healthy"))
        session.commit()

        plan = build_collection_reset_plan(session, now=now)
        assert plan.blockers == ()
        assert plan.delete_counts["videos"] == 1
        assert plan.delete_counts["review_items"] == 1
        assert plan.delete_counts["topics"] == 1
        assert plan.preserved_counts["youtube_quota_requests"] == 1

        executed = execute_collection_reset(
            session,
            confirmation=RESET_CONFIRMATION,
            now=now,
        )
        session.commit()
        assert executed == plan
        session.expire_all()

        assert session.scalar(select(func.count(Video.id))) == 0
        assert session.scalar(select(func.count(ChannelStatisticSnapshot.id))) == 0
        assert session.scalar(select(func.count(CollectionJob.id))) == 0
        assert session.scalar(select(func.count(Topic.id))) == 0
        assert session.scalar(select(func.count(ServiceHeartbeat.service_name))) == 0
        assert session.scalar(select(func.count(OperationalLease.lock_key))) == 0
        assert session.scalar(select(func.count(ReviewItem.id))) == 1
        preserved_review = session.scalar(select(ReviewItem))
        assert preserved_review is not None
        assert preserved_review.id == manual_review.id
        assert preserved_review.video_id is None

        preserved_quota_request = session.get(YouTubeQuotaRequest, quota_request.id)
        assert preserved_quota_request is not None
        assert preserved_quota_request.collection_job_id is None
        assert session.scalar(select(func.count(QuotaUsage.id))) == 1
        assert session.scalar(select(func.count(AuditLog.id))) == 1
        assert session.scalar(select(func.count(Program.id))) == 1
        assert session.scalar(select(func.count(ProgramAlias.id))) == 1
        assert session.scalar(select(func.count(AppSetting.id))) == 1
        preserved_channel = session.get(Channel, channel.id)
        assert preserved_channel is not None
        assert preserved_channel.uploads_playlist_id == "UU_SAFE_RESET"
        assert preserved_channel.collector_cursor is None
        assert preserved_channel.freshness_status == FreshnessStatus.NEVER_COLLECTED


def test_collection_reset_refuses_active_work(harness: AppHarness) -> None:
    now = datetime(2026, 8, 4, 12, tzinfo=UTC)
    with harness.session() as session:
        session.add(
            OperationalLease(
                lock_key="active-reset-lease",
                owner_token="active-worker",
                acquired_at=now,
                heartbeat_at=now,
                expires_at=now + timedelta(minutes=5),
            )
        )
        session.commit()

        plan = build_collection_reset_plan(session, now=now)
        assert plan.blockers == ("1 unexpired operational lease(s) exist",)

        try:
            execute_collection_reset(
                session,
                confirmation=RESET_CONFIRMATION,
                now=now,
            )
        except RuntimeError as exc:
            assert "unexpired operational lease" in str(exc)
        else:
            raise AssertionError("Reset should refuse to run while a lease is active.")
