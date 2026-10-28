"""Explicitly re-date a marked synthetic website demo; never refresh live data."""

from __future__ import annotations

import argparse
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from app.ai_beta_web import beta_settings
from app.db import Database
from app.enums import Provenance
from app.metrics import ensure_utc
from app.models import Channel, Video, VideoStatisticSnapshot


def refresh(root: Path, now: datetime) -> dict[str, int | str]:
    root = root.resolve()
    source = root / "synthetic.sqlite3"
    if not (root / "BETA_ONLY").is_file() or not source.is_file():
        raise ValueError("A prepared BETA_ONLY directory is required")
    now = ensure_utc(now)
    database = Database(beta_settings(root).database_url)
    try:
        with database.session() as db, db.begin():
            channels = list(db.scalars(select(Channel)))
            videos = list(db.scalars(select(Video)))
            snapshots = list(db.scalars(select(VideoStatisticSnapshot)))
            if (
                not channels
                or any(not c.synthetic or c.provenance != Provenance.DEMO for c in channels)
                or any(not v.synthetic or v.provenance != Provenance.DEMO for v in videos)
                or any(s.source != Provenance.DEMO for s in snapshots)
            ):
                raise ValueError("Refusing mixed or real data")
            backup = root / f"before-date-refresh-{now.strftime('%Y%m%d-%H%M%S-%f')}.sqlite3"
            with sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True) as src:
                with sqlite3.connect(backup) as dest:
                    src.backup(dest)
            groups: dict[str, list[Video]] = {}
            for v in videos:
                groups.setdefault(v.source_audit.get("dataset", "transcript-demo"), []).append(v)
            changed = 0
            for group in groups.values():
                ids = {v.id for v in group}
                observations = [s for s in snapshots if s.video_id in ids]
                latest = max(
                    [ensure_utc(v.published_at) for v in group]
                    + [ensure_utc(v.first_discovered_at) for v in group]
                    + [ensure_utc(s.observed_at) for s in observations]
                )
                days = max(0, (now - latest).days)
                delta = timedelta(days=days)
                for v in group:
                    for field in [
                        "published_at",
                        "first_discovered_at",
                        "last_metadata_refresh_at",
                        "compliance_refresh_due_at",
                    ]:
                        value = getattr(v, field)
                        if value is not None:
                            setattr(v, field, ensure_utc(value) + delta)
                    v.source_audit = {
                        **v.source_audit,
                        "demo_date_shift_days": v.source_audit.get("demo_date_shift_days", 0)
                        + days,
                        "demo_dates_refreshed_at": now.isoformat(),
                    }
                    changed += int(days > 0)
                for s in observations:
                    s.observed_at = ensure_utc(s.observed_at) + delta
                    s.observation_window_start = ensure_utc(s.observation_window_start) + delta
            for c in channels:
                c.last_successfully_refreshed_at = now
        return {"videos_shifted": changed, "backup": str(backup)}
    finally:
        database.engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(refresh(parser.parse_args().root, datetime.now(UTC)))
