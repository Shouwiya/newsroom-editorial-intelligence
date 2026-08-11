from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select

from app.enums import Provenance, Role
from app.errors import AppError
from app.models import (
    AuditLog,
    Channel,
    OAuthCredential,
    OwnedAnalyticsSnapshot,
    Report,
    Video,
    VideoStatisticSnapshot,
)
from app.services import oauth as oauth_service
from app.services.oauth import TokenGrant

from .conftest import AppHarness, create_organization, create_user, login


def _configure_oauth(harness: AppHarness) -> None:
    harness.settings.google_client_id = "google-client-id"
    harness.settings.google_client_secret = "google-client-secret"
    harness.settings.google_redirect_uri = "http://testserver/api/oauth/youtube/callback"
    harness.settings.oauth_token_encryption_key = Fernet.generate_key().decode("ascii")


def _start_state(harness: AppHarness) -> str:
    response = harness.client.get("/api/oauth/youtube/start")
    assert response.status_code == 200, response.text
    authorization_url = response.json()["authorization_url"]
    query = parse_qs(urlparse(authorization_url).query)
    assert query["access_type"] == ["offline"]
    assert query["prompt"] == ["consent"]
    assert query["include_granted_scopes"] == ["true"]
    return str(query["state"][0])


def _token_response(
    *,
    access_token: str,
    refresh_token: str | None = None,
    expires_in: int = 3600,
) -> httpx.Response:
    payload: dict[str, object] = {
        "access_token": access_token,
        "expires_in": expires_in,
        "scope": (
            "https://www.googleapis.com/auth/yt-analytics.readonly "
            "https://www.googleapis.com/auth/youtube.readonly"
        ),
        "token_type": "Bearer",
    }
    if refresh_token is not None:
        payload["refresh_token"] = refresh_token
    return httpx.Response(200, json=payload)


def test_callback_encrypts_org_scoped_tokens_and_preserves_refresh_token(
    harness: AppHarness, monkeypatch: object
) -> None:
    _configure_oauth(harness)
    with harness.session() as session:
        first_org = create_organization(session, slug="oauth-first")
        first_admin = create_user(
            session,
            first_org,
            email="oauth-first@example.test",
            role=Role.ADMINISTRATOR,
        )
        second_org = create_organization(session, slug="oauth-second")
        create_user(
            session,
            second_org,
            email="oauth-second@example.test",
            role=Role.ADMINISTRATOR,
        )
        session.commit()
        first_org_id = first_org.id
        first_admin_id = first_admin.id

    csrf = login(harness.client, "oauth-first@example.test")
    calls: list[tuple[str, dict[str, str]]] = []
    responses = iter(
        [
            _token_response(
                access_token="initial-access-token",
                refresh_token="durable-refresh-token",
            ),
            _token_response(access_token="replacement-access-token"),
        ]
    )

    def fake_post_form(url: str, data: dict[str, str]) -> httpx.Response:
        calls.append((url, data))
        return next(responses)

    monkeypatch.setattr(oauth_service, "_post_form", fake_post_form)  # type: ignore[attr-defined]

    state = _start_state(harness)
    callback = harness.client.get(
        "/api/oauth/youtube/callback",
        params={"code": "authorization-code", "state": state},
    )
    assert callback.status_code == 200, callback.text
    assert callback.json()["connected"] is True
    assert callback.json()["usable"] is True
    assert callback.json()["refresh_available"] is True
    assert callback.json()["data_scope"] == "authorized_first_party_only"
    assert callback.json()["separate_from_public_metrics"] is True
    assert calls[0][0] == oauth_service.GOOGLE_TOKEN_URL
    assert calls[0][1]["grant_type"] == "authorization_code"
    assert calls[0][1]["client_secret"] == "google-client-secret"

    with harness.session() as session:
        credential = session.scalar(
            select(OAuthCredential).where(OAuthCredential.organization_id == first_org_id)
        )
        assert credential is not None
        assert credential.provider == oauth_service.YOUTUBE_OAUTH_PROVIDER
        assert "initial-access-token" not in credential.encrypted_token_payload
        assert "durable-refresh-token" not in credential.encrypted_token_payload
        decrypted = oauth_service._decrypt_payload(
            harness.settings,
            credential.encrypted_token_payload,
        )
        assert decrypted["access_token"] == "initial-access-token"
        assert decrypted["refresh_token"] == "durable-refresh-token"
        assert session.scalar(
            select(AuditLog).where(
                AuditLog.organization_id == first_org_id,
                AuditLog.actor_user_id == first_admin_id,
                AuditLog.action == "oauth.youtube.connect",
            )
        )

    second_state = _start_state(harness)
    reconnected = harness.client.get(
        "/api/oauth/youtube/callback",
        params={"code": "second-code", "state": second_state},
    )
    assert reconnected.status_code == 200, reconnected.text
    assert reconnected.json()["refresh_available"] is True
    with harness.session() as session:
        credential = session.scalar(
            select(OAuthCredential).where(OAuthCredential.organization_id == first_org_id)
        )
        assert credential is not None
        decrypted = oauth_service._decrypt_payload(
            harness.settings,
            credential.encrypted_token_payload,
        )
        assert decrypted["access_token"] == "replacement-access-token"
        assert decrypted["refresh_token"] == "durable-refresh-token"

    logout = harness.client.post(
        "/api/auth/logout",
        headers={"X-CSRF-Token": csrf},
    )
    assert logout.status_code == 200
    login(harness.client, "oauth-second@example.test")
    second_status = harness.client.get("/api/oauth/youtube/status")
    assert second_status.status_code == 200
    assert second_status.json()["connected"] is False


def test_disconnect_requires_csrf_revokes_refresh_token_and_audits(
    harness: AppHarness,
    monkeypatch: object,
    tmp_path: Path,
) -> None:
    _configure_oauth(harness)
    harness.settings.report_storage_path = str(tmp_path / "reports")
    with harness.session() as session:
        organization = create_organization(session, slug="oauth-disconnect")
        administrator = create_user(
            session,
            organization,
            email="oauth-disconnect@example.test",
            role=Role.ADMINISTRATOR,
        )
        session.commit()
        credential = oauth_service.store_authorization_grant(
            session,
            harness.settings,
            organization_id=organization.id,
            grant=TokenGrant(
                access_token="access-to-revoke",
                refresh_token="refresh-to-revoke",
                token_type="Bearer",
                scopes=harness.settings.youtube_oauth_scopes,
                expires_in=3600,
            ),
        )
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="OAUTH_PURGE_CHANNEL",
            name="Authorized channel",
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.flush()
        video = Video(
            channel_id=channel.id,
            youtube_video_id="oauth-video",
            title="Authorized copied title",
            published_at=datetime.now(UTC),
            metadata_hash="o" * 64,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(video)
        session.flush()
        observed_at = datetime.now(UTC).replace(second=0, microsecond=0)
        session.add_all(
            [
                VideoStatisticSnapshot(
                    video_id=video.id,
                    observed_at=observed_at,
                    observation_window_start=observed_at,
                    view_count=100,
                    source=Provenance.GNN_AUTHORIZED,
                ),
                OwnedAnalyticsSnapshot(
                    organization_id=organization.id,
                    video_id=video.id,
                    observed_at=observed_at,
                    metric_scope="channel_owned_video_daily",
                    impressions=1_000,
                ),
            ]
        )
        report = Report(
            organization_id=organization.id,
            report_type="authorized",
            coverage_start=observed_at - timedelta(days=1),
            coverage_end=observed_at,
            generated_at=credential.authorized_at + timedelta(seconds=1),
            html_content="<html>Authorized impressions: 1000</html>",
            content={
                "owned_analytics": {"impressions": 1_000},
                "provenance": Provenance.GNN_AUTHORIZED.value,
            },
        )
        session.add(report)
        session.flush()
        report_dir = Path(harness.settings.report_storage_path) / organization.id / report.id
        report_dir.mkdir(parents=True)
        html_path = report_dir / "report.html"
        html_path.write_text(report.html_content, encoding="utf-8")
        report.html_location = str(html_path)
        report.content = {**report.content, "artifacts": {"html": str(html_path)}}
        session.commit()
        organization_id = organization.id
        administrator_id = administrator.id
        report_id = report.id

    csrf = login(harness.client, "oauth-disconnect@example.test")
    denied = harness.client.delete("/api/oauth/youtube/disconnect")
    assert denied.status_code == 403
    with harness.session() as session:
        assert oauth_service.find_youtube_credential(session, organization_id) is not None

    calls: list[tuple[str, dict[str, str]]] = []

    def fake_post_form(url: str, data: dict[str, str]) -> httpx.Response:
        calls.append((url, data))
        return httpx.Response(200, json={})

    monkeypatch.setattr(oauth_service, "_post_form", fake_post_form)  # type: ignore[attr-defined]
    disconnected = harness.client.delete(
        "/api/oauth/youtube/disconnect",
        headers={"X-CSRF-Token": csrf},
    )
    assert disconnected.status_code == 200, disconnected.text
    assert disconnected.json()["connected"] is False
    assert calls == [
        (
            oauth_service.GOOGLE_REVOKE_URL,
            {"token": "refresh-to-revoke"},
        )
    ]
    with harness.session() as session:
        assert oauth_service.find_youtube_credential(session, organization_id) is None
        audit = session.scalar(
            select(AuditLog).where(
                AuditLog.organization_id == organization_id,
                AuditLog.actor_user_id == administrator_id,
                AuditLog.action == "oauth.youtube.disconnect",
            )
        )
        assert audit is not None
        assert audit.details["provider_revoked"] is True
        assert audit.details["authorized_data_cleanup"]["authorized_snapshots_deleted"] == 2
        assert "refresh-to-revoke" not in str(audit.details)
        assert (
            session.scalar(
                select(OwnedAnalyticsSnapshot).where(
                    OwnedAnalyticsSnapshot.organization_id == organization_id
                )
            )
            is None
        )
        assert (
            session.scalar(
                select(VideoStatisticSnapshot).where(
                    VideoStatisticSnapshot.source == Provenance.GNN_AUTHORIZED
                )
            )
            is None
        )
        loaded_report = session.get(Report, report_id)
        assert (
            loaded_report is not None and loaded_report.content["retention"]["status"] == "redacted"
        )
    assert not html_path.exists()


def test_failed_provider_revoke_keeps_encrypted_credential(
    harness: AppHarness, monkeypatch: object
) -> None:
    _configure_oauth(harness)
    with harness.session() as session:
        organization = create_organization(session, slug="oauth-revoke-failure")
        create_user(
            session,
            organization,
            email="oauth-revoke-failure@example.test",
            role=Role.ADMINISTRATOR,
        )
        session.commit()
        oauth_service.store_authorization_grant(
            session,
            harness.settings,
            organization_id=organization.id,
            grant=TokenGrant(
                access_token="failed-revoke-access",
                refresh_token="failed-revoke-refresh",
                token_type="Bearer",
                scopes=harness.settings.youtube_oauth_scopes,
                expires_in=3600,
            ),
        )
        session.commit()
        organization_id = organization.id

    csrf = login(harness.client, "oauth-revoke-failure@example.test")
    monkeypatch.setattr(  # type: ignore[attr-defined]
        oauth_service,
        "_post_form",
        lambda _url, _data: httpx.Response(
            503,
            json={"error": "temporarily_unavailable"},
        ),
    )
    failed = harness.client.delete(
        "/api/oauth/youtube/disconnect",
        headers={"X-CSRF-Token": csrf},
    )
    assert failed.status_code == 502
    assert failed.json()["error"]["code"] == "oauth_revoke_failed"
    with harness.session() as session:
        assert oauth_service.find_youtube_credential(session, organization_id) is not None
        assert session.scalar(
            select(AuditLog).where(
                AuditLog.organization_id == organization_id,
                AuditLog.action == "oauth.youtube.disconnect_failed",
            )
        )


def test_expired_access_token_refreshes_without_losing_refresh_token(
    harness: AppHarness, monkeypatch: object
) -> None:
    _configure_oauth(harness)
    old_time = datetime.now(UTC) - timedelta(hours=2)
    with harness.session() as session:
        organization = create_organization(session, slug="oauth-refresh")
        session.commit()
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
            now=old_time,
        )
        session.commit()
        organization_id = organization.id

    calls: list[tuple[str, dict[str, str]]] = []

    def fake_post_form(url: str, data: dict[str, str]) -> httpx.Response:
        calls.append((url, data))
        return _token_response(access_token="refreshed-access-token")

    monkeypatch.setattr(oauth_service, "_post_form", fake_post_form)  # type: ignore[attr-defined]
    with harness.session() as session:
        access_token = oauth_service.get_valid_youtube_access_token(
            session,
            harness.settings,
            organization_id=organization_id,
        )
        assert access_token == "refreshed-access-token"
        session.commit()
        credential = oauth_service.find_youtube_credential(session, organization_id)
        assert credential is not None
        decrypted = oauth_service._decrypt_payload(
            harness.settings,
            credential.encrypted_token_payload,
        )
        assert decrypted["refresh_token"] == "persistent-refresh-token"
        assert decrypted["access_token"] == "refreshed-access-token"
    assert calls == [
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


def test_provider_revocation_during_refresh_purges_credential_and_authorized_data(
    harness: AppHarness,
    monkeypatch: object,
) -> None:
    _configure_oauth(harness)
    old_time = datetime.now(UTC) - timedelta(hours=2)
    with harness.session() as session:
        organization = create_organization(session, slug="oauth-provider-revoked")
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="OAUTH_REVOKED_CHANNEL",
            name="Revoked authorized channel",
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(channel)
        session.flush()
        video = Video(
            channel_id=channel.id,
            youtube_video_id="revoked-video",
            title="Revoked video",
            published_at=old_time,
            metadata_hash="r" * 64,
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(video)
        session.flush()
        session.add(
            OwnedAnalyticsSnapshot(
                organization_id=organization.id,
                video_id=video.id,
                observed_at=old_time,
                metric_scope="channel_owned_video_daily",
                impressions=100,
            )
        )
        oauth_service.store_authorization_grant(
            session,
            harness.settings,
            organization_id=organization.id,
            grant=TokenGrant(
                access_token="revoked-access-token",
                refresh_token="revoked-refresh-token",
                token_type="Bearer",
                scopes=harness.settings.youtube_oauth_scopes,
                expires_in=60,
            ),
            now=old_time,
        )
        session.commit()
        organization_id = organization.id

    monkeypatch.setattr(  # type: ignore[attr-defined]
        oauth_service,
        "_post_form",
        lambda _url, _data: httpx.Response(400, json={"error": "invalid_grant"}),
    )
    with harness.session() as session:
        with pytest.raises(AppError) as revoked:
            oauth_service.get_valid_youtube_access_token(
                session,
                harness.settings,
                organization_id=organization_id,
            )
    assert revoked.value.code == "oauth_reauthorization_required"
    with harness.session() as session:
        assert oauth_service.find_youtube_credential(session, organization_id) is None
        assert (
            session.scalar(
                select(OwnedAnalyticsSnapshot).where(
                    OwnedAnalyticsSnapshot.organization_id == organization_id
                )
            )
            is None
        )


def test_callback_rejects_state_mismatch_without_token_exchange(
    harness: AppHarness, monkeypatch: object
) -> None:
    _configure_oauth(harness)
    with harness.session() as session:
        organization = create_organization(session, slug="oauth-state")
        create_user(
            session,
            organization,
            email="oauth-state@example.test",
            role=Role.ADMINISTRATOR,
        )
        session.commit()

    login(harness.client, "oauth-state@example.test")
    _start_state(harness)

    def should_not_call(_url: str, _data: dict[str, str]) -> httpx.Response:
        raise AssertionError("OAuth token endpoint must not be called")

    monkeypatch.setattr(oauth_service, "_post_form", should_not_call)  # type: ignore[attr-defined]
    response = harness.client.get(
        "/api/oauth/youtube/callback",
        params={"code": "authorization-code", "state": "wrong-state"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "invalid_oauth_state"


def test_authorization_review_deadline_blocks_collection_until_reconnected(
    harness: AppHarness,
    monkeypatch: object,
) -> None:
    _configure_oauth(harness)
    now = datetime.now(UTC)
    authorized_at = now - timedelta(
        days=harness.settings.oauth_authorization_recheck_days,
        minutes=1,
    )
    with harness.session() as session:
        organization = create_organization(session, slug="oauth-review-deadline")
        session.commit()
        oauth_service.store_authorization_grant(
            session,
            harness.settings,
            organization_id=organization.id,
            grant=TokenGrant(
                access_token="still-unexpired-access-token",
                refresh_token="review-refresh-token",
                token_type="Bearer",
                scopes=harness.settings.youtube_oauth_scopes,
                expires_in=60 * 24 * 60 * 60,
            ),
            now=authorized_at,
        )
        session.commit()
        organization_id = organization.id

    status = None
    with harness.session() as session:
        status = oauth_service.youtube_authorization_status(
            session,
            harness.settings,
            organization_id=organization_id,
            now=now,
        )
    assert status["status"] == "authorization_review_required"
    assert status["usable"] is False
    assert status["authorization_review_due"] is True

    def should_not_refresh(_url: str, _data: dict[str, str]) -> httpx.Response:
        raise AssertionError("An overdue authorization must not be refreshed")

    monkeypatch.setattr(oauth_service, "_post_form", should_not_refresh)  # type: ignore[attr-defined]
    with harness.session() as session:
        with pytest.raises(AppError) as blocked:
            oauth_service.get_valid_youtube_access_token(
                session,
                harness.settings,
                organization_id=organization_id,
                now=now,
            )
    assert blocked.value.code == "oauth_authorization_review_required"
