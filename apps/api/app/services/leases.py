from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, or_, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import OperationalLease


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def acquire_lease(
    session: Session,
    *,
    lock_key: str,
    owner_token: str,
    ttl: timedelta,
    now: datetime | None = None,
    details: dict[str, Any] | None = None,
) -> bool:
    """Acquire or renew a recoverable lease without stealing a live owner's lock."""
    if ttl <= timedelta(0):
        raise ValueError("lease ttl must be positive")
    observed_at = _utc(now or datetime.now(UTC))
    expires_at = observed_at + ttl
    lease_details = dict(details or {})

    updated = session.execute(
        update(OperationalLease)
        .where(
            OperationalLease.lock_key == lock_key,
            or_(
                OperationalLease.owner_token == owner_token,
                OperationalLease.expires_at <= observed_at,
            ),
        )
        .values(
            owner_token=owner_token,
            acquired_at=observed_at,
            heartbeat_at=observed_at,
            expires_at=expires_at,
            details=lease_details,
        )
    )
    if int(updated.rowcount or 0) == 1:  # type: ignore[attr-defined]
        session.flush()
        return True

    try:
        with session.begin_nested():
            session.add(
                OperationalLease(
                    lock_key=lock_key,
                    owner_token=owner_token,
                    acquired_at=observed_at,
                    heartbeat_at=observed_at,
                    expires_at=expires_at,
                    details=lease_details,
                )
            )
            session.flush()
        return True
    except IntegrityError:
        # Another process inserted the lease after our UPDATE. It owns the
        # unexpired row; an expired row can be claimed by one final atomic UPDATE.
        session.expire_all()

    claimed_after_race = session.execute(
        update(OperationalLease)
        .where(
            OperationalLease.lock_key == lock_key,
            or_(
                OperationalLease.owner_token == owner_token,
                OperationalLease.expires_at <= observed_at,
            ),
        )
        .values(
            owner_token=owner_token,
            acquired_at=observed_at,
            heartbeat_at=observed_at,
            expires_at=expires_at,
            details=lease_details,
        )
    )
    session.flush()
    return int(claimed_after_race.rowcount or 0) == 1  # type: ignore[attr-defined]


def renew_lease(
    session: Session,
    *,
    lock_key: str,
    owner_token: str,
    ttl: timedelta,
    now: datetime | None = None,
    details: dict[str, Any] | None = None,
) -> bool:
    """Extend a live lease. An expired owner cannot renew after takeover."""
    if ttl <= timedelta(0):
        raise ValueError("lease ttl must be positive")
    observed_at = _utc(now or datetime.now(UTC))
    values: dict[str, Any] = {
        "heartbeat_at": observed_at,
        "expires_at": observed_at + ttl,
    }
    if details is not None:
        values["details"] = dict(details)
    renewed = session.execute(
        update(OperationalLease)
        .where(
            OperationalLease.lock_key == lock_key,
            OperationalLease.owner_token == owner_token,
            OperationalLease.expires_at > observed_at,
        )
        .values(**values)
    )
    session.flush()
    return int(renewed.rowcount or 0) == 1  # type: ignore[attr-defined]


def release_lease(
    session: Session,
    *,
    lock_key: str,
    owner_token: str,
) -> bool:
    """Release only the caller's lease, preserving fencing after an expiry takeover."""
    released = session.execute(
        delete(OperationalLease).where(
            OperationalLease.lock_key == lock_key,
            OperationalLease.owner_token == owner_token,
        )
    )
    session.flush()
    return int(released.rowcount or 0) == 1  # type: ignore[attr-defined]


def purge_expired_leases(
    session: Session,
    *,
    now: datetime | None = None,
) -> int:
    """Remove expired bookkeeping rows; acquisition never depends on this cleanup."""
    observed_at = _utc(now or datetime.now(UTC))
    deleted = session.execute(
        delete(OperationalLease).where(OperationalLease.expires_at <= observed_at)
    )
    session.flush()
    return int(deleted.rowcount or 0)  # type: ignore[attr-defined]
