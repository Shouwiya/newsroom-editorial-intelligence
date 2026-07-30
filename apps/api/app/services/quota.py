from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.enums import JobStatus
from app.errors import AppError
from app.metrics import ensure_utc
from app.models import CollectionJob, QuotaUsage, YouTubeQuotaRequest
from app.services.circuit_breaker import BreakerStatus, CircuitBreakerService

YOUTUBE_ENDPOINT_COSTS: dict[str, int] = {
    "channels.list": 1,
    "playlistItems.list": 1,
    "videos.list": 1,
    # YouTube currently meters search.list as one unit in a separate daily
    # request bucket. The provider intentionally does not use search for routine
    # channel discovery.
    "search.list": 1,
}

QuotaClass = Literal["standard", "discovery", "retry", "admin_emergency"]
RESERVE_QUOTA_CLASSES: frozenset[QuotaClass] = frozenset(
    {"discovery", "retry", "admin_emergency"}
)


class QuotaExceededError(AppError):
    def __init__(
        self,
        *,
        remaining: int,
        estimated_cost: int,
        reset_at: datetime | None = None,
    ) -> None:
        super().__init__(
            "youtube_quota_exhausted",
            "YouTube quota protection is active until the next reset.",
            status_code=429,
            details={
                "remaining_units": remaining,
                "estimated_cost": estimated_cost,
                "reset_at": reset_at.isoformat() if reset_at else None,
            },
        )


@dataclass(frozen=True, slots=True)
class QuotaRequestContext:
    channel_id: str | None = None
    collection_job_id: str | None = None
    requesting_user_id: str | None = None
    batch: dict[str, Any] | None = None
    quota_class: QuotaClass = "standard"


@dataclass(frozen=True, slots=True)
class QuotaReservation:
    request_id: str
    units: int


@dataclass(frozen=True, slots=True)
class HourlyQuotaUsage:
    hour_start: datetime
    endpoint: str
    units: int
    requests: int


@dataclass(frozen=True, slots=True)
class QuotaStatus:
    usage_date: date
    used_units: int
    daily_budget: int
    reserve_ratio: float
    reserve_units: int
    usable_budget: int
    usable_remaining_units: int
    remaining_units: int
    emergency_limit_units: int
    usage_ratio: float
    warning_thresholds: tuple[float, ...]
    warning_threshold_reached: float | None
    emergency_stop_ratio: float
    emergency_stop_active: bool
    protection_active: bool
    level: str
    degraded: bool
    reset_at: datetime
    reset_timezone: str
    projected_exhaustion_at: datetime | None
    per_endpoint: dict[str, dict[str, int]]
    hourly_usage: tuple[HourlyQuotaUsage, ...]
    search_calls_remaining: int
    deferred_jobs: int
    circuit_breakers: tuple[BreakerStatus, ...]


class QuotaService:
    """Atomically budgets the single Google-project quota across every tenant."""

    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.quota_timezone = ZoneInfo(settings.quota_reset_timezone)

    def _local_boundary(self, observed: datetime) -> datetime:
        local = ensure_utc(observed).astimezone(self.quota_timezone)
        boundary = datetime.combine(
            local.date(),
            time(
                hour=self.settings.quota_reset_hour,
                minute=self.settings.quota_reset_minute,
            ),
            self.quota_timezone,
        )
        if local < boundary:
            boundary -= timedelta(days=1)
        return boundary

    def quota_date(self, now: datetime | None = None) -> date:
        observed = now or datetime.now(UTC)
        return self._local_boundary(observed).date()

    def reset_at(self, usage_date: date) -> datetime:
        next_day = usage_date + timedelta(days=1)
        return datetime.combine(
            next_day,
            time(
                hour=self.settings.quota_reset_hour,
                minute=self.settings.quota_reset_minute,
            ),
            self.quota_timezone,
        ).astimezone(UTC)

    def period_started_at(self, usage_date: date) -> datetime:
        return datetime.combine(
            usage_date,
            time(
                hour=self.settings.quota_reset_hour,
                minute=self.settings.quota_reset_minute,
            ),
            self.quota_timezone,
        ).astimezone(UTC)

    def _lock_daily_budget(self, usage_date: date) -> None:
        """Serialize reservations on PostgreSQL; local workers are single-owner."""
        if self.session.get_bind().dialect.name != "postgresql":
            return
        digest = hashlib.sha256(f"gnn-youtube-quota:{usage_date}".encode()).digest()
        lock_key = int.from_bytes(digest[:8], byteorder="big", signed=True)
        self.session.execute(
            text("SELECT pg_advisory_xact_lock(:lock_key)"),
            {"lock_key": lock_key},
        )

    def used(self, usage_date: date | None = None) -> int:
        target_date = usage_date or self.quota_date()
        return int(
            self.session.scalar(
                select(func.coalesce(func.sum(QuotaUsage.units), 0)).where(
                    QuotaUsage.usage_date == target_date
                )
            )
            or 0
        )

    def _status_from_rows(
        self,
        *,
        target_date: date,
        observed: datetime,
        rows: list[QuotaUsage],
    ) -> QuotaStatus:
        used = sum(row.units for row in rows)
        budget = self.settings.youtube_daily_quota
        reserve_units = math.floor(budget * self.settings.youtube_quota_reserve_ratio)
        usable_budget = max(0, budget - reserve_units)
        emergency_limit = math.floor(budget * self.settings.quota_critical_ratio)
        ratio = used / budget
        reached = next(
            (
                threshold
                for threshold in reversed(self.settings.quota_warning_thresholds)
                if ratio >= threshold
            ),
            None,
        )
        emergency_active = used >= emergency_limit
        if emergency_active:
            level = "critical"
        elif reached is not None:
            level = "warning"
        else:
            level = "normal"

        request_rows = self.session.scalars(
            select(YouTubeQuotaRequest)
            .where(YouTubeQuotaRequest.usage_date == target_date)
            .order_by(YouTubeQuotaRequest.requested_at, YouTubeQuotaRequest.id)
        ).all()
        buckets: dict[tuple[datetime, str], dict[str, int]] = {}
        for request_row in request_rows:
            requested_at = ensure_utc(request_row.requested_at)
            hour_start = requested_at.replace(minute=0, second=0, microsecond=0)
            key = (hour_start, request_row.endpoint)
            bucket = buckets.setdefault(key, {"units": 0, "requests": 0})
            bucket["units"] += request_row.units
            bucket["requests"] += 1
        hourly_usage = tuple(
            HourlyQuotaUsage(
                hour_start=hour_start,
                endpoint=endpoint,
                units=values["units"],
                requests=values["requests"],
            )
            for (hour_start, endpoint), values in sorted(buckets.items())
        )

        projected_exhaustion_at: datetime | None = None
        period_start = self.period_started_at(target_date)
        elapsed_hours = max(
            0.0,
            (observed - period_start).total_seconds() / 3600,
        )
        if used > 0 and elapsed_hours >= (5 / 60):
            units_per_hour = used / elapsed_hours
            hard_remaining = max(0, emergency_limit - used)
            projected_exhaustion_at = observed + timedelta(
                hours=hard_remaining / units_per_hour
            )

        breakers = tuple(CircuitBreakerService(self.session, self.settings).statuses(observed))
        protection_active = emergency_active or any(item.active for item in breakers)
        deferred_jobs = int(
            self.session.scalar(
                select(func.count(CollectionJob.id)).where(
                    CollectionJob.status == JobStatus.DEFERRED
                )
            )
            or 0
        )
        return QuotaStatus(
            usage_date=target_date,
            used_units=used,
            daily_budget=budget,
            reserve_ratio=self.settings.youtube_quota_reserve_ratio,
            reserve_units=reserve_units,
            usable_budget=usable_budget,
            usable_remaining_units=max(0, usable_budget - used),
            remaining_units=max(0, budget - used),
            emergency_limit_units=emergency_limit,
            usage_ratio=round(ratio, 6),
            warning_thresholds=tuple(self.settings.quota_warning_thresholds),
            warning_threshold_reached=reached,
            emergency_stop_ratio=self.settings.quota_critical_ratio,
            emergency_stop_active=emergency_active,
            protection_active=protection_active,
            level=level,
            degraded=protection_active,
            reset_at=self.reset_at(target_date),
            reset_timezone=self.settings.quota_reset_timezone,
            projected_exhaustion_at=projected_exhaustion_at,
            per_endpoint={
                row.endpoint: {
                    "units": row.units,
                    "request_count": row.request_count,
                }
                for row in rows
            },
            hourly_usage=hourly_usage,
            search_calls_remaining=max(
                0,
                self.settings.youtube_search_daily_limit
                - next(
                    (
                        row.request_count
                        for row in rows
                        if row.endpoint == "search.list"
                    ),
                    0,
                ),
            ),
            deferred_jobs=deferred_jobs,
            circuit_breakers=breakers,
        )

    def status(self, now: datetime | None = None) -> QuotaStatus:
        observed = ensure_utc(now or datetime.now(UTC))
        target_date = self.quota_date(observed)
        rows = list(
            self.session.scalars(
                select(QuotaUsage)
                .where(QuotaUsage.usage_date == target_date)
                .order_by(QuotaUsage.endpoint)
            ).all()
        )
        return self._status_from_rows(
            target_date=target_date,
            observed=observed,
            rows=rows,
        )

    def ensure_job_allowed(
        self,
        estimated_cost: int,
        priority: str = "standard",
        quota_class: QuotaClass | None = None,
        *,
        now: datetime | None = None,
    ) -> None:
        if estimated_cost < 0:
            raise ValueError("estimated_cost must not be negative")
        observed = ensure_utc(now or datetime.now(UTC))
        CircuitBreakerService(self.session, self.settings).ensure_calls_allowed(
            observed
        )
        status = self.status(observed)
        effective_class: QuotaClass = (
            quota_class
            if quota_class is not None
            else "admin_emergency"
            if priority == "high"
            else "standard"
        )
        projected = status.used_units + estimated_cost
        if status.emergency_stop_active:
            CircuitBreakerService(self.session, self.settings).record_failure(
                "quota",
                reason="daily emergency stop reached",
                now=observed,
                retry_at=status.reset_at,
                details={
                    "used_units": status.used_units,
                    "emergency_limit_units": status.emergency_limit_units,
                },
            )
            raise QuotaExceededError(
                remaining=0,
                estimated_cost=estimated_cost,
                reset_at=status.reset_at,
            )

        # Ordinary work stops at the usable budget so the protected reserve is
        # preserved for discovery, bounded retries, and administrator emergency
        # work. Report this as a deferral even when the same request would also
        # cross the hard-stop projection; that keeps reserve behavior explicit.
        if (
            effective_class not in RESERVE_QUOTA_CLASSES
            and projected > status.usable_budget
        ):
            raise AppError(
                "job_deferred_for_quota",
                "Refresh postponed to preserve the API quota reserve.",
                status_code=429,
                details={
                    "usable_remaining_units": status.usable_remaining_units,
                    "estimated_cost": estimated_cost,
                    "reserved_units": status.reserve_units,
                    "reset_at": status.reset_at.isoformat(),
                },
            )

        if projected > status.emergency_limit_units:
            raise QuotaExceededError(
                remaining=max(
                    0, status.emergency_limit_units - status.used_units
                ),
                estimated_cost=estimated_cost,
                reset_at=status.reset_at,
            )

    def reserve_request(
        self,
        endpoint: str,
        *,
        context: QuotaRequestContext | None = None,
        retry_count: int = 0,
    ) -> QuotaReservation:
        unit_cost = YOUTUBE_ENDPOINT_COSTS.get(endpoint)
        if unit_cost is None:
            raise ValueError(f"Unknown YouTube endpoint cost: {endpoint}")
        if retry_count < 0:
            raise ValueError("retry_count must not be negative")
        request_context = context or QuotaRequestContext(
            quota_class="admin_emergency"
        )
        target_date = self.quota_date()
        self._lock_daily_budget(target_date)
        if endpoint == "search.list":
            existing_search_calls = self.session.scalar(
                select(func.coalesce(func.sum(QuotaUsage.request_count), 0)).where(
                    QuotaUsage.usage_date == target_date,
                    QuotaUsage.endpoint == "search.list",
                )
            )
            if int(existing_search_calls or 0) + 1 > (
                self.settings.youtube_search_daily_limit
            ):
                raise AppError(
                    "youtube_search_bucket_exhausted",
                    "The separate search.list daily request bucket is exhausted.",
                    status_code=429,
                    details={
                        "daily_call_limit": self.settings.youtube_search_daily_limit
                    },
                )
        self.ensure_job_allowed(
            unit_cost,
            quota_class=request_context.quota_class,
        )
        row = self.session.scalar(
            select(QuotaUsage)
            .where(
                QuotaUsage.usage_date == target_date,
                QuotaUsage.endpoint == endpoint,
            )
            .with_for_update()
        )
        if row is None:
            row = QuotaUsage(
                usage_date=target_date,
                endpoint=endpoint,
                units=0,
                request_count=0,
            )
            self.session.add(row)
        row.units += unit_cost
        row.request_count += 1
        request_row = YouTubeQuotaRequest(
            usage_date=target_date,
            endpoint=endpoint,
            units=unit_cost,
            channel_id=request_context.channel_id,
            collection_job_id=request_context.collection_job_id,
            requesting_user_id=request_context.requesting_user_id,
            request_metadata=request_context.batch or {},
            retry_count=retry_count,
        )
        self.session.add(request_row)
        self.session.flush()
        request_id = request_row.id
        # Quota is consumed before provider I/O and is never refunded on failure.
        self.session.commit()
        return QuotaReservation(request_id=request_id, units=unit_cost)

    def complete_request(
        self,
        reservation: QuotaReservation | str,
        *,
        success: bool,
        response_status: int | None = None,
        failure_code: str | None = None,
        completed_at: datetime | None = None,
    ) -> None:
        request_id = (
            reservation.request_id
            if isinstance(reservation, QuotaReservation)
            else reservation
        )
        row = self.session.get(YouTubeQuotaRequest, request_id)
        if row is None:
            raise RuntimeError("Quota reservation no longer exists")
        row.success = success
        row.response_status = response_status
        row.failure_code = failure_code[:120] if failure_code else None
        row.completed_at = ensure_utc(completed_at or datetime.now(UTC))
        self.session.commit()

    def consume(
        self,
        endpoint: str,
        requests: int = 1,
        *,
        context: QuotaRequestContext | None = None,
        retry_count: int = 0,
    ) -> int:
        """Compatibility helper for non-network callers and deterministic tests."""
        if requests < 1:
            raise ValueError("requests must be positive")
        total = 0
        for offset in range(requests):
            reservation = self.reserve_request(
                endpoint,
                context=context,
                retry_count=retry_count + offset,
            )
            self.complete_request(reservation, success=True)
            total += reservation.units
        return total
