from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.models import OperationalLease
from app.services.leases import acquire_lease, release_lease, renew_lease

from .conftest import AppHarness


def test_database_lease_excludes_live_owner_and_recovers_after_expiry(
    harness: AppHarness,
) -> None:
    started_at = datetime(2026, 7, 30, 9, tzinfo=UTC)
    with harness.session() as session:
        assert acquire_lease(
            session,
            lock_key="scheduler:test",
            owner_token="owner-one",
            ttl=timedelta(minutes=1),
            now=started_at,
            details={"cycle": 1},
        )
        session.commit()

    with harness.session() as session:
        assert not acquire_lease(
            session,
            lock_key="scheduler:test",
            owner_token="owner-two",
            ttl=timedelta(minutes=1),
            now=started_at + timedelta(seconds=30),
        )
        session.commit()

    takeover_at = started_at + timedelta(seconds=61)
    with harness.session() as session:
        assert acquire_lease(
            session,
            lock_key="scheduler:test",
            owner_token="owner-two",
            ttl=timedelta(minutes=2),
            now=takeover_at,
            details={"cycle": 2},
        )
        session.commit()

    with harness.session() as session:
        assert not renew_lease(
            session,
            lock_key="scheduler:test",
            owner_token="owner-one",
            ttl=timedelta(minutes=1),
            now=takeover_at + timedelta(seconds=1),
        )
        assert not release_lease(
            session,
            lock_key="scheduler:test",
            owner_token="owner-one",
        )
        lease = session.get(OperationalLease, "scheduler:test")
        assert lease is not None
        assert lease.owner_token == "owner-two"
        assert lease.details == {"cycle": 2}

        assert release_lease(
            session,
            lock_key="scheduler:test",
            owner_token="owner-two",
        )
        session.commit()
        assert session.get(OperationalLease, "scheduler:test") is None
