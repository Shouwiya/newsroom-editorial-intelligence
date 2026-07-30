from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import AppError
from app.metrics import ensure_utc
from app.models import CircuitBreakerState

BreakerKind = Literal["quota", "authorization", "provider"]


@dataclass(frozen=True, slots=True)
class BreakerStatus:
    key: str
    active: bool
    state: str
    reason: str | None
    retry_at: datetime | None
    consecutive_failures: int


class CircuitBreakerService:
    """Persistent YouTube safety breakers shared by web, scheduler, and workers."""

    prefix = "youtube:"

    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    def _key(self, kind: BreakerKind) -> str:
        return f"{self.prefix}{kind}"

    def _row(self, kind: BreakerKind) -> CircuitBreakerState | None:
        return self.session.get(CircuitBreakerState, self._key(kind))

    def statuses(self, now: datetime | None = None) -> list[BreakerStatus]:
        observed = ensure_utc(now or datetime.now(UTC))
        rows = self.session.scalars(
            select(CircuitBreakerState)
            .where(CircuitBreakerState.breaker_key.like(f"{self.prefix}%"))
            .order_by(CircuitBreakerState.breaker_key)
        ).all()
        return [
            BreakerStatus(
                key=row.breaker_key.removeprefix(self.prefix),
                active=bool(
                    row.state == "open"
                    and (row.retry_at is None or ensure_utc(row.retry_at) > observed)
                ),
                state=(
                    "half_open"
                    if row.state == "open"
                    and row.retry_at is not None
                    and ensure_utc(row.retry_at) <= observed
                    else row.state
                ),
                reason=row.reason,
                retry_at=ensure_utc(row.retry_at) if row.retry_at else None,
                consecutive_failures=row.consecutive_failures,
            )
            for row in rows
        ]

    def ensure_calls_allowed(self, now: datetime | None = None) -> None:
        active = [status for status in self.statuses(now) if status.active]
        if not active:
            return
        breaker = min(
            active,
            key=lambda item: item.retry_at or datetime.max.replace(tzinfo=UTC),
        )
        message = (
            "YouTube quota protection is active until the next reset."
            if breaker.key == "quota"
            else "Automated YouTube collection is paused by the provider circuit breaker."
        )
        raise AppError(
            "youtube_circuit_open",
            message,
            status_code=503,
            details={
                "breaker": breaker.key,
                "reason": breaker.reason,
                "retry_at": breaker.retry_at.isoformat() if breaker.retry_at else None,
            },
        )

    def record_success(self, *kinds: BreakerKind) -> None:
        changed = False
        for kind in kinds:
            row = self._row(kind)
            if row is None or (
                row.state == "closed"
                and row.consecutive_failures == 0
                and row.reason is None
            ):
                continue
            row.state = "closed"
            row.reason = None
            row.consecutive_failures = 0
            row.opened_at = None
            row.retry_at = None
            row.details = {}
            changed = True
        if changed:
            self.session.commit()

    def record_failure(
        self,
        kind: BreakerKind,
        *,
        reason: str,
        now: datetime | None = None,
        retry_at: datetime | None = None,
        details: dict[str, Any] | None = None,
    ) -> BreakerStatus:
        observed = ensure_utc(now or datetime.now(UTC))
        row = self._row(kind)
        if row is None:
            row = CircuitBreakerState(
                breaker_key=self._key(kind),
                state="closed",
                consecutive_failures=0,
            )
            self.session.add(row)
        row.consecutive_failures += 1
        row.last_failure_at = observed
        row.reason = reason[:240]
        row.details = details or {}
        threshold = (
            1
            if kind == "quota"
            else self.settings.authorization_failure_breaker_threshold
            if kind == "authorization"
            else self.settings.provider_failure_breaker_threshold
        )
        if row.consecutive_failures >= threshold:
            row.state = "open"
            row.opened_at = row.opened_at or observed
            if retry_at is not None:
                row.retry_at = ensure_utc(retry_at)
            elif kind == "authorization":
                row.retry_at = observed + timedelta(
                    minutes=self.settings.authorization_breaker_cooldown_minutes
                )
            elif kind == "provider":
                row.retry_at = observed + timedelta(
                    minutes=self.settings.provider_breaker_cooldown_minutes
                )
        self.session.commit()
        status = next(
            item for item in self.statuses(observed) if item.key == kind
        )
        return status
