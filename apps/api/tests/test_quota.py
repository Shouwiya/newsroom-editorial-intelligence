from __future__ import annotations

import pytest

from app.errors import AppError
from app.services.quota import QuotaExceededError, QuotaService

from .conftest import AppHarness


def test_quota_usage_thresholds_and_exhaustion(harness: AppHarness) -> None:
    with harness.session() as session:
        quota = QuotaService(session, harness.settings)
        for _ in range(8):
            assert quota.consume("channels.list") == 1
        status = quota.status()
        assert status.used_units == 8
        assert status.level == "warning"
        assert status.remaining_units == 2

        with pytest.raises(AppError) as deferred:
            quota.ensure_job_allowed(2, "low")
        assert deferred.value.code == "job_deferred_for_quota"

        quota.consume("videos.list")
        quota.consume("playlistItems.list")
        with pytest.raises(QuotaExceededError):
            quota.consume("channels.list")


def test_search_uses_separate_call_bucket_not_hundred_units(
    harness: AppHarness,
) -> None:
    harness.settings.youtube_search_daily_limit = 1
    with harness.session() as session:
        quota = QuotaService(session, harness.settings)
        assert quota.consume("search.list") == 1
        assert quota.status().search_calls_remaining == 0
        with pytest.raises(AppError) as exhausted:
            quota.consume("search.list")
        assert exhausted.value.code == "youtube_search_bucket_exhausted"
