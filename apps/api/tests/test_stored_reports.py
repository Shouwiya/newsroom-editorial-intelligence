from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

import pytest

from app.enums import Provenance, Role
from app.models import (
    AppSetting,
    Channel,
    Organization,
    Program,
    ProgramSchedule,
    Report,
    Video,
    VideoProgramMatch,
    VideoStatisticSnapshot,
    VideoUploadClassification,
)
from app.providers.youtube import YouTubeOfficialProvider
from app.services.reports import generate_report, report_csv, report_requires_live_policy

from .conftest import AppHarness, create_organization, create_user, login


def _video(
    harness: AppHarness,
    *,
    channel_id: str,
    youtube_id: str,
    title: str,
    published_at: datetime,
    views: int,
    program_id: str | None = None,
    classification: str | None = None,
) -> str:
    with harness.session() as session:
        video = Video(
            channel_id=channel_id,
            youtube_video_id=youtube_id,
            title=title,
            description="Stored API description",
            tags=["news"],
            published_at=published_at,
            duration_seconds=900,
            thumbnails={"high": {"url": "https://example.test/thumb.jpg"}},
            metadata_hash=youtube_id.ljust(64, "0")[:64],
            source_audit={"fixture": True},
            provenance=Provenance.YOUTUBE_PUBLIC,
            last_metadata_refresh_at=published_at + timedelta(minutes=5),
        )
        session.add(video)
        session.flush()
        session.add_all(
            [
                VideoStatisticSnapshot(
                    video_id=video.id,
                    observed_at=published_at + timedelta(minutes=10),
                    observation_window_start=(published_at + timedelta(minutes=10)).replace(
                        second=0, microsecond=0
                    ),
                    view_count=max(0, views - 500),
                    like_count=20,
                    comment_count=5,
                    source=Provenance.YOUTUBE_PUBLIC,
                ),
                VideoStatisticSnapshot(
                    video_id=video.id,
                    observed_at=published_at + timedelta(hours=2),
                    observation_window_start=(published_at + timedelta(hours=2)).replace(
                        second=0, microsecond=0
                    ),
                    view_count=views,
                    like_count=40,
                    comment_count=10,
                    source=Provenance.YOUTUBE_PUBLIC,
                ),
            ]
        )
        if program_id:
            session.add(
                VideoProgramMatch(
                    video_id=video.id,
                    program_id=program_id,
                    method="exact_alias",
                    confidence=1.0,
                    evidence={"alias": title},
                    review_status="matched",
                    matched_at=published_at + timedelta(minutes=5),
                )
            )
        if classification:
            session.add(
                VideoUploadClassification(
                    video_id=video.id,
                    program_id=program_id,
                    classification=classification,
                    method="approved_title_rule",
                    confidence=1.0,
                    evidence={"fixture": True},
                    review_status="matched",
                    classified_at=published_at + timedelta(minutes=5),
                )
            )
        session.commit()
        return video.id


def _stored_report_fixture(harness: AppHarness) -> tuple[str, str, str]:
    now = datetime.now(UTC)
    harness.settings.youtube_derived_analytics_external_approval = True
    harness.settings.advanced_derived_metrics = True
    harness.settings.policy_amendment_accepted_at = now
    with harness.session() as session:
        organization = create_organization(session, slug="stored-reports")
        session.add(
            AppSetting(
                organization_id=organization.id,
                key="policy_amendment_accepted_at",
                value=now.isoformat(),
            )
        )
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_STORED_REPORT",
            name="Stored News",
            uploads_playlist_id="UU_STORED_REPORT",
            collection_frequency_minutes=15,
            last_successfully_refreshed_at=datetime.now(UTC),
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.flush()
        program = Program(
            organization_id=organization.id,
            channel_id=channel.id,
            canonical_name="Evening Report",
            normalized_name="evening report",
            is_active=True,
        )
        program.schedules.append(
            ProgramSchedule(
                broadcast_time=time(20, 0),
                broadcast_days=["monday"],
                timezone="Asia/Karachi",
            )
        )
        session.add(program)
        session.commit()
        return organization.id, channel.id, program.id


def test_slot_report_persists_program_uploads_and_unassigned_rows(
    harness: AppHarness,
) -> None:
    organization_id, channel_id, program_id = _stored_report_fixture(harness)
    published = datetime(2026, 8, 3, 15, 15, tzinfo=UTC)
    clip_id = _video(
        harness,
        channel_id=channel_id,
        youtube_id="slot-clip",
        title="Evening Report — Clip 1",
        published_at=published,
        views=1_500,
        program_id=program_id,
        classification="clip_chunk",
    )
    _video(
        harness,
        channel_id=channel_id,
        youtube_id="slot-full",
        title="Evening Report — Full Program",
        published_at=published + timedelta(minutes=15),
        views=2_500,
        program_id=program_id,
        classification="full_program",
    )
    unassigned_id = _video(
        harness,
        channel_id=channel_id,
        youtube_id="slot-unassigned",
        title="Breaking update without a registry match",
        published_at=published + timedelta(minutes=30),
        views=900,
    )

    with harness.session() as session:
        report = generate_report(
            session,
            settings=harness.settings,
            organization_id=organization_id,
            report_type="slot",
            report_date=date(2026, 8, 3),
            broadcast_slot=time(20, 0),
        )
        session.commit()

    assert report.version == "report-v3"
    assert report.snapshot_schema_version == "stored-report-v3"
    assert report.configuration["broadcast_slot"] == "20:00:00"
    assert report.content["methodology"]["provider_requests_during_generation"] == 0
    assert report.content["methodology"]["requires_live_youtube_policy"] is True
    assert len(report.content["program_groups"]) == 1
    group = report.content["program_groups"][0]
    assert group["clip_count"] == 1
    assert group["clip_views"] == 1_500
    assert group["full_program_views"] == 2_500
    assert group["combined_upload_views"] == 4_000
    assert group["ranking"] == 1
    assert {row["video_id"] for row in report.content["unassigned_uploads"]} == {unassigned_id}
    clip = next(row for row in report.content["video_table"] if row["video_id"] == clip_id)
    assert clip["title"] == "Evening Report — Clip 1"
    assert clip["youtube_url"].endswith("watch?v=slot-clip")
    assert clip["mapping_method"] == "exact_alias"
    assert (
        "combined upload views" in " ".join(report.content["methodology"]["limitations"]).casefold()
    )
    with harness.session() as session:
        exported = report_csv(report, session=session, settings=harness.settings)
    assert "original_title" in exported
    assert "Evening Report — Clip 1" in exported


def test_basic_live_report_endpoint_never_calls_youtube_and_survives_disabled_ai(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    organization_id, channel_id, _ = _stored_report_fixture(harness)
    _video(
        harness,
        channel_id=channel_id,
        youtube_id="stored-live-row",
        title="Stored live public row",
        published_at=datetime.now(UTC) - timedelta(hours=1),
        views=3_200,
    )
    with harness.session() as session:
        organization = session.get(Organization, organization_id)
        assert organization is not None
        create_user(
            session,
            organization,
            email="stored-report-analyst@example.test",
            role=Role.ANALYST,
        )
        session.commit()

    async def forbidden_collect(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("Report generation must not call YouTube")

    monkeypatch.setattr(YouTubeOfficialProvider, "collect", forbidden_collect)
    csrf = login(harness.client, "stored-report-analyst@example.test")
    generated = harness.client.post(
        "/api/reports/generate",
        json={"report_type": "daily"},
        headers={"X-CSRF-Token": csrf},
    )
    assert generated.status_code == 201, generated.text
    payload = generated.json()
    assert payload["basic_reporting"] is True
    assert payload["advanced_intelligence"]["available"] is False
    assert payload["raw_content"]["methodology"]["provider_requests_during_generation"] == 0
    report_id = payload["id"]
    assert harness.client.get(f"/api/reports/{report_id}").status_code == 200
    csv_response = harness.client.get(f"/api/reports/{report_id}/export.csv")
    assert csv_response.status_code == 200
    assert "Stored live public row" in csv_response.text


def test_48_hour_report_compares_publication_periods_without_claiming_period_views(
    harness: AppHarness,
) -> None:
    organization_id, channel_id, _ = _stored_report_fixture(harness)
    cutoff = datetime.now(UTC)
    _video(
        harness,
        channel_id=channel_id,
        youtube_id="recent-period-row",
        title="Recent period row",
        published_at=cutoff - timedelta(hours=12),
        views=2_000,
    )
    _video(
        harness,
        channel_id=channel_id,
        youtube_id="prior-period-row",
        title="Prior period row",
        published_at=cutoff - timedelta(hours=36),
        views=1_000,
    )

    with harness.session() as session:
        report = generate_report(
            session,
            settings=harness.settings,
            organization_id=organization_id,
            report_type="48_hour",
            coverage_end=cutoff,
        )

    comparison = report.content["period_comparison"]
    assert comparison["recent_24h"]["upload_count"] == 1
    assert comparison["recent_24h"]["stored_current_views"] == 2_000
    assert comparison["prior_24h"]["upload_count"] == 1
    assert comparison["prior_24h"]["stored_current_views"] == 1_000
    assert comparison["changes"] == {"upload_count": 0, "stored_current_views": 1_000}
    assert "not views gained" in comparison["limitation"]


def test_report_regeneration_approval_and_tenant_isolation(harness: AppHarness) -> None:
    organization_id, channel_id, _ = _stored_report_fixture(harness)
    _video(
        harness,
        channel_id=channel_id,
        youtube_id="workflow-row",
        title="Workflow row",
        published_at=datetime.now(UTC) - timedelta(hours=1),
        views=700,
    )
    with harness.session() as session:
        organization = session.get(Organization, organization_id)
        assert organization is not None
        create_user(
            session,
            organization,
            email="report-editor@example.test",
            role=Role.ADMINISTRATOR,
        )
        other = create_organization(session, slug="other-report-tenant")
        create_user(
            session,
            other,
            email="other-report-viewer@example.test",
            role=Role.VIEWER,
        )
        session.commit()

    csrf = login(harness.client, "report-editor@example.test")
    generated = harness.client.post(
        "/api/reports/generate",
        json={"report_type": "daily"},
        headers={"X-CSRF-Token": csrf},
    )
    assert generated.status_code == 201
    report_id = generated.json()["id"]
    approved = harness.client.post(
        f"/api/reports/{report_id}/approval",
        json={"action": "approve", "note": "Ready for the daily desk."},
        headers={"X-CSRF-Token": csrf},
    )
    assert approved.status_code == 200
    assert approved.json()["approval_status"] == "approved"

    regenerated = harness.client.post(
        f"/api/reports/{report_id}/regenerate",
        headers={"X-CSRF-Token": csrf},
    )
    assert regenerated.status_code == 201, regenerated.text
    replacement = regenerated.json()
    assert replacement["id"] != report_id
    assert replacement["source_report_id"] == report_id
    assert replacement["approval_status"] == "draft"

    login(harness.client, "other-report-viewer@example.test")
    assert harness.client.get(f"/api/reports/{report_id}").status_code == 404
    with harness.session() as session:
        original = session.get(Report, report_id)
        assert original is not None
        assert original.approval_status == "approved"
        assert original.content["video_table"][0]["title"] == "Workflow row"


def test_stored_report_policy_marker_fails_closed_when_incomplete(harness: AppHarness) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="tampered-report-marker")
        now = datetime.now(UTC)
        report = Report(
            organization_id=organization.id,
            report_type="daily",
            coverage_start=now - timedelta(days=1),
            coverage_end=now,
            snapshot_schema_version="stored-report-v2",
            content={
                "report_mode": "basic_stored_data",
                "methodology": {"requires_live_youtube_policy": False},
                "video_table": [
                    {
                        "title": "Untrusted incomplete marker",
                        "provenance": Provenance.YOUTUBE_PUBLIC.value,
                    }
                ],
            },
        )
        session.add(report)
        session.flush()

        assert report_requires_live_policy(report) is True
