from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import Settings
from app.enums import JobStatus, Provenance
from app.errors import AppError
from app.local_worker import (
    collection_job_lease_key,
    retry_sqlite_contention,
    run_local_worker_cycle,
)
from app.metrics import ensure_utc
from app.models import Channel, CollectionJob, OperationalLease, ServiceHeartbeat
from app.providers.base import ChannelData, CollectionBatch, Provider
from app.services.leases import acquire_lease

from .conftest import AppHarness, create_organization


def test_worker_retries_real_sqlite_contention(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "contention.db"
    with sqlite3.connect(path) as setup:
        setup.execute("CREATE TABLE evidence (id INTEGER PRIMARY KEY)")
    lock = sqlite3.connect(path)
    lock.execute("BEGIN IMMEDIATE")
    sleeps: list[float] = []

    def release_lock(delay: float) -> None:
        sleeps.append(delay)
        lock.rollback()

    monkeypatch.setattr("app.local_worker.time.sleep", release_lock)

    def write() -> None:
        connection = sqlite3.connect(path, timeout=0)
        try:
            with connection:
                connection.execute("INSERT INTO evidence VALUES (1)")
        except sqlite3.OperationalError as error:
            raise OperationalError("INSERT", {}, error) from error
        finally:
            connection.close()

    try:
        retry_sqlite_contention(write, once=True)
        with sqlite3.connect(path) as check:
            assert check.execute("SELECT COUNT(*) FROM evidence").fetchone()[0] == 1
        assert sleeps == [2]
    finally:
        lock.close()


def test_worker_does_not_retry_other_database_errors() -> None:
    error = OperationalError("SELECT", {}, sqlite3.OperationalError("no such table"))

    def fail() -> None:
        raise error

    with pytest.raises(OperationalError) as caught:
        retry_sqlite_contention(fail)
    assert caught.value is error


def test_worker_once_bounds_lock_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    original = sqlite3.OperationalError("database is locked")
    original.sqlite_errorcode = sqlite3.SQLITE_BUSY
    sleeps: list[float] = []
    monkeypatch.setattr("app.local_worker.time.sleep", sleeps.append)

    def fail() -> None:
        raise OperationalError("UPDATE", {}, original)

    with pytest.raises(OperationalError):
        retry_sqlite_contention(fail, once=True)
    assert sleeps == [2, 4, 8, 16]


class CountingProvider:
    name = "counting_youtube"
    provenance = Provenance.YOUTUBE_PUBLIC

    def __init__(self, observed_at: datetime, *, fail: bool = False) -> None:
        self.observed_at = observed_at
        self.fail = fail
        self.calls = 0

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
    ) -> CollectionBatch:
        del uploads_playlist_id, cursor, refresh_video_ids, channel_context
        self.calls += 1
        if self.fail:
            raise OSError("temporary fake provider failure")
        return CollectionBatch(
            provider_name=self.name,
            provenance=self.provenance,
            channel=ChannelData(
                youtube_channel_id=youtube_channel_id,
                name="Local worker channel",
                uploads_playlist_id="UU_LOCAL_WORKER",
                observed_at=self.observed_at,
                subscriber_count=100,
                total_view_count=1_000,
                total_video_count=10,
            ),
            videos=[],
            next_cursor="video:local-worker-high-water",
            endpoint_usage={"channels.list": 1, "playlistItems.list": 1},
            quota_consumed=2,
            uploads_discovered=discover_uploads,
            channel_statistics_refreshed=refresh_channel_statistics,
        )


class PermanentFailureProvider(CountingProvider):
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
    ) -> CollectionBatch:
        del (
            youtube_channel_id,
            uploads_playlist_id,
            cursor,
            refresh_video_ids,
            discover_uploads,
            refresh_channel_statistics,
            channel_context,
        )
        self.calls += 1
        raise AppError(
            "credentials_required",
            "Fake permanent authorization failure.",
            status_code=503,
        )


def _seed_pending_job(harness: AppHarness, *, slug: str, now: datetime) -> str:
    with harness.session() as session:
        organization = create_organization(session, slug=slug)
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id=f"UC_{slug.upper().replace('-', '_')}",
            name="Local worker channel",
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.flush()
        job = CollectionJob(
            organization_id=organization.id,
            channel_id=channel.id,
            request_origin="scheduled",
            job_type="collect_channel",
            idempotency_key=f"scheduled:{slug}",
            status=JobStatus.PENDING,
            available_at=now,
            correlation_id=f"{slug}-correlation",
            result={
                "provider": "youtube_official",
                "priority": "standard",
                "collection_scope": {
                    "discover_uploads": True,
                    "refresh_channel_statistics": True,
                    "refresh_video_ids": [],
                },
            },
        )
        session.add(job)
        session.commit()
        return job.id


def test_local_worker_executes_one_durable_job_and_updates_schedule_timestamps(
    harness: AppHarness,
) -> None:
    now = datetime(2026, 7, 30, 12, tzinfo=UTC)
    job_id = _seed_pending_job(harness, slug="local-worker-success", now=now)
    provider = CountingProvider(now)

    def provider_factory(
        _session: Session,
        _settings: Settings,
        _job: CollectionJob,
        _channel: Channel,
        _provider_name: str,
    ) -> Provider:
        return provider

    result = run_local_worker_cycle(
        harness.database,
        settings=harness.settings,
        owner_token="local-worker-test-owner",
        max_jobs=1,
        provider_factory=provider_factory,
        now=now,
    )

    assert result["processed"] == 1
    assert result["succeeded"] == 1
    assert provider.calls == 1
    with harness.session() as session:
        job = session.get(CollectionJob, job_id)
        assert job is not None
        assert job.status == JobStatus.SUCCEEDED
        assert job.worker == "local-worker-test-owner"
        assert job.result["collection_scope"]["discover_uploads"] is True
        channel = session.get(Channel, job.channel_id)
        assert channel is not None
        assert channel.last_uploads_discovered_at is not None
        assert channel.last_channel_statistics_refreshed_at is not None
        assert session.get(OperationalLease, collection_job_lease_key(job_id)) is None
        heartbeat = session.get(ServiceHeartbeat, "worker")
        assert heartbeat is not None
        assert heartbeat.details["mode"] == "database-local-worker"
        assert heartbeat.details["succeeded"] == 1


def test_local_worker_defers_retryable_failure_and_reuses_the_same_job(
    harness: AppHarness,
) -> None:
    now = datetime(2026, 7, 30, 13, tzinfo=UTC)
    job_id = _seed_pending_job(harness, slug="local-worker-retry", now=now)
    failing_provider = CountingProvider(now, fail=True)

    def failing_factory(
        _session: Session,
        _settings: Settings,
        _job: CollectionJob,
        _channel: Channel,
        _provider_name: str,
    ) -> Provider:
        return failing_provider

    failed_cycle = run_local_worker_cycle(
        harness.database,
        settings=harness.settings,
        owner_token="local-worker-retry-owner",
        max_jobs=1,
        provider_factory=failing_factory,
        now=now,
    )
    assert failed_cycle["deferred"] == 1
    assert failing_provider.calls == 1
    with harness.session() as session:
        job = session.get(CollectionJob, job_id)
        assert job is not None
        assert job.status == JobStatus.DEFERRED
        assert job.attempts == 1
        assert ensure_utc(job.available_at) > now
        job.available_at = now
        session.commit()

    recovered_provider = CountingProvider(now + timedelta(minutes=1))

    def recovered_factory(
        _session: Session,
        _settings: Settings,
        _job: CollectionJob,
        _channel: Channel,
        _provider_name: str,
    ) -> Provider:
        return recovered_provider

    recovered_cycle = run_local_worker_cycle(
        harness.database,
        settings=harness.settings,
        owner_token="local-worker-retry-owner",
        max_jobs=1,
        provider_factory=recovered_factory,
        now=now + timedelta(minutes=1),
    )
    assert recovered_cycle["succeeded"] == 1
    assert recovered_provider.calls == 1
    with harness.session() as session:
        job = session.get(CollectionJob, job_id)
        assert job is not None
        assert job.status == JobStatus.SUCCEEDED
        assert job.attempts == 2


def test_local_worker_does_not_execute_a_job_with_a_live_foreign_lease(
    harness: AppHarness,
) -> None:
    now = datetime(2026, 7, 30, 14, tzinfo=UTC)
    job_id = _seed_pending_job(harness, slug="local-worker-locked", now=now)
    with harness.session() as session:
        assert acquire_lease(
            session,
            lock_key=collection_job_lease_key(job_id),
            owner_token="other-worker",
            ttl=timedelta(minutes=5),
            now=now,
        )
        session.commit()
    provider = CountingProvider(now)

    def provider_factory(
        _session: Session,
        _settings: Settings,
        _job: CollectionJob,
        _channel: Channel,
        _provider_name: str,
    ) -> Provider:
        return provider

    result = run_local_worker_cycle(
        harness.database,
        settings=harness.settings,
        owner_token="duplicate-worker",
        max_jobs=1,
        provider_factory=provider_factory,
        now=now + timedelta(seconds=1),
    )
    assert result["processed"] == 0
    assert result["skipped_locked"] == 1
    assert provider.calls == 0
    with harness.session() as session:
        job = session.scalar(select(CollectionJob).where(CollectionJob.id == job_id))
        assert job is not None
        assert job.status == JobStatus.PENDING


def test_local_worker_recovers_an_abandoned_running_job_before_scheduling(
    harness: AppHarness,
) -> None:
    now = datetime(2026, 7, 30, 14, 30, tzinfo=UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="local-worker-stale-running")
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_LOCAL_WORKER_STALE_RUNNING",
            name="Abandoned worker channel",
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.flush()
        job = CollectionJob(
            organization_id=organization.id,
            channel_id=channel.id,
            request_origin="scheduled",
            job_type="collect_channel",
            idempotency_key="scheduled:local-worker-stale-running",
            status=JobStatus.RUNNING,
            started_at=now - timedelta(hours=2),
            available_at=now - timedelta(hours=2),
            correlation_id="local-worker-stale-running",
            result={"provider": "youtube_official", "priority": "standard"},
        )
        session.add(job)
        session.commit()
        job_id = job.id

    result = run_local_worker_cycle(
        harness.database,
        settings=harness.settings,
        owner_token="local-worker-recovery-owner",
        max_jobs=1,
        now=now,
    )

    assert result["stale_jobs_recovered"] == 1
    assert result["processed"] == 0
    with harness.session() as session:
        recovered = session.get(CollectionJob, job_id)
        assert recovered is not None
        assert recovered.status == JobStatus.FAILED
        assert recovered.error_summary == "worker_lost_or_timed_out"
        assert recovered.result["recovered_by"] == "app.local_worker"
        heartbeat = session.get(ServiceHeartbeat, "worker")
        assert heartbeat is not None
        assert heartbeat.details["stale_jobs_recovered"] == 1


def test_permanent_failure_does_not_block_the_next_local_job(
    harness: AppHarness,
) -> None:
    now = datetime(2026, 7, 30, 15, tzinfo=UTC)
    failing_job_id = _seed_pending_job(
        harness,
        slug="local-worker-permanent-failure",
        now=now - timedelta(minutes=1),
    )
    healthy_job_id = _seed_pending_job(
        harness,
        slug="local-worker-after-failure",
        now=now,
    )
    failing_provider = PermanentFailureProvider(now)
    healthy_provider = CountingProvider(now)

    def provider_factory(
        _session: Session,
        _settings: Settings,
        job: CollectionJob,
        _channel: Channel,
        _provider_name: str,
    ) -> Provider:
        return failing_provider if job.id == failing_job_id else healthy_provider

    result = run_local_worker_cycle(
        harness.database,
        settings=harness.settings,
        owner_token="local-worker-isolation-owner",
        max_jobs=2,
        provider_factory=provider_factory,
        now=now,
    )

    assert result["processed"] == 2
    assert result["failed"] == 1
    assert result["succeeded"] == 1
    assert failing_provider.calls == 1
    assert healthy_provider.calls == 1
    with harness.session() as session:
        failing_job = session.get(CollectionJob, failing_job_id)
        healthy_job = session.get(CollectionJob, healthy_job_id)
        assert failing_job is not None
        assert healthy_job is not None
        assert failing_job.status == JobStatus.FAILED
        assert healthy_job.status == JobStatus.SUCCEEDED
