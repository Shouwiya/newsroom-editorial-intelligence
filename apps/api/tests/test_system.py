from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from app.config import Settings
from app.enums import JobStatus, Provenance, Role
from app.models import AppSetting, Channel, CollectionJob, ServiceHeartbeat
from app.services.collection import organization_live_derivation_allowed
from app.services.system import redis_ready

from .conftest import AppHarness, create_organization, create_user, login


def test_liveness_probe_does_not_write_heartbeat(harness: AppHarness) -> None:
    with harness.session() as session:
        before = session.get(ServiceHeartbeat, "api")
        assert before is not None
        observed_at = before.observed_at

    response = harness.client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "alive"
    with harness.session() as session:
        after = session.get(ServiceHeartbeat, "api")
        assert after is not None
        assert after.observed_at == observed_at


def test_readiness_reports_intentionally_disabled_redis(harness: AppHarness) -> None:
    harness.settings.redis_url = ""

    response = harness.client.get("/api/ready")

    assert response.status_code == 200
    assert response.json()["checks"] == {
        "database": "ready",
        "redis": "not_configured",
    }


def test_redis_readiness_fails_closed_for_unavailable_queue() -> None:
    assert redis_ready("redis://127.0.0.1:1/0") is False


def test_readiness_accepts_a_current_database_worker_when_redis_is_unavailable(
    harness: AppHarness,
) -> None:
    harness.settings.redis_url = "redis://127.0.0.1:1/0"
    with harness.session() as session:
        heartbeat = session.get(ServiceHeartbeat, "worker")
        if heartbeat is None:
            heartbeat = ServiceHeartbeat(
                service_name="worker",
                observed_at=datetime.now(UTC),
                status="healthy",
                details={"mode": "database-local-worker"},
            )
            session.add(heartbeat)
        else:
            heartbeat.observed_at = datetime.now(UTC)
            heartbeat.status = "healthy"
            heartbeat.details = {"mode": "database-local-worker"}
        session.commit()

    response = harness.client.get("/api/ready")

    assert response.status_code == 200
    assert response.json()["checks"] == {
        "database": "ready",
        "redis": "unavailable",
        "database_worker": "ready",
    }


def test_production_database_worker_mode_requires_a_current_worker_heartbeat(
    harness: AppHarness,
) -> None:
    harness.settings.database_worker_mode = True
    harness.settings.redis_url = ""

    unavailable = harness.client.get("/api/ready")
    assert unavailable.status_code == 503
    assert unavailable.json()["checks"] == {
        "database": "ready",
        "redis": "not_used",
        "database_worker": "unavailable",
    }

    with harness.session() as session:
        heartbeat = session.get(ServiceHeartbeat, "worker")
        if heartbeat is None:
            heartbeat = ServiceHeartbeat(
                service_name="worker",
                observed_at=datetime.now(UTC),
                status="healthy",
                details={"mode": "database-local-worker"},
            )
            session.add(heartbeat)
        else:
            heartbeat.observed_at = datetime.now(UTC)
            heartbeat.status = "healthy"
            heartbeat.details = {"mode": "database-local-worker"}
        session.commit()

    ready = harness.client.get("/api/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"


def test_compliance_acceptance_requires_a_recorded_review(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="compliance-review")
        administrator = create_user(
            session,
            organization,
            email="compliance-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        organization_id = organization.id
        administrator_id = administrator.id
        session.commit()

    csrf = login(harness.client, "compliance-admin@example.test")
    missing_review = harness.client.patch(
        "/api/settings",
        json={"compliance": {"accepted": True}},
        headers={"X-CSRF-Token": csrf},
    )
    assert missing_review.status_code == 409
    assert missing_review.json()["error"]["code"] == "compliance_review_reference_required"

    recorded = harness.client.patch(
        "/api/settings",
        json={"compliance_review_reference": "YT-API-POLICY-2026-07"},
        headers={"X-CSRF-Token": csrf},
    )
    assert recorded.status_code == 200, recorded.text
    accepted = harness.client.patch(
        "/api/settings",
        json={"compliance": {"accepted": True}},
        headers={"X-CSRF-Token": csrf},
    )
    assert accepted.status_code == 200, accepted.text

    with harness.session() as session:
        rows = session.query(AppSetting).filter(AppSetting.organization_id == organization_id)
        values = {row.key: row.value for row in rows}
    assert values["compliance_review_reference"] == "YT-API-POLICY-2026-07"
    assert values["compliance_review_recorded_by"] == administrator_id
    assert values["policy_amendment_accepted_by"] == administrator_id
    assert datetime.fromisoformat(values["policy_amendment_accepted_at"]).tzinfo is not None


def test_live_derivation_requires_runtime_and_organization_gates(
    harness: AppHarness,
) -> None:
    enabled_settings = Settings(
        _env_file=None,
        environment="test",
        database_url="sqlite://",
        redis_url="",
        auto_create_schema=False,
        demo_mode=False,
        secret_key="test-secret-key-that-is-longer-than-32-characters",
        cors_origins=["http://testserver"],
        youtube_derived_analytics_external_approval=True,
        advanced_derived_metrics=True,
        policy_amendment_accepted_at=datetime.now(UTC),
    )
    with harness.session() as session:
        organization = create_organization(session, slug="derivation-gate")
        session.commit()

        assert not organization_live_derivation_allowed(
            session,
            organization_id=organization.id,
            provenance=Provenance.YOUTUBE_PUBLIC,
            settings=enabled_settings,
        )
        assert not organization_live_derivation_allowed(
            session,
            organization_id=organization.id,
            provenance=Provenance.DEMO,
            settings=enabled_settings,
        )

        session.add(
            AppSetting(
                organization_id=organization.id,
                key="policy_amendment_accepted_at",
                value=datetime.now(UTC).isoformat(),
            )
        )
        session.commit()
        assert organization_live_derivation_allowed(
            session,
            organization_id=organization.id,
            provenance=Provenance.YOUTUBE_PUBLIC,
            settings=enabled_settings,
        )
        assert organization_live_derivation_allowed(
            session,
            organization_id=organization.id,
            provenance=Provenance.DEMO,
            settings=enabled_settings,
        )


def test_settings_reject_an_invalid_organization_timezone(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="invalid-timezone")
        create_user(
            session,
            organization,
            email="timezone-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        session.commit()

    csrf = login(harness.client, "timezone-admin@example.test")
    response = harness.client.patch(
        "/api/settings",
        json={"timezone": "Not/A_Real_Timezone"},
        headers={"X-CSRF-Token": csrf},
    )

    assert response.status_code == 422


def test_system_status_is_administrator_only_and_tenant_scoped(
    harness: AppHarness,
) -> None:
    now = datetime.now(UTC)
    with harness.session() as session:
        first = create_organization(session, slug="health-first")
        second = create_organization(session, slug="health-second")
        create_user(
            session,
            first,
            email="health-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        create_user(
            session,
            first,
            email="health-viewer@example.test",
            role=Role.VIEWER,
        )
        session.add(
            Channel(
                organization_id=first.id,
                youtube_channel_id="UC_DAILY_HEALTHY",
                name="Daily healthy channel",
                collection_frequency_minutes=1440,
                last_successfully_refreshed_at=now - timedelta(hours=3),
                provenance=Provenance.YOUTUBE_PUBLIC,
            )
        )
        foreign_channel = Channel(
            organization_id=second.id,
            youtube_channel_id="UC_FOREIGN_STALE",
            name="Foreign stale channel",
            collection_frequency_minutes=15,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(foreign_channel)
        session.flush()
        session.add(
            CollectionJob(
                organization_id=second.id,
                channel_id=foreign_channel.id,
                job_type="collect_channel",
                idempotency_key="foreign-failed-health-job",
                status=JobStatus.FAILED,
                correlation_id="foreign-health-correlation",
            )
        )
        session.commit()

    login(harness.client, "health-viewer@example.test")
    forbidden = harness.client.get("/api/system/status")
    assert forbidden.status_code == 403

    login(harness.client, "health-admin@example.test")
    response = harness.client.get("/api/system/status")
    assert response.status_code == 200, response.text
    status = response.json()
    assert status["stale_channels"] == 0
    assert status["failed_jobs"] == 0


def test_vendor_quota_and_costs_are_platform_administrator_only(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="platform-cost-boundary")
        create_user(
            session,
            organization,
            email="cost-org-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        create_user(
            session,
            organization,
            email="cost-platform-admin@example.test",
            role=Role.PLATFORM_ADMIN,
        )
        session.commit()

    login(harness.client, "cost-org-admin@example.test")
    organization_status = harness.client.get("/api/system/status")
    assert organization_status.status_code == 200, organization_status.text
    assert "quota" not in organization_status.json()
    assert harness.client.get("/api/system/quota").status_code == 403
    assert harness.client.get("/api/system/costs").status_code == 403

    login(harness.client, "cost-platform-admin@example.test")
    platform_status = harness.client.get("/api/system/status")
    assert platform_status.status_code == 200, platform_status.text
    assert "quota" in platform_status.json()
    quota = harness.client.get("/api/system/quota")
    assert quota.status_code == 200, quota.text
    costs = harness.client.get("/api/system/costs")
    assert costs.status_code == 200, costs.text
    payload = costs.json()
    assert payload["estimated_monthly_total"] is None
    assert payload["monthly_budget"] is None
    assert all(item["estimated_cost"] is None for item in payload["items"])
    assert "unavailable" in payload["limitation"].lower()


def test_automatic_channel_refresh_setting_controls_scheduler_visibility(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="automatic-refresh-setting")
        create_user(
            session,
            organization,
            email="automatic-refresh-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        session.add(
            Channel(
                organization_id=organization.id,
                youtube_channel_id="UC_AUTOMATIC_REFRESH_SETTING",
                name="Automatic refresh setting",
                collection_frequency_minutes=15,
                provenance=Provenance.YOUTUBE_PUBLIC,
            )
        )
        session.add(
            Channel(
                organization_id=organization.id,
                youtube_channel_id="UC_INACTIVE_REFRESH_SETTING",
                name="Inactive refresh setting",
                collection_frequency_minutes=15,
                is_active=False,
                provenance=Provenance.YOUTUBE_PUBLIC,
            )
        )
        session.commit()

    csrf = login(harness.client, "automatic-refresh-admin@example.test")
    disabled = harness.client.patch(
        "/api/settings",
        json={"automatic_channel_refresh_enabled": False},
        headers={"X-CSRF-Token": csrf},
    )
    assert disabled.status_code == 200, disabled.text

    settings_response = harness.client.get("/api/settings")
    assert settings_response.status_code == 200
    payload = settings_response.json()
    assert payload["automatic_channel_refresh_enabled"] is False
    assert payload["automatic_channel_refresh_interval_minutes"] == 15
    assert payload["automatic_channel_refresh_timezone"] == "Asia/Karachi"

    collection_response = harness.client.get("/api/system/collection-status")
    assert collection_response.status_code == 200
    collection = collection_response.json()
    assert collection["state"] == "paused"
    assert collection["automatic_refresh_enabled"] is False
    assert collection["next_planned_refresh_at"] is None
    assert collection["active_channel_count"] == 1
    assert collection["paused_channel_count"] == 1
    assert collection["overdue_channel_count"] == 0
    assert collection["inactive_channel_count"] == 1
    assert {item["state"] for item in collection["channels"]} == {
        "paused",
        "inactive",
    }

    enabled = harness.client.patch(
        "/api/settings",
        json={"automatic_channel_refresh_enabled": True},
        headers={"X-CSRF-Token": csrf},
    )
    assert enabled.status_code == 200, enabled.text

    resumed = harness.client.get("/api/system/collection-status").json()
    assert resumed["automatic_refresh_enabled"] is True
    assert resumed["next_planned_refresh_at"] is not None
    assert resumed["overdue_channel_count"] == 1
    assert resumed["inactive_channel_count"] == 1
    next_planned = datetime.fromisoformat(resumed["next_planned_refresh_at"])
    assert next_planned.astimezone(ZoneInfo("Asia/Karachi")).minute in {0, 15, 30, 45}
