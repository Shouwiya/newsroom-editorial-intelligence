from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.api import topics as topics_api
from app.enums import ChannelKind, Provenance, Role, VideoType
from app.models import (
    AppSetting,
    Channel,
    Topic,
    Video,
    VideoStatisticSnapshot,
    VideoTopic,
)
from app.services import bounded_presentation

from .conftest import AppHarness, create_organization, create_user, login


def _approve_derivation(
    harness: AppHarness,
    session: Session,
    organization_id: str,
    approved_at: datetime,
) -> None:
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


def test_channel_list_batches_two_hundred_summaries_and_bounds_computed_scan(
    harness: AppHarness,
) -> None:
    now = datetime.now(UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="bounded-channels")
        _approve_derivation(harness, session, organization.id, now)
        create_user(
            session,
            organization,
            email="bounded-channels@example.test",
            role=Role.EDITOR,
        )
        channels = [
            Channel(
                organization_id=organization.id,
                youtube_channel_id=f"UC_BOUND_{index:04d}",
                name=f"Bounded channel {index:04d}",
                kind=ChannelKind.COMPETITOR,
                synthetic=True,
                provenance=Provenance.DEMO,
            )
            for index in range(300)
        ]
        session.add_all(channels)
        session.flush()
        session.add_all(
            [
                Video(
                    channel_id=channel.id,
                    youtube_video_id=f"bounded-channel-video-{index:04d}",
                    title=f"Bounded channel video {index:04d}",
                    description="",
                    tags=[],
                    published_at=now - timedelta(minutes=index),
                    duration_seconds=60,
                    thumbnails={},
                    video_type=VideoType.STANDARD,
                    metadata_hash=f"{index:064x}",
                    source_audit={},
                    synthetic=True,
                    provenance=Provenance.DEMO,
                )
                for index, channel in enumerate(channels)
            ]
        )
        session.commit()

    login(harness.client, "bounded-channels@example.test")
    statements: list[str] = []

    def count_statement(
        _connection: object,
        _cursor: object,
        statement: str,
        _parameters: object,
        _context: object,
        _executemany: object,
    ) -> None:
        statements.append(statement)

    event.listen(
        harness.database.engine,
        "before_cursor_execute",
        count_statement,
    )
    try:
        page = harness.client.get("/api/channels", params={"limit": 200})
    finally:
        event.remove(
            harness.database.engine,
            "before_cursor_execute",
            count_statement,
        )

    assert page.status_code == 200, page.text
    assert len(page.json()["items"]) == 200
    assert page.json()["next_cursor"] is not None
    assert len(statements) <= 16
    assert all(item["analysis_scope"]["video_sample_limit"] == 20 for item in page.json()["items"])
    assert all(item["analysis_scope"]["video_sample_size"] == 1 for item in page.json()["items"])
    assert all(
        "report_period_views" not in item and item["latest_sampled_views"] == 0
        for item in page.json()["items"]
    )

    response = harness.client.get(
        "/api/channels",
        params={"freshness": "unknown", "limit": 3},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["items"]) == 3
    assert body["next_cursor"] is not None
    assert body["total"] is None
    assert body["evaluation_scope"] == {
        "candidate_order": "-created_at",
        "candidate_scan_limit": 24,
        "candidates_scanned": 3,
        "complete": False,
        "channel_video_sample_limit": 20,
        "limitation": (
            "Computed momentum and freshness filters are evaluated over a bounded "
            "cursor window. Follow next_cursor to continue the configured monitored set."
        ),
    }


def test_topic_lists_page_before_computed_presentation(
    harness: AppHarness,
    monkeypatch: Any,
) -> None:
    now = datetime.now(UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="bounded-topics")
        _approve_derivation(harness, session, organization.id, now)
        create_user(
            session,
            organization,
            email="bounded-topics@example.test",
            role=Role.EDITOR,
        )
        session.add_all(
            [
                Topic(
                    organization_id=organization.id,
                    canonical_label=f"bounded topic {index:04d}",
                )
                for index in range(300)
            ]
        )
        session.commit()

    presented_ids: list[str] = []

    def present_stub(
        _session: Session,
        topic: Topic,
        _settings: object,
        **_kwargs: object,
    ) -> dict[str, object]:
        presented_ids.append(topic.id)
        return {
            "id": topic.id,
            "label": topic.canonical_label,
            "state": "emerging",
            "gnn_coverage_status": "missing",
            "monitored_attention": 1,
            "relative_performance": None,
        }

    monkeypatch.setattr(topics_api, "present_topic_bounded", present_stub)
    login(harness.client, "bounded-topics@example.test")
    response = harness.client.get(
        "/api/topics",
        params={"state": "emerging", "limit": 4},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["items"]) == 4
    assert body["next_cursor"] is not None
    assert body["total"] is None
    assert len(presented_ids) == 4
    assert body["evaluation_scope"]["candidate_scan_limit"] == 32
    assert body["evaluation_scope"]["candidates_scanned"] == 4
    assert body["evaluation_scope"]["complete"] is False


def test_topic_detail_timeline_and_coverage_have_hard_expansion_bounds(
    harness: AppHarness,
    monkeypatch: Any,
) -> None:
    now = datetime.now(UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="bounded-topic-detail")
        _approve_derivation(harness, session, organization.id, now)
        create_user(
            session,
            organization,
            email="bounded-detail@example.test",
            role=Role.EDITOR,
        )
        channels = [
            Channel(
                organization_id=organization.id,
                youtube_channel_id=f"UC_TOPIC_BOUND_{index:03d}",
                name=f"Topic bound channel {index:03d}",
                kind=(ChannelKind.OWNED if index == 0 else ChannelKind.COMPETITOR),
                synthetic=True,
                provenance=Provenance.DEMO,
            )
            for index in range(12)
        ]
        topic = Topic(
            organization_id=organization.id,
            canonical_label="large bounded topic",
        )
        session.add_all([*channels, topic])
        session.flush()
        for index in range(116):
            video = Video(
                channel_id=channels[index % len(channels)].id,
                youtube_video_id=f"bounded-video-{index:04d}",
                title=f"Bounded video {index:04d}",
                description="",
                tags=[],
                published_at=now - timedelta(minutes=index),
                duration_seconds=120,
                thumbnails={},
                video_type=VideoType.STANDARD,
                metadata_hash=f"{index:064x}",
                source_audit={},
                synthetic=True,
                provenance=Provenance.DEMO,
            )
            session.add(video)
            session.flush()
            session.add(
                VideoTopic(
                    video_id=video.id,
                    topic_id=topic.id,
                    confidence=0.9,
                )
            )
        topic_id = topic.id
        session.commit()

    presented_ids: list[str] = []

    def present_video_stub(
        _session: Session,
        video: Video,
        _settings: object,
        **_kwargs: object,
    ) -> dict[str, object]:
        presented_ids.append(video.id)
        return {
            "title": video.title,
            "published_at": video.published_at.isoformat(),
            "views": 1,
            "relative_performance": None,
            "momentum": "insufficient_data",
        }

    monkeypatch.setattr(
        bounded_presentation,
        "present_video",
        present_video_stub,
    )
    login(harness.client, "bounded-detail@example.test")

    detail = harness.client.get(f"/api/topics/{topic_id}")
    assert detail.status_code == 200, detail.text
    provenance = detail.json()["provenance"]
    assert len(presented_ids) == bounded_presentation.TOPIC_VIDEO_SAMPLE_LIMIT
    assert provenance["sample_size"] == bounded_presentation.TOPIC_VIDEO_SAMPLE_LIMIT
    assert provenance["population_size"] == 116
    assert provenance["sample_limit"] == bounded_presentation.TOPIC_VIDEO_SAMPLE_LIMIT
    assert provenance["sample_truncated"] is True
    assert "most recent linked videos" in provenance["limitation"]

    timeline = harness.client.get(
        f"/api/topics/{topic_id}/timeline",
        params={"limit": 5},
    )
    assert timeline.status_code == 200, timeline.text
    assert len(timeline.json()["items"]) == 5
    assert timeline.json()["next_cursor"] is not None

    coverage = harness.client.get(
        f"/api/topics/{topic_id}/coverage",
        params={"limit": 5},
    )
    assert coverage.status_code == 200, coverage.text
    assert len(coverage.json()["coverage"]) == 5
    assert coverage.json()["configured_channel_count"] == 12
    assert coverage.json()["next_cursor"] is not None


def test_bounded_topic_routes_redact_revoked_live_intelligence(
    harness: AppHarness,
) -> None:
    now = datetime.now(UTC)
    policy_settings = harness.settings.model_copy(
        update={
            "youtube_derived_analytics_external_approval": True,
            "advanced_derived_metrics": True,
            "policy_amendment_accepted_at": now,
        }
    )
    harness.client.app.state.settings = policy_settings
    with harness.session() as session:
        organization = create_organization(session, slug="bounded-policy")
        create_user(
            session,
            organization,
            email="bounded-policy@example.test",
            role=Role.EDITOR,
        )
        acceptance = AppSetting(
            organization_id=organization.id,
            key="policy_amendment_accepted_at",
            value=now.isoformat(),
        )
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_BOUNDED_POLICY",
            name="Policy source channel",
            kind=ChannelKind.COMPETITOR,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        topic = Topic(
            organization_id=organization.id,
            canonical_label="sensitive derived policy topic",
            alternate_labels=["sensitive alias"],
            named_entities=["Sensitive Entity"],
            language="en",
            active_from=now - timedelta(hours=2),
            active_until=now + timedelta(hours=2),
        )
        session.add_all([acceptance, channel, topic])
        session.flush()
        video = Video(
            channel_id=channel.id,
            youtube_video_id="bounded-policy-video",
            title="Sensitive source title",
            description="",
            tags=[],
            published_at=now - timedelta(hours=1),
            duration_seconds=180,
            thumbnails={},
            video_type=VideoType.STANDARD,
            metadata_hash="f" * 64,
            source_audit={},
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(video)
        session.flush()
        session.add_all(
            [
                VideoTopic(
                    video_id=video.id,
                    topic_id=topic.id,
                    confidence=1.0,
                    detection_method="provider_tag_exact",
                    tag_origin="gnn_derived",
                ),
                VideoStatisticSnapshot(
                    video_id=video.id,
                    observed_at=now,
                    observation_window_start=now.replace(second=0, microsecond=0),
                    view_count=999,
                    like_count=10,
                    comment_count=1,
                    source=Provenance.YOUTUBE_PUBLIC,
                ),
            ]
        )
        topic_id = topic.id
        acceptance_id = acceptance.id
        session.commit()

    login(harness.client, "bounded-policy@example.test")
    visible = harness.client.get(f"/api/topics/{topic_id}")
    assert visible.status_code == 200, visible.text
    assert visible.json()["label"] == "sensitive derived policy topic"
    assert visible.json()["monitored_attention"] == 999

    with harness.session() as session:
        acceptance = session.get(AppSetting, acceptance_id)
        assert acceptance is not None
        session.delete(acceptance)
        session.commit()

    for path, params in (
        (f"/api/topics/{topic_id}", None),
        ("/api/topics", {"limit": 10}),
        ("/api/topics", {"q": "sensitive derived policy topic", "limit": 10}),
        (f"/api/topics/{topic_id}/timeline", None),
        (f"/api/topics/{topic_id}/coverage", None),
    ):
        blocked = harness.client.get(path, params=params)
        assert blocked.status_code == 409, blocked.text
        assert "sensitive derived policy topic" not in blocked.text
