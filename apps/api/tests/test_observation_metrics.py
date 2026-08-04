from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.observation_metrics import (
    Observation,
    calculate_observation_metrics,
    video_age_bucket,
)


def _point(identifier: str, observed_at: datetime, views: int | None) -> Observation:
    return Observation(id=identifier, observed_at=observed_at, views=views)


def test_exact_rolling_windows_and_checkpoints_use_stored_observations() -> None:
    published = datetime(2026, 8, 1, tzinfo=UTC)
    as_of = published + timedelta(hours=48)
    observations = [
        _point("0", published, 10),
        _point("6", published + timedelta(hours=6), 610),
        _point("12", published + timedelta(hours=12), 1_210),
        _point("24", published + timedelta(hours=24), 2_410),
        _point("42", published + timedelta(hours=42), 3_000),
        _point("47", as_of - timedelta(hours=1), 4_700),
        _point("recent", as_of - timedelta(minutes=15), 4_850),
        _point("48", as_of, 5_000),
    ]

    result = calculate_observation_metrics(
        observations,
        published_at=published,
        as_of=as_of,
    )

    metrics = result["metrics"]
    assert metrics["recent_pace_15m"]["value"] == pytest.approx(600)
    assert metrics["recent_pace_15m"]["status"] == "available"
    assert metrics["sustained_pace_1h"]["value"] == pytest.approx(300)
    assert metrics["views_gained_6h"]["value"] == 2_000
    assert metrics["views_gained_24h"]["value"] == 2_590
    assert result["checkpoints"]["6h"]["value"] == 610
    assert result["checkpoints"]["12h"]["value"] == 1_210
    assert result["checkpoints"]["24h"]["value"] == 2_410
    assert result["checkpoints"]["48h"]["value"] == 5_000
    assert result["video_age_bucket"] == "1_3d"
    assert result["observation_window"]["hours"] == 48


def test_missing_and_delayed_samples_are_null_or_explicitly_provisional() -> None:
    published = datetime(2026, 8, 1, tzinfo=UTC)
    as_of = published + timedelta(hours=30)
    result = calculate_observation_metrics(
        [
            _point("short", as_of - timedelta(minutes=10), 180),
            _point("latest", as_of, 200),
        ],
        published_at=published,
        as_of=as_of,
    )

    recent = result["metrics"]["recent_pace_15m"]
    assert recent["value"] == pytest.approx(120)
    assert recent["status"] == "provisional"
    assert recent["actual_seconds"] == 600
    sustained = result["metrics"]["sustained_pace_1h"]
    assert sustained["value"] is None
    assert sustained["status"] == "provisional"
    assert sustained["reason"] == "The available observation interval is too short for this window."
    assert result["checkpoints"]["6h"]["value"] is None
    assert result["checkpoints"]["6h"]["status"] == "unavailable"


def test_checkpoint_tolerance_never_fabricates_an_exact_value() -> None:
    published = datetime(2026, 8, 1, tzinfo=UTC)
    result = calculate_observation_metrics(
        [
            _point("before", published + timedelta(hours=4), 400),
            _point("after", published + timedelta(hours=8), 800),
        ],
        published_at=published,
        as_of=published + timedelta(hours=9),
    )
    checkpoint = result["checkpoints"]["6h"]
    assert checkpoint["value"] is None
    assert checkpoint["observed_at"] is None
    assert checkpoint["tolerance_seconds"] == 90 * 60


def test_duplicate_and_zero_length_observations_are_deterministic() -> None:
    published = datetime(2026, 8, 1, tzinfo=UTC)
    same_time = published + timedelta(hours=1)
    result = calculate_observation_metrics(
        [
            _point("a", same_time, 100),
            _point("z", same_time, 120),
        ],
        published_at=published,
        as_of=same_time,
    )
    assert result["observation_count"] == 2
    assert result["unique_observation_count"] == 1
    assert result["duplicate_timestamps_ignored"] == 1
    assert result["current"]["views"] == 120
    assert result["metrics"]["recent_pace_15m"]["value"] is None


def test_negative_counts_are_labelled_as_source_corrections() -> None:
    published = datetime(2026, 8, 1, tzinfo=UTC)
    as_of = published + timedelta(hours=1)
    result = calculate_observation_metrics(
        [
            _point("previous", published, 500),
            _point("latest", as_of, 450),
        ],
        published_at=published,
        as_of=as_of,
    )
    sustained = result["metrics"]["sustained_pace_1h"]
    assert sustained["value"] == -50
    assert sustained["raw_change"] == -50
    assert sustained["status"] == "source_correction"
    assert sustained["source_correction"] is True
    assert result["source_corrections"]["views"] is True


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0, "0_1h"),
        (3_600, "1_3h"),
        (3 * 3_600, "3_6h"),
        (6 * 3_600, "6_12h"),
        (12 * 3_600, "12_24h"),
        (24 * 3_600, "1_3d"),
        (72 * 3_600, "3_7d"),
        (168 * 3_600, "7d_plus"),
    ],
)
def test_video_age_buckets(seconds: int, expected: str) -> None:
    assert video_age_bucket(seconds) == expected
