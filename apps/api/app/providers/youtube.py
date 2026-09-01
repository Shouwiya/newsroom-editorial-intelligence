from __future__ import annotations

import asyncio
import logging
import random
import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from app.enums import AvailabilityStatus, EventTypeSource, Provenance, VideoType
from app.errors import AppError, CredentialRequiredError
from app.providers.base import ChannelData, CollectionBatch, VideoData
from app.services.circuit_breaker import CircuitBreakerService
from app.services.quota import QuotaRequestContext, QuotaService
from app.video_classification import (
    VIDEO_FORMAT_CLASSIFICATION_VERSION,
    classify_youtube_video,
    youtube_source_lifecycle,
)

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"
ISO_DURATION = re.compile(r"^PT(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?$")
CURSOR_PREFIX = "video:"
PENDING_CURSOR_PREFIX = "pending:"
INITIAL_BACKFILL_PAGES = 4
MAX_INCREMENTAL_PAGES = 10
MAX_BACKLOG_PAGES = 50


def playlist_page_budget(
    cursor: str | None,
    *,
    initial_lookback_hours: int | None = None,
) -> int:
    if not cursor:
        return MAX_BACKLOG_PAGES if initial_lookback_hours is not None else INITIAL_BACKFILL_PAGES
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


def cursor_boundary_video_id(cursor: str | None) -> str | None:
    """Return the committed boundary represented by a durable playlist cursor."""

    boundary, _, _ = _cursor_state(cursor)
    return boundary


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
        backoff_base_seconds: float = 0.15,
        backoff_max_seconds: float = 60.0,
        request_context: QuotaRequestContext | None = None,
        initial_lookback_hours: int | None = None,
        derived_analytics_approved: bool = False,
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
        self.backoff_base_seconds = backoff_base_seconds
        self.backoff_max_seconds = backoff_max_seconds
        self.request_context = request_context or QuotaRequestContext()
        self.initial_lookback_hours = initial_lookback_hours
        self.derived_analytics_approved = derived_analytics_approved
        quota_session = getattr(quota, "session", None)
        quota_settings = getattr(quota, "settings", None)
        self.breakers = (
            CircuitBreakerService(quota_session, quota_settings)
            if quota_session is not None and quota_settings is not None
            else None
        )
        self.endpoint_usage: dict[str, int] = {}
        self.quota_consumed = 0

    def bind_request_context(self, context: QuotaRequestContext) -> None:
        self.request_context = context

    @staticmethod
    def _failure_reason(response: httpx.Response) -> str:
        try:
            payload = response.json()
        except ValueError:
            return f"http_{response.status_code}"
        if not isinstance(payload, dict):
            return f"http_{response.status_code}"
        error = payload.get("error")
        if not isinstance(error, dict):
            return f"http_{response.status_code}"
        errors = error.get("errors")
        if isinstance(errors, list) and errors and isinstance(errors[0], dict):
            reason = errors[0].get("reason")
            if isinstance(reason, str) and reason:
                return reason
        status = error.get("status")
        return str(status or f"http_{response.status_code}")

    @staticmethod
    def _retry_after_seconds(response: httpx.Response) -> float | None:
        raw_value = response.headers.get("Retry-After")
        if not raw_value:
            return None
        try:
            return max(0.0, float(raw_value))
        except ValueError:
            try:
                retry_at = parsedate_to_datetime(raw_value)
            except (TypeError, ValueError):
                return None
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=UTC)
            return max(
                0.0,
                (retry_at.astimezone(UTC) - datetime.now(UTC)).total_seconds(),
            )

    def _retry_delay(
        self,
        attempt: int,
        response: httpx.Response | None = None,
    ) -> float:
        header_delay = self._retry_after_seconds(response) if response is not None else None
        if header_delay is not None:
            return min(self.backoff_max_seconds, header_delay)
        exponential = self.backoff_base_seconds * (2 ** (attempt - 1))
        jitter = random.random() * min(1.0, self.backoff_base_seconds)
        return float(min(self.backoff_max_seconds, exponential + jitter))

    async def _get(
        self,
        endpoint: str,
        params: dict[str, Any],
        *,
        request_metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self.api_key:
            raise CredentialRequiredError("YouTube Public Data API", ["YOUTUBE_API_KEY"])
        last_error: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            if self.breakers is not None:
                self.breakers.ensure_calls_allowed()
            context = replace(
                self.request_context,
                batch={
                    **(self.request_context.batch or {}),
                    **(request_metadata or {}),
                },
            )
            reservation = self.quota.reserve_request(
                endpoint,
                context=context,
                retry_count=attempt - 1,
            )
            self.quota_consumed += reservation.units
            self.endpoint_usage[endpoint] = self.endpoint_usage.get(endpoint, 0) + 1
            response: httpx.Response | None = None
            reservation_completed = False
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
                if response.is_success:
                    payload = response.json()
                    if not isinstance(payload, dict):
                        raise ValueError("YouTube returned a non-object response")
                    self.quota.complete_request(
                        reservation,
                        success=True,
                        response_status=response.status_code,
                    )
                    reservation_completed = True
                    if self.breakers is not None:
                        self.breakers.record_success(
                            "quota",
                            "authorization",
                            "provider",
                        )
                    return payload

                failure_reason = self._failure_reason(response)
                self.quota.complete_request(
                    reservation,
                    success=False,
                    response_status=response.status_code,
                    failure_code=failure_reason,
                )
                reservation_completed = True
                quota_reasons = {
                    "quotaExceeded",
                    "dailyLimitExceeded",
                    "dailyLimitExceededUnreg",
                }
                if response.status_code == 429 or failure_reason in quota_reasons:
                    reset_at = self.quota.status().reset_at
                    if self.breakers is not None:
                        self.breakers.record_failure(
                            "quota",
                            reason=failure_reason,
                            retry_at=reset_at,
                            details={"endpoint": endpoint},
                        )
                    raise AppError(
                        "youtube_quota_exhausted",
                        "YouTube quota protection is active until the next reset.",
                        status_code=429,
                        details={
                            "endpoint": endpoint,
                            "retry_at": reset_at.isoformat(),
                        },
                    )
                if response.status_code in {401, 403}:
                    if self.breakers is not None:
                        self.breakers.record_failure(
                            "authorization",
                            reason=failure_reason,
                            details={"endpoint": endpoint},
                        )
                    raise AppError(
                        "youtube_authorization_error",
                        "The official YouTube API rejected the configured credential.",
                        status_code=503,
                        details={"endpoint": endpoint, "reason": failure_reason},
                    )
                if response.status_code not in {500, 502, 503, 504}:
                    raise AppError(
                        "youtube_provider_request_rejected",
                        "The official YouTube API rejected a permanent request.",
                        status_code=502,
                        details={
                            "endpoint": endpoint,
                            "provider_status": response.status_code,
                            "reason": failure_reason,
                        },
                    )
                last_error = httpx.HTTPStatusError(
                    "retryable YouTube response",
                    request=response.request,
                    response=response,
                )
                if self.breakers is not None:
                    self.breakers.record_failure(
                        "provider",
                        reason=failure_reason,
                        details={"endpoint": endpoint},
                    )
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
                if not reservation_completed:
                    self.quota.complete_request(
                        reservation,
                        success=False,
                        response_status=(response.status_code if response is not None else None),
                        failure_code=type(exc).__name__,
                    )
                    if self.breakers is not None:
                        self.breakers.record_failure(
                            "provider",
                            reason=type(exc).__name__,
                            details={"endpoint": endpoint},
                        )
            if attempt == self.max_attempts:
                break
            await asyncio.sleep(self._retry_delay(attempt, response))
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
        discover_uploads: bool = True,
        refresh_channel_statistics: bool = True,
        channel_context: ChannelData | None = None,
        initial_lookback_hours: int | None = None,
        missing_boundary_published_at: datetime | None = None,
    ) -> CollectionBatch:
        self.endpoint_usage = {}
        self.quota_consumed = 0
        now = datetime.now(UTC).replace(microsecond=0)
        channel_item: dict[str, Any] | None = None
        if refresh_channel_statistics or (discover_uploads and not uploads_playlist_id):
            channel_item = await self._resolve_channel(youtube_channel_id)
        if channel_item is None and channel_context is None:
            raise AppError(
                "youtube_channel_context_missing",
                "Stored channel context is required for a statistics-only refresh.",
                status_code=500,
            )
        channel_item = channel_item or {}
        snippet = channel_item.get("snippet", {})
        details = channel_item.get("contentDetails", {})
        statistics = channel_item.get("statistics", {})
        resolved_playlist = (
            details.get("relatedPlaylists", {}).get("uploads") or uploads_playlist_id
        )
        if discover_uploads and not resolved_playlist:
            raise AppError(
                "youtube_uploads_playlist_missing",
                "YouTube did not return the channel uploads playlist.",
                status_code=502,
            )

        # Page tokens are short-lived traversal state, not durable cursors. Every
        # cycle starts at the newest page and walks until the last committed video
        # boundary. This prevents a multi-page channel from hiding fresh uploads.
        historical_override = initial_lookback_hours is not None
        lookback_hours = (
            initial_lookback_hours
            if historical_override
            else self.initial_lookback_hours
            if cursor is None
            else None
        )
        initial_cutoff = (
            now - timedelta(hours=lookback_hours) if lookback_hours is not None else None
        )
        effective_cursor = None if historical_override else cursor
        boundary_video_id, pending_high_water_id, page_limit = _cursor_state(effective_cursor)
        boundary_published_at = missing_boundary_published_at
        if boundary_published_at is not None:
            boundary_published_at = (
                boundary_published_at.replace(tzinfo=UTC)
                if boundary_published_at.tzinfo is None
                else boundary_published_at.astimezone(UTC)
            )
        if initial_cutoff is not None:
            page_limit = MAX_BACKLOG_PAGES
        page_token: str | None = None
        playlist_items: list[dict[str, Any]] = []
        first_video_id: str | None = None
        boundary_found = False
        unavailable_boundary_recovered = False
        more_pages_available = False
        pages_fetched = 0
        cutoff_reached = False
        if discover_uploads:
            assert resolved_playlist is not None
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
                    request_metadata={
                        "scope": "upload_discovery",
                        "playlist_page": pages_fetched + 1,
                    },
                )
                pages_fetched += 1
                page_items = [
                    dict(item)
                    for item in playlist_payload.get("items", [])
                    if isinstance(item, dict)
                ]
                if first_video_id is None and page_items:
                    first_video_id = page_items[0].get("contentDetails", {}).get("videoId")
                if initial_cutoff is not None:
                    eligible_items: list[dict[str, Any]] = []
                    for page_item in page_items:
                        snippet_published_at = page_item.get("contentDetails", {}).get(
                            "videoPublishedAt"
                        ) or page_item.get("snippet", {}).get("publishedAt")
                        if isinstance(snippet_published_at, str):
                            try:
                                if parse_youtube_datetime(snippet_published_at) < initial_cutoff:
                                    cutoff_reached = True
                                    continue
                            except ValueError:
                                # Preserve an item with malformed provider metadata so
                                # videos.list can establish its authoritative timestamp.
                                pass
                        eligible_items.append(page_item)
                    playlist_items.extend(eligible_items)
                    if cutoff_reached:
                        break
                else:
                    playlist_items.extend(page_items)
                if boundary_video_id and any(
                    item.get("contentDetails", {}).get("videoId") == boundary_video_id
                    for item in page_items
                ):
                    boundary_found = True
                    break
                if boundary_video_id and boundary_published_at is not None and page_items:
                    page_published_at: list[datetime] = []
                    for page_item in page_items:
                        raw_published_at = page_item.get("contentDetails", {}).get(
                            "videoPublishedAt"
                        ) or page_item.get("snippet", {}).get("publishedAt")
                        if not isinstance(raw_published_at, str):
                            break
                        try:
                            page_published_at.append(parse_youtube_datetime(raw_published_at))
                        except ValueError:
                            break
                    if (
                        len(page_published_at) == len(page_items)
                        and max(page_published_at) <= boundary_published_at
                    ):
                        # A confirmed unavailable/private/deleted cursor video can no
                        # longer appear in the public uploads playlist. A complete page
                        # at or before its stored publication time proves that traversal
                        # crossed the missing boundary without skipping newer uploads.
                        boundary_found = True
                        unavailable_boundary_recovered = True
                        break
                next_page_token = playlist_payload.get("nextPageToken")
                more_pages_available = bool(isinstance(next_page_token, str) and next_page_token)
                if not more_pages_available:
                    break
                assert isinstance(next_page_token, str)
                page_token = next_page_token
        if (
            initial_cutoff is not None
            and not cutoff_reached
            and more_pages_available
            and pages_fetched >= MAX_BACKLOG_PAGES
        ):
            raise AppError(
                "youtube_initial_window_too_large",
                "The requested initial collection window exceeded the safe traversal limit. "
                "The channel cursor was not advanced.",
                status_code=503,
                details={
                    "pages_scanned": pages_fetched,
                    "maximum_pages": MAX_BACKLOG_PAGES,
                    "lookback_hours": lookback_hours,
                },
            )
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
                        "liveStreamingDetails(scheduledStartTime,actualStartTime,actualEndTime,"
                        "concurrentViewers),status(uploadStatus,privacyStatus))"
                    ),
                },
                request_metadata={
                    "scope": "video_statistics",
                    "batch_size": len(batch_ids),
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
                            "collector": "YouTubeOfficialProvider/v2",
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
                            "collector": "YouTubeOfficialProvider/v2",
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
            live_broadcast_content = item_snippet.get("liveBroadcastContent")
            duration = parse_duration_seconds(content.get("duration"))
            tags = [str(tag) for tag in item_snippet.get("tags", [])]
            thumbnails = dict(item_snippet.get("thumbnails") or {})
            live_streaming_details = item.get("liveStreamingDetails")
            if not isinstance(live_streaming_details, dict):
                live_streaming_details = {}
            published_at = parse_youtube_datetime(item_snippet["publishedAt"])
            raw_live_broadcast_content = (
                str(live_broadcast_content) if isinstance(live_broadcast_content, str) else None
            )
            live_status, event_state = youtube_source_lifecycle(
                raw_live_broadcast_content, live_streaming_details
            )
            classification = (
                classify_youtube_video(
                    title=str(item_snippet.get("title") or playlist_snippet.get("title") or ""),
                    description=str(item_snippet.get("description") or ""),
                    tags=tags,
                    duration_seconds=duration,
                    published_at=published_at,
                    thumbnails=thumbnails,
                    live_broadcast_content=raw_live_broadcast_content,
                    live_streaming_details=live_streaming_details,
                )
                if self.derived_analytics_approved
                else None
            )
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
                    published_at=published_at,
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
                    tags=tags,
                    category_id=item_snippet.get("categoryId"),
                    thumbnails=thumbnails,
                    video_type=(
                        classification.video_type
                        if classification is not None
                        else VideoType.STANDARD
                    ),
                    event_type_source=(
                        classification.event_type_source
                        if classification is not None
                        else EventTypeSource.UNCONFIRMED
                    ),
                    event_type_review_required=(
                        classification.event_type_review_required
                        if classification is not None
                        else False
                    ),
                    live_status=live_status,
                    event_state=event_state,
                    concurrent_viewer_count=(
                        int(live_streaming_details["concurrentViewers"])
                        if "concurrentViewers" in live_streaming_details
                        else None
                    ),
                    language=item_snippet.get("defaultLanguage"),
                    availability_status=availability_status,
                    raw_audit={
                        "collector": "YouTubeOfficialProvider/v2",
                        "item_etag": item.get("etag"),
                        "provider_status": {
                            "upload_status": item_status.get("uploadStatus"),
                            "privacy_status": item_status.get("privacyStatus"),
                        },
                        "discovery": {
                            "pages_fetched": pages_fetched,
                            "boundary_found": boundary_found,
                            "boundary_recovery": (
                                "confirmed_unavailable_published_at"
                                if unavailable_boundary_recovered
                                else None
                            ),
                            "bounded_page_limit": page_limit,
                            "initial_cutoff": (
                                initial_cutoff.isoformat() if initial_cutoff is not None else None
                            ),
                        },
                        **(
                            {
                                "format_classification": {
                                    "version": VIDEO_FORMAT_CLASSIFICATION_VERSION,
                                    "format": classification.public_format.value,
                                    "video_type": classification.video_type.value,
                                    "live_status": classification.live_status,
                                    "event_state": classification.event_state.value,
                                    "event_type_source": classification.event_type_source.value,
                                    "review_required": classification.event_type_review_required,
                                    "signals": classification.signals,
                                }
                            }
                            if classification is not None
                            else {}
                        ),
                        "youtube_lifecycle": {
                            "live_broadcast_content": raw_live_broadcast_content,
                            **{
                                key: live_streaming_details.get(key)
                                for key in (
                                    "scheduledStartTime",
                                    "actualStartTime",
                                    "actualEndTime",
                                    "concurrentViewers",
                                )
                                if live_streaming_details.get(key) is not None
                            },
                        },
                    },
                    derived_classification_applied=classification is not None,
                )
            )

        high_water_id = pending_high_water_id or first_video_id
        next_cursor = cursor
        if discover_uploads:
            next_cursor = (
                (f"{PENDING_CURSOR_PREFIX}{boundary_video_id}:{high_water_id}:{pages_fetched}")
                if (
                    boundary_video_id
                    and high_water_id
                    and not boundary_found
                    and more_pages_available
                )
                else f"{CURSOR_PREFIX}{high_water_id}"
                if high_water_id
                else cursor
            )
        if channel_item:
            channel_data = ChannelData(
                youtube_channel_id=str(channel_item["id"]),
                name=str(snippet.get("title") or youtube_channel_id),
                uploads_playlist_id=(
                    str(resolved_playlist) if resolved_playlist is not None else None
                ),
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
            )
        else:
            assert channel_context is not None
            channel_data = replace(channel_context, observed_at=now)
        return CollectionBatch(
            provider_name=self.name,
            provenance=self.provenance,
            channel=channel_data,
            videos=videos,
            next_cursor=next_cursor,
            collected_at=now,
            uploads_discovered=discover_uploads,
            channel_statistics_refreshed=refresh_channel_statistics,
            endpoint_usage=dict(self.endpoint_usage),
            quota_consumed=self.quota_consumed,
            collector_version="2.0",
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
        discover_uploads: bool = True,
        refresh_channel_statistics: bool = True,
        channel_context: ChannelData | None = None,
        initial_lookback_hours: int | None = None,
    ) -> CollectionBatch:
        del (
            youtube_channel_id,
            uploads_playlist_id,
            cursor,
            refresh_video_ids,
            discover_uploads,
            refresh_channel_statistics,
            channel_context,
            initial_lookback_hours,
        )
        if not self.configured:
            raise CredentialRequiredError(
                "workspace authorized YouTube Analytics",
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
