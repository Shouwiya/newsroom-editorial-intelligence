from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import AppError
from app.models import QuotaUsage

YOUTUBE_ENDPOINT_COSTS: dict[str, int] = {
    "channels.list": 1,
    "playlistItems.list": 1,
    "videos.list": 1,
    "search.list": 1,
}


class QuotaExceededError(AppError):
    def __init__(self, *, remaining: int, estimated_cost: int) -> None:
        super().__init__(
            "youtube_quota_exhausted",
            "The YouTube API quota budget cannot accommodate this request.",
            status_code=429,
            details={"remaining_units": remaining, "estimated_cost": estimated_cost},
        )


@dataclass(frozen=True, slots=True)
class QuotaStatus:
    usage_date: date
    used_units: int
    daily_budget: int
    remaining_units: int
    usage_ratio: float
    level: str
    degraded: bool
    reset_at: datetime
    per_endpoint: dict[str, dict[str, int]]
    search_calls_remaining: int


class QuotaService:
    """Tracks the single Google-project quota budget; usage is intentionally global."""

    quota_timezone = ZoneInfo("America/Los_Angeles")

    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    def quota_date(self, now: datetime | None = None) -> date:
        observed = now or datetime.now(UTC)
        if observed.tzinfo is None:
            observed = observed.replace(tzinfo=UTC)
        return observed.astimezone(self.quota_timezone).date()

    def reset_at(self, usage_date: date) -> datetime:
        next_day = usage_date + timedelta(days=1)
        return datetime.combine(next_day, time.min, self.quota_timezone).astimezone(UTC)

    def _lock_daily_budget(self, usage_date: date) -> None:
        """Serialize global budget reservations on the production PostgreSQL path."""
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

    def status(self, now: datetime | None = None) -> QuotaStatus:
        target_date = self.quota_date(now)
        rows = self.session.scalars(
            select(QuotaUsage)
            .where(QuotaUsage.usage_date == target_date)
            .order_by(QuotaUsage.endpoint)
        ).all()
        used = sum(row.units for row in rows)
        budget = self.settings.youtube_daily_quota
        ratio = used / budget
        if ratio >= self.settings.quota_critical_ratio:
            level = "critical"
        elif ratio >= self.settings.quota_warning_ratio:
            level = "warning"
        else:
            level = "normal"
        return QuotaStatus(
            usage_date=target_date,
            used_units=used,
            daily_budget=budget,
            remaining_units=max(0, budget - used),
            usage_ratio=round(ratio, 6),
            level=level,
            degraded=level == "critical",
            reset_at=self.reset_at(target_date),
            per_endpoint={
                row.endpoint: {"units": row.units, "request_count": row.request_count}
                for row in rows
            },
            search_calls_remaining=max(
                0,
                self.settings.youtube_search_daily_limit
                - next(
                    (row.request_count for row in rows if row.endpoint == "search.list"),
                    0,
                ),
            ),
        )

    def ensure_job_allowed(self, estimated_cost: int, priority: str) -> None:
        status = self.status()
        if estimated_cost > status.remaining_units:
            raise QuotaExceededError(
                remaining=status.remaining_units, estimated_cost=estimated_cost
            )
        projected_ratio = (status.used_units + estimated_cost) / status.daily_budget
        if priority == "low" and projected_ratio >= self.settings.quota_critical_ratio:
            raise AppError(
                "job_deferred_for_quota",
                "Low-priority collection was deferred to protect the quota budget.",
                status_code=429,
                details={
                    "remaining_units": status.remaining_units,
                    "estimated_cost": estimated_cost,
                    "reset_at": status.reset_at.isoformat(),
                },
            )

    def consume(self, endpoint: str, requests: int = 1) -> int:
        if requests < 1:
            raise ValueError("requests must be positive")
        unit_cost = YOUTUBE_ENDPOINT_COSTS.get(endpoint)
        if unit_cost is None:
            raise ValueError(f"Unknown YouTube endpoint cost: {endpoint}")
        units = unit_cost * requests
        target_date = self.quota_date()
        self._lock_daily_budget(target_date)
        if endpoint == "search.list":
            existing_search_calls = self.session.scalar(
                select(func.coalesce(func.sum(QuotaUsage.request_count), 0)).where(
                    QuotaUsage.usage_date == target_date,
                    QuotaUsage.endpoint == "search.list",
                )
            )
            if int(existing_search_calls or 0) + requests > (
                self.settings.youtube_search_daily_limit
            ):
                raise AppError(
                    "youtube_search_bucket_exhausted",
                    "The separate search.list daily request bucket is exhausted.",
                    status_code=429,
                    details={"daily_call_limit": self.settings.youtube_search_daily_limit},
                )
        self.ensure_job_allowed(units, "standard")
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
        row.units += units
        row.request_count += requests
        self.session.flush()
        # Quota is consumed before the provider performs the network request and
        # remains consumed even when that request fails. Commit this tiny
        # reservation immediately so PostgreSQL's daily advisory lock is never
        # held across provider I/O or a whole channel collection.
        self.session.commit()
        return units
