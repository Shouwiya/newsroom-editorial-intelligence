from __future__ import annotations

import pytest

from app import worker
from app.enums import JobStatus, Provenance, Role
from app.models import Channel, CollectionJob, Video
from app.services import job_queue

from .conftest import AppHarness, create_organization, create_user, login


def test_live_api_collection_is_persisted_and_dispatched_without_provider_io(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    harness.settings.redis_url = "redis://queue.example.test/0"
    harness.settings.youtube_api_key = "unused-until-worker"
    harness.settings.youtube_daily_quota = 1_000
    dispatched: list[str] = []
    monkeypatch.setattr(
        job_queue,
        "_send_collection_task",
        lambda _settings, job: dispatched.append(job.id),
    )
    with harness.session() as session:
        organization = create_organization(session, slug="queued-collection")
        create_user(
            session,
            organization,
            email="queue-editor@example.test",
            role=Role.EDITOR,
        )
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_QUEUE_TEST",
            name="Queued channel",
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.commit()
        channel_id = channel.id

    csrf = login(harness.client, "queue-editor@example.test")
    response = harness.client.post(
        "/api/jobs/collect",
        json={
            "channel_id": channel_id,
            "provider": "auto",
            "priority": "high",
            "idempotency_key": "queued-api-collection",
        },
        headers={"X-CSRF-Token": csrf},
    )

    assert response.status_code == 202, response.text
    payload = response.json()
    assert payload["status"] == JobStatus.PENDING.value
    assert payload["result"]["provider"] == "youtube_official"
    assert dispatched == [payload["id"]]
    assert harness.client.get(f"/api/jobs/{payload['id']}").status_code == 200
    with harness.session() as session:
        assert session.query(Video).count() == 0


def test_worker_executes_a_pending_collection_job(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    harness.settings.demo_mode = True
    harness.settings.redis_url = ""
    with harness.session() as session:
        organization = create_organization(session, slug="queued-worker")
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="DEMO_QUEUE_WORKER",
            name="Queued demo worker channel",
            synthetic=True,
            provenance=Provenance.DEMO,
        )
        session.add(channel)
        session.flush()
        job = CollectionJob(
            organization_id=organization.id,
            channel_id=channel.id,
            job_type="collect_channel",
            idempotency_key="queued-worker-collection",
            status=JobStatus.PENDING,
            attempts=0,
            correlation_id="queued-worker-correlation",
            result={"provider": "demo", "priority": "standard"},
        )
        session.add(job)
        session.commit()
        job_id = job.id

    monkeypatch.setattr(worker, "_database", lambda: harness.database)
    monkeypatch.setattr(worker, "settings", harness.settings)
    result = worker.collect_channel_job.run(job_id, "demo", "standard")

    assert result == {"job_id": job_id, "status": JobStatus.SUCCEEDED.value}
    with harness.session() as session:
        completed = session.get(CollectionJob, job_id)
        assert completed is not None
        assert completed.status == JobStatus.SUCCEEDED
        assert session.query(Video).filter(Video.channel_id == completed.channel_id).count() > 0
