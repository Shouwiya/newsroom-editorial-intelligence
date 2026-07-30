from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from app.config import Settings


@dataclass(frozen=True, slots=True)
class RetentionPolicy:
    public_statistics_days: int
    owned_statistics_days: int
    metadata_days: int


def _validated_override(
    value: Any,
    *,
    fallback: int,
    minimum: int,
    maximum: int,
) -> int:
    """Accept only settings values that satisfy the API's validated bounds."""
    if isinstance(value, bool) or not isinstance(value, int):
        return fallback
    if value < minimum or value > maximum:
        return fallback
    return int(value)


def resolve_retention_policy(
    values: Mapping[str, Any],
    settings: Settings,
) -> RetentionPolicy:
    """Resolve tenant overrides without trusting historical or direct DB writes."""
    return RetentionPolicy(
        public_statistics_days=_validated_override(
            values.get("public_statistics_retention_days"),
            fallback=settings.public_statistics_retention_days,
            minimum=1,
            maximum=30,
        ),
        owned_statistics_days=_validated_override(
            values.get("owned_statistics_retention_days"),
            fallback=settings.owned_statistics_retention_days,
            minimum=30,
            maximum=3650,
        ),
        metadata_days=_validated_override(
            values.get("metadata_retention_days"),
            fallback=settings.metadata_retention_days,
            minimum=1,
            maximum=30,
        ),
    )
