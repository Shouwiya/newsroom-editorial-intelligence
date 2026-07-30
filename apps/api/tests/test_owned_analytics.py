from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
from cryptography.fernet import Fernet
from pytest import MonkeyPatch
from sqlalchemy import func, select

from app.enums import ChannelKind, Provenance, Role
from app.models import (
    AuditLog,
    Channel,
    OwnedAnalyticsSnapshot,
    Video,
    VideoStatisticSnapshot,
)
from app.services import oauth as oauth_service
from app.services import owned_analytics as owned_service
from app.services.oauth import TokenGrant

from .conftest import AppHarness, create_organization, create_user, login


def _configure_oauth(harness: AppHarness) -> None:
    harness.settings.google_client_id = "google-client-id"
    harness.settings.google_client_secret = "google-client-secret"
    harness.settings.oauth_token_encryption_key = Fernet.generate_key().decode("ascii")


def _token_response(access_token: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "access_token": access_token,
            "expires_in": 3600,
            "scope": " ".join(
                [
                    "https://www.googleapis.com/auth/yt-analytics.readonly",
                    "https://www.googleapis.com/auth/youtube.readonly",
                ]
            ),
            "token_type": "Bearer",
        },
    )


def _video(
    *,
    channel: Channel,
    youtube_video_id: str,
    title: str,
) -> Video:
    return Video(
        channel_id=channel.id,
        youtube_video_id=youtube_video_id,
        title=title,
        description="",
        tags=[],
        published_at=datetime.now(UTC) - timedelta(days=2),
        thumbnails={},
        metadata_hash=youtube_video_id.ljust(64, "x")[:64],
        source_audit={},
        provenance=Provenance.YOUTUBE_PUBLIC,
    )


def test_owned_collection_refreshes_token_and_upserts_daily_org_scoped_rows(
    harness: AppHarness,
    monkeypatch: MonkeyPatch,
) -> None:
    _configure_oauth(harness)
    expired_at = datetime.now(UTC) - timedelta(hours=2)
    with harness.session() as session:
        organization = create_organization(session, slug="owned-analytics")
        analyst = create_user(
            session,
            organization,
            email="owned-analyst@example.test",
            role=Role.ANALYST,
        )
        owned_channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_OWNED_GNN",
            name="GNN Owned",
            kind=ChannelKind.OWNED,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        competitor_channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_COMPETITOR",
            name="Competitor",
            kind=ChannelKind.COMPETITOR,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        foreign_organization = create_organization(
            session,
            slug="foreign-owned-analytics",
        )
        foreign_channel = Channel(
            organization_id=foreign_organization.id,
            youtube_channel_id="UC_FOREIGN",
            name="Foreign owned",
            kind=ChannelKind.OWNED,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add_all([owned_channel, competitor_channel, foreign_channel])
        session.flush()
        owned_video = _video(
            channel=owned_channel,
            youtube_video_id="owned-video-1",
            title="Owned video",
        )
        competitor_video = _video(
            channel=competitor_channel,
            youtube_video_id="competitor-video-1",
            title="Competitor video",
        )
        foreign_video = _video(
            channel=foreign_channel,
            youtube_video_id="foreign-video-1",
            title="Foreign video",
        )
        session.add_all([owned_video, competitor_video, foreign_video])
        session.flush()
        oauth_service.store_authorization_grant(
            session,
            harness.settings,
            organization_id=organization.id,
            grant=TokenGrant(
                access_token="expired-access-token",
                refresh_token="persistent-refresh-token",
                token_type="Bearer",
                scopes=harness.settings.youtube_oauth_scopes,
                expires_in=60,
            ),
            now=expired_at,
        )
        session.commit()
        organization_id = organization.id
        analyst_id = analyst.id
        owned_video_id = owned_video.id
        competitor_video_id = competitor_video.id
        foreign_video_id = foreign_video.id

    refresh_calls: list[tuple[str, dict[str, str]]] = []

    def fake_post_form(
        url: str,
        data: dict[str, str],
    ) -> httpx.Response:
        refresh_calls.append((url, data))
        return _token_response("refreshed-access-token")

    report_calls: list[tuple[str, dict[str, str | int]]] = []

    def fake_report_page(
        *,
        access_token: str,
        params: dict[str, str | int],
    ) -> dict[str, Any]:
        report_calls.append((access_token, params))
        start_day = date.fromisoformat(str(params["startDate"]))
        end_day = date.fromisoformat(str(params["endDate"]))
        return {
            "columnHeaders": [
                {"name": "day", "columnType": "DIMENSION"},
                {"name": "video", "columnType": "DIMENSION"},
                {
                    "name": "estimatedMinutesWatched",
                    "columnType": "METRIC",
                },
                {
                    "name": "averageViewDuration",
                    "columnType": "METRIC",
                },
                {
                    "name": "averageViewPercentage",
                    "columnType": "METRIC",
                },
                {"name": "subscribersGained", "columnType": "METRIC"},
                {"name": "subscribersLost", "columnType": "METRIC"},
            ],
            "rows": [
                [
                    start_day.isoformat(),
                    "owned-video-1",
                    120.5,
                    87.0,
                    54.25,
                    3,
                    1,
                ],
                [
                    end_day.isoformat(),
                    "owned-video-1",
                    240,
                    91,
                    56.5,
                    4,
                    0,
                ],
            ],
        }

    monkeypatch.setattr(oauth_service, "_post_form", fake_post_form)
    monkeypatch.setattr(
        owned_service,
        "_fetch_report_page",
        fake_report_page,
    )

    csrf = login(harness.client, "owned-analyst@example.test")
    response = harness.client.post(
        "/api/owned-analytics/collect",
        params={"lookback_days": 7, "video_limit": 10},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["data_scope"] == "authorized_first_party_only"
    assert payload["separate_from_public_metrics"] is True
    assert payload["provenance"] == Provenance.GNN_AUTHORIZED.value
    assert payload["videos_requested"] == 1
    assert payload["rows_received"] == 2
    assert payload["snapshots_created"] == 2
    assert payload["snapshots_updated"] == 0
    assert payload["limitations"]["thumbnail_impressions_collected"] is False
    assert payload["limitations"]["thumbnail_impression_ctr_collected"] is False
    assert refresh_calls == [
        (
            oauth_service.GOOGLE_TOKEN_URL,
            {
                "client_id": "google-client-id",
                "client_secret": "google-client-secret",
                "refresh_token": "persistent-refresh-token",
                "grant_type": "refresh_token",
            },
        )
    ]
    assert len(report_calls) == 1
    report_token, report_params = report_calls[0]
    assert report_token == "refreshed-access-token"
    assert report_params["ids"] == "channel==UC_OWNED_GNN"
    assert report_params["dimensions"] == "day,video"
    assert report_params["filters"] == "video==owned-video-1"
    assert report_params["sort"] == "day,video"
    assert "impression" not in str(report_params["metrics"]).lower()
    assert "competitor-video-1" not in str(report_params)
    assert "foreign-video-1" not in str(report_params)

    with harness.session() as session:
        rows = list(
            session.scalars(
                select(OwnedAnalyticsSnapshot).order_by(OwnedAnalyticsSnapshot.observed_at)
            ).all()
        )
        assert len(rows) == 2
        assert {row.organization_id for row in rows} == {organization_id}
        assert {row.video_id for row in rows} == {owned_video_id}
        assert {row.source for row in rows} == {Provenance.GNN_AUTHORIZED}
        assert rows[0].watch_time_minutes == 120.5
        assert rows[0].average_view_duration_seconds == 87.0
        assert rows[0].average_percentage_viewed == 54.25
        assert rows[0].subscribers_gained == 3
        assert rows[0].subscribers_lost == 1
        assert rows[0].impressions is None
        assert rows[0].impression_click_through_rate is None
        assert rows[0].dimensions["activity_timezone"] == ("America/Los_Angeles")
        assert rows[0].dimensions["youtube_channel_id"] == "UC_OWNED_GNN"
        assert (
            session.scalar(
                select(func.count(OwnedAnalyticsSnapshot.id)).where(
                    OwnedAnalyticsSnapshot.video_id.in_([competitor_video_id, foreign_video_id])
                )
            )
            == 0
        )
        assert session.scalar(select(func.count(VideoStatisticSnapshot.id))) == 0
        audit = session.scalar(
            select(AuditLog).where(
                AuditLog.organization_id == organization_id,
                AuditLog.actor_user_id == analyst_id,
                AuditLog.action == "owned_analytics.collect",
            )
        )
        assert audit is not None
        assert audit.details["data_scope"] == ("authorized_first_party_only")

    repeated = harness.client.post(
        "/api/owned-analytics/collect",
        params={"lookback_days": 7, "video_limit": 10},
        headers={"X-CSRF-Token": csrf},
    )
    assert repeated.status_code == 200, repeated.text
    assert repeated.json()["snapshots_created"] == 0
    assert repeated.json()["snapshots_updated"] == 0
    assert repeated.json()["snapshots_unchanged"] == 2
    with harness.session() as session:
        assert session.scalar(select(func.count(OwnedAnalyticsSnapshot.id))) == 2


def test_owned_collection_requires_analyst_and_active_owned_channel(
    harness: AppHarness,
    monkeypatch: MonkeyPatch,
) -> None:
    with harness.session() as session:
        organization = create_organization(
            session,
            slug="owned-analytics-permissions",
        )
        create_user(
            session,
            organization,
            email="owned-viewer@example.test",
            role=Role.VIEWER,
        )
        create_user(
            session,
            organization,
            email="owned-analyst-empty@example.test",
            role=Role.ANALYST,
        )
        session.commit()

    def should_not_query(**_kwargs: object) -> dict[str, Any]:
        raise AssertionError("YouTube Analytics must not be queried")

    monkeypatch.setattr(
        owned_service,
        "_fetch_report_page",
        should_not_query,
    )

    viewer_csrf = login(harness.client, "owned-viewer@example.test")
    denied = harness.client.post(
        "/api/owned-analytics/collect",
        headers={"X-CSRF-Token": viewer_csrf},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "permission_denied"

    logout = harness.client.post(
        "/api/auth/logout",
        headers={"X-CSRF-Token": viewer_csrf},
    )
    assert logout.status_code == 200
    analyst_csrf = login(
        harness.client,
        "owned-analyst-empty@example.test",
    )
    missing_channel = harness.client.post(
        "/api/owned-analytics/collect",
        headers={"X-CSRF-Token": analyst_csrf},
    )
    assert missing_channel.status_code == 409
    assert missing_channel.json()["error"]["code"] == ("owned_channel_required")
