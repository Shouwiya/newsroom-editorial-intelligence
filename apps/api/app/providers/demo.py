from __future__ import annotations

import hashlib
import random
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from app.enums import Provenance, VideoType
from app.errors import AppError
from app.providers.base import ChannelData, CollectionBatch, VideoData


class DemoProvider:
    name = "demo"
    provenance = Provenance.DEMO

    def __init__(
        self,
        *,
        enabled: bool,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.enabled = enabled
        self.clock = clock or (lambda: datetime.now(UTC))

    async def collect(
        self,
        *,
        youtube_channel_id: str,
        uploads_playlist_id: str | None,
        cursor: str | None,
        refresh_video_ids: list[str] | None = None,
        discover_uploads: bool = True,
        refresh_channel_statistics: bool = True,
        channel_context: ChannelData | None = None,
        initial_lookback_hours: int | None = None,
        missing_boundary_published_at: datetime | None = None,
    ) -> CollectionBatch:
        del (
            cursor,
            refresh_video_ids,
            discover_uploads,
            refresh_channel_statistics,
            channel_context,
            initial_lookback_hours,
            missing_boundary_published_at,
        )
        if not self.enabled:
            raise AppError(
                "demo_mode_disabled",
                "Synthetic collection is available only when DEMO_MODE=true.",
                status_code=409,
            )
        now = self.clock().astimezone(UTC).replace(second=0, microsecond=0)
        seed = int(hashlib.sha256(youtube_channel_id.encode()).hexdigest()[:12], 16)
        randomizer = random.Random(seed)
        channel_name = f"Demo Newsroom {seed % 97 + 1}"
        playlist = uploads_playlist_id or f"UU_DEMO_{seed % 100000:05d}"
        topics = [
            ("Budget measures reshape household costs", ["economy", "budget"]),
            ("Regional weather response enters a new phase", ["weather", "public safety"]),
            ("Explainer: what the policy announcement changes", ["policy", "explainer"]),
        ]
        videos: list[VideoData] = []
        for index, (title, tags) in enumerate(topics):
            published = now - timedelta(hours=(index + 1) * 2)
            base_views = 18_000 + randomizer.randint(0, 35_000)
            videos.append(
                VideoData(
                    youtube_video_id=f"DEMO_{seed % 100000:05d}_{index + 1}",
                    title=f"[SYNTHETIC] {title}",
                    description=(
                        "Synthetic demonstration record. It does not represent a real "
                        "channel, story, audience, or YouTube measurement."
                    ),
                    published_at=published,
                    observed_at=now,
                    view_count=base_views,
                    like_count=max(1, int(base_views * (0.018 + index * 0.002))),
                    comment_count=max(1, int(base_views * (0.0015 + index * 0.0002))),
                    duration_seconds=(240, 390, 520)[index],
                    tags=tags + ["synthetic-demo"],
                    category_id="25",
                    category_label="News & Politics",
                    thumbnails={
                        "medium": {
                            "url": (
                                "https://placehold.co/320x180/f2efe8/7b1e25"
                                f"?text=Synthetic+Demo+{index + 1}"
                            ),
                            "width": 320,
                            "height": 180,
                        }
                    },
                    video_type=VideoType.STANDARD,
                    language="en",
                    raw_audit={
                        "synthetic": True,
                        "generator": "DemoProvider/v1",
                        "seed_basis": "sha256(channel identifier)",
                    },
                )
            )
        return CollectionBatch(
            provider_name=self.name,
            provenance=self.provenance,
            channel=ChannelData(
                youtube_channel_id=youtube_channel_id,
                name=channel_name,
                uploads_playlist_id=playlist,
                observed_at=now,
                subscriber_count=125_000 + seed % 500_000,
                total_view_count=58_000_000 + seed % 25_000_000,
                total_video_count=4_200 + seed % 1_000,
                handle=f"@synthetic-demo-{seed % 1000}",
                description="Synthetic channel generated only for DEMO_MODE.",
                country="PK",
                default_language="en",
            ),
            videos=videos,
            next_cursor=None,
            endpoint_usage={"demo.generate": 1},
            quota_consumed=0,
            synthetic=True,
        )
