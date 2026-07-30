from __future__ import annotations

import asyncio
import logging
import random
import re
from datetime import UTC, datetime
from typing import Any

import httpx

from app.enums import AvailabilityStatus, Provenance, VideoType
from app.errors import AppError, CredentialRequiredError
from app.providers.base import ChannelData, CollectionBatch, VideoData
from app.services.quota import QuotaService

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"
ISO_DURATION = re.compile(r"^PT(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?$")
CURSOR_PREFIX = "video:"
PENDING_CURSOR_PREFIX = "pending:"
INITIAL_BACKFILL_PAGES = 4
MAX_INCREMENTAL_PAGES = 10
MAX_BACKLOG_PAGES = 50


def playlist_page_budget(cursor: str | None) -> int:
    if not cursor:
        return INITIAL_BACKFILL_PAGES
    if cursor.startswith(PENDING_CURSOR_PREFIX):
        try:
            previous_pages = int(cursor.rsplit(":", 1)[1])
        except (IndexError, ValueError):
            return MAX_INCREMENTAL_PAGES
        return min(
            max(previous_pages, MAX_INCREMENTAL_PAGES) + MAX_INCREMENTAL_PAGES,
            MAX_BACKLOG_PAGES,
        )
    return MAX_INCREMENTAL_PAGES


def _cursor_state(cursor: str | None) -> tuple[str | None, str | None, int]:
    if cursor and cursor.startswith(CURSOR_PREFIX):
        boundary = cursor.removeprefix(CURSOR_PREFIX)
        return boundary or None, None, MAX_INCREMENTAL_PAGES
    if cursor and cursor.startswith(PENDING_CURSOR_PREFIX):
        parts = cursor.split(":")
        if len(parts) == 4:
            _, boundary, high_water, raw_pages = parts
            try:
                previous_pages = int(raw_pages)
            except ValueError:
                previous_pages = 0
            if boundary and high_water and previous_pages >= MAX_INCREMENTAL_PAGES:
                return (
                    boundary,
                    high_water,
                    min(previous_pages + MAX_INCREMENTAL_PAGES, MAX_BACKLOG_PAGES),
                )
    return None, None, INITIAL_BACKFILL_PAGES


def parse_duration_seconds(value: str | None) -> int | None:
    if not value:
        return None
    match = ISO_DURATION.match(value)
    if match is None:
        return None
    return (
        int(match.group("hours") or 0) * 3600
        + int(match.group("minutes") or 0) * 60
        + int(match.group("seconds") or 0)
    )


def parse_youtube_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


class YouTubeOfficialProvider:
    name = "youtube_official"
    provenance = Provenance.YOUTUBE_PUBLIC

    def __init__(
        self,
        *,
        api_key: str | None,
        quota: QuotaService,
        client: httpx.AsyncClient | None = None,
        max_attempts: int = 3,
    ) -> None:
        # Celery configures the process root logger independently of FastAPI.
        # Keep dependency request logging below INFO in workers so query-string
        # API keys cannot be emitted.
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("httpcore").setLevel(logging.WARNING)
        self.api_key = api_key
        self.quota = quota
        self.client = client
        self.max_attempts = max_attempts
        self.endpoint_usage: dict[str, int] = {}
        self.quota_consumed = 0

    async def _get(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        if not self.api_key:
            raise CredentialRequiredError("YouTube Public Data API", ["YOUTUBE_API_KEY"])
        last_error: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            self.quota_consumed += self.quota.consume(endpoint)
            self.endpoint_usage[endpoint] = self.endpoint_usage.get(endpoint, 0) + 1
            try:
                if self.client is not None:
                    response = await self.client.get(
                        f"{YOUTUBE_API_BASE}/{endpoint.removesuffix('.list')}",
                        params={**params, "key": self.api_key},
                    )
                else:
                    async with httpx.AsyncClient(timeout=20.0) as client:
                        response = await client.get(
                            f"{YOUTUBE_API_BASE}/{endpoint.removesuffix('.list')}",
                            params={**params, "key": self.api_key},
                        )
                if response.status_code in {429, 500, 502, 503, 504}:
                    raise httpx.HTTPStatusError(
                        "retryable YouTube response",
                        request=response.request,
                        response=response,
                    )
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict):
                    raise ValueError("YouTube returned a non-object response")
                return payload
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
                if attempt == self.max_attempts:
                    break
                await asyncio.sleep((2 ** (attempt - 1)) * 0.15 + random.random() * 0.1)
        raise AppError(
            "youtube_provider_error",
            "The official YouTube API request failed after retries.",
            status_code=502,
            details={"endpoint": endpoint, "attempts": self.max_attempts},
        ) from last_error

    async def _resolve_channel(self, identifier: str) -> dict[str, Any]:
        lookup: dict[str, str]
        if identifier.startswith("UC"):
            lookup = {"id": identifier}
        else:
            lookup = {"forHandle": identifier.lstrip("@")}
        payload = await self._get(
            "channels.list",
            {
                "part": "snippet,contentDetails,statistics",
                **lookup,
                "maxResults": 1,
                "fields": (
                    "items(id,etag,snippet(title,description,customUrl,country,"
                    "defaultLanguage,thumbnails),contentDetails(relatedPlaylists(uploads)),"
                    "statistics(subscriberCount,viewCount,videoCount,hiddenSubscriberCount))"
                ),
            },
        )
        items = payload.get("items", [])
        if not items:
            raise AppError(
                "youtube_channel_not_found",
                "The YouTube channel could not be resolved through the official API.",
                status_code=404,
            )
        return dict(items[0])

    async def collect(
        self,
        *,
        youtube_channel_id: str,
        uploads_playlist_id: str | None,
        cursor: str | None,
        refresh_video_ids: list[str] | None = None,
    ) -> CollectionBatch:
        self.endpoint_usage = {}
        self.quota_consumed = 0
        now = datetime.now(UTC).replace(microsecond=0)
        channel_item = await self._resolve_channel(youtube_channel_id)
        snippet = channel_item.get("snippet", {})
        details = channel_item.get("contentDetails", {})
        statistics = channel_item.get("statistics", {})
        resolved_playlist = (
            details.get("relatedPlaylists", {}).get("uploads") or uploads_playlist_id
        )
        if not resolved_playlist:
            raise AppError(
                "youtube_uploads_playlist_missing",
                "YouTube did not return the channel uploads playlist.",
                status_code=502,
            )

        # Page tokens are short-lived traversal state, not durable cursors. Every
        # cycle starts at the newest page and walks until the last committed video
        # boundary. This prevents a multi-page channel from hiding fresh uploads.
        boundary_video_id, pending_high_water_id, page_limit = _cursor_state(cursor)
        page_token: str | None = None
        playlist_items: list[dict[str, Any]] = []
        first_video_id: str | None = None
        boundary_found = False
        more_pages_available = False
        pages_fetched = 0
        for _ in range(page_limit):
            playlist_payload = await self._get(
                "playlistItems.list",
                {
                    "part": "snippet,contentDetails",
                    "playlistId": resolved_playlist,
                    "maxResults": 50,
                    **({"pageToken": page_token} if page_token else {}),
                    "fields": (
                        "nextPageToken,items(etag,snippet(title,description,publishedAt,"
                        "thumbnails),contentDetails(videoId,videoPublishedAt))"
                    ),
                },
            )
            pages_fetched += 1
            page_items = [
                dict(item) for item in playlist_payload.get("items", []) if isinstance(item, dict)
            ]
            if first_video_id is None and page_items:
                first_video_id = page_items[0].get("contentDetails", {}).get("videoId")
            playlist_items.extend(page_items)
            if boundary_video_id and any(
                item.get("contentDetails", {}).get("videoId") == boundary_video_id
                for item in page_items
            ):
                boundary_found = True
                break
            next_page_token = playlist_payload.get("nextPageToken")
            more_pages_available = bool(isinstance(next_page_token, str) and next_page_token)
            if not more_pages_available:
                break
            assert isinstance(next_page_token, str)
            page_token = next_page_token
        if (
            boundary_video_id
            and not boundary_found
            and more_pages_available
            and page_limit >= MAX_BACKLOG_PAGES
        ):
            raise AppError(
                "youtube_upload_backlog_too_large",
                "The uploads backlog exceeded the safe traversal limit. The stored "
                "high-water cursor was not advanced, so unseen uploads were not "
                "silently skipped.",
                status_code=503,
                details={
                    "pages_scanned": pages_fetched,
                    "maximum_pages": MAX_BACKLOG_PAGES,
                },
            )
        playlist_by_video = {
            item.get("contentDetails", {}).get("videoId"): item
            for item in playlist_items
            if item.get("contentDetails", {}).get("videoId")
        }
        video_ids = list(dict.fromkeys([*playlist_by_video, *(refresh_video_ids or [])]))
        video_details: dict[str, dict[str, Any]] = {}
        for start in range(0, len(video_ids), 50):
            batch_ids = video_ids[start : start + 50]
            payload = await self._get(
                "videos.list",
                {
                    "part": "snippet,contentDetails,statistics,liveStreamingDetails,status",
                    "id": ",".join(batch_ids),
                    "maxResults": 50,
                    "fields": (
                        "items(id,etag,snippet(title,description,publishedAt,tags,categoryId,"
                        "defaultLanguage,thumbnails,liveBroadcastContent),"
                        "contentDetails(duration),statistics(viewCount,likeCount,commentCount),"
                        "liveStreamingDetails(concurrentViewers),status(uploadStatus,"
                        "privacyStatus))"
                    ),
                },
            )
            video_details.update({str(item["id"]): dict(item) for item in payload.get("items", [])})

        videos: list[VideoData] = []
        for video_id in video_ids:
            item = video_details.get(video_id)
            playlist_item = playlist_by_video.get(video_id)
            if item is None and playlist_item is None:
                videos.append(
                    VideoData(
                        youtube_video_id=video_id,
                        title="Unavailable video",
                        description="",
                        published_at=now,
                        observed_at=now,
                        view_count=None,
                        like_count=None,
                        comment_count=None,
                        duration_seconds=None,
                        availability_status=AvailabilityStatus.UNAVAILABLE,
                        raw_audit={
                            "collector": "YouTubeOfficialProvider/v1",
                            "reason": (
                                "scheduled refresh missing from both videos.list "
                                "and the observed uploads playlist"
                            ),
                        },
                    )
                )
                continue
            assert playlist_item is not None or item is not None
            playlist_item = playlist_item or {}
            playlist_snippet = playlist_item.get("snippet", {})
            if item is None:
                videos.append(
                    VideoData(
                        youtube_video_id=video_id,
                        title=str(playlist_snippet.get("title") or "Unavailable video"),
                        description=str(playlist_snippet.get("description") or ""),
                        published_at=parse_youtube_datetime(
                            playlist_item.get("contentDetails", {}).get("videoPublishedAt")
                            or playlist_snippet["publishedAt"]
                        ),
                        observed_at=now,
                        view_count=None,
                        like_count=None,
                        comment_count=None,
                        duration_seconds=None,
                        thumbnails=dict(playlist_snippet.get("thumbnails") or {}),
                        availability_status=AvailabilityStatus.UNAVAILABLE,
                        raw_audit={
                            "collector": "YouTubeOfficialProvider/v1",
                            "reason": "video missing from videos.list",
                            "playlist_item_etag": playlist_item.get("etag"),
                        },
                    )
                )
                continue
            item_snippet = item.get("snippet", {})
            content = item.get("contentDetails", {})
            item_stats = item.get("statistics", {})
            item_status = item.get("status", {})
            live_status = item_snippet.get("liveBroadcastContent")
            duration = parse_duration_seconds(content.get("duration"))
            if live_status in {"live", "upcoming"}:
                video_type = VideoType.LIVESTREAM
            else:
                video_type = VideoType.STANDARD
            availability_status = (
                AvailabilityStatus.DELETED
                if item_status.get("uploadStatus") == "deleted"
                else AvailabilityStatus.PRIVATE
                if item_status.get("privacyStatus") == "private"
                else AvailabilityStatus.AVAILABLE
            )
            videos.append(
                VideoData(
                    youtube_video_id=video_id,
                    title=str(item_snippet.get("title") or playlist_snippet.get("title")),
                    description=str(item_snippet.get("description") or ""),
                    published_at=parse_youtube_datetime(item_snippet["publishedAt"]),
                    observed_at=now,
                    view_count=(
                        int(item_stats["viewCount"]) if "viewCount" in item_stats else None
                    ),
                    like_count=(
                        int(item_stats["likeCount"]) if "likeCount" in item_stats else None
                    ),
                    comment_count=(
                        int(item_stats["commentCount"]) if "commentCount" in item_stats else None
                    ),
                    duration_seconds=duration,
                    tags=[str(tag) for tag in item_snippet.get("tags", [])],
                    category_id=item_snippet.get("categoryId"),
                    thumbnails=dict(item_snippet.get("thumbnails") or {}),
                    video_type=video_type,
                    live_status=live_status,
                    language=item_snippet.get("defaultLanguage"),
                    availability_status=availability_status,
                    raw_audit={
                        "collector": "YouTubeOfficialProvider/v1",
                        "item_etag": item.get("etag"),
                        "provider_status": {
                            "upload_status": item_status.get("uploadStatus"),
                            "privacy_status": item_status.get("privacyStatus"),
                        },
                        "discovery": {
                            "pages_fetched": pages_fetched,
                            "boundary_found": boundary_found,
                            "bounded_page_limit": page_limit,
                        },
                        "format_limitation": (
                            "The Data API does not provide a definitive Shorts flag; "
                            "non-live uploads remain standard unless a reliable signal "
                            "is added."
                        ),
                    },
                )
            )

        high_water_id = pending_high_water_id or first_video_id
        next_cursor = (
            (f"{PENDING_CURSOR_PREFIX}{boundary_video_id}:{high_water_id}:{pages_fetched}")
            if (boundary_video_id and high_water_id and not boundary_found and more_pages_available)
            else f"{CURSOR_PREFIX}{high_water_id}"
            if high_water_id
            else cursor
        )
        return CollectionBatch(
            provider_name=self.name,
            provenance=self.provenance,
            channel=ChannelData(
                youtube_channel_id=str(channel_item["id"]),
                name=str(snippet.get("title") or youtube_channel_id),
                uploads_playlist_id=str(resolved_playlist),
                observed_at=now,
                subscriber_count=(
                    None
                    if statistics.get("hiddenSubscriberCount")
                    else int(statistics["subscriberCount"])
                    if "subscriberCount" in statistics
                    else None
                ),
                total_view_count=(
                    int(statistics["viewCount"]) if "viewCount" in statistics else None
                ),
                total_video_count=(
                    int(statistics["videoCount"]) if "videoCount" in statistics else None
                ),
                handle=snippet.get("customUrl"),
                description=snippet.get("description"),
                thumbnail_url=(snippet.get("thumbnails", {}).get("default", {}).get("url")),
                country=snippet.get("country"),
                default_language=snippet.get("defaultLanguage"),
            ),
            videos=videos,
            next_cursor=next_cursor,
            endpoint_usage=dict(self.endpoint_usage),
            quota_consumed=self.quota_consumed,
        )


class YouTubeOwnedAnalyticsProvider:
    name = "youtube_owned_analytics"
    provenance = Provenance.GNN_AUTHORIZED

    def __init__(self, *, configured: bool) -> None:
        self.configured = configured

    def status(self) -> dict[str, Any]:
        return {
            "provider": self.name,
            "configured": self.configured,
            "data_scope": "authorized_first_party_only",
            "separate_from_public_metrics": True,
            "credential_lifecycle_status": (
                "available" if self.configured else "credentials_required"
            ),
            "analytics_collection_status": "manual_trigger_available",
            "collection_trigger": "/api/owned-analytics/collect",
        }

    async def collect(
        self,
        *,
        youtube_channel_id: str,
        uploads_playlist_id: str | None,
        cursor: str | None,
        refresh_video_ids: list[str] | None = None,
    ) -> CollectionBatch:
        del youtube_channel_id, uploads_playlist_id, cursor, refresh_video_ids
        if not self.configured:
            raise CredentialRequiredError(
                "GNN authorized YouTube Analytics",
                [
                    "YOUTUBE_OAUTH_CLIENT_ID",
                    "YOUTUBE_OAUTH_CLIENT_SECRET",
                    "TOKEN_ENCRYPTION_KEY",
                ],
            )
        raise AppError(
            "owned_analytics_requires_organization_context",
            "Owned YouTube Analytics requires an organization-scoped database "
            "session and OAuth credential. Use the dedicated owned analytics "
            "collection service.",
            status_code=409,
        )
