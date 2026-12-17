"""Shared, auditable Nuqta research interval rule. Never production classification."""

from __future__ import annotations

from bisect import bisect_right
from collections import Counter
from datetime import timedelta
from typing import Any

from app.metadata_pilot import aware

MAX_SEQUENCE_HOURS = 36


def sequence_window(
    published_at: str, anchors: list[dict[str, Any]]
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str]:
    """Only a closed, unique chronological interval can propose an episode.

    The 36h bound is an explicit experiment safeguard, not learned confidence.
    A missing, duplicate or out-of-order full upload must not become a certainty.
    """
    ordered = sorted(anchors, key=lambda r: (aware(r["published_at"]), r["video_id"]))
    if len({a["video_id"] for a in ordered}) != len(ordered):
        return None, None, "Duplicate full-programme source identities"
    times = [aware(a["published_at"]) for a in ordered]
    published = aware(published_at)
    index = bisect_right(times, published) - 1
    if index < 0 or index + 1 >= len(ordered):
        return None, None, "Open publication boundary; no previous/next full pair"
    previous, following = ordered[index : index + 2]
    dates = Counter(a["report_date"] for a in ordered)
    if (
        not times[index] < published < times[index + 1]
        or times[index + 1] - times[index] > timedelta(hours=MAX_SEQUENCE_HOURS)
        or dates[previous["report_date"]] != 1
        or dates[following["report_date"]] != 1
        or previous["report_date"] >= following["report_date"]
    ):
        return None, None, "Ambiguous, duplicate or wider-than-36h full-programme interval"
    return previous, following, "Closed unique full-programme interval"
