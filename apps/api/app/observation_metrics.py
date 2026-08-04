from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

MetricStatus = Literal["available", "provisional", "unavailable", "source_correction"]


@dataclass(frozen=True, slots=True)
class Observation:
    id: str
    observed_at: datetime
    views: int | None
    likes: int | None = None
    comments: int | None = None


@dataclass(frozen=True, slots=True)
class WindowDefinition:
    key: str
    target: timedelta
    minimum: timedelta
    preferred_tolerance: timedelta
    maximum_tolerance: timedelta
    rate: bool


WINDOWS = (
    WindowDefinition(
        key="recent_pace_15m",
        target=timedelta(minutes=15),
        minimum=timedelta(minutes=5),
        preferred_tolerance=timedelta(minutes=3),
        maximum_tolerance=timedelta(minutes=10),
        rate=True,
    ),
    WindowDefinition(
        key="sustained_pace_1h",
        target=timedelta(hours=1),
        minimum=timedelta(minutes=30),
        preferred_tolerance=timedelta(minutes=15),
        maximum_tolerance=timedelta(minutes=30),
        rate=True,
    ),
    WindowDefinition(
        key="views_gained_6h",
        target=timedelta(hours=6),
        minimum=timedelta(hours=4),
        preferred_tolerance=timedelta(minutes=45),
        maximum_tolerance=timedelta(hours=2),
        rate=False,
    ),
    WindowDefinition(
        key="views_gained_24h",
        target=timedelta(hours=24),
        minimum=timedelta(hours=20),
        preferred_tolerance=timedelta(hours=2),
        maximum_tolerance=timedelta(hours=4),
        rate=False,
    ),
)

CHECKPOINT_TOLERANCES = {
    "6h": (timedelta(hours=6), timedelta(minutes=90)),
    "12h": (timedelta(hours=12), timedelta(hours=2)),
    "24h": (timedelta(hours=24), timedelta(hours=3)),
    "48h": (timedelta(hours=48), timedelta(hours=6)),
}


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _normalized(observations: Sequence[Observation], as_of: datetime) -> list[Observation]:
    cutoff = _utc(as_of)
    by_time: dict[datetime, Observation] = {}
    for observation in sorted(observations, key=lambda item: (_utc(item.observed_at), item.id)):
        observed_at = _utc(observation.observed_at)
        if observed_at <= cutoff:
            by_time[observed_at] = observation
    return sorted(by_time.values(), key=lambda item: (_utc(item.observed_at), item.id))


def _classification(value: int | None) -> str:
    if value is None:
        return "unavailable"
    if value < 0:
        return "source_correction"
    if value > 0:
        return "increase"
    return "unchanged"


def _window_metric(
    observations: Sequence[Observation],
    definition: WindowDefinition,
) -> dict[str, Any]:
    usable = [item for item in observations if item.views is not None]
    base: dict[str, Any] = {
        "value": None,
        "status": "unavailable",
        "provisional": False,
        "source_correction": False,
        "target_seconds": int(definition.target.total_seconds()),
        "actual_seconds": None,
        "from": None,
        "to": None,
        "views_from": None,
        "views_to": None,
        "raw_change": None,
        "reason": "At least two view-count observations are required.",
    }
    if len(usable) < 2:
        return base

    latest = usable[-1]
    latest_at = _utc(latest.observed_at)
    target_at = latest_at - definition.target
    candidates = [
        item for item in usable[:-1] if latest_at - _utc(item.observed_at) >= definition.minimum
    ]
    if not candidates:
        previous = usable[-2]
        elapsed_seconds = (latest_at - _utc(previous.observed_at)).total_seconds()
        base.update(
            {
                "status": "provisional",
                "provisional": True,
                "actual_seconds": elapsed_seconds,
                "from": _utc(previous.observed_at).isoformat(),
                "to": latest_at.isoformat(),
                "views_from": previous.views,
                "views_to": latest.views,
                "reason": "The available observation interval is too short for this window.",
            }
        )
        return base
    start = min(
        candidates,
        key=lambda item: (abs((_utc(item.observed_at) - target_at).total_seconds()), item.id),
    )
    start_at = _utc(start.observed_at)
    elapsed = latest_at - start_at
    elapsed_seconds = elapsed.total_seconds()
    deviation = abs(elapsed_seconds - definition.target.total_seconds())
    base.update(
        {
            "actual_seconds": elapsed_seconds,
            "from": start_at.isoformat(),
            "to": latest_at.isoformat(),
            "views_from": start.views,
            "views_to": latest.views,
        }
    )
    if elapsed <= timedelta(0):
        base["reason"] = "The selected observations do not have a positive interval."
        return base
    if deviation > definition.maximum_tolerance.total_seconds():
        base.update(
            {
                "status": "provisional",
                "provisional": True,
                "reason": "No stored observation is close enough to the target window.",
            }
        )
        return base

    assert start.views is not None
    assert latest.views is not None
    raw_change = latest.views - start.views
    provisional = deviation > definition.preferred_tolerance.total_seconds()
    source_correction = raw_change < 0
    value: int | float = raw_change / (elapsed_seconds / 3600) if definition.rate else raw_change
    base.update(
        {
            "value": value,
            "status": (
                "source_correction"
                if source_correction
                else "provisional"
                if provisional
                else "available"
            ),
            "provisional": provisional,
            "source_correction": source_correction,
            "raw_change": raw_change,
            "reason": None,
        }
    )
    return base


def _checkpoint(
    observations: Sequence[Observation],
    *,
    published_at: datetime,
    target: timedelta,
    tolerance: timedelta,
) -> dict[str, Any]:
    published = _utc(published_at)
    target_at = published + target
    usable = [
        item
        for item in observations
        if item.views is not None and _utc(item.observed_at) >= published
    ]
    base: dict[str, Any] = {
        "value": None,
        "status": "unavailable",
        "provisional": False,
        "observed_at": None,
        "target_at": target_at.isoformat(),
        "target_age_seconds": int(target.total_seconds()),
        "actual_age_seconds": None,
        "deviation_seconds": None,
        "tolerance_seconds": int(tolerance.total_seconds()),
        "reason": "No view-count observation exists within the checkpoint tolerance.",
    }
    if not usable:
        return base
    candidate = min(
        usable,
        key=lambda item: (abs((_utc(item.observed_at) - target_at).total_seconds()), item.id),
    )
    candidate_at = _utc(candidate.observed_at)
    deviation = abs((candidate_at - target_at).total_seconds())
    if deviation > tolerance.total_seconds():
        return base
    provisional = deviation > tolerance.total_seconds() / 2
    base.update(
        {
            "value": candidate.views,
            "status": "provisional" if provisional else "available",
            "provisional": provisional,
            "observed_at": candidate_at.isoformat(),
            "actual_age_seconds": (candidate_at - published).total_seconds(),
            "deviation_seconds": deviation,
            "reason": None,
        }
    )
    return base


def video_age_bucket(age_seconds: int) -> str:
    age_hours = max(0, age_seconds) / 3600
    if age_hours < 1:
        return "0_1h"
    if age_hours < 3:
        return "1_3h"
    if age_hours < 6:
        return "3_6h"
    if age_hours < 12:
        return "6_12h"
    if age_hours < 24:
        return "12_24h"
    if age_hours < 72:
        return "1_3d"
    if age_hours < 168:
        return "3_7d"
    return "7d_plus"


def calculate_observation_metrics(
    observations: Sequence[Observation],
    *,
    published_at: datetime,
    as_of: datetime,
) -> dict[str, Any]:
    normalized = _normalized(observations, as_of)
    latest = normalized[-1] if normalized else None
    previous = normalized[-2] if len(normalized) > 1 else None
    changes: dict[str, int | None] = {"views": None, "likes": None, "comments": None}
    latest_interval: dict[str, Any] | None = None
    if latest is not None and previous is not None:
        start_at = _utc(previous.observed_at)
        end_at = _utc(latest.observed_at)
        seconds = (end_at - start_at).total_seconds()
        latest_interval = {
            "from": start_at.isoformat(),
            "to": end_at.isoformat(),
            "seconds": seconds,
            "hours": seconds / 3600,
        }
        for key in changes:
            current_value = getattr(latest, key)
            previous_value = getattr(previous, key)
            if current_value is not None and previous_value is not None:
                changes[key] = int(current_value - previous_value)

    window_metrics = {
        definition.key: _window_metric(normalized, definition) for definition in WINDOWS
    }
    checkpoints = {
        key: _checkpoint(
            normalized,
            published_at=published_at,
            target=target,
            tolerance=tolerance,
        )
        for key, (target, tolerance) in CHECKPOINT_TOLERANCES.items()
    }
    age_seconds = max(0, int((_utc(as_of) - _utc(published_at)).total_seconds()))
    observation_window = None
    if normalized:
        window_start = _utc(normalized[0].observed_at)
        window_end = _utc(normalized[-1].observed_at)
        window_seconds = max(0.0, (window_end - window_start).total_seconds())
        observation_window = {
            "from": window_start.isoformat(),
            "to": window_end.isoformat(),
            "seconds": window_seconds,
            "hours": window_seconds / 3600,
        }
    classifications = {key: _classification(value) for key, value in changes.items()}
    return {
        "state": "available" if len(normalized) >= 2 else "insufficient_observations",
        "message": (
            None
            if len(normalized) >= 2
            else "Insufficient observations — collect this video again to measure change."
        ),
        "observation_count": len(observations),
        "unique_observation_count": len(normalized),
        "duplicate_timestamps_ignored": max(0, len(observations) - len(normalized)),
        "current": {
            "views": latest.views if latest else None,
            "likes": latest.likes if latest else None,
            "comments": latest.comments if latest else None,
        },
        "latest_pair_changes": changes,
        "latest_pair_interval": latest_interval,
        "source_corrections": {
            key: classification == "source_correction"
            for key, classification in classifications.items()
        },
        "change_classification": classifications,
        "metrics": window_metrics,
        "checkpoints": checkpoints,
        "video_age_seconds": age_seconds,
        "video_age_bucket": video_age_bucket(age_seconds),
        "observation_window": observation_window,
        "decrease_semantics": (
            "Negative changes are retained as YouTube source corrections, "
            "not interpreted as negative audience activity."
        ),
    }
