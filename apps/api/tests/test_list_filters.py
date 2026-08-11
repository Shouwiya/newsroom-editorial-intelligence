from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.enums import (
    AlertSeverity,
    ChannelKind,
    DeliveryStatus,
    MomentumStatus,
    PriorityTier,
    Provenance,
    RecommendationStatus,
    ReportStatus,
    Role,
    VideoType,
)
from app.models import (
    Alert,
    AppSetting,
    Channel,
    DerivedVideoMetric,
    Recommendation,
    Report,
    Topic,
    Video,
    VideoStatisticSnapshot,
    VideoTopic,
)

from .conftest import AppHarness, create_organization, create_user, login


def seed_filter_records(harness: AppHarness) -> dict[str, str]:
    now = datetime.now(UTC)
    harness.settings.youtube_derived_analytics_external_approval = True
    harness.settings.advanced_derived_metrics = True
    harness.settings.policy_amendment_accepted_at = now
    with harness.session() as session:
        organization = create_organization(session)
        session.add(
            AppSetting(
                organization_id=organization.id,
                key="policy_amendment_accepted_at",
                value=now.isoformat(),
            )
        )
        editor = create_user(
            session,
            organization,
            email="filters@example.test",
            role=Role.EDITOR,
        )
        alpha = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_ALPHA",
            name="Alpha Ledger",
            kind=ChannelKind.COMPETITOR,
            priority=PriorityTier.HIGH,
            last_successfully_refreshed_at=now,
            synthetic=True,
            provenance=Provenance.DEMO,
        )
        beta = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_BETA",
            name="Beta World",
            kind=ChannelKind.COMPETITOR,
            priority=PriorityTier.STANDARD,
            synthetic=True,
            provenance=Provenance.DEMO,
        )
        owned = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_GNN",
            name="GNN",
            kind=ChannelKind.OWNED,
            priority=PriorityTier.HIGH,
            synthetic=True,
            provenance=Provenance.DEMO,
        )
        session.add_all([alpha, beta, owned])
        session.flush()

        budget = Topic(
            organization_id=organization.id,
            canonical_label="household budget",
            alternate_labels=["cost of living"],
            named_entities=["Fiscal Council"],
            language="en",
        )
        sports = Topic(
            organization_id=organization.id,
            canonical_label="sports result",
            alternate_labels=[],
            named_entities=[],
            language="en",
        )
        session.add_all([budget, sports])
        session.flush()

        alpha_video = Video(
            channel_id=alpha.id,
            youtube_video_id="alpha-budget",
            title="Budget shock reaches households",
            description="Fiscal Council reaction",
            tags=[],
            published_at=now - timedelta(hours=2),
            duration_seconds=360,
            thumbnails={},
            video_type=VideoType.STANDARD,
            metadata_hash="a" * 64,
            source_audit={},
            synthetic=True,
            provenance=Provenance.DEMO,
        )
        owned_video = Video(
            channel_id=owned.id,
            youtube_video_id="gnn-budget",
            title="GNN explains the household budget",
            description="A verified explainer",
            tags=[],
            published_at=now - timedelta(hours=1),
            duration_seconds=420,
            thumbnails={},
            video_type=VideoType.STANDARD,
            metadata_hash="b" * 64,
            source_audit={},
            synthetic=True,
            provenance=Provenance.DEMO,
        )
        beta_video = Video(
            channel_id=beta.id,
            youtube_video_id="beta-sports",
            title="Late sports result",
            description="Match report",
            tags=[],
            published_at=now - timedelta(hours=30),
            duration_seconds=45,
            thumbnails={},
            video_type=VideoType.SHORT,
            metadata_hash="c" * 64,
            source_audit={},
            synthetic=True,
            provenance=Provenance.DEMO,
        )
        session.add_all([alpha_video, owned_video, beta_video])
        session.flush()
        session.add_all(
            [
                VideoTopic(
                    video_id=alpha_video.id,
                    topic_id=budget.id,
                    confidence=0.95,
                ),
                VideoTopic(
                    video_id=owned_video.id,
                    topic_id=budget.id,
                    confidence=0.9,
                ),
                VideoTopic(
                    video_id=beta_video.id,
                    topic_id=sports.id,
                    confidence=0.9,
                ),
                VideoStatisticSnapshot(
                    video_id=alpha_video.id,
                    observed_at=now,
                    observation_window_start=now.replace(second=0, microsecond=0),
                    view_count=50_000,
                    like_count=500,
                    comment_count=100,
                    source=Provenance.DEMO,
                ),
                DerivedVideoMetric(
                    video_id=alpha_video.id,
                    calculated_at=now,
                    video_age_hours=2,
                    lifetime_views_per_hour=25_000,
                    recent_view_velocity=10_000,
                    view_acceleration=2_000,
                    public_engagement_rate=0.012,
                    performance_percentile=95,
                    expected_views=20_000,
                    actual_vs_expected_ratio=2.5,
                    outlier_score=3,
                    momentum_status=MomentumStatus.ACCELERATING,
                    confidence="high",
                    explanation={},
                ),
                DerivedVideoMetric(
                    video_id=beta_video.id,
                    calculated_at=now,
                    video_age_hours=30,
                    lifetime_views_per_hour=100,
                    recent_view_velocity=20,
                    view_acceleration=0,
                    public_engagement_rate=0.01,
                    performance_percentile=50,
                    expected_views=3_000,
                    actual_vs_expected_ratio=1,
                    outlier_score=0,
                    momentum_status=MomentumStatus.STABLE,
                    confidence="medium",
                    explanation={},
                ),
            ]
        )

        high_recommendation = Recommendation(
            organization_id=organization.id,
            topic_id=budget.id,
            recommendation_type="explainer",
            generated_at=now,
            valid_until=now + timedelta(hours=12),
            evidence={"summary": "Household costs are accelerating."},
            suggested_action="Publish the verified household budget explainer.",
            suggested_titles=[],
            thumbnail_direction="Use a clear document crop.",
            format_recommendation="standard",
            suggested_publication_window="Within two hours",
            confidence="high",
            expected_range="Comparable historical range",
            status=RecommendationStatus.RECOMMENDED,
            assigned_user_id=editor.id,
        )
        low_recommendation = Recommendation(
            organization_id=organization.id,
            topic_id=sports.id,
            recommendation_type="follow_up",
            generated_at=now - timedelta(hours=1),
            valid_until=now + timedelta(hours=2),
            evidence={"summary": "Limited evidence."},
            suggested_action="Review the sports result.",
            suggested_titles=[],
            thumbnail_direction="No supported direction.",
            format_recommendation="short",
            suggested_publication_window="No recommendation",
            confidence="low",
            expected_range="Insufficient evidence",
            status=RecommendationStatus.REJECTED,
        )
        daily_report = Report(
            organization_id=organization.id,
            report_type="daily",
            coverage_start=now - timedelta(days=1),
            coverage_end=now,
            generated_at=now,
            content={
                "executive_briefing": "Household budget decision.",
                "methodology": {"requires_live_youtube_policy": False},
            },
            data_freshness={},
            status=ReportStatus.READY,
            delivery_status=DeliveryStatus.DELIVERED,
            recipients=["editor@example.test"],
        )
        weekly_report = Report(
            organization_id=organization.id,
            report_type="weekly",
            coverage_start=now - timedelta(days=7),
            coverage_end=now,
            generated_at=now - timedelta(hours=1),
            content={
                "executive_briefing": "Sports review.",
                "methodology": {"requires_live_youtube_policy": False},
            },
            data_freshness={},
            status=ReportStatus.FAILED,
            delivery_status=DeliveryStatus.NOT_REQUESTED,
        )
        active_alert = Alert(
            organization_id=organization.id,
            alert_type="competitor_video_breakout",
            severity=AlertSeverity.CRITICAL,
            channel_id=alpha.id,
            video_id=alpha_video.id,
            trigger_value="Household views crossed 50,000",
            evidence={"comparison": "2.5x expected"},
            recommended_action="Review the household angle.",
            fingerprint="1" * 64,
        )
        resolved_alert = Alert(
            organization_id=organization.id,
            alert_type="quota_threshold",
            severity=AlertSeverity.WARNING,
            trigger_value="Quota warning",
            evidence={"remaining": 100},
            recommended_action="Defer low priority work.",
            fingerprint="2" * 64,
            acknowledged_at=now - timedelta(hours=1),
            resolved_at=now,
        )
        session.add_all(
            [
                high_recommendation,
                low_recommendation,
                daily_report,
                weekly_report,
                active_alert,
                resolved_alert,
            ]
        )
        session.commit()
        return {
            "alpha": alpha.id,
            "owned": owned.id,
            "budget": budget.id,
            "editor": editor.id,
            "alpha_video": alpha_video.id,
        }


def test_channel_and_video_url_filters_match_the_displayed_contract(
    harness: AppHarness,
) -> None:
    identifiers = seed_filter_records(harness)
    login(harness.client, "filters@example.test")

    channels = harness.client.get(
        "/api/channels",
        params={
            "q": "Alpha",
            "kind": "competitor",
            "priority": "tier_1",
            "freshness": "fresh",
        },
    )
    assert channels.status_code == 200, channels.text
    assert [item["id"] for item in channels.json()["items"]] == [identifiers["alpha"]]

    owned = harness.client.get("/api/channels", params={"scope": "owned"})
    assert owned.status_code == 200, owned.text
    assert [item["id"] for item in owned.json()["items"]] == [identifiers["owned"]]

    videos = harness.client.get(
        "/api/videos",
        params={
            "q": "Fiscal Council",
            "channel": identifiers["alpha"],
            "topic": identifiers["budget"],
            "format": "standard",
            "age": "0_6h",
            "momentum": "accelerating",
            "sort": "-views",
        },
    )
    assert videos.status_code == 200, videos.text
    assert [item["id"] for item in videos.json()["items"]] == [identifiers["alpha_video"]]


def test_derived_workflow_report_and_alert_filters_are_paginated(
    harness: AppHarness,
) -> None:
    identifiers = seed_filter_records(harness)
    login(harness.client, "filters@example.test")

    topics = harness.client.get(
        "/api/topics",
        params={
            "q": "Fiscal Council",
            "state": "accelerating",
            "coverage": "covered",
            "window": "24h",
            "limit": 1,
        },
    )
    assert topics.status_code == 200, topics.text
    assert topics.json()["total"] == 1
    assert [item["id"] for item in topics.json()["items"]] == [identifiers["budget"]]

    recommendations = harness.client.get(
        "/api/recommendations",
        params={
            "q": "household",
            "status": "recommended",
            "priority": "high",
            "topic": identifiers["budget"],
            "owner": identifiers["editor"],
            "workflow": "active",
            "limit": 1,
        },
    )
    assert recommendations.status_code == 200, recommendations.text
    assert len(recommendations.json()["items"]) == 1
    assert recommendations.json()["items"][0]["priority"] == "high"
    assert "next_cursor" in recommendations.json()

    first_recommendation_page = harness.client.get(
        "/api/recommendations", params={"limit": 1}
    ).json()
    assert first_recommendation_page["next_cursor"]
    second_recommendation_page = harness.client.get(
        "/api/recommendations",
        params={"limit": 1, "cursor": first_recommendation_page["next_cursor"]},
    ).json()
    assert (
        first_recommendation_page["items"][0]["id"] != second_recommendation_page["items"][0]["id"]
    )

    reports = harness.client.get(
        "/api/reports",
        params={
            "q": "household",
            "type": "daily",
            "status": "ready",
            "delivery": "delivered",
            "limit": 1,
        },
    )
    assert reports.status_code == 200, reports.text
    assert [item["report_type"] for item in reports.json()["items"]] == ["daily"]
    assert "next_cursor" in reports.json()

    alerts = harness.client.get(
        "/api/alerts",
        params={
            "q": "household",
            "severity": "critical",
            "status": "active",
            "type": "competitor_video_breakout",
            "limit": 1,
        },
    )
    assert alerts.status_code == 200, alerts.text
    assert [item["status"] for item in alerts.json()["items"]] == ["active"]
    assert "next_cursor" in alerts.json()

    resolved = harness.client.get("/api/alerts", params={"status": "resolved"})
    assert resolved.status_code == 200, resolved.text
    assert [item["status"] for item in resolved.json()["items"]] == ["resolved"]
