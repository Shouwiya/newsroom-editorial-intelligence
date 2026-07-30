from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import cast

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import worker
from app.enums import JobStatus, PriorityTier, Provenance
from app.models import AppSetting, Channel, CollectionJob, ServiceHeartbeat
from app.services import scheduler
from app.services.leases import acquire_lease

from .conftest import AppHarness, create_organization


def _persist_fake_job(session: Session, **kwargs: object) -> CollectionJob:
    channel = cast(Channel, kwargs["channel"])
    idempotency_key = str(kwargs["idempotency_key"])
    existing = session.scalar(
        select(CollectionJob).where(
            CollectionJob.organization_id == channel.organization_id,
            CollectionJob.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        return existing
    job = CollectionJob(
        organization_id=channel.organization_id,
        channel_id=channel.id,
        job_type="collect_channel",
        idempotency_key=idempotency_key,
        status=JobStatus.PENDING,
        request_origin=str(kwargs["request_origin"]),
        requested_by_user_id=cast(str | None, kwargs["requested_by_user_id"]),
        estimated_quota_cost=int(cast(int, kwargs["estimated_quota_cost"])),
        correlation_id=str(kwargs["correlation_id"]),
        result={
            "provider": str(kwargs["provider_name"]),
            "priority": str(kwargs["priority"]),
            "collection_scope": cast(dict[str, object], kwargs["collection_scope"]),
        },
    )
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


def test_scheduler_uses_one_lease_and_deterministic_slot_job(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2026, 7, 30, 9, 7, tzinfo=UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="scheduler-deterministic")
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_SCHEDULER_DETERMINISTIC",
            name="Scheduler deterministic",
            priority=PriorityTier.HIGH,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.commit()
        channel_id = channel.id

    calls: list[str] = []

    def fake_enqueue(session: Session, **kwargs: object) -> CollectionJob:
        calls.append(str(kwargs["idempotency_key"]))
        return _persist_fake_job(session, **kwargs)

    monkeypatch.setattr(scheduler, "enqueue_collection_job", fake_enqueue)
    first = scheduler.run_scheduler_cycle(
        harness.database,
        settings=harness.settings,
        owner_token="scheduler-owner-one",
        now=now,
    )
    second = scheduler.run_scheduler_cycle(
        harness.database,
        settings=harness.settings,
        owner_token="scheduler-owner-two",
        now=now + timedelta(seconds=1),
    )

    assert first.lease_acquired is True
    assert first.due == 1
    assert first.enqueued == 1
    assert second.lease_acquired is True
    assert second.enqueued == 0
    assert second.joined == 1
    assert calls == [
        scheduler.scheduled_idempotency_key(
            channel_id=channel_id,
            slot=scheduler.scheduler_slot(now, harness.settings),
        )
    ]
    with harness.session() as session:
        job = session.scalar(select(CollectionJob))
        assert job is not None
        assert job.request_origin == "scheduled"
        assert job.estimated_quota_cost > 0
        assert job.result["collection_scope"]["discover_uploads"] is True
        assert job.result["collection_scope"]["refresh_channel_statistics"] is True
        heartbeat = session.get(ServiceHeartbeat, "scheduler")
        assert heartbeat is not None
        assert heartbeat.details["schedule"] == "karachi-quarter-hour-planner"
        assert heartbeat.details["joined"] == 1


def test_scheduler_live_owner_prevents_duplicate_planning(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2026, 7, 30, 10, tzinfo=UTC)
    with harness.session() as session:
        assert acquire_lease(
            session,
            lock_key=scheduler.SCHEDULER_LEASE_KEY,
            owner_token="already-running",
            ttl=timedelta(minutes=2),
            now=now,
        )
        session.commit()

    def unexpected_enqueue(_session: Session, **_kwargs: object) -> CollectionJob:
        raise AssertionError("a non-owner must not plan collection work")

    monkeypatch.setattr(scheduler, "enqueue_collection_job", unexpected_enqueue)
    result = scheduler.run_scheduler_cycle(
        harness.database,
        settings=harness.settings,
        owner_token="duplicate-scheduler",
        now=now + timedelta(seconds=1),
    )
    assert result.lease_acquired is False
    assert result.enqueued == 0


def test_one_channel_planning_failure_does_not_block_another(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2026, 7, 30, 11, tzinfo=UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="scheduler-isolation")
        failing = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_FAILING_PLAN",
            name="Failing plan",
            priority=PriorityTier.HIGH,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        healthy = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_HEALTHY_PLAN",
            name="Healthy plan",
            priority=PriorityTier.LOW,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add_all([failing, healthy])
        session.commit()
        healthy_id = healthy.id

    def isolated_enqueue(session: Session, **kwargs: object) -> CollectionJob:
        channel = cast(Channel, kwargs["channel"])
        if channel.name == "Failing plan":
            raise RuntimeError("synthetic planning failure")
        return _persist_fake_job(session, **kwargs)

    monkeypatch.setattr(scheduler, "enqueue_collection_job", isolated_enqueue)
    result = scheduler.run_scheduler_cycle(
        harness.database,
        settings=harness.settings,
        owner_token="scheduler-isolation-owner",
        now=now,
    )

    assert result.due == 2
    assert result.failed == 1
    assert result.enqueued == 1
    with harness.session() as session:
        assert session.scalar(select(func.count(CollectionJob.id))) == 1
        job = session.scalar(select(CollectionJob))
        assert job is not None
        assert job.channel_id == healthy_id


def test_scheduler_slots_align_to_karachi_quarter_hours(
    harness: AppHarness,
) -> None:
    now = datetime(2026, 7, 30, 19, 13, tzinfo=UTC)

    assert scheduler.scheduler_slot(now, harness.settings) == datetime(
        2026,
        7,
        30,
        19,
        0,
        tzinfo=UTC,
    )
    assert scheduler.next_scheduler_slot(now, harness.settings) == datetime(
        2026,
        7,
        30,
        19,
        15,
        tzinfo=UTC,
    )
    assert scheduler.seconds_until_next_scheduler_slot(now, harness.settings) == 120


def test_waiting_heartbeat_records_the_next_aligned_slot(
    harness: AppHarness,
) -> None:
    now = datetime(2026, 7, 30, 19, 13, tzinfo=UTC)

    scheduler.record_scheduler_waiting_heartbeat(
        harness.database,
        settings=harness.settings,
        owner_token="local-scheduler-test",
        now=now,
    )

    with harness.session() as session:
        heartbeat = session.get(ServiceHeartbeat, "scheduler")
        assert heartbeat is not None
        assert heartbeat.status == "healthy"
        assert heartbeat.details["state"] == "waiting"
        assert heartbeat.details["timezone"] == "Asia/Karachi"
        assert heartbeat.details["next_slot"] == "2026-07-30T19:15:00+00:00"


def test_channel_becomes_due_at_the_next_quarter_hour_not_at_an_arbitrary_minute(
    harness: AppHarness,
) -> None:
    last_refresh = datetime(2026, 7, 30, 19, 13, tzinfo=UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="scheduler-quarter-hour-due")
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_QUARTER_HOUR_DUE",
            name="Quarter-hour due",
            provenance=Provenance.YOUTUBE_PUBLIC,
            last_successfully_refreshed_at=last_refresh,
            last_uploads_discovered_at=last_refresh,
            last_channel_statistics_refreshed_at=last_refresh,
        )
        session.add(channel)
        session.commit()

        before_boundary = scheduler.due_collection_for_channel(
            session,
            settings=harness.settings,
            channel=channel,
            now=datetime(2026, 7, 30, 19, 14, 59, tzinfo=UTC),
        )
        on_boundary = scheduler.due_collection_for_channel(
            session,
            settings=harness.settings,
            channel=channel,
            now=datetime(2026, 7, 30, 19, 15, tzinfo=UTC),
        )

    assert before_boundary is None
    assert on_boundary is not None
    assert on_boundary.discover_uploads is True
    assert on_boundary.refresh_channel_statistics is True


def test_scheduler_skips_organizations_with_automatic_refresh_disabled(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2026, 7, 30, 19, 15, tzinfo=UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="scheduler-disabled")
        session.add_all(
            [
                Channel(
                    organization_id=organization.id,
                    youtube_channel_id="UC_SCHEDULER_DISABLED",
                    name="Scheduler disabled",
                    provenance=Provenance.YOUTUBE_PUBLIC,
                ),
                AppSetting(
                    organization_id=organization.id,
                    key=scheduler.AUTOMATIC_REFRESH_SETTING_KEY,
                    value=False,
                ),
            ]
        )
        session.commit()

    def unexpected_enqueue(_session: Session, **_kwargs: object) -> CollectionJob:
        raise AssertionError("disabled automatic refresh must not enqueue work")

    monkeypatch.setattr(scheduler, "enqueue_collection_job", unexpected_enqueue)
    result = scheduler.run_scheduler_cycle(
        harness.database,
        settings=harness.settings,
        owner_token="scheduler-disabled-owner",
        now=now,
    )

    assert result.candidates == 0
    assert result.due == 0
    assert result.enqueued == 0


def test_celery_scheduler_redispatches_a_stale_durable_job(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2026, 7, 30, 12, tzinfo=UTC)
    harness.settings.redis_url = "redis://queue.example.test/0"
    with harness.session() as session:
        organization = create_organization(session, slug="scheduler-redispatch")
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_SCHEDULER_REDISPATCH",
            name="Scheduler redispatch",
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.flush()
        job = CollectionJob(
            organization_id=organization.id,
            channel_id=channel.id,
            request_origin="scheduled",
            job_type="collect_channel",
            idempotency_key="scheduled:redispatch",
            status=JobStatus.PENDING,
            available_at=now - timedelta(minutes=5),
            correlation_id="scheduler-redispatch-correlation",
            result={"provider": "youtube_official", "priority": "standard"},
        )
        session.add(job)
        session.commit()
        job.updated_at = now - timedelta(minutes=2)
        session.commit()
        job_id = job.id

    dispatched: list[tuple[str, list[str], str]] = []

    def fake_send_task(
        name: str,
        *,
        args: list[str],
        task_id: str,
    ) -> None:
        dispatched.append((name, args, task_id))

    monkeypatch.setattr(worker, "settings", harness.settings)
    monkeypatch.setattr(worker.celery_app, "send_task", fake_send_task)
    result = worker._redispatch_stale_pending_jobs(  # noqa: SLF001
        harness.database,
        now=now,
    )

    assert result == {"redispatched": 1, "dispatch_failed": 0}
    assert dispatched == [
        (
            "gnn.collect_channel_job",
            [job_id, "youtube_official", "standard"],
            f"collection-{job_id}",
        )
    ]
    with harness.session() as session:
        job = session.get(CollectionJob, job_id)
        assert job is not None
        assert job.status == JobStatus.PENDING
        assert job.result["redispatched_at"] == now.isoformat()
