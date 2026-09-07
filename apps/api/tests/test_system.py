from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from app.config import Settings
from app.enums import JobStatus, Provenance, Role
from app.models import (
    AppSetting,
    AuditLog,
    Channel,
    CollectionJob,
    Organization,
    ServiceHeartbeat,
)
from app.services.collection import organization_live_derivation_allowed
from app.services.system import redis_queue_diagnostics, redis_ready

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


def test_redis_queue_diagnostics_share_one_bounded_connection(monkeypatch) -> None:
    calls: list[object] = []

    class FakePipeline:
        def ping(self) -> None:
            calls.append("ping")

        def llen(self, key: str) -> None:
            calls.append(("llen", key))

        def execute(self, *, raise_on_error: bool) -> list[object]:
            calls.append(("execute", raise_on_error))
            return [True, 7]

    class FakeClient:
        def pipeline(self, *, transaction: bool) -> FakePipeline:
            calls.append(("pipeline", transaction))
            return FakePipeline()

        def close(self) -> None:
            calls.append("close")

    def fake_from_url(redis_url: str, **options: object) -> FakeClient:
        calls.append(("connect", redis_url, options))
        return FakeClient()

    monkeypatch.setattr("app.services.system.Redis.from_url", fake_from_url)

    assert redis_queue_diagnostics("redis://queue.example/0") == (True, 7)
    assert [call for call in calls if isinstance(call, tuple) and call[0] == "connect"] == [
        (
            "connect",
            "redis://queue.example/0",
            {
                "socket_connect_timeout": 1,
                "socket_timeout": 1,
                "decode_responses": True,
            },
        )
    ]
    assert calls[-1] == "close"


def test_redis_queue_diagnostics_fail_closed_and_close_the_client(monkeypatch) -> None:
    closed: list[bool] = []

    class FailingPipeline:
        def ping(self) -> None:
            pass

        def llen(self, key: str) -> None:
            del key

        def execute(self, *, raise_on_error: bool) -> list[object]:
            assert raise_on_error is False
            raise TimeoutError("queue diagnostics timed out")

    class FailingClient:
        def pipeline(self, *, transaction: bool) -> FailingPipeline:
            assert transaction is False
            return FailingPipeline()

        def close(self) -> None:
            closed.append(True)

    monkeypatch.setattr(
        "app.services.system.Redis.from_url",
        lambda *args, **kwargs: FailingClient(),
    )

    assert redis_queue_diagnostics("redis://queue.example/0") == (False, None)
    assert closed == [True]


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


def test_organization_customization_is_normalized_audited_and_tenant_scoped(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        first = create_organization(session, slug="identity-first")
        first.name = "First Workspace"
        first.branding = {
            "name": "First",
            "synthetic_demo": False,
            "preserved": "keep-me",
        }
        second = create_organization(session, slug="identity-second")
        second.name = "Second Workspace"
        second.branding = {"name": "Second", "preserved": "second-value"}
        create_user(
            session,
            first,
            email="identity-first-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        create_user(
            session,
            second,
            email="identity-second-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        first_id = first.id
        second_id = second.id
        session.commit()

    first_csrf = login(harness.client, "identity-first-admin@example.test")
    updated = harness.client.patch(
        "/api/settings",
        json={
            "organization_name": "  First   Newsroom\nCompany  ",
            "branding_name": "  First   Desk  ",
        },
        headers={"X-CSRF-Token": first_csrf},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["fields"] == ["branding_name", "organization_name"]

    first_settings = harness.client.get("/api/settings")
    assert first_settings.status_code == 200, first_settings.text
    assert first_settings.json()["organization_name"] == "First Newsroom Company"
    assert first_settings.json()["branding_name"] == "First Desk"

    with harness.session() as session:
        stored_first = session.get(Organization, first_id)
        stored_second = session.get(Organization, second_id)
        assert stored_first is not None
        assert stored_second is not None
        assert stored_first.name == "First Newsroom Company"
        assert stored_first.branding == {
            "name": "First Desk",
            "synthetic_demo": False,
            "preserved": "keep-me",
        }
        assert stored_second.name == "Second Workspace"
        assert stored_second.branding == {
            "name": "Second",
            "preserved": "second-value",
        }
        audit = (
            session.query(AuditLog)
            .filter(
                AuditLog.organization_id == first_id,
                AuditLog.action == "settings.update",
            )
            .one()
        )
        assert audit.object_type == "organization"
        assert audit.object_id == first_id
        assert audit.details == {"fields": ["branding_name", "organization_name"]}

    second_csrf = login(harness.client, "identity-second-admin@example.test")
    second_settings = harness.client.get("/api/settings")
    assert second_settings.status_code == 200, second_settings.text
    assert second_settings.json()["organization_name"] == "Second Workspace"
    assert second_settings.json()["branding_name"] == "Second"
    assert "First" not in str(second_settings.json())

    tenant_override = harness.client.patch(
        "/api/settings",
        json={
            "organization_id": first_id,
            "organization_name": "Cross-tenant overwrite",
            "branding_name": "Cross-tenant",
        },
        headers={"X-CSRF-Token": second_csrf},
    )
    assert tenant_override.status_code == 422

    with harness.session() as session:
        stored_first = session.get(Organization, first_id)
        stored_second = session.get(Organization, second_id)
        assert stored_first is not None
        assert stored_second is not None
        assert stored_first.name == "First Newsroom Company"
        assert stored_second.name == "Second Workspace"


def test_organization_customization_requires_csrf_and_an_administrator(
    harness: AppHarness,
) -> None:
    non_administrator_roles = [Role.VIEWER, Role.ANALYST, Role.EDITOR, Role.EXECUTIVE]
    with harness.session() as session:
        organization = create_organization(session, slug="identity-rbac")
        organization.name = "RBAC Workspace"
        organization.branding = {"name": "RBAC"}
        for role in non_administrator_roles:
            create_user(
                session,
                organization,
                email=f"identity-{role.value}@example.test",
                role=role,
            )
        create_user(
            session,
            organization,
            email="identity-rbac-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        organization_id = organization.id
        session.commit()

    payload = {
        "organization_name": "Unauthorized Workspace",
        "branding_name": "Unauthorized",
    }
    for role in non_administrator_roles:
        csrf = login(harness.client, f"identity-{role.value}@example.test")
        denied = harness.client.patch(
            "/api/settings",
            json=payload,
            headers={"X-CSRF-Token": csrf},
        )
        assert denied.status_code == 403

    login(harness.client, "identity-rbac-admin@example.test")
    missing_csrf = harness.client.patch("/api/settings", json=payload)
    assert missing_csrf.status_code == 403
    invalid_csrf = harness.client.patch(
        "/api/settings",
        json=payload,
        headers={"X-CSRF-Token": "not-the-session-token"},
    )
    assert invalid_csrf.status_code == 403

    with harness.session() as session:
        organization = session.get(Organization, organization_id)
        assert organization is not None
        assert organization.name == "RBAC Workspace"
        assert organization.branding == {"name": "RBAC"}
        assert (
            session.query(AuditLog)
            .filter(
                AuditLog.organization_id == organization_id,
                AuditLog.action == "settings.update",
            )
            .count()
            == 0
        )


def test_platform_administrator_customizes_only_its_attached_organization(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        first = create_organization(session, slug="platform-identity-first")
        first.name = "Platform First"
        first.branding = {"name": "PF"}
        second = create_organization(session, slug="platform-identity-second")
        second.name = "Platform Second"
        second.branding = {"name": "PS"}
        create_user(
            session,
            first,
            email="identity-platform@example.test",
            role=Role.PLATFORM_ADMIN,
        )
        first_id = first.id
        second_id = second.id
        session.commit()

    csrf = login(harness.client, "identity-platform@example.test")
    response = harness.client.patch(
        "/api/settings",
        json={
            "organization_name": "Platform First Updated",
            "branding_name": "PFU",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 200, response.text

    with harness.session() as session:
        stored_first = session.get(Organization, first_id)
        stored_second = session.get(Organization, second_id)
        assert stored_first is not None
        assert stored_second is not None
        assert stored_first.name == "Platform First Updated"
        assert stored_first.branding == {"name": "PFU"}
        assert stored_second.name == "Platform Second"
        assert stored_second.branding == {"name": "PS"}


def test_organization_customization_validation_is_atomic(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="identity-validation")
        organization.name = "Validation Workspace"
        organization.branding = {"name": "Validation", "preserved": True}
        create_user(
            session,
            organization,
            email="identity-validation-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        organization_id = organization.id
        session.commit()

    csrf = login(harness.client, "identity-validation-admin@example.test")
    invalid_payloads = [
        {"organization_name": "   \n\t  ", "branding_name": "Valid Brand"},
        {"organization_name": "Valid Workspace", "branding_name": "  \n\t "},
        {"organization_name": "O" * 161, "branding_name": "Valid Brand"},
        {"organization_name": "Valid Workspace", "branding_name": "B" * 81},
    ]
    for payload in invalid_payloads:
        response = harness.client.patch(
            "/api/settings",
            json=payload,
            headers={"X-CSRF-Token": csrf},
        )
        assert response.status_code == 422

    with harness.session() as session:
        organization = session.get(Organization, organization_id)
        assert organization is not None
        assert organization.name == "Validation Workspace"
        assert organization.branding == {"name": "Validation", "preserved": True}

    exact_limits = harness.client.patch(
        "/api/settings",
        json={"organization_name": "O" * 160, "branding_name": "B" * 80},
        headers={"X-CSRF-Token": csrf},
    )
    assert exact_limits.status_code == 200, exact_limits.text

    with harness.session() as session:
        organization = session.get(Organization, organization_id)
        assert organization is not None
        assert organization.name == "O" * 160
        assert organization.branding == {"name": "B" * 80, "preserved": True}


def test_default_appearance_is_audited_and_tenant_scoped(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        first = create_organization(session, slug="appearance-first")
        first.branding = {
            "name": "First",
            "default_appearance": "dark",
            "preserved": "keep-me",
        }
        second = create_organization(session, slug="appearance-second")
        second.branding = {
            "name": "Second",
            "default_appearance": "dark",
            "preserved": "second-value",
        }
        create_user(
            session,
            first,
            email="appearance-first-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        create_user(
            session,
            second,
            email="appearance-second-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        first_id = first.id
        second_id = second.id
        session.commit()

    first_csrf = login(harness.client, "appearance-first-admin@example.test")
    updated = harness.client.patch(
        "/api/settings",
        json={"default_appearance": "light"},
        headers={"X-CSRF-Token": first_csrf},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["fields"] == ["default_appearance"]
    assert harness.client.get("/api/settings").json()["default_appearance"] == "light"

    with harness.session() as session:
        stored_first = session.get(Organization, first_id)
        stored_second = session.get(Organization, second_id)
        assert stored_first is not None
        assert stored_second is not None
        assert stored_first.branding == {
            "name": "First",
            "default_appearance": "light",
            "preserved": "keep-me",
        }
        assert stored_second.branding == {
            "name": "Second",
            "default_appearance": "dark",
            "preserved": "second-value",
        }
        audit = (
            session.query(AuditLog)
            .filter(
                AuditLog.organization_id == first_id,
                AuditLog.action == "settings.update",
            )
            .one()
        )
        assert audit.object_type == "organization"
        assert audit.object_id == first_id
        assert audit.details == {"fields": ["default_appearance"]}

    second_csrf = login(harness.client, "appearance-second-admin@example.test")
    second_settings = harness.client.get("/api/settings")
    assert second_settings.status_code == 200, second_settings.text
    assert second_settings.json()["default_appearance"] == "dark"

    tenant_override = harness.client.patch(
        "/api/settings",
        json={"organization_id": first_id, "default_appearance": "dark"},
        headers={"X-CSRF-Token": second_csrf},
    )
    assert tenant_override.status_code == 422

    with harness.session() as session:
        stored_first = session.get(Organization, first_id)
        stored_second = session.get(Organization, second_id)
        assert stored_first is not None
        assert stored_second is not None
        assert stored_first.branding["default_appearance"] == "light"
        assert stored_second.branding["default_appearance"] == "dark"


def test_default_appearance_requires_an_administrator_and_valid_value(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="appearance-rbac")
        organization.branding = {"name": "Appearance", "preserved": True}
        create_user(
            session,
            organization,
            email="appearance-viewer@example.test",
            role=Role.VIEWER,
        )
        create_user(
            session,
            organization,
            email="appearance-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        organization_id = organization.id
        session.commit()

    viewer_csrf = login(harness.client, "appearance-viewer@example.test")
    denied = harness.client.patch(
        "/api/settings",
        json={"default_appearance": "light"},
        headers={"X-CSRF-Token": viewer_csrf},
    )
    assert denied.status_code == 403

    admin_csrf = login(harness.client, "appearance-admin@example.test")
    invalid = harness.client.patch(
        "/api/settings",
        json={"default_appearance": "system"},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert invalid.status_code == 422
    missing_csrf = harness.client.patch(
        "/api/settings",
        json={"default_appearance": "light"},
    )
    assert missing_csrf.status_code == 403

    with harness.session() as session:
        organization = session.get(Organization, organization_id)
        assert organization is not None
        assert organization.branding == {"name": "Appearance", "preserved": True}
        assert (
            session.query(AuditLog)
            .filter(
                AuditLog.organization_id == organization_id,
                AuditLog.action == "settings.update",
            )
            .count()
            == 0
        )


def test_default_appearance_falls_back_to_dark_for_unconfigured_or_invalid_branding(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="appearance-fallback")
        organization.branding = {"default_appearance": "unsupported"}
        create_user(
            session,
            organization,
            email="appearance-fallback@example.test",
            role=Role.VIEWER,
        )
        session.commit()

    login(harness.client, "appearance-fallback@example.test")
    response = harness.client.get("/api/settings")
    assert response.status_code == 200, response.text
    assert response.json()["default_appearance"] == "dark"


def test_visual_branding_is_validated_audited_and_tenant_scoped(
    harness: AppHarness,
) -> None:
    logo_bytes = b"\x89PNG\r\n\x1a\n" + b"tenant-logo"
    logo = "data:image/png;base64," + base64.b64encode(logo_bytes).decode("ascii")
    with harness.session() as session:
        first = create_organization(session, slug="visual-brand-first")
        first.branding = {"name": "First", "preserved": "keep-me"}
        second = create_organization(session, slug="visual-brand-second")
        second.branding = {"name": "Second", "preserved": "second-value"}
        create_user(
            session,
            first,
            email="visual-brand-first@example.test",
            role=Role.ADMINISTRATOR,
        )
        create_user(
            session,
            second,
            email="visual-brand-second@example.test",
            role=Role.ADMINISTRATOR,
        )
        first_id = first.id
        second_id = second.id
        session.commit()

    first_csrf = login(harness.client, "visual-brand-first@example.test")
    updated = harness.client.patch(
        "/api/settings",
        json={"branding_accent": "  #1267a5  ", "branding_logo_data_url": logo},
        headers={"X-CSRF-Token": first_csrf},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["fields"] == ["branding_accent", "branding_logo_data_url"]
    first_settings = harness.client.get("/api/settings").json()
    assert first_settings["branding_accent"] == "#1267A5"
    assert first_settings["branding_logo_data_url"] == logo

    with harness.session() as session:
        stored_first = session.get(Organization, first_id)
        stored_second = session.get(Organization, second_id)
        assert stored_first is not None
        assert stored_second is not None
        assert stored_first.branding == {
            "name": "First",
            "accent_color": "#1267A5",
            "logo_data_url": logo,
            "preserved": "keep-me",
        }
        assert stored_second.branding == {"name": "Second", "preserved": "second-value"}
        audit = (
            session.query(AuditLog)
            .filter(
                AuditLog.organization_id == first_id,
                AuditLog.action == "settings.update",
            )
            .one()
        )
        assert audit.details == {"fields": ["branding_accent", "branding_logo_data_url"]}

    login(harness.client, "visual-brand-second@example.test")
    second_settings = harness.client.get("/api/settings").json()
    assert second_settings["branding_accent"] is None
    assert second_settings["branding_logo_data_url"] is None
    assert logo not in str(second_settings)


def test_visual_branding_rejects_unsafe_images_atomically_and_can_remove_a_logo(
    harness: AppHarness,
) -> None:
    existing_logo = "data:image/png;base64," + base64.b64encode(
        b"\x89PNG\r\n\x1a\nexisting"
    ).decode("ascii")
    with harness.session() as session:
        organization = create_organization(session, slug="visual-brand-validation")
        organization.branding = {
            "name": "Validation",
            "accent_color": "#334455",
            "logo_data_url": existing_logo,
            "preserved": True,
        }
        create_user(
            session,
            organization,
            email="visual-brand-validation@example.test",
            role=Role.ADMINISTRATOR,
        )
        organization_id = organization.id
        session.commit()

    csrf = login(harness.client, "visual-brand-validation@example.test")
    invalid_payloads = [
        {"branding_accent": "orange", "branding_name": "Must not persist"},
        {
            "branding_logo_data_url": "data:image/svg+xml;base64,PHN2Zz48L3N2Zz4=",
            "branding_name": "Must not persist",
        },
        {
            "branding_logo_data_url": "data:image/png;base64,not-base64",
            "branding_name": "Must not persist",
        },
        {
            "branding_logo_data_url": "data:image/png;base64,"
            + base64.b64encode(b"not-a-png").decode("ascii"),
            "branding_name": "Must not persist",
        },
    ]
    for payload in invalid_payloads:
        response = harness.client.patch(
            "/api/settings",
            json=payload,
            headers={"X-CSRF-Token": csrf},
        )
        assert response.status_code == 422

    with harness.session() as session:
        organization = session.get(Organization, organization_id)
        assert organization is not None
        assert organization.branding == {
            "name": "Validation",
            "accent_color": "#334455",
            "logo_data_url": existing_logo,
            "preserved": True,
        }

    removed = harness.client.patch(
        "/api/settings",
        json={"remove_branding_logo": True},
        headers={"X-CSRF-Token": csrf},
    )
    assert removed.status_code == 200, removed.text
    assert removed.json()["fields"] == ["branding_logo_data_url"]
    assert harness.client.get("/api/settings").json()["branding_logo_data_url"] is None

    with harness.session() as session:
        organization = session.get(Organization, organization_id)
        assert organization is not None
        assert organization.branding == {
            "name": "Validation",
            "accent_color": "#334455",
            "preserved": True,
        }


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


def test_system_status_collects_redis_evidence_once(
    harness: AppHarness,
    monkeypatch,
) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="single-redis-diagnostic")
        create_user(
            session,
            organization,
            email="single-redis-diagnostic@example.test",
            role=Role.ADMINISTRATOR,
        )
        session.commit()

    calls: list[str] = []

    def fake_diagnostics(redis_url: str) -> tuple[bool | None, int | None]:
        calls.append(redis_url)
        return True, 4

    harness.settings.redis_url = "redis://queue.example/0"
    monkeypatch.setattr(
        "app.services.system.redis_queue_diagnostics",
        fake_diagnostics,
    )
    login(harness.client, "single-redis-diagnostic@example.test")

    response = harness.client.get("/api/system/status")

    assert response.status_code == 200, response.text
    assert response.json()["queue_depth"] == 4
    assert response.json()["redis"]["status"] == "healthy"
    assert calls == ["redis://queue.example/0"]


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
