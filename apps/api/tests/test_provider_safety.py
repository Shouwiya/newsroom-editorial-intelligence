from __future__ import annotations

import asyncio

import httpx
import pytest
from sqlalchemy import func, select

from app.errors import AppError
from app.models import YouTubeQuotaRequest
from app.providers.youtube import YouTubeOfficialProvider
from app.services.circuit_breaker import CircuitBreakerService
from app.services.quota import QuotaService

from .conftest import AppHarness


def test_temporary_provider_failure_retries_with_retry_after_and_logs_each_attempt(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    harness.settings.youtube_daily_quota = 1_000
    calls = 0
    delays: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(
                503,
                headers={"Retry-After": "7"},
                json={"error": {"errors": [{"reason": "backendError"}]}},
            )
        return httpx.Response(200, json={"items": []})

    async def fake_sleep(delay: float) -> None:
        delays.append(delay)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    async def run() -> None:
        with harness.session() as session:
            provider = YouTubeOfficialProvider(
                api_key="test-key",
                quota=QuotaService(session, harness.settings),
                client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
                max_attempts=3,
                backoff_base_seconds=0,
                backoff_max_seconds=10,
            )
            try:
                payload = await provider._get(  # noqa: SLF001
                    "channels.list",
                    {"part": "snippet", "id": "UC_TEST"},
                )
            finally:
                assert provider.client is not None
                await provider.client.aclose()
            assert payload == {"items": []}
            assert provider.endpoint_usage == {"channels.list": 2}
            rows = session.scalars(
                select(YouTubeQuotaRequest).order_by(YouTubeQuotaRequest.requested_at)
            ).all()
            assert len(rows) == 2
            assert rows[0].success is False
            assert rows[0].response_status == 503
            assert rows[0].retry_count == 0
            assert rows[1].success is True
            assert rows[1].response_status == 200
            assert rows[1].retry_count == 1

    asyncio.run(run())
    assert calls == 2
    assert delays == [7.0]


def test_authorization_failure_is_not_retried_and_opens_breaker(
    harness: AppHarness,
) -> None:
    harness.settings.youtube_daily_quota = 1_000
    harness.settings.authorization_failure_breaker_threshold = 1
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            403,
            json={"error": {"errors": [{"reason": "keyInvalid"}]}},
        )

    async def run() -> None:
        with harness.session() as session:
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                provider = YouTubeOfficialProvider(
                    api_key="bad-key",
                    quota=QuotaService(session, harness.settings),
                    client=client,
                    max_attempts=3,
                )
                with pytest.raises(AppError) as rejected:
                    await provider._get(  # noqa: SLF001
                        "channels.list",
                        {"part": "snippet", "id": "UC_TEST"},
                    )
            assert rejected.value.code == "youtube_authorization_error"
            assert session.scalar(select(func.count(YouTubeQuotaRequest.id))) == 1
            statuses = CircuitBreakerService(session, harness.settings).statuses()
            authorization = next(item for item in statuses if item.key == "authorization")
            assert authorization.active is True
            assert authorization.reason == "keyInvalid"

    asyncio.run(run())
    assert calls == 1


def test_quota_response_is_not_retried_and_opens_until_reset(
    harness: AppHarness,
) -> None:
    harness.settings.youtube_daily_quota = 1_000
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            403,
            json={"error": {"errors": [{"reason": "quotaExceeded"}]}},
        )

    async def run() -> None:
        with harness.session() as session:
            quota = QuotaService(session, harness.settings)
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                provider = YouTubeOfficialProvider(
                    api_key="test-key",
                    quota=quota,
                    client=client,
                    max_attempts=3,
                )
                with pytest.raises(AppError) as rejected:
                    await provider._get(  # noqa: SLF001
                        "channels.list",
                        {"part": "snippet", "id": "UC_TEST"},
                    )
            assert rejected.value.code == "youtube_quota_exhausted"
            assert session.scalar(select(func.count(YouTubeQuotaRequest.id))) == 1
            quota_breaker = next(
                item
                for item in CircuitBreakerService(
                    session, harness.settings
                ).statuses()
                if item.key == "quota"
            )
            assert quota_breaker.active is True
            assert quota_breaker.retry_at == quota.status().reset_at

    asyncio.run(run())
    assert calls == 1
