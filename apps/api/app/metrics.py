from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from math import isfinite
from statistics import median
from typing import Any

from app.enums import MomentumStatus, Provenance


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


@dataclass(frozen=True, slots=True)
class MetricSnapshot:
    observed_at: datetime
    view_count: int
    like_count: int | None = None
    comment_count: int | None = None


@dataclass(frozen=True, slots=True)
class MetricComputation:
    calculated_at: datetime
    video_age_hours: float
    lifetime_views_per_hour: float
    recent_view_velocity: float | None
    view_acceleration: float | None
    public_engagement_rate: float | None
    performance_percentile: float | None
    expected_views: float | None
    actual_vs_expected_ratio: float | None
    outlier_score: float | None
    momentum_status: MomentumStatus
    confidence: str
    explanation: dict[str, Any]


def velocity(first: MetricSnapshot, second: MetricSnapshot) -> float | None:
    elapsed_hours = (
        ensure_utc(second.observed_at) - ensure_utc(first.observed_at)
    ).total_seconds() / 3600
    if elapsed_hours <= 0 or second.view_count < first.view_count:
        return None
    return (second.view_count - first.view_count) / elapsed_hours


def acceleration(snapshots: Sequence[MetricSnapshot]) -> float | None:
    ordered = sorted(snapshots, key=lambda item: ensure_utc(item.observed_at))
    if len(ordered) < 3:
        return None
    previous_velocity = velocity(ordered[-3], ordered[-2])
    recent_velocity = velocity(ordered[-2], ordered[-1])
    if previous_velocity is None or recent_velocity is None:
        return None
    return recent_velocity - previous_velocity


def percentile_rank(actual: int, comparable_values: Sequence[int]) -> float | None:
    values = [value for value in comparable_values if value >= 0]
    if len(values) < 5:
        return None
    below = sum(value < actual for value in values)
    equal = sum(value == actual for value in values)
    return round((below + 0.5 * equal) / len(values) * 100, 2)


def robust_z_score(actual: int, comparable_values: Sequence[int]) -> float | None:
    values = [float(value) for value in comparable_values if value >= 0]
    if len(values) < 5:
        return None
    center = median(values)
    mad = median(abs(value - center) for value in values)
    if mad == 0:
        return 0.0 if actual == center else (3.5 if actual > center else -3.5)
    score = 0.6745 * (actual - center) / mad
    return round(score, 3) if isfinite(score) else None


def calculate_metrics(
    *,
    published_at: datetime,
    snapshots: Sequence[MetricSnapshot],
    comparable_views: Sequence[int] = (),
    source: Provenance,
    minimum_age_floor_hours: float = 0.5,
) -> MetricComputation:
    if not snapshots:
        raise ValueError("At least one snapshot is required.")
    if minimum_age_floor_hours <= 0:
        raise ValueError("minimum_age_floor_hours must be positive.")

    ordered = sorted(snapshots, key=lambda item: ensure_utc(item.observed_at))
    current = ordered[-1]
    calculated_at = ensure_utc(current.observed_at)
    age_hours = max(
        0.0,
        (calculated_at - ensure_utc(published_at)).total_seconds() / 3600,
    )
    lifetime_vph = current.view_count / max(age_hours, minimum_age_floor_hours)
    recent_velocity = velocity(ordered[-2], current) if len(ordered) >= 2 else None
    view_acceleration = acceleration(ordered)

    engagement: float | None = None
    engagement_limitation: str | None = None
    if current.like_count is not None and current.comment_count is not None:
        engagement = (current.like_count + current.comment_count) / max(current.view_count, 1)
    else:
        engagement_limitation = "Likes or comments are unavailable; rate is not estimated."

    comparable = [value for value in comparable_views if value >= 0]
    expected = float(median(comparable)) if len(comparable) >= 5 else None
    relative = current.view_count / expected if expected and expected > 0 else None
    percentile = percentile_rank(current.view_count, comparable)
    outlier = robust_z_score(current.view_count, comparable)

    if len(ordered) < 2:
        momentum = MomentumStatus.INSUFFICIENT_DATA
    elif relative is not None and relative >= 1.75 and (recent_velocity or 0) > 0:
        momentum = MomentumStatus.BREAKOUT
    elif view_acceleration is not None and view_acceleration > max(
        10.0, abs((recent_velocity or 0) - view_acceleration) * 0.25
    ):
        momentum = MomentumStatus.ACCELERATING
    elif age_hours <= 6 and (recent_velocity or 0) > 0:
        momentum = MomentumStatus.EMERGING
    elif relative is not None and relative < 0.60:
        momentum = MomentumStatus.UNDERPERFORMING
    elif view_acceleration is not None and view_acceleration < -10:
        momentum = MomentumStatus.SLOWING
    else:
        momentum = MomentumStatus.STABLE

    if len(ordered) >= 3 and len(comparable) >= 10:
        confidence = "high"
    elif len(ordered) >= 2 and len(comparable) >= 5:
        confidence = "medium"
    else:
        confidence = "low"

    explanation: dict[str, Any] = {
        "source": source.value,
        "classification": "transparent_calculation",
        "definitions": {
            "video_age_hours": "current observation time minus publication time",
            "lifetime_views_per_hour": (
                f"views divided by max(video age, {minimum_age_floor_hours} hours)"
            ),
            "recent_view_velocity": (
                "view-count change divided by hours between the two latest real snapshots"
            ),
            "view_acceleration": (
                "latest interval velocity minus the immediately preceding interval velocity"
            ),
            "public_engagement_rate": "(likes + comments) divided by max(views, 1)",
            "channel_relative": (
                "actual views divided by median comparable-age historical views; "
                "requires at least five examples"
            ),
        },
        "observation_window": {
            "from": ensure_utc(ordered[0].observed_at).isoformat(),
            "to": calculated_at.isoformat(),
            "snapshot_count": len(ordered),
            "estimated_snapshots": 0,
        },
        "sample_size": {
            "snapshots": len(ordered),
            "comparable_videos": len(comparable),
        },
        "thresholds": {
            "breakout": "relative performance >= 1.75 with positive recent velocity",
            "underperforming": "relative performance < 0.60",
            "insufficient_data": "fewer than two valid snapshots",
        },
        "limitations": [
            limitation
            for limitation in [
                engagement_limitation,
                (
                    "Fewer than five comparable-age videos; relative performance omitted."
                    if len(comparable) < 5
                    else None
                ),
                (
                    "Competitor impressions, CTR, retention, and watch time are not public."
                    if source == Provenance.YOUTUBE_PUBLIC
                    else None
                ),
            ]
            if limitation
        ],
    }

    return MetricComputation(
        calculated_at=calculated_at,
        video_age_hours=round(age_hours, 4),
        lifetime_views_per_hour=round(lifetime_vph, 4),
        recent_view_velocity=(round(recent_velocity, 4) if recent_velocity is not None else None),
        view_acceleration=(round(view_acceleration, 4) if view_acceleration is not None else None),
        public_engagement_rate=(round(engagement, 6) if engagement is not None else None),
        performance_percentile=percentile,
        expected_views=expected,
        actual_vs_expected_ratio=round(relative, 4) if relative is not None else None,
        outlier_score=outlier,
        momentum_status=momentum,
        confidence=confidence,
        explanation=explanation,
    )


def age_window_matches(
    target_age_hours: float,
    candidate_age_hours: float,
    *,
    tolerance_ratio: float = 0.20,
    minimum_tolerance_hours: float = 0.5,
) -> bool:
    tolerance = max(minimum_tolerance_hours, target_age_hours * tolerance_ratio)
    return abs(candidate_age_hours - target_age_hours) <= tolerance
