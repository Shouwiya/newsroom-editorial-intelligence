from __future__ import annotations

import hashlib

from sqlalchemy import text
from sqlalchemy.orm import Session


def lock_alert_fingerprint(
    session: Session,
    *,
    organization_id: str,
    fingerprint: str,
) -> None:
    """Serialize sliding-window cooldown checks on the production database."""
    if session.get_bind().dialect.name != "postgresql":
        return
    digest = hashlib.sha256(f"gnn-alert-cooldown:{organization_id}:{fingerprint}".encode()).digest()
    lock_key = int.from_bytes(digest[:8], byteorder="big", signed=True)
    session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": lock_key},
    )
