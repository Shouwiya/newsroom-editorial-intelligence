from __future__ import annotations

from datetime import UTC, datetime

from app.enums import AlertSeverity, Provenance, Role
from app.models import Alert, AppSetting, Channel, Video

from .conftest import (
    AppHarness,
    create_organization,
    create_user,
    login,
)


def test_alert_relations_cannot_cross_organization_boundaries(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        first_org = create_organization(session, slug="alert-first")
        second_org = create_organization(session, slug="alert-second")
        approved_at = datetime.now(UTC)
        harness.settings.youtube_derived_analytics_external_approval = True
        harness.settings.advanced_derived_metrics = True
        harness.settings.policy_amendment_accepted_at = approved_at
        session.add(
            AppSetting(
                organization_id=first_org.id,
                key="policy_amendment_accepted_at",
                value=approved_at.isoformat(),
            )
        )
        create_user(
            session,
            first_org,
            email="analyst@example.test",
            role=Role.ANALYST,
        )
        foreign_user = create_user(
            session,
            second_org,
            email="foreign@example.test",
            role=Role.ANALYST,
        )
        foreign_channel = Channel(
            organization_id=second_org.id,
            youtube_channel_id="FOREIGN_CHANNEL",
            name="Foreign channel",
            provenance=Provenance.MANUAL,
        )
        session.add(foreign_channel)
        session.flush()
        foreign_video = Video(
            channel_id=foreign_channel.id,
            youtube_video_id="foreign-video",
            title="Foreign video",
            published_at=datetime.now(UTC),
            metadata_hash="d" * 64,
            provenance=Provenance.MANUAL,
        )
        local_alert = Alert(
            organization_id=first_org.id,
            alert_type="tenant_test",
            severity=AlertSeverity.WARNING,
            trigger_value="fixture",
            evidence={},
            recommended_action="Review",
            fingerprint="e" * 64,
        )
        session.add_all([foreign_video, local_alert])
        session.commit()
        foreign_channel_id = foreign_channel.id
        foreign_user_id = foreign_user.id
        local_alert_id = local_alert.id

    csrf = login(harness.client, "analyst@example.test")
    cross_channel = harness.client.post(
        "/api/alerts",
        json={
            "alert_type": "cross_tenant",
            "severity": "warning",
            "channel_id": foreign_channel_id,
            "trigger_value": "fixture",
            "evidence": {},
            "recommended_action": "Review",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert cross_channel.status_code == 404
    assert cross_channel.json()["error"]["code"] == "not_found"

    cross_assignee = harness.client.post(
        f"/api/alerts/{local_alert_id}/acknowledge",
        json={"assigned_user_id": foreign_user_id},
        headers={"X-CSRF-Token": csrf},
    )
    assert cross_assignee.status_code == 404
    with harness.session() as session:
        alert = session.get(Alert, local_alert_id)
        assert alert is not None
        assert alert.assigned_user_id is None
        assert alert.acknowledged_at is None


def test_channel_deletion_requires_exact_identifier_confirmation(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="delete-channel")
        create_user(
            session,
            organization,
            email="admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_DELETE_EXACT",
            name="Deletion fixture",
            provenance=Provenance.MANUAL,
        )
        session.add(channel)
        session.commit()
        channel_id = channel.id

    csrf = login(harness.client, "admin@example.test")
    rejected = harness.client.delete(
        f"/api/channels/{channel_id}",
        params={"confirm": "wrong"},
        headers={"X-CSRF-Token": csrf},
    )
    assert rejected.status_code == 409

    deleted = harness.client.delete(
        f"/api/channels/{channel_id}",
        params={"confirm": "UC_DELETE_EXACT"},
        headers={"X-CSRF-Token": csrf},
    )
    assert deleted.status_code == 200
    assert deleted.json() == {"status": "deleted", "channel_id": channel_id}
    with harness.session() as session:
        assert session.get(Channel, channel_id) is None
