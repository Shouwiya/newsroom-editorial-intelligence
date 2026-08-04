from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.enums import JobStatus, Provenance, Role
from app.errors import AppError
from app.models import AuditLog, Channel, CollectionJob, YouTubeQuotaRequest
from app.services.manual_refresh import (
    manual_refresh_capability,
    request_manual_refresh,
)
from app.services.quota import QuotaService

from .conftest import AppHarness, create_organization, create_user, login


def _public_channel(session, organization, suffix: str = "MANUAL") -> Channel:
    channel = Channel(
        organization_id=organization.id,
        youtube_channel_id=f"UC_{suffix}",
        uploads_playlist_id=f"UU_{suffix}",
        name=f"Channel {suffix}",
        provenance=Provenance.YOUTUBE_PUBLIC,
    )
    session.add(channel)
    session.flush()
    return channel


def test_viewer_cannot_request_manual_collection(harness: AppHarness) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="manual-viewer")
        create_user(
            session,
            organization,
            email="manual-viewer@example.test",
            role=Role.VIEWER,
        )
        channel = _public_channel(session, organization, "VIEWER")
        session.commit()
        channel_id = channel.id

    csrf = login(harness.client, "manual-viewer@example.test")
    response = harness.client.post(
        f"/api/channels/{channel_id}/refresh",
        json={},
        headers={"X-CSRF-Token": csrf},
    )

    assert response.status_code == 403
    with harness.session() as session:
        assert session.scalar(select(func.count(CollectionJob.id))) == 0
        assert session.scalar(select(func.count(YouTubeQuotaRequest.id))) == 0


def test_only_administrator_can_queue_longer_historical_import(
    harness: AppHarness,
) -> None:
    harness.settings.youtube_daily_quota = 1_000
    with harness.session() as session:
        organization = create_organization(session, slug="historical-import")
        create_user(
            session,
            organization,
            email="historical-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        create_user(
            session,
            organization,
            email="historical-editor@example.test",
            role=Role.EDITOR,
        )
        channel = _public_channel(session, organization, "HISTORICAL")
        session.commit()
        channel_id = channel.id

    editor_csrf = login(harness.client, "historical-editor@example.test")
    forbidden = harness.client.post(
        f"/api/channels/{channel_id}/refresh",
        json={"historical_lookback_hours": 168},
        headers={"X-CSRF-Token": editor_csrf},
    )
    assert forbidden.status_code == 403

    admin_csrf = login(harness.client, "historical-admin@example.test")
    accepted = harness.client.post(
        f"/api/channels/{channel_id}/refresh",
        json={"historical_lookback_hours": 168},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert accepted.status_code == 202, accepted.text
    scope = accepted.json()["result"]["collection_scope"]
    assert scope["initial_lookback_hours"] == 168


def test_repeated_editor_clicks_join_one_organization_job(
    harness: AppHarness,
) -> None:
    harness.settings.youtube_daily_quota = 1_000
    with harness.session() as session:
        organization = create_organization(session, slug="manual-join")
        create_user(
            session,
            organization,
            email="manual-editor@example.test",
            role=Role.EDITOR,
        )
        channel = _public_channel(session, organization, "JOIN")
        session.commit()
        channel_id = channel.id

    csrf = login(harness.client, "manual-editor@example.test")
    first = harness.client.post(
        f"/api/channels/{channel_id}/refresh",
        json={},
        headers={"X-CSRF-Token": csrf},
    )
    second = harness.client.post(
        f"/api/channels/{channel_id}/refresh",
        json={},
        headers={"X-CSRF-Token": csrf},
    )

    assert first.status_code == 202, first.text
    assert second.status_code == 200, second.text
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["result"]["manual_request"]["outcome"] == "joined"
    with harness.session() as session:
        jobs = session.scalars(
            select(CollectionJob).where(CollectionJob.request_origin == "manual")
        ).all()
        outcomes = session.scalars(
            select(AuditLog).where(AuditLog.action == "youtube.manual_refresh")
        ).all()
        assert len(jobs) == 1
        assert {item.details["outcome"] for item in outcomes} == {
            "accepted",
            "joined",
        }


def test_organization_cooldown_is_enforced_server_side(
    harness: AppHarness,
) -> None:
    harness.settings.youtube_daily_quota = 1_000
    observed = datetime.now(UTC).replace(microsecond=0)
    with harness.session() as session:
        organization = create_organization(session, slug="manual-cooldown")
        actor = create_user(
            session,
            organization,
            email="manual-cooldown-editor@example.test",
            role=Role.EDITOR,
        )
        channel = _public_channel(session, organization, "COOLDOWN")
        session.commit()

        accepted = request_manual_refresh(
            session,
            settings=harness.settings,
            actor=actor,
            channel=channel,
            provider_name="youtube_official",
            requested_priority="standard",
            correlation_id="manual-cooldown-first",
            now=observed,
        )
        accepted.job.status = JobStatus.SUCCEEDED
        accepted.job.finished_at = observed
        session.commit()

        with pytest.raises(AppError) as blocked:
            request_manual_refresh(
                session,
                settings=harness.settings,
                actor=actor,
                channel=channel,
                provider_name="youtube_official",
                requested_priority="standard",
                correlation_id="manual-cooldown-second",
                now=observed + timedelta(minutes=8),
            )

    assert blocked.value.code == "manual_refresh_cooldown"
    assert "22 minutes" in blocked.value.message


def test_per_user_hourly_limit_is_enforced_after_cooldown(
    harness: AppHarness,
) -> None:
    harness.settings.youtube_daily_quota = 1_000
    harness.settings.manual_refresh_cooldown_minutes = 1
    harness.settings.manual_refresh_hourly_limit = 2
    observed = datetime.now(UTC).replace(microsecond=0)
    with harness.session() as session:
        organization = create_organization(session, slug="manual-hourly")
        actor = create_user(
            session,
            organization,
            email="manual-hourly-editor@example.test",
            role=Role.EDITOR,
        )
        channel = _public_channel(session, organization, "HOURLY")
        for index, minutes_ago in enumerate((50, 20), start=1):
            when = observed - timedelta(minutes=minutes_ago)
            session.add(
                CollectionJob(
                    organization_id=organization.id,
                    channel_id=channel.id,
                    requested_by_user_id=actor.id,
                    request_origin="manual",
                    job_type="collect_channel",
                    idempotency_key=f"manual-hourly-{index}",
                    status=JobStatus.SUCCEEDED,
                    available_at=when,
                    created_at=when,
                    finished_at=when,
                    correlation_id=f"manual-hourly-{index}",
                )
            )
        session.commit()

        with pytest.raises(AppError) as blocked:
            request_manual_refresh(
                session,
                settings=harness.settings,
                actor=actor,
                channel=channel,
                provider_name="youtube_official",
                requested_priority="standard",
                correlation_id="manual-hourly-request",
                now=observed,
            )

    assert blocked.value.code == "manual_refresh_hourly_limit"


def test_per_user_daily_limit_is_enforced(harness: AppHarness) -> None:
    harness.settings.youtube_daily_quota = 1_000
    harness.settings.manual_refresh_cooldown_minutes = 1
    harness.settings.manual_refresh_hourly_limit = 100
    harness.settings.manual_refresh_daily_limit = 10
    observed = datetime(2026, 7, 30, 20, tzinfo=UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="manual-daily")
        actor = create_user(
            session,
            organization,
            email="manual-daily-editor@example.test",
            role=Role.EDITOR,
        )
        channel = _public_channel(session, organization, "DAILY")
        for index in range(10):
            when = observed - timedelta(hours=index + 1)
            session.add(
                CollectionJob(
                    organization_id=organization.id,
                    channel_id=channel.id,
                    requested_by_user_id=actor.id,
                    request_origin="manual",
                    job_type="collect_channel",
                    idempotency_key=f"manual-daily-{index}",
                    status=JobStatus.SUCCEEDED,
                    available_at=when,
                    created_at=when,
                    finished_at=when,
                    correlation_id=f"manual-daily-{index}",
                )
            )
        session.commit()

        with pytest.raises(AppError) as blocked:
            request_manual_refresh(
                session,
                settings=harness.settings,
                actor=actor,
                channel=channel,
                provider_name="youtube_official",
                requested_priority="standard",
                correlation_id="manual-daily-request",
                now=observed,
            )

    assert blocked.value.code == "manual_refresh_daily_limit"


def test_administrator_priority_cannot_bypass_emergency_stop(
    harness: AppHarness,
) -> None:
    observed = datetime.now(UTC).replace(microsecond=0)
    with harness.session() as session:
        organization = create_organization(session, slug="manual-hard-stop")
        actor = create_user(
            session,
            organization,
            email="manual-hard-stop-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        channel = _public_channel(session, organization, "HARD_STOP")
        session.commit()
        quota = QuotaService(session, harness.settings)
        for _ in range(9):
            quota.consume("channels.list")

        with pytest.raises(AppError) as blocked:
            request_manual_refresh(
                session,
                settings=harness.settings,
                actor=actor,
                channel=channel,
                provider_name="youtube_official",
                requested_priority="high",
                correlation_id="manual-hard-stop-request",
                now=observed,
            )

    assert blocked.value.code == "youtube_quota_exhausted"


def test_demo_refresh_does_not_consume_or_depend_on_youtube_quota(
    harness: AppHarness,
) -> None:
    harness.settings.demo_mode = True
    observed = datetime.now(UTC).replace(microsecond=0)
    with harness.session() as session:
        organization = create_organization(session, slug="manual-demo-budget")
        actor = create_user(
            session,
            organization,
            email="manual-demo-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="DEMO_MANUAL_BUDGET",
            name="Demo manual budget",
            synthetic=True,
            provenance=Provenance.DEMO,
        )
        session.add(channel)
        session.commit()
        quota = QuotaService(session, harness.settings)
        for _ in range(9):
            quota.consume("channels.list")

        decision = request_manual_refresh(
            session,
            settings=harness.settings,
            actor=actor,
            channel=channel,
            provider_name="demo",
            requested_priority="high",
            correlation_id="manual-demo-budget-request",
            now=observed,
        )

        assert decision.outcome == "accepted"
        assert decision.job.estimated_quota_cost == 0
        assert decision.job.result["provider"] == "demo"


def test_fifty_dashboard_reads_do_not_create_youtube_requests(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="read-only-dashboard")
        create_user(
            session,
            organization,
            email="read-only-viewer@example.test",
            role=Role.VIEWER,
        )
        _public_channel(session, organization, "READ_ONLY")
        session.commit()

    login(harness.client, "read-only-viewer@example.test")
    responses = [harness.client.get("/api/system/collection-status") for _ in range(50)]
    assert all(response.status_code == 200 for response in responses)
    with harness.session() as session:
        assert session.scalar(select(func.count(CollectionJob.id))) == 0
        assert session.scalar(select(func.count(YouTubeQuotaRequest.id))) == 0


def test_capability_reports_hourly_limit_before_user_clicks(
    harness: AppHarness,
) -> None:
    harness.settings.manual_refresh_cooldown_minutes = 1
    harness.settings.manual_refresh_hourly_limit = 2
    observed = datetime.now(UTC).replace(microsecond=0)
    with harness.session() as session:
        organization = create_organization(session, slug="capability-hourly")
        actor = create_user(
            session,
            organization,
            email="capability-hourly@example.test",
            role=Role.EDITOR,
        )
        channel = _public_channel(session, organization, "CAPABILITY_HOURLY")
        for index, minutes_ago in enumerate((50, 20), start=1):
            when = observed - timedelta(minutes=minutes_ago)
            session.add(
                CollectionJob(
                    organization_id=organization.id,
                    channel_id=channel.id,
                    requested_by_user_id=actor.id,
                    request_origin="manual",
                    job_type="collect_channel",
                    idempotency_key=f"capability-hourly-{index}",
                    status=JobStatus.SUCCEEDED,
                    available_at=when,
                    created_at=when,
                    finished_at=when,
                    correlation_id=f"capability-hourly-{index}",
                )
            )
        session.commit()

        capability = manual_refresh_capability(
            session,
            settings=harness.settings,
            actor=actor,
            now=observed,
        )

    assert capability["permitted"] is False
    assert capability["state"] == "rate_limited"
    assert capability["message"] == "Hourly manual-refresh limit reached."


def test_capability_reports_daily_limit_with_quota_reset(
    harness: AppHarness,
) -> None:
    harness.settings.manual_refresh_cooldown_minutes = 1
    harness.settings.manual_refresh_hourly_limit = 100
    harness.settings.manual_refresh_daily_limit = 2
    observed = datetime(2026, 7, 30, 20, tzinfo=UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="capability-daily")
        actor = create_user(
            session,
            organization,
            email="capability-daily@example.test",
            role=Role.EDITOR,
        )
        channel = _public_channel(session, organization, "CAPABILITY_DAILY")
        for index, hours_ago in enumerate((8, 4), start=1):
            when = observed - timedelta(hours=hours_ago)
            session.add(
                CollectionJob(
                    organization_id=organization.id,
                    channel_id=channel.id,
                    requested_by_user_id=actor.id,
                    request_origin="manual",
                    job_type="collect_channel",
                    idempotency_key=f"capability-daily-{index}",
                    status=JobStatus.SUCCEEDED,
                    available_at=when,
                    created_at=when,
                    finished_at=when,
                    correlation_id=f"capability-daily-{index}",
                )
            )
        session.commit()

        capability = manual_refresh_capability(
            session,
            settings=harness.settings,
            actor=actor,
            now=observed,
        )

    assert capability["permitted"] is False
    assert capability["state"] == "rate_limited"
    assert capability["message"] == "Daily manual-refresh limit reached."
    assert capability["available_at"] is not None
