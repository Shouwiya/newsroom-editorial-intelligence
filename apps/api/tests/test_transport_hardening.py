from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError

from app import worker
from app.config import Settings
from app.enums import JobStatus, Provenance
from app.errors import AppError
from app.models import Channel, CollectionJob, Organization, Report
from app.providers.base import CollectionBatch
from app.providers.youtube import MAX_BACKLOG_PAGES, YouTubeOfficialProvider
from app.request_limits import RequestBodyLimitMiddleware
from app.schemas import ManualImportRow
from app.services import collection, reports
from app.services.collection import CollectionLockHandle, collect_channel
from app.services.quota import QuotaService
from app.services.reports import deliver_report

from .conftest import AppHarness, create_organization


class _BodyPayload(BaseModel):
    value: str


def test_content_length_limit_rejects_before_pydantic_and_route_execution() -> None:
    application = FastAPI()
    route_calls = 0

    @application.post("/parse")
    async def parse_payload(payload: _BodyPayload) -> dict[str, str]:
        nonlocal route_calls
        route_calls += 1
        return {"value": payload.value}

    application.add_middleware(RequestBodyLimitMiddleware, max_bytes=16)

    with TestClient(application) as client:
        response = client.post("/parse", json={"value": "body is too long"})

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_body_too_large"
    assert route_calls == 0


def test_chunked_limit_rejects_before_the_asgi_application_is_invoked() -> None:
    invoked = False
    sent: list[dict[str, Any]] = []
    inbound = iter(
        [
            {"type": "http.request", "body": b"12345", "more_body": True},
            {"type": "http.request", "body": b"67890", "more_body": False},
        ]
    )

    async def downstream(scope: Any, receive: Any, send: Any) -> None:
        del scope, receive, send
        nonlocal invoked
        invoked = True

    async def receive() -> dict[str, Any]:
        return next(inbound)

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/chunked",
        "raw_path": b"/chunked",
        "query_string": b"",
        "headers": [(b"transfer-encoding", b"chunked")],
        "client": ("127.0.0.1", 1234),
        "server": ("testserver", 80),
        "state": {},
    }
    middleware = RequestBodyLimitMiddleware(downstream, max_bytes=8)

    asyncio.run(middleware(scope, receive, send))  # type: ignore[arg-type]

    assert invoked is False
    assert sent[0]["type"] == "http.response.start"
    assert sent[0]["status"] == 413


def test_manual_import_tag_items_are_bounded_and_trimmed() -> None:
    values = {
        "youtube_video_id": "video-123",
        "channel_youtube_id": "channel-123",
        "channel_name": "Channel",
        "title": "Title",
        "published_at": datetime.now(UTC),
        "view_count": 1,
    }

    row = ManualImportRow.model_validate({**values, "tags": ["  valid tag  "]})
    assert row.tags == ["valid tag"]

    with pytest.raises(ValidationError):
        ManualImportRow.model_validate({**values, "tags": ["x" * 101]})


def _production_settings(**updates: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "environment": "production",
        "database_url": "postgresql://gnn:safe-password@postgres/gnn",
        "redis_url": "redis://redis:6379/0",
        "secret_key": "a-production-secret-that-is-longer-than-thirty-two-characters",
        "demo_mode": False,
        "cookie_secure": True,
        "report_storage_path": "/var/lib/gnn/reports",
        "cors_origins": ["https://gnn.example"],
    }
    values.update(updates)
    return Settings(**values)


def test_production_rejects_configured_smtp_without_tls() -> None:
    with pytest.raises(ValidationError, match="SMTP_USE_TLS must be true"):
        _production_settings(
            smtp_host="smtp.example.test",
            smtp_from_address="reports@example.test",
            smtp_use_tls=False,
        )


@pytest.mark.parametrize(
    ("username", "password"),
    [("smtp-user", None), (None, "smtp-password")],
)
def test_production_rejects_incomplete_smtp_credentials(
    username: str | None,
    password: str | None,
) -> None:
    with pytest.raises(ValidationError, match="SMTP_USERNAME and SMTP_PASSWORD"):
        _production_settings(
            smtp_host="smtp.example.test",
            smtp_from_address="reports@example.test",
            smtp_username=username,
            smtp_password=password,
        )


def test_smtp_starttls_uses_a_verified_default_ssl_context(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tls_context = object()
    observed_contexts: list[object] = []

    class FakeSmtp:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def __enter__(self) -> FakeSmtp:
            return self

        def __exit__(self, *_args: object) -> None:
            pass

        def starttls(self, *, context: object) -> None:
            observed_contexts.append(context)

        def login(self, _username: str, _password: str) -> None:
            pass

        def send_message(self, _message: object) -> None:
            pass

    monkeypatch.setattr(reports.ssl, "create_default_context", lambda: tls_context)
    monkeypatch.setattr(reports.smtplib, "SMTP", FakeSmtp)
    delivery_settings = harness.settings.model_copy(
        update={
            "smtp_host": "smtp.example.test",
            "smtp_from_address": "reports@example.test",
            "smtp_use_tls": True,
        }
    )
    now = datetime.now(UTC)
    with harness.session() as session:
        organization = create_organization(session, slug="smtp-tls-org")
        report = Report(
            organization_id=organization.id,
            report_type="daily",
            coverage_start=now - timedelta(days=1),
            coverage_end=now,
            html_content="<p>Verified</p>",
            content={"methodology": {"requires_live_youtube_policy": False}},
        )
        session.add(report)
        session.commit()

        deliver_report(
            session,
            settings=delivery_settings,
            report=report,
            recipients=["editor@example.test"],
        )

    assert observed_contexts == [tls_context]


class _FakeLock:
    def __init__(self, *, extension_succeeds: bool) -> None:
        self.extension_succeeds = extension_succeeds
        self.acquired = False
        self.released = False
        self.extensions: list[tuple[int, bool]] = []

    def acquire(self, *, blocking: bool) -> bool:
        assert blocking is False
        self.acquired = True
        return True

    def owned(self) -> bool:
        return self.acquired and not self.released

    def extend(self, ttl_seconds: int, *, replace_ttl: bool) -> bool:
        self.extensions.append((ttl_seconds, replace_ttl))
        return self.extension_succeeds

    def release(self) -> None:
        self.released = True


class _FakeRedis:
    def __init__(self, lock: _FakeLock) -> None:
        self._lock = lock
        self.closed = False
        self.requested_timeout: int | None = None

    def lock(self, _name: str, *, timeout: int, **_kwargs: object) -> _FakeLock:
        self.requested_timeout = timeout
        return self._lock

    def close(self) -> None:
        self.closed = True


def test_collection_lock_renewal_extends_lease_and_updates_job_heartbeat(
    harness: AppHarness,
) -> None:
    fake_lock = _FakeLock(extension_succeeds=True)
    fake_lock.acquire(blocking=False)
    fake_redis = _FakeRedis(fake_lock)
    with harness.session() as session:
        organization = create_organization(session, slug="renew-lock-org")
        job = CollectionJob(
            organization_id=organization.id,
            job_type="collect_channel",
            idempotency_key="renew-lock-job",
            status=JobStatus.RUNNING,
            started_at=datetime.now(UTC),
            attempts=1,
            correlation_id="renew-lock-correlation",
        )
        session.add(job)
        session.commit()

        renewed = collection._renew_channel_lock(  # noqa: SLF001
            CollectionLockHandle(
                client=fake_redis,  # type: ignore[arg-type]
                lock=fake_lock,  # type: ignore[arg-type]
                ttl_seconds=1_800,
            ),
            session=session,
            job_id=job.id,
        )

        assert renewed is True
        assert fake_lock.extensions == [(1_800, True)]
        assert job.result["collection_lock_lease_seconds"] == 1_800
        assert datetime.fromisoformat(job.result["heartbeat_at"]).tzinfo is not None


class _SlowProvider:
    name = "slow_manual"
    provenance = Provenance.MANUAL

    def __init__(self) -> None:
        self.cancelled = False

    async def collect(
        self,
        *,
        youtube_channel_id: str,
        uploads_playlist_id: str | None,
        cursor: str | None,
        refresh_video_ids: list[str] | None = None,
    ) -> CollectionBatch:
        del youtube_channel_id, uploads_playlist_id, cursor, refresh_video_ids
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        raise AssertionError("collection should have been cancelled")


def test_lost_collection_lease_cancels_provider_and_preserves_cursor(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_lock = _FakeLock(extension_succeeds=False)
    fake_redis = _FakeRedis(fake_lock)
    monkeypatch.setattr(
        collection.Redis,
        "from_url",
        lambda *_args, **_kwargs: fake_redis,
    )
    harness.settings.redis_url = "redis://lock.test/0"
    harness.settings.collection_lock_ttl_seconds = 3
    provider = _SlowProvider()
    with harness.session() as session:
        organization = create_organization(session, slug="lost-lock-org")
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="LOST_LOCK_CHANNEL",
            name="Lost lock channel",
            provenance=Provenance.MANUAL,
            collector_cursor="video:committed",
        )
        session.add(channel)
        session.commit()

        with pytest.raises(AppError) as lost:
            asyncio.run(
                collect_channel(
                    session,
                    settings=harness.settings,
                    channel=channel,
                    provider=provider,
                    idempotency_key="lost-lock-job",
                    correlation_id="lost-lock-correlation",
                )
            )

        session.refresh(channel)
        job = session.query(CollectionJob).filter_by(idempotency_key="lost-lock-job").one()
        assert lost.value.code == "collection_lock_lost"
        assert provider.cancelled is True
        assert channel.collector_cursor == "video:committed"
        assert job.status == JobStatus.FAILED
        assert fake_lock.released is True
        assert fake_redis.closed is True


def test_stale_reaper_preserves_running_job_with_recent_lease_heartbeat(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    with harness.session() as session:
        organization = Organization(name="Heartbeat Organization", slug="heartbeat-job")
        session.add(organization)
        session.flush()
        job = CollectionJob(
            organization_id=organization.id,
            job_type="collect_channel",
            idempotency_key="heartbeat-job-key",
            status=JobStatus.RUNNING,
            started_at=now - timedelta(minutes=31),
            attempts=1,
            correlation_id="heartbeat-job-correlation",
            result={"heartbeat_at": now.isoformat()},
        )
        session.add(job)
        session.commit()
        job_id = job.id

    monkeypatch.setattr(worker, "_database", lambda: harness.database)
    monkeypatch.setattr(worker, "settings", harness.settings)
    result = worker.reap_stale_jobs.run()

    with harness.session() as session:
        job = session.get(CollectionJob, job_id)
        assert job is not None
        assert job.status == JobStatus.RUNNING
    assert result == {"stale_jobs_recovered": 0}


def test_maximum_youtube_backlog_fails_without_advancing_committed_cursor(
    harness: AppHarness,
) -> None:
    original_cursor = "pending:missing-boundary:committed-head:40"
    playlist_requests = 0
    harness.settings.youtube_daily_quota = 1_000

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal playlist_requests
        if request.url.path.endswith("/channels"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "UC_BACKLOG_CAP",
                            "snippet": {"title": "Backlog cap"},
                            "contentDetails": {"relatedPlaylists": {"uploads": "UU_BACKLOG_CAP"}},
                            "statistics": {},
                        }
                    ]
                },
            )
        if request.url.path.endswith("/playlistItems"):
            playlist_requests += 1
            return httpx.Response(
                200,
                json={
                    "nextPageToken": f"page-{playlist_requests + 1}",
                    "items": [
                        {
                            "snippet": {
                                "title": f"video-{playlist_requests}",
                                "description": "",
                                "publishedAt": "2026-07-29T06:00:00Z",
                            },
                            "contentDetails": {
                                "videoId": f"video-{playlist_requests}",
                                "videoPublishedAt": "2026-07-29T06:00:00Z",
                            },
                        }
                    ],
                },
            )
        return httpx.Response(404)

    async def run() -> None:
        with harness.session() as session:
            organization = create_organization(session, slug="backlog-cap-org")
            channel = Channel(
                organization_id=organization.id,
                youtube_channel_id="UC_BACKLOG_CAP",
                name="Backlog cap",
                provenance=Provenance.YOUTUBE_PUBLIC,
                uploads_playlist_id="UU_BACKLOG_CAP",
                collector_cursor=original_cursor,
            )
            session.add(channel)
            session.commit()
            quota = QuotaService(session, harness.settings)
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                provider = YouTubeOfficialProvider(
                    api_key="test-key",
                    quota=quota,
                    client=client,
                )
                with pytest.raises(AppError) as too_large:
                    await collect_channel(
                        session,
                        settings=harness.settings,
                        channel=channel,
                        provider=provider,
                        idempotency_key="backlog-cap-job",
                        correlation_id="backlog-cap-correlation",
                    )
            session.refresh(channel)
            assert too_large.value.code == "youtube_upload_backlog_too_large"
            assert too_large.value.details == {
                "pages_scanned": MAX_BACKLOG_PAGES,
                "maximum_pages": MAX_BACKLOG_PAGES,
            }
            assert channel.collector_cursor == original_cursor

    asyncio.run(run())
    assert playlist_requests == MAX_BACKLOG_PAGES
