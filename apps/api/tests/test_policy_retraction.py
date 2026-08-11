from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.enums import (
    AlertSeverity,
    Provenance,
    RecommendationStatus,
    Role,
)
from app.models import Alert, AppSetting, Recommendation, RecommendationOutcome, Topic

from .conftest import AppHarness, create_organization, create_user, login


def test_alert_and_outcome_evidence_retract_after_policy_revocation(
    harness: AppHarness,
) -> None:
    now = datetime.now(UTC)
    harness.settings.youtube_derived_analytics_external_approval = True
    harness.settings.advanced_derived_metrics = True
    harness.settings.policy_amendment_accepted_at = now
    with harness.session() as session:
        organization = create_organization(session, slug="policy-retraction")
        create_user(
            session,
            organization,
            email="policy-retraction-viewer@example.test",
            role=Role.VIEWER,
        )
        acceptance = AppSetting(
            organization_id=organization.id,
            key="policy_amendment_accepted_at",
            value=now.isoformat(),
        )
        topic = Topic(
            organization_id=organization.id,
            canonical_label="secret-live-topic",
            alternate_labels=[],
            named_entities=[],
            language="en",
        )
        session.add(topic)
        session.flush()
        alert = Alert(
            organization_id=organization.id,
            alert_type="competitor_video_breakout",
            severity=AlertSeverity.WARNING,
            trigger_value="secret-live-trigger",
            evidence={
                "provenance": Provenance.YOUTUBE_PUBLIC.value,
                "recent_view_velocity": 12_345,
            },
            recommended_action="secret-live-action",
            fingerprint="e" * 64,
        )
        recommendation = Recommendation(
            organization_id=organization.id,
            topic_id=topic.id,
            recommendation_type="editorial_opportunity",
            generated_at=now,
            valid_until=now + timedelta(hours=1),
            evidence={
                "examples": [
                    {
                        "provenance": Provenance.YOUTUBE_PUBLIC.value,
                        "recent_view_velocity": 12_345,
                    }
                ]
            },
            suggested_action="Use the calculated live opportunity.",
            suggested_titles=[],
            thumbnail_direction="Use attributable imagery.",
            format_recommendation="explainer",
            suggested_publication_window="Within 90 minutes",
            confidence="medium",
            expected_range="Calculated live range",
            status=RecommendationStatus.MEASURING,
        )
        session.add_all([acceptance, alert, recommendation])
        session.flush()
        outcome = RecommendationOutcome(
            recommendation_id=recommendation.id,
            adopted_elements=["title"],
            outcomes_by_window={
                "6h": {
                    "view_count": 99_999,
                    "source": Provenance.YOUTUBE_PUBLIC.value,
                }
            },
            expected_vs_actual={"secret-live-comparison": "outperformed"},
        )
        session.add(outcome)
        session.commit()
        recommendation_id = recommendation.id
        topic_id = topic.id
        acceptance_id = acceptance.id

    login(harness.client, "policy-retraction-viewer@example.test")
    visible = harness.client.get("/api/alerts")
    assert visible.status_code == 200
    assert visible.json()["items"][0]["raw_evidence"]["recent_view_velocity"] == 12_345
    visible_recommendation = harness.client.get("/api/recommendations", params={"q": "secret-live"})
    assert visible_recommendation.status_code == 200
    assert len(visible_recommendation.json()["items"]) == 1

    with harness.session() as session:
        stored_acceptance = session.get(AppSetting, acceptance_id)
        assert stored_acceptance is not None
        session.delete(stored_acceptance)
        session.commit()

    for path, params in (
        ("/api/alerts", None),
        ("/api/alerts", {"q": "secret-live-trigger"}),
        ("/api/alerts", {"type": "competitor_video_breakout"}),
        ("/api/recommendations", None),
        ("/api/recommendations", {"q": "secret-live"}),
        ("/api/recommendations", {"topic": topic_id}),
        ("/api/recommendations", {"type": "editorial_opportunity"}),
        ("/api/recommendations", {"priority": "standard"}),
        (f"/api/recommendations/{recommendation_id}/outcome", None),
    ):
        response = harness.client.get(path, params=params)
        assert response.status_code == 409
        assert "secret-live" not in response.text

    dashboard = harness.client.get("/api/dashboard/today")
    assert dashboard.status_code == 200
    dashboard_data = dashboard.json()
    assert "alerts" not in dashboard_data
    assert "recent_outcomes" not in dashboard_data
    assert "secret-live" not in str(dashboard_data)
