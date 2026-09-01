from __future__ import annotations

from datetime import UTC, datetime

from app.enums import Provenance
from app.providers.base import ChannelData, CollectionBatch, VideoData
from app.schemas import ManualImportRow
from app.services.retention import manual_import_source_audit


class ManualImportProvider:
    name = "manual_import"
    provenance = Provenance.MANUAL

    def __init__(self, rows: list[ManualImportRow]) -> None:
        if not rows:
            raise ValueError("Manual import requires at least one row.")
        self.rows = rows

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
        matching = [row for row in self.rows if row.channel_youtube_id == youtube_channel_id]
        if not matching:
            raise ValueError("No manual rows match the requested channel.")
        observed_at = datetime.now(UTC).replace(second=0, microsecond=0)
        return CollectionBatch(
            provider_name=self.name,
            provenance=self.provenance,
            channel=ChannelData(
                youtube_channel_id=youtube_channel_id,
                name=matching[0].channel_name,
                uploads_playlist_id=uploads_playlist_id,
                observed_at=observed_at,
                subscriber_count=None,
                total_view_count=None,
                total_video_count=None,
            ),
            videos=[
                VideoData(
                    youtube_video_id=row.youtube_video_id,
                    title=row.title,
                    description=row.description,
                    published_at=row.published_at,
                    observed_at=observed_at,
                    view_count=row.view_count,
                    like_count=row.like_count,
                    comment_count=row.comment_count,
                    duration_seconds=row.duration_seconds,
                    tags=row.tags,
                    raw_audit=manual_import_source_audit(index),
                )
                for index, row in enumerate(matching, start=1)
            ],
            next_cursor=None,
            endpoint_usage={"manual.import": 1},
            quota_consumed=0,
        )
