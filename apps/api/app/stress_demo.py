"""Explicitly synthetic load fixtures. Never seed an existing database."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import Database
from app.enums import ChannelKind, Provenance, Role
from app.models import Channel, Organization, Video, VideoStatisticSnapshot
from app.seed import DEMO_ADMIN_EMAIL, DEMO_ADMIN_PASSWORD, _create_user, _organization


def seed_stress(session: Session, settings: Settings, count: int) -> None:
    if not settings.demo_mode or settings.environment == "production":
        raise ValueError("Stress fixtures require non-production DEMO_MODE")
    if not 100 <= count <= 100_000:
        raise ValueError("Choose 100 to 100,000 videos")
    if session.scalar(select(func.count(Organization.id))):
        raise ValueError("Stress fixtures require an empty database")
    organization = _organization(session, settings)
    organization.name = "SYNTHETIC Load Test — not live data"
    organization.branding = {"name": "TEST", "synthetic_demo": True}
    _create_user(
        session,
        organization,
        name="Test Administrator",
        email=DEMO_ADMIN_EMAIL,
        password=DEMO_ADMIN_PASSWORD,
        role=Role.ADMINISTRATOR,
    )
    now = datetime.now(UTC).replace(second=0, microsecond=0)
    channels = []
    for index in range(5):
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id=f"STRESS_CHANNEL_{index}",
            name=f"Synthetic newsroom {index + 1}",
            synthetic=True,
            provenance=Provenance.DEMO,
            kind=ChannelKind.OWNED if index == 0 else ChannelKind.COMPETITOR,
            last_successfully_refreshed_at=now,
        )
        session.add(channel)
        channels.append(channel)
    session.flush()
    for index in range(count):
        # Mixed ages, bursts, long titles, zero counts and deliberately missing history.
        age_minutes = 5 + (index * 17) % (28 * 24 * 60)
        published = now - timedelta(minutes=age_minutes)
        video = Video(
            channel_id=channels[index % 5].id,
            youtube_video_id=f"STRESS_{index:08d}",
            title=f"[SYNTHETIC] Test video {index + 1}: newsroom publication evidence",
            published_at=published,
            first_discovered_at=published,
            last_metadata_refresh_at=now,
            duration_seconds=30 + index % 3600,
            thumbnails={},
            metadata_hash=f"stress-{index}",
            synthetic=True,
            provenance=Provenance.DEMO,
        )
        session.add(video)
        session.flush()
        if index % 17 != 0:
            for observation in range(1 if index % 11 == 0 else 4):
                observed = published + (now - published) * ((observation + 1) / 4)
                views = (
                    0
                    if index % 13 == 0
                    else (index * 137 % 1_000_000) + observation * (index % 100)
                )
                session.add(
                    VideoStatisticSnapshot(
                        video_id=video.id,
                        observed_at=observed,
                        observation_window_start=observed,
                        view_count=views,
                        like_count=views // 50,
                        comment_count=views // 200,
                        source=Provenance.DEMO,
                        validity_status="valid",
                    )
                )
        if index % 500 == 499:
            session.flush()
            session.expunge(video)
    session.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--videos", type=int, default=20_000)
    args = parser.parse_args()
    path = args.database.resolve()
    # Exclusive creation: refuse even an empty pre-existing database.
    with path.open("xb"):
        pass
    settings = Settings(
        _env_file=None,
        environment="test",
        demo_mode=True,
        database_url=f"sqlite:///{path.as_posix()}",
        redis_url="",
    )
    database = Database(settings.database_url)
    try:
        database.create_schema()
        with database.session() as session:
            seed_stress(session, settings, args.videos)
    finally:
        database.engine.dispose()
    print(f"Created {args.videos:,} synthetic videos in {path}")


if __name__ == "__main__":
    main()
