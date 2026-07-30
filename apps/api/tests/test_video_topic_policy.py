from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.enums import ChannelKind, PriorityTier, Provenance, Role, VideoType
from app.models import AppSetting, Channel, Topic, Video, VideoTopic

from .conftest import AppHarness, create_organization, create_user, login


def test_live_video_topics_are_suppressed_until_runtime_policy_authorization(
    harness: AppHarness,
) -> None:
    now = datetime.now(UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="video-topic-policy")
        create_user(
            session,
            organization,
            email="video-topic-policy@example.test",
            role=Role.VIEWER,
        )
        live_channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_LIVE_TOPIC_POLICY",
            name="Live Public Channel",
            kind=ChannelKind.COMPETITOR,
            priority=PriorityTier.HIGH,
            synthetic=False,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        demo_channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_DEMO_TOPIC_POLICY",
            name="Demo Channel",
            kind=ChannelKind.COMPETITOR,
            priority=PriorityTier.STANDARD,
            synthetic=True,
            provenance=Provenance.DEMO,
        )
        session.add_all([live_channel, demo_channel])
        session.flush()

        live_topic = Topic(
            organization_id=organization.id,
            canonical_label="policy-secret-topic",
            alternate_labels=["policy-secret-alias"],
            named_entities=["Policy Secret Entity"],
            language="en",
        )
        demo_topic = Topic(
            organization_id=organization.id,
            canonical_label="safe-demo-topic",
            alternate_labels=[],
            named_entities=[],
            language="en",
        )
        session.add_all([live_topic, demo_topic])
        session.flush()

        live_video = Video(
            channel_id=live_channel.id,
            youtube_video_id="live-topic-video",
            title="Searchable public metadata headline",
            description="Ordinary public description",
            tags=[],
            published_at=now - timedelta(hours=1),
            duration_seconds=120,
            thumbnails={},
            video_type=VideoType.STANDARD,
            metadata_hash="live-topic".ljust(64, "l"),
            source_audit={},
            synthetic=False,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        demo_video = Video(
            channel_id=demo_channel.id,
            youtube_video_id="demo-topic-video",
            title="Synthetic topic example",
            description="Demo-only content",
            tags=[],
            published_at=now - timedelta(hours=2),
            duration_seconds=120,
            thumbnails={},
            video_type=VideoType.STANDARD,
            metadata_hash="demo-topic".ljust(64, "d"),
            source_audit={},
            synthetic=True,
            provenance=Provenance.DEMO,
        )
        session.add_all([live_video, demo_video])
        session.flush()
        session.add_all(
            [
                VideoTopic(
                    video_id=live_video.id,
                    topic_id=live_topic.id,
                    confidence=1,
                    detection_method="provider_tag_exact",
                    tag_origin="gnn_derived",
                ),
                VideoTopic(
                    video_id=demo_video.id,
                    topic_id=demo_topic.id,
                    confidence=1,
                    detection_method="provider_tag_exact",
                    tag_origin="gnn_derived",
                ),
            ]
        )
        session.commit()
        organization_id = organization.id
        live_video_id = live_video.id
        demo_video_id = demo_video.id
        live_topic_id = live_topic.id
        demo_topic_id = demo_topic.id

    login(harness.client, "video-topic-policy@example.test")

    listed = harness.client.get("/api/videos")
    assert listed.status_code == 200, listed.text
    items = {item["id"]: item for item in listed.json()["items"]}
    assert items[live_video_id]["topic"] is None
    assert items[live_video_id]["topic_id"] is None
    assert items[demo_video_id]["topic"] == "safe-demo-topic"
    assert items[demo_video_id]["topic_id"] == demo_topic_id
    assert (
        items[live_video_id]["public_observations"]["calculation_notice"]
        == "Independently calculated from public YouTube API observations. "
        "Not a YouTube-provided metric."
    )
    assert (
        items[demo_video_id]["public_observations"]["calculation_notice"]
        == "Independently calculated from synthetic demo observations. "
        "Not a YouTube-provided metric."
    )

    live_topic_search = harness.client.get(
        "/api/videos",
        params={"q": "policy-secret-topic"},
    )
    assert live_topic_search.status_code == 200, live_topic_search.text
    assert live_topic_search.json()["items"] == []

    live_topic_filter = harness.client.get(
        "/api/videos",
        params={"topic": live_topic_id},
    )
    assert live_topic_filter.status_code == 200, live_topic_filter.text
    assert live_topic_filter.json()["items"] == []

    public_metadata_search = harness.client.get(
        "/api/videos",
        params={"q": "Searchable public metadata headline"},
    )
    assert public_metadata_search.status_code == 200, public_metadata_search.text
    assert [item["id"] for item in public_metadata_search.json()["items"]] == [live_video_id]

    demo_topic_search = harness.client.get(
        "/api/videos",
        params={"q": "safe-demo-topic"},
    )
    assert [item["id"] for item in demo_topic_search.json()["items"]] == [demo_video_id]
    demo_topic_filter = harness.client.get(
        "/api/videos",
        params={"topic": demo_topic_id},
    )
    assert [item["id"] for item in demo_topic_filter.json()["items"]] == [demo_video_id]

    harness.settings.advanced_derived_metrics = True
    harness.settings.policy_amendment_accepted_at = now
    with harness.session() as session:
        session.add(
            AppSetting(
                organization_id=organization_id,
                key="policy_amendment_accepted_at",
                value=now.isoformat(),
            )
        )
        session.commit()

    authorized_search = harness.client.get(
        "/api/videos",
        params={"q": "policy-secret-topic"},
    )
    assert authorized_search.status_code == 200, authorized_search.text
    assert [item["id"] for item in authorized_search.json()["items"]] == [live_video_id]
    authorized_filter = harness.client.get(
        "/api/videos",
        params={"topic": live_topic_id},
    )
    assert [item["id"] for item in authorized_filter.json()["items"]] == [live_video_id]
    assert authorized_filter.json()["items"][0]["topic"] == "policy-secret-topic"
