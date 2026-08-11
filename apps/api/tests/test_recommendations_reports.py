from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from app.enums import (
    DeliveryStatus,
    MomentumStatus,
    Provenance,
    RecommendationStatus,
    Role,
)
from app.errors import AppError
from app.models import (
    AppSetting,
    Channel,
    DerivedVideoMetric,
    Organization,
    Report,
    Topic,
    Video,
    VideoStatisticSnapshot,
    VideoTopic,
)
from app.presentation import present_recommendation, present_topic
from app.schemas import ReportDeliver
from app.services.recommendations import (
    decide_recommendation,
    generate_recommendation,
    link_recommendation_video,
)
from app.services.reports import (
    deliver_report,
    generate_report,
    report_csv,
    report_requires_live_policy,
)

from .conftest import AppHarness, create_organization, create_user, login


def seed_evidence(
    harness: AppHarness,
    *,
    provenance: Provenance = Provenance.DEMO,
    title: str = "Verified development",
) -> tuple[Organization, Channel, Video]:
    approval_time = datetime.now(UTC)
    harness.settings.youtube_derived_analytics_external_approval = True
    harness.settings.advanced_derived_metrics = True
    harness.settings.policy_amendment_accepted_at = approval_time
    with harness.session() as session:
        organization = create_organization(session)
        session.add(
            AppSetting(
                organization_id=organization.id,
                key="policy_amendment_accepted_at",
                value=approval_time.isoformat(),
            )
        )
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="EVIDENCE_CHANNEL",
            name="Evidence Channel",
            synthetic=provenance == Provenance.DEMO,
            provenance=provenance,
        )
        session.add(channel)
        session.flush()
        now = datetime.now(UTC)
        video = Video(
            channel_id=channel.id,
            youtube_video_id="evidence-video",
            title=title,
            description="Fixture evidence",
            tags=[],
            published_at=now - timedelta(hours=3),
            duration_seconds=300,
            thumbnails={},
            metadata_hash="a" * 64,
            source_audit={"fixture": True},
            synthetic=provenance == Provenance.DEMO,
            provenance=provenance,
        )
        session.add(video)
        session.flush()
        session.add(
            VideoStatisticSnapshot(
                video_id=video.id,
                observed_at=now,
                observation_window_start=now.replace(second=0, microsecond=0),
                view_count=5_000,
                like_count=100,
                comment_count=20,
                source=provenance,
            )
        )
        session.add(
            DerivedVideoMetric(
                video_id=video.id,
                calculated_at=now,
                video_age_hours=3,
                lifetime_views_per_hour=1_666.67,
                recent_view_velocity=1_200,
                view_acceleration=300,
                public_engagement_rate=0.024,
                performance_percentile=85,
                expected_views=3_000,
                actual_vs_expected_ratio=1.67,
                outlier_score=1.8,
                momentum_status=MomentumStatus.ACCELERATING,
                confidence="medium",
                explanation={"limitations": [], "sample_size": {"snapshots": 3}},
            )
        )
        session.commit()
        session.expunge_all()
        return organization, channel, video


def test_recommendation_is_deterministic_and_evidence_backed(
    harness: AppHarness,
) -> None:
    organization, _, video = seed_evidence(harness)
    with harness.session() as session:
        recommendation = generate_recommendation(
            session,
            settings=harness.settings,
            organization_id=organization.id,
            topic_id=None,
            target_channel_id=None,
            verified_facts=["The editor verified the policy announcement."],
            editorial_angle="Explain household consequences.",
        )
        assert recommendation.model_version == "deterministic-v1"
        assert recommendation.evidence["calculation"].startswith("deterministic")
        assert recommendation.evidence["examples"][0]["video_id"] == video.id
        assert recommendation.confidence in {"low", "medium", "high"}
        assert "exactly" not in recommendation.expected_range.lower()


def test_recommendation_honors_editorial_angle_format_and_requested_outputs(
    harness: AppHarness,
) -> None:
    organization, _, _ = seed_evidence(harness)
    with harness.session() as session:
        recommendation = generate_recommendation(
            session,
            settings=harness.settings,
            organization_id=organization.id,
            topic_id=None,
            target_channel_id=None,
            verified_facts=["The editor verified the development."],
            editorial_angle="Show the direct consequence for home cooks",
            preferred_format="vertical short",
            requested_outputs=["thumbnail_brief"],
        )

    assert "Show the direct consequence for home cooks" in recommendation.suggested_action
    assert recommendation.format_recommendation == "vertical short"
    assert recommendation.suggested_titles == []
    assert recommendation.thumbnail_direction != "Not requested."
    assert recommendation.suggested_publication_window == "Not requested."
    assert recommendation.evidence["requested_outputs"] == ["thumbnail_brief"]


def test_live_youtube_metric_is_blocked_at_recommendation_read_gate(
    harness: AppHarness,
) -> None:
    organization, _, _ = seed_evidence(harness, provenance=Provenance.YOUTUBE_PUBLIC)
    harness.settings.youtube_derived_analytics_external_approval = False
    with harness.session() as session:
        with pytest.raises(AppError) as blocked:
            generate_recommendation(
                session,
                settings=harness.settings,
                organization_id=organization.id,
                topic_id=None,
                target_channel_id=None,
                verified_facts=["Verified fact."],
                editorial_angle=None,
            )
        assert blocked.value.code == "insufficient_evidence"


def test_persisted_recommendation_evidence_is_redacted_after_policy_revocation(
    harness: AppHarness,
) -> None:
    organization, _, _ = seed_evidence(
        harness,
        provenance=Provenance.YOUTUBE_PUBLIC,
    )
    policy_settings = harness.settings.model_copy(
        update={
            "youtube_derived_analytics_external_approval": True,
            "advanced_derived_metrics": True,
            "policy_amendment_accepted_at": datetime.now(UTC),
        }
    )
    with harness.session() as session:
        acceptance = session.scalar(
            select(AppSetting).where(
                AppSetting.organization_id == organization.id,
                AppSetting.key == "policy_amendment_accepted_at",
            )
        )
        assert acceptance is not None
        recommendation = generate_recommendation(
            session,
            settings=policy_settings,
            organization_id=organization.id,
            topic_id=None,
            target_channel_id=None,
            verified_facts=["Verified fact."],
            editorial_angle="Explain the policy consequence.",
        )
        visible = present_recommendation(session, recommendation, policy_settings)
        assert visible["evidence"]
        assert visible["policy_limited"] is False

        session.delete(acceptance)
        session.commit()
        redacted = present_recommendation(session, recommendation, policy_settings)

    assert redacted["policy_limited"] is True
    assert redacted["evidence"] == []
    assert "sample" not in redacted["raw_evidence"]
    assert "current policy acceptance" in redacted["what_is_happening"]
    assert redacted["type"] == "policy_limited"
    assert redacted["confidence"] == "insufficient_data"
    assert redacted["suggested_titles"] == []
    assert redacted["suggested_action"] != recommendation.suggested_action


def test_topic_intelligence_is_redacted_after_policy_revocation(
    harness: AppHarness,
) -> None:
    organization, _, video = seed_evidence(
        harness,
        provenance=Provenance.YOUTUBE_PUBLIC,
    )
    policy_settings = harness.settings.model_copy(
        update={
            "youtube_derived_analytics_external_approval": True,
            "advanced_derived_metrics": True,
            "policy_amendment_accepted_at": datetime.now(UTC),
        }
    )
    with harness.session() as session:
        acceptance = session.scalar(
            select(AppSetting).where(
                AppSetting.organization_id == organization.id,
                AppSetting.key == "policy_amendment_accepted_at",
            )
        )
        assert acceptance is not None
        topic = Topic(
            organization_id=organization.id,
            canonical_label="policy-derived-topic",
            alternate_labels=[],
            named_entities=[],
            language="en",
        )
        session.add(topic)
        session.flush()
        session.add(
            VideoTopic(
                video_id=video.id,
                topic_id=topic.id,
                confidence=1.0,
                detection_method="provider_tag_exact",
                tag_origin="gnn_derived",
            )
        )
        session.commit()
        assert present_topic(session, topic, policy_settings)["monitored_attention"] == 5_000

        session.delete(acceptance)
        session.commit()
        redacted = present_topic(session, topic, policy_settings)

    assert redacted["policy_limited"] is True
    assert redacted["label"] == "Policy-limited topic"
    assert redacted["state"] == "unknown"
    assert redacted["monitored_attention"] == 0
    assert redacted["relative_performance"] is None
    assert redacted["top_angle"] is None


def test_recommendation_targets_and_outcomes_require_owned_channels(
    harness: AppHarness,
) -> None:
    organization, competitor, competitor_video = seed_evidence(harness)
    with harness.session() as session:
        with pytest.raises(AppError) as invalid_target:
            generate_recommendation(
                session,
                settings=harness.settings,
                organization_id=organization.id,
                topic_id=None,
                target_channel_id=competitor.id,
                verified_facts=["Verified fact."],
                editorial_angle=None,
            )
        assert invalid_target.value.code == "target_channel_not_owned"

        recommendation = generate_recommendation(
            session,
            settings=harness.settings,
            organization_id=organization.id,
            topic_id=None,
            target_channel_id=None,
            verified_facts=["Verified fact."],
            editorial_angle=None,
        )
        decide_recommendation(
            session,
            recommendation=recommendation,
            decision="accept",
            note=None,
        )
        with pytest.raises(AppError) as invalid_outcome:
            link_recommendation_video(
                session,
                recommendation=recommendation,
                organization_id=organization.id,
                video_id=competitor_video.id,
                adopted_elements=["title"],
            )
        assert invalid_outcome.value.code == "published_video_not_owned"


def test_report_persists_methodology_and_escapes_csv_formulas(
    harness: AppHarness,
    tmp_path: Path,
) -> None:
    organization, _, _ = seed_evidence(harness, title='=HYPERLINK("bad")')
    settings = harness.settings.model_copy(
        update={"report_storage_path": str(tmp_path / "reports")}
    )
    with harness.session() as session:
        report = generate_report(
            session,
            settings=settings,
            organization_id=organization.id,
            report_type="daily",
        )
        assert report.status.value == "ready"
        assert report.content["methodology"]["limitations"]
        assert report.content["synthetic_data"]["present"] is True
        assert "<html" in report.html_content
        exported = report_csv(report, session=session, settings=settings)
        assert "'=HYPERLINK" in exported
        assert "Synthetic Demo Data" in report.html_content
        assert report.html_location is not None
        assert Path(report.html_location).read_text(encoding="utf-8") == report.html_content
        csv_path = Path(report.content["artifacts"]["csv"])
        assert "'=HYPERLINK" in csv_path.read_text(encoding="utf-8")


def test_manual_report_remains_available_without_live_policy(
    harness: AppHarness,
) -> None:
    organization, _, _ = seed_evidence(
        harness,
        provenance=Provenance.MANUAL,
    )
    harness.settings.youtube_derived_analytics_external_approval = False
    with harness.session() as session:
        report = generate_report(
            session,
            settings=harness.settings,
            organization_id=organization.id,
            report_type="daily",
        )
        assert report.content["report_mode"] == "pre_approval_raw_only"
        exported = report_csv(report, session=session, settings=harness.settings)

    assert Provenance.MANUAL.value in exported


def test_unclassified_legacy_report_content_fails_closed(
    harness: AppHarness,
) -> None:
    now = datetime.now(UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="unclassified-report")
        report = Report(
            organization_id=organization.id,
            report_type="daily",
            coverage_start=now - timedelta(days=1),
            coverage_end=now,
            content={"executive_briefing": "Source classification is unavailable."},
        )
        session.add(report)
        session.flush()

        assert report_requires_live_policy(report) is True
        with pytest.raises(AppError) as blocked:
            report_csv(report)
        assert blocked.value.code == "report_live_data_policy_blocked"


def test_report_ignores_snapshots_from_a_different_provenance(
    harness: AppHarness,
) -> None:
    organization, _, video = seed_evidence(harness)
    now = datetime.now(UTC)
    with harness.session() as session:
        inactive_channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="INACTIVE_EVIDENCE_CHANNEL",
            name="Inactive Evidence Channel",
            is_active=False,
            synthetic=True,
            provenance=Provenance.DEMO,
        )
        session.add(inactive_channel)
        session.flush()
        inactive_video = Video(
            channel_id=inactive_channel.id,
            youtube_video_id="inactive-evidence-video",
            title="Inactive evidence must not enter reports",
            description="Fixture evidence",
            tags=[],
            published_at=now - timedelta(hours=1),
            duration_seconds=300,
            thumbnails={},
            metadata_hash="b" * 64,
            source_audit={"fixture": True},
            synthetic=True,
            provenance=Provenance.DEMO,
        )
        session.add(inactive_video)
        session.flush()
        session.add(
            VideoStatisticSnapshot(
                video_id=video.id,
                observed_at=now,
                observation_window_start=now.replace(second=0, microsecond=0),
                view_count=999_999,
                source=Provenance.MANUAL,
            )
        )
        session.add(
            VideoStatisticSnapshot(
                video_id=inactive_video.id,
                observed_at=now,
                observation_window_start=now.replace(second=0, microsecond=0),
                view_count=2_000_000,
                source=Provenance.DEMO,
            )
        )
        session.commit()
        report = generate_report(
            session,
            settings=harness.settings,
            organization_id=organization.id,
            report_type="daily",
        )

    assert report.content["top_videos"][0]["current_views"] == 5_000
    assert report.content["top_videos"][0]["provenance"] == Provenance.DEMO.value
    assert all(item["video_id"] != inactive_video.id for item in report.content["top_videos"])


def test_report_includes_only_recommendations_that_are_still_actionable(
    harness: AppHarness,
) -> None:
    organization, _, _ = seed_evidence(harness)
    with harness.session() as session:
        for status in RecommendationStatus:
            recommendation = generate_recommendation(
                session,
                settings=harness.settings,
                organization_id=organization.id,
                topic_id=None,
                target_channel_id=None,
                verified_facts=[f"Verified fact for {status.value}."],
                editorial_angle=None,
            )
            recommendation.status = status
            session.commit()

        report = generate_report(
            session,
            settings=harness.settings,
            organization_id=organization.id,
            report_type="daily",
        )

    assert report.content["recommended_actions"] == []
    assert report.content["advanced_intelligence"] == {
        "available": False,
        "message": "Advanced intelligence is disabled pending configuration or approval.",
        "topic_clustering_enabled": False,
        "video_classification_ai_enabled": False,
        "recommendation_phrasing_enabled": False,
    }
    assert report.content["methodology"]["requires_live_youtube_policy"] is True


def test_live_report_content_and_delivery_are_retracted_after_policy_revocation(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    organization, _, _ = seed_evidence(
        harness,
        provenance=Provenance.YOUTUBE_PUBLIC,
    )
    policy_settings = harness.settings.model_copy(
        update={
            "youtube_derived_analytics_external_approval": True,
            "advanced_derived_metrics": True,
            "policy_amendment_accepted_at": datetime.now(UTC),
            "smtp_host": "smtp.example.test",
            "smtp_from_address": "reports@example.test",
        }
    )
    harness.client.app.state.settings = policy_settings
    with harness.session() as session:
        acceptance = session.scalar(
            select(AppSetting).where(
                AppSetting.organization_id == organization.id,
                AppSetting.key == "policy_amendment_accepted_at",
            )
        )
        assert acceptance is not None
        create_user(
            session,
            organization,
            email="report-admin@example.test",
            role=Role.ADMINISTRATOR,
        )
        session.commit()
        acceptance_id = acceptance.id

    csrf = login(harness.client, "report-admin@example.test")
    generated = harness.client.post(
        "/api/reports/generate",
        json={"report_type": "daily"},
        headers={"X-CSRF-Token": csrf},
    )
    assert generated.status_code == 201, generated.text
    report_id = generated.json()["id"]

    with harness.session() as session:
        now = datetime.now(UTC)
        manual_archive = Report(
            organization_id=organization.id,
            report_type="daily",
            coverage_start=now - timedelta(days=1),
            coverage_end=now,
            generated_at=now - timedelta(minutes=1),
            content={
                "executive_briefing": "Manual newsroom brief.",
                "methodology": {"requires_live_youtube_policy": False},
            },
        )
        session.add(manual_archive)
        session.flush()
        stored_acceptance = session.get(AppSetting, acceptance_id)
        assert stored_acceptance is not None
        session.delete(stored_acceptance)
        session.commit()

    smtp_calls = 0

    class FakeSmtp:
        def __enter__(self) -> FakeSmtp:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def starttls(self, **_kwargs: object) -> None:
            return None

        def login(self, *_args: object) -> None:
            return None

        def send_message(self, *_args: object) -> None:
            return None

    def smtp_factory(*_args: object, **_kwargs: object) -> object:
        nonlocal smtp_calls
        smtp_calls += 1
        return FakeSmtp()

    monkeypatch.setattr("app.services.reports.smtplib.SMTP", smtp_factory)

    archive = harness.client.get("/api/reports")
    content_probe = harness.client.get(
        "/api/reports",
        params={"q": "Verified development"},
    )
    manual_probe = harness.client.get(
        "/api/reports",
        params={"q": "Manual newsroom brief"},
    )
    assert archive.status_code == 200
    assert archive.json()["items"] == []
    assert content_probe.status_code == 200
    assert content_probe.json()["items"] == []
    assert manual_probe.status_code == 200
    assert manual_probe.json()["items"] == []

    gated_requests = [
        harness.client.get(f"/api/reports/{report_id}"),
        harness.client.get(f"/api/reports/{report_id}/print"),
        harness.client.get(f"/api/reports/{report_id}/export.csv"),
        harness.client.post(
            f"/api/reports/{report_id}/deliver",
            json={"recipients": ["editor@example.test"]},
            headers={"X-CSRF-Token": csrf},
        ),
    ]
    assert [response.status_code for response in gated_requests] == [409, 409, 409, 409]
    raw_report = harness.client.post(
        "/api/reports/generate",
        json={"report_type": "daily"},
        headers={"X-CSRF-Token": csrf},
    )
    assert raw_report.status_code == 201
    raw_report_id = raw_report.json()["id"]
    assert smtp_calls == 0

    with harness.session() as session:
        raw_stored_report = session.get(Report, raw_report_id)
        assert raw_stored_report is not None
        assert raw_stored_report.content["report_mode"] == "pre_approval_raw_only"
        report = session.get(Report, report_id)
        assert report is not None
        assert report.delivery_status == DeliveryStatus.NOT_REQUESTED
        assert report.recipients == []
        with pytest.raises(AppError, match="policy acceptance"):
            report_csv(report, session=session, settings=policy_settings)


def test_report_and_endpoint_audit_share_one_transaction(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    organization, _, _ = seed_evidence(harness)
    with harness.session() as session:
        create_user(
            session,
            organization,
            email="atomic-report@example.test",
            role=Role.ANALYST,
        )
        session.commit()

    csrf = login(harness.client, "atomic-report@example.test")

    def fail_audit(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("audit persistence unavailable")

    monkeypatch.setattr("app.api.reports.record_audit", fail_audit)
    with pytest.raises(RuntimeError, match="audit persistence unavailable"):
        harness.client.post(
            "/api/reports/generate",
            json={"report_type": "daily"},
            headers={"X-CSRF-Token": csrf},
        )

    with harness.session() as session:
        reports = session.query(Report).filter_by(organization_id=organization.id).all()
        assert reports == []


def test_report_delivery_failure_is_persisted_and_sanitized(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    organization, _, _ = seed_evidence(harness)
    delivery_settings = harness.settings.model_copy(
        update={
            "smtp_host": "smtp.example.test",
            "smtp_from_address": "reports@example.test",
        }
    )
    monkeypatch.setattr(
        "app.services.reports.smtplib.SMTP",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("provider secret")),
    )

    with harness.session() as session:
        report = generate_report(
            session,
            settings=delivery_settings,
            organization_id=organization.id,
            report_type="daily",
        )
        with pytest.raises(AppError) as failed:
            deliver_report(
                session,
                settings=delivery_settings,
                report=report,
                recipients=["editor@example.test"],
            )
        assert failed.value.code == "report_delivery_failed"
        assert "provider secret" not in failed.value.message
        assert report.delivery_status == DeliveryStatus.FAILED


def test_report_recipient_validation_rejects_header_injection() -> None:
    with pytest.raises(ValueError):
        ReportDeliver(recipients=["editor@example.test\r\nBcc: attacker@example.test"])
