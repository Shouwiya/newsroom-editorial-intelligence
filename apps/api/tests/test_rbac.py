from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.enums import Role
from app.models import Alert, AppSetting

from .conftest import (
    AppHarness,
    create_organization,
    create_user,
    login,
)


def _approve_derivation(harness: AppHarness, session, organization_id: str) -> None:
    approved_at = datetime.now(UTC)
    harness.settings.youtube_derived_analytics_external_approval = True
    harness.settings.advanced_derived_metrics = True
    harness.settings.policy_amendment_accepted_at = approved_at
    session.add(
        AppSetting(
            organization_id=organization_id,
            key="policy_amendment_accepted_at",
            value=approved_at.isoformat(),
        )
    )


def test_viewer_cannot_create_channel_but_administrator_can(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        organization = create_organization(session)
        _approve_derivation(harness, session, organization.id)
        create_user(
            session,
            organization,
            email="viewer@example.test",
            role=Role.VIEWER,
        )
        create_user(
            session,
            organization,
            email="admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        session.commit()

    viewer_csrf = login(harness.client, "viewer@example.test")
    denied = harness.client.post(
        "/api/channels",
        json={
            "channel_reference": "@competitor",
            "competitor": True,
            "priority_tier": "tier_2",
            "active_monitoring": True,
        },
        headers={"X-CSRF-Token": viewer_csrf},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "permission_denied"

    harness.client.post("/api/auth/logout", headers={"X-CSRF-Token": viewer_csrf})
    admin_csrf = login(harness.client, "admin@example.test")
    created = harness.client.post(
        "/api/channels",
        json={
            "channel_reference": "@competitor",
            "competitor": True,
            "priority_tier": "tier_2",
            "active_monitoring": True,
        },
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert created.status_code == 201, created.text
    assert created.json()["youtube_channel_id"] == "@competitor"

    enum_created = harness.client.post(
        "/api/channels",
        json={
            "youtube_channel_id": "UC_ENUM_TEST",
            "name": "Enum Test",
            "kind": "competitor",
            "priority": "high",
            "is_active": True,
        },
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert enum_created.status_code == 201, enum_created.text
    alert = harness.client.post(
        "/api/alerts",
        json={
            "alert_type": "test_warning",
            "severity": "warning",
            "trigger_value": "threshold crossed",
            "evidence": {"fixture": True},
            "recommended_action": "Review the fixture.",
        },
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert alert.status_code == 201, alert.text
    assert alert.json()["severity"] == "warning"


def test_identical_manual_alerts_are_suppressed_only_during_the_cooldown(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="alert-cooldown")
        _approve_derivation(harness, session, organization.id)
        create_user(
            session,
            organization,
            email="alert-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        session.commit()

    csrf = login(harness.client, "alert-admin@example.test")
    payload = {
        "alert_type": "manual_breakout",
        "severity": "warning",
        "trigger_value": "velocity threshold crossed",
        "evidence": {"metric": "windowed_velocity", "value": 42},
        "recommended_action": "Review the developing story.",
    }
    first = harness.client.post(
        "/api/alerts",
        json=payload,
        headers={"X-CSRF-Token": csrf},
    )
    duplicate = harness.client.post(
        "/api/alerts",
        json=payload,
        headers={"X-CSRF-Token": csrf},
    )
    assert first.status_code == 201, first.text
    assert duplicate.status_code == 201, duplicate.text
    assert duplicate.json()["id"] == first.json()["id"]

    with harness.session() as session:
        alert = session.scalar(select(Alert).where(Alert.id == first.json()["id"]))
        assert alert is not None
        alert.created_at = datetime.now(UTC) - timedelta(
            minutes=harness.settings.alert_cooldown_minutes + 1
        )
        session.commit()

    repeated_after_cooldown = harness.client.post(
        "/api/alerts",
        json=payload,
        headers={"X-CSRF-Token": csrf},
    )
    assert repeated_after_cooldown.status_code == 201, repeated_after_cooldown.text
    assert repeated_after_cooldown.json()["id"] != first.json()["id"]
    with harness.session() as session:
        assert session.scalar(select(func.count()).select_from(Alert)) == 2
