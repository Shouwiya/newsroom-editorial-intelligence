from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.enums import MomentumStatus, Provenance
from app.metrics import (
    MetricSnapshot,
    acceleration,
    age_window_matches,
    calculate_metrics,
    velocity,
)


def test_velocity_acceleration_and_transparent_explanation() -> None:
    published = datetime(2026, 7, 29, 6, tzinfo=UTC)
    snapshots = [
        MetricSnapshot(published + timedelta(hours=1), 1_000, 50, 10),
        MetricSnapshot(published + timedelta(hours=2), 2_000, 90, 20),
        MetricSnapshot(published + timedelta(hours=3), 4_500, 180, 45),
    ]
    result = calculate_metrics(
        published_at=published,
        snapshots=snapshots,
        comparable_views=[900, 1_100, 1_300, 1_500, 1_700, 2_000],
        source=Provenance.DEMO,
    )

    assert velocity(snapshots[0], snapshots[1]) == 1_000
    assert acceleration(snapshots) == 1_500
    assert result.recent_view_velocity == 2_500
    assert result.actual_vs_expected_ratio is not None
    assert result.momentum_status in {
        MomentumStatus.ACCELERATING,
        MomentumStatus.BREAKOUT,
    }
    assert result.explanation["observation_window"]["estimated_snapshots"] == 0
    assert "definitions" in result.explanation


def test_missing_or_invalid_snapshots_are_not_fabricated() -> None:
    now = datetime.now(UTC)
    single = MetricSnapshot(now, 100, None, None)
    result = calculate_metrics(
        published_at=now - timedelta(hours=1),
        snapshots=[single],
        source=Provenance.YOUTUBE_PUBLIC,
    )
    assert result.recent_view_velocity is None
    assert result.view_acceleration is None
    assert result.public_engagement_rate is None
    assert result.momentum_status == MomentumStatus.INSUFFICIENT_DATA
    assert any("not estimated" in item for item in result.explanation["limitations"])

    decreasing = MetricSnapshot(now + timedelta(hours=1), 90)
    assert velocity(single, decreasing) is None


@pytest.mark.parametrize(
    ("target", "candidate", "expected"),
    [(6.0, 6.9, True), (6.0, 8.0, False), (1.0, 1.4, True)],
)
def test_comparable_age_window(target: float, candidate: float, expected: bool) -> None:
    assert age_window_matches(target, candidate) is expected
