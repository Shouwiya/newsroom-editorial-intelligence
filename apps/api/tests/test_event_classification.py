from __future__ import annotations

import csv
from datetime import UTC, datetime
from io import StringIO

from sqlalchemy import select

from app.enums import (
    AvailabilityStatus,
    ChannelKind,
    EventState,
    EventTypeSource,
    PriorityTier,
    Provenance,
    Role,
    VideoType,
)
from app.models import AppSetting, AuditLog, Channel, Video

from .conftest import AppHarness, create_organization, create_user, login


def _seed(harness: AppHarness) -> tuple[str, str, str]:
    approved_at = datetime.now(UTC)
    harness.settings.youtube_derived_analytics_external_approval = True
    harness.settings.advanced_derived_metrics = True
    harness.settings.policy_amendment_accepted_at = approved_at
    with harness.session() as session:
        organization = create_organization(session)
        session.add(
            AppSetting(
                organization_id=organization.id,
                key="policy_amendment_accepted_at",
                value=approved_at.isoformat(),
            )
        )
        administrator = create_user(
            session,
            organization,
            email="event-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        editor = create_user(
            session,
            organization,
            email="event-editor@example.test",
            role=Role.EDITOR,
        )
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_EVENT_REVIEW",
            name="Event review channel",
            kind=ChannelKind.COMPETITOR,
            priority=PriorityTier.STANDARD,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.flush()
        video = Video(
            channel_id=channel.id,
            youtube_video_id="event-review-video",
            title="Ambiguous scheduled event",
            description="",
            tags=["LIVE"],
            published_at=datetime(2026, 8, 4, tzinfo=UTC),
            duration_seconds=3600,
            thumbnails={},
            video_type=VideoType.LIVE_EVENT_UNCONFIRMED,
            live_status="upcoming",
            event_state=EventState.UPCOMING,
            event_type_source=EventTypeSource.UNCONFIRMED,
            event_type_review_required=True,
            event_type_established_at=datetime(2026, 8, 4, tzinfo=UTC),
            availability_status=AvailabilityStatus.AVAILABLE,
            metadata_hash="event-review-hash",
            source_audit={
                "format_classification": {"signals": {"live_broadcast_content": "upcoming"}}
            },
            synthetic=False,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(video)
        session.commit()
        return video.id, administrator.id, editor.id


def test_only_administrator_can_confirm_ambiguous_event_type(
    harness: AppHarness,
) -> None:
    video_id, administrator_id, _ = _seed(harness)
    endpoint = f"/api/videos/{video_id}/event-classification"

    editor_csrf = login(harness.client, "event-editor@example.test")
    forbidden = harness.client.patch(
        endpoint,
        json={"video_type": "livestream", "note": "Editorial review"},
        headers={"X-CSRF-Token": editor_csrf},
    )
    assert forbidden.status_code == 403

    harness.client.post(
        "/api/auth/logout",
        headers={"X-CSRF-Token": editor_csrf},
    )
    admin_csrf = login(harness.client, "event-admin@example.test")
    confirmed = harness.client.patch(
        endpoint,
        json={
            "video_type": "premiere",
            "note": "Confirmed against the approved program rundown.",
        },
        headers={"X-CSRF-Token": admin_csrf},
    )

    assert confirmed.status_code == 200
    body = confirmed.json()
    assert body["event_type"] == "premiere"
    assert body["event_state"] == "upcoming"
    assert body["event_type_label"] == "Upcoming premiere"
    assert body["event_type_source"] == "admin_confirmed"
    assert body["event_type_review_required"] is False
    assert body["event_type_confirmed_by_id"] == administrator_id

    with harness.session() as session:
        video = session.get(Video, video_id)
        assert video is not None
        assert video.video_type == VideoType.PREMIERE
        assert video.event_type_source == EventTypeSource.ADMIN_CONFIRMED
        assert video.source_audit["event_type_history"][-1]["to_type"] == "premiere"
        audit = session.scalar(
            select(AuditLog).where(
                AuditLog.object_id == video_id,
                AuditLog.action == "video.event_classification_confirmed",
            )
        )
        assert audit is not None


def test_administrator_can_reopen_event_review(harness: AppHarness) -> None:
    video_id, _, _ = _seed(harness)
    csrf = login(harness.client, "event-admin@example.test")
    endpoint = f"/api/videos/{video_id}/event-classification"
    harness.client.patch(
        endpoint,
        json={"video_type": "livestream", "note": "First review"},
        headers={"X-CSRF-Token": csrf},
    )

    reopened = harness.client.patch(
        endpoint,
        json={"video_type": "live_event_unconfirmed", "note": "Evidence disputed"},
        headers={"X-CSRF-Token": csrf},
    )

    assert reopened.status_code == 200
    assert reopened.json()["event_type_source"] == "unconfirmed"
    assert reopened.json()["event_type_review_required"] is True
    assert reopened.json()["event_type_confirmed_by_id"] is None


def test_event_fields_filter_list_and_csv_export(harness: AppHarness) -> None:
    video_id, _, _ = _seed(harness)
    csrf = login(harness.client, "event-admin@example.test")
    confirmed = harness.client.patch(
        f"/api/videos/{video_id}/event-classification",
        json={"video_type": "premiere", "note": "Approved evidence"},
        headers={"X-CSRF-Token": csrf},
    )
    assert confirmed.status_code == 200

    query = (
        "event_type=premiere&event_state=upcoming&"
        "event_type_source=admin_confirmed&event_review_required=false"
    )
    listing = harness.client.get(f"/api/videos?{query}")
    assert listing.status_code == 200
    assert [item["id"] for item in listing.json()["items"]] == [video_id]

    exported = harness.client.get(f"/api/videos/export.csv?{query}")
    assert exported.status_code == 200
    rows = list(csv.DictReader(StringIO(exported.text)))
    assert len(rows) == 1
    assert rows[0]["video_id"] == video_id
    assert rows[0]["event_type"] == "premiere"
    assert rows[0]["event_state"] == "upcoming"
    assert rows[0]["event_type_source"] == "admin_confirmed"
    assert rows[0]["event_type_review_required"] == "False"
