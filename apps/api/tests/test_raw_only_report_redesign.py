from __future__ import annotations

import csv
from datetime import UTC, datetime, timedelta
from io import StringIO
from typing import Any

import pytest

from app.enums import Provenance, Role
from app.models import Channel, Organization, Video, VideoStatisticSnapshot
from app.presentation import present_report_detail
from app.providers.youtube import YouTubeOfficialProvider
from app.services.reports import (
    generate_report,
    regenerate_report,
    report_csv,
    set_report_approval,
)

from .conftest import AppHarness, create_organization, create_user, login

PROHIBITED_KEYS = {
    "program_groups",
    "program_id",
    "program_name",
    "upload_classification",
    "video_type",
    "mapping_method",
    "mapping_confidence",
    "mapping_review_status",
    "topics",
    "topic_id",
    "ranking",
    "percentile",
    "momentum",
    "outliers",
    "recommendations",
    "recommended_actions",
    "competitor_scoreboard",
    "custom_score",
}


def _all_keys(value: object) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {key for item in value.values() for key in _all_keys(item)}
    if isinstance(value, list):
        return {key for item in value for key in _all_keys(item)}
    return set()


def _add_video(
    harness: AppHarness,
    *,
    channel_id: str,
    youtube_id: str,
    title: str,
    published_at: datetime,
    views: int,
    likes: int | None = 20,
    comments: int | None = 5,
) -> str:
    with harness.session() as session:
        video = Video(
            channel_id=channel_id,
            youtube_video_id=youtube_id,
            title=title,
            description="Stored public description",
            tags=[],
            published_at=published_at,
            duration_seconds=300,
            thumbnails={"high": {"url": "https://example.test/thumbnail.jpg"}},
            metadata_hash=youtube_id.ljust(64, "0")[:64],
            source_audit={"youtube_lifecycle": {"live_broadcast_content": "none"}},
            provenance=Provenance.YOUTUBE_PUBLIC,
            last_metadata_refresh_at=published_at + timedelta(minutes=15),
        )
        session.add(video)
        session.flush()
        session.add_all(
            [
                VideoStatisticSnapshot(
                    video_id=video.id,
                    observed_at=published_at + timedelta(minutes=30),
                    observation_window_start=(published_at + timedelta(minutes=30)).replace(
                        second=0, microsecond=0
                    ),
                    view_count=max(0, views - 100),
                    like_count=likes,
                    comment_count=comments,
                    source=Provenance.YOUTUBE_PUBLIC,
                ),
                VideoStatisticSnapshot(
                    video_id=video.id,
                    observed_at=published_at + timedelta(hours=7),
                    observation_window_start=(published_at + timedelta(hours=7)).replace(
                        second=0, microsecond=0
                    ),
                    view_count=views,
                    like_count=likes,
                    comment_count=comments,
                    source=Provenance.YOUTUBE_PUBLIC,
                ),
            ]
        )
        session.commit()
        return video.id


def _seed_raw_report(harness: AppHarness) -> tuple[str, datetime, dict[str, str]]:
    cutoff = datetime(2026, 8, 11, 12, tzinfo=UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="raw-report-redesign")
        alpha = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_ALPHA_REPORT",
            name="Alpha News",
            uploads_playlist_id="UU_ALPHA_REPORT",
            last_successfully_refreshed_at=datetime.now(UTC),
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        zeta = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_ZETA_REPORT",
            name="Zeta News",
            uploads_playlist_id="UU_ZETA_REPORT",
            last_successfully_refreshed_at=None,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add_all([zeta, alpha])
        session.commit()
        organization_id = organization.id
        alpha_id = alpha.id
        zeta_id = zeta.id

    oldest = _add_video(
        harness,
        channel_id=zeta_id,
        youtube_id="raw-oldest",
        title="Oldest stored upload",
        published_at=cutoff - timedelta(hours=20),
        views=900,
    )
    middle = _add_video(
        harness,
        channel_id=alpha_id,
        youtube_id="raw-middle",
        title="Middle stored upload",
        published_at=cutoff - timedelta(hours=10),
        views=1_200,
        likes=None,
        comments=None,
    )
    newest = _add_video(
        harness,
        channel_id=zeta_id,
        youtube_id="raw-newest",
        title="Newest stored upload",
        published_at=cutoff - timedelta(hours=2),
        views=1_800,
    )
    return organization_id, cutoff, {"oldest": oldest, "middle": middle, "newest": newest}


def test_raw_report_information_architecture_and_policy_boundary(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    organization_id, cutoff, video_ids = _seed_raw_report(harness)

    async def forbidden_collect(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("Report generation must not call YouTube")

    monkeypatch.setattr(YouTubeOfficialProvider, "collect", forbidden_collect)
    with harness.session() as session:
        report = generate_report(
            session,
            settings=harness.settings,
            organization_id=organization_id,
            report_type="daily",
            coverage_end=cutoff,
        )
        session.commit()

        presentation: dict[str, Any] = report.content["presentation"]
        summary = presentation["executive_summary"]
        assert summary == {
            "upload_count": 3,
            "monitored_channel_count": 2,
            "channels_with_uploads": 2,
            "current_views_available": 3,
            "recent_movement_available": 2,
            "attention_channel_count": 1,
        }
        assert presentation["key_upload_order"] == "published_at_desc"
        assert presentation["key_upload_ids"] == [
            video_ids["newest"],
            video_ids["middle"],
            video_ids["oldest"],
        ]
        assert [item["channel_name"] for item in presentation["channel_sections"]] == [
            "Alpha News",
            "Zeta News",
        ]
        assert [item["upload_count"] for item in presentation["channel_sections"]] == [1, 2]
        assert {item["code"] for item in presentation["exceptions"]} == {
            "channel_missing",
            "unavailable_statistics",
        }
        assert PROHIBITED_KEYS.isdisjoint(_all_keys(report.content))
        assert report.content["methodology"]["provider_requests_during_generation"] == 0

        payload = present_report_detail(report)
        assert payload["raw_report"]["executive_summary"]["upload_count"] == 3
        assert payload["raw_methodology"]["provider_requests_during_generation"] == 0
        assert PROHIBITED_KEYS.isdisjoint(_all_keys(payload))

        exported = report_csv(report, session=session, settings=harness.settings)
        headers = next(csv.reader(StringIO(exported)))
        assert "current_views" in headers
        assert "live_broadcast_content" in headers
        assert PROHIBITED_KEYS.isdisjoint(headers)


def test_raw_report_print_html_is_concise_and_presentation_ready(harness: AppHarness) -> None:
    organization_id, cutoff, _ = _seed_raw_report(harness)
    with harness.session() as session:
        report = generate_report(
            session,
            settings=harness.settings,
            organization_id=organization_id,
            report_type="daily",
            coverage_end=cutoff,
        )

    html = report.html_content
    expected_sections = [
        "Executive summary",
        "Key uploads",
        "Recent activity",
        "Channel sections",
        "Exceptions and data quality",
        "Detailed evidence",
        "Methodology",
    ]
    positions = [html.index(section) for section in expected_sections]
    assert positions == sorted(positions)
    assert "Newest uploads first; this is not a competitive ranking." in html
    assert "No YouTube request was made during report generation." in html
    assert "@media print" in html
    assert "break-before: page" in html
    assert "<thead>" in html
    assert "Program and channel summary" not in html
    assert "Combined upload views" not in html


def test_xlsx_export_architecture_fails_closed_and_preserves_tenant_boundary(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    organization_id, cutoff, _ = _seed_raw_report(harness)

    async def forbidden_collect(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("XLSX export must not call YouTube")

    monkeypatch.setattr(YouTubeOfficialProvider, "collect", forbidden_collect)
    with harness.session() as session:
        organization = session.get(Organization, organization_id)
        assert organization is not None
        create_user(
            session,
            organization,
            email="xlsx-report-viewer@example.test",
            role=Role.VIEWER,
        )
        other = create_organization(session, slug="xlsx-other-tenant")
        create_user(
            session,
            other,
            email="xlsx-other-viewer@example.test",
            role=Role.VIEWER,
        )
        report = generate_report(
            session,
            settings=harness.settings,
            organization_id=organization_id,
            report_type="daily",
            coverage_end=cutoff,
        )
        session.commit()
        report_id = report.id

    login(harness.client, "xlsx-report-viewer@example.test")
    detail = harness.client.get(f"/api/reports/{report_id}")
    assert detail.status_code == 200
    capability = detail.json()["xlsx_export"]
    assert capability == {
        "available": False,
        "url": f"/api/reports/{report_id}/export.xlsx",
        "filename": "newsroom-report-2026-08-11.xlsx",
        "source": "immutable_stored_report_snapshot",
        "provider_requests_during_export": 0,
        "reason": "approved_spreadsheet_runtime_unavailable",
    }

    unavailable = harness.client.get(f"/api/reports/{report_id}/export.xlsx")
    assert unavailable.status_code == 503
    assert unavailable.json()["error"]["code"] == "xlsx_export_unavailable"
    assert "Content-Disposition" not in unavailable.headers
    assert harness.client.get(f"/api/reports/{report_id}/print").status_code == 200
    assert harness.client.get(f"/api/reports/{report_id}/export.csv").status_code == 200

    login(harness.client, "xlsx-other-viewer@example.test")
    isolated = harness.client.get(f"/api/reports/{report_id}/export.xlsx")
    assert isolated.status_code == 404


def test_raw_report_regeneration_preserves_lineage_window_and_draft_state(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    organization_id, cutoff, _ = _seed_raw_report(harness)

    async def forbidden_collect(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("Report regeneration must not call YouTube")

    monkeypatch.setattr(YouTubeOfficialProvider, "collect", forbidden_collect)
    with harness.session() as session:
        organization = session.get(Organization, organization_id)
        assert organization is not None
        editor = create_user(
            session,
            organization,
            email="raw-report-editor@example.test",
            role=Role.ADMINISTRATOR,
        )
        source = generate_report(
            session,
            settings=harness.settings,
            organization_id=organization_id,
            report_type="daily",
            coverage_end=cutoff,
        )
        set_report_approval(source, action="approve", actor_user_id=editor.id)
        session.flush()
        replacement = regenerate_report(session, settings=harness.settings, report=source)

        assert source.approval_status == "approved"
        assert replacement.approval_status == "draft"
        assert replacement.source_report_id == source.id
        assert replacement.coverage_start == source.coverage_start
        assert replacement.coverage_end == source.coverage_end
        assert replacement.configuration == source.configuration
        assert replacement.content["presentation"]["version"] == "raw-newsroom-v1"
        assert replacement.content["methodology"]["provider_requests_during_generation"] == 0
