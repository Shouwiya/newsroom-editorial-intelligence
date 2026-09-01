from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import httpx

from app.enums import AvailabilityStatus, VideoType
from app.providers.youtube import YouTubeOfficialProvider, playlist_page_budget
from app.services.quota import QuotaService

from .conftest import AppHarness


def _youtube_time(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def test_official_provider_uses_playlist_and_batched_video_endpoints(
    harness: AppHarness,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/channels"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "UC_OFFICIAL",
                            "etag": "channel-etag",
                            "snippet": {"title": "Official Test Channel"},
                            "contentDetails": {"relatedPlaylists": {"uploads": "UU_UPLOADS"}},
                            "statistics": {
                                "subscriberCount": "1000",
                                "viewCount": "50000",
                                "videoCount": "25",
                            },
                        }
                    ]
                },
            )
        if request.url.path.endswith("/playlistItems"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "etag": "playlist-etag",
                            "snippet": {
                                "title": "Two-minute regular upload",
                                "description": "Not reliably identified as a Short.",
                                "publishedAt": "2026-07-29T06:00:00Z",
                                "thumbnails": {},
                            },
                            "contentDetails": {
                                "videoId": "video-1",
                                "videoPublishedAt": "2026-07-29T06:00:00Z",
                            },
                        }
                    ]
                },
            )
        if request.url.path.endswith("/videos"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "video-1",
                            "etag": "video-etag",
                            "snippet": {
                                "title": "Two-minute regular upload",
                                "description": "Description",
                                "publishedAt": "2026-07-29T06:00:00Z",
                                "categoryId": "25",
                                "liveBroadcastContent": "none",
                                "thumbnails": {},
                            },
                            "contentDetails": {"duration": "PT2M"},
                            "statistics": {"likeCount": "15", "commentCount": "3"},
                            "status": {
                                "uploadStatus": "processed",
                                "privacyStatus": "public",
                            },
                        }
                    ]
                },
            )
        return httpx.Response(404)

    async def run() -> None:
        with harness.session() as session:
            quota = QuotaService(session, harness.settings)
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                provider = YouTubeOfficialProvider(
                    api_key="test-key",
                    quota=quota,
                    client=client,
                    derived_analytics_approved=True,
                )
                batch = await provider.collect(
                    youtube_channel_id="UC_OFFICIAL",
                    uploads_playlist_id=None,
                    cursor=None,
                )
            assert batch.channel.uploads_playlist_id == "UU_UPLOADS"
            assert batch.videos[0].view_count is None
            assert batch.videos[0].video_type == VideoType.STANDARD
            assert batch.endpoint_usage == {
                "channels.list": 1,
                "playlistItems.list": 1,
                "videos.list": 1,
            }
            assert batch.next_cursor == "video:video-1"
            assert "search.list" not in batch.endpoint_usage

    asyncio.run(run())


def test_initial_collection_stops_at_cutoff_and_does_not_fetch_old_details(
    harness: AppHarness,
) -> None:
    now = datetime.now(UTC).replace(microsecond=0)
    requested_page_tokens: list[str | None] = []
    detail_ids: list[str] = []

    def playlist_item(video_id: str, published_at: datetime) -> dict[str, object]:
        published = _youtube_time(published_at)
        return {
            "snippet": {
                "title": video_id,
                "description": "",
                "publishedAt": published,
                "thumbnails": {},
            },
            "contentDetails": {"videoId": video_id, "videoPublishedAt": published},
        }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/channels"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "UC_CUTOFF",
                            "snippet": {"title": "Cutoff channel"},
                            "contentDetails": {"relatedPlaylists": {"uploads": "UU_CUTOFF"}},
                            "statistics": {},
                        }
                    ]
                },
            )
        if request.url.path.endswith("/playlistItems"):
            requested_page_tokens.append(request.url.params.get("pageToken"))
            return httpx.Response(
                200,
                json={
                    "nextPageToken": "must-not-be-requested",
                    "items": [
                        playlist_item("recent-video", now - timedelta(hours=1)),
                        playlist_item("old-video", now - timedelta(hours=25)),
                    ],
                },
            )
        if request.url.path.endswith("/videos"):
            detail_ids.extend(request.url.params["id"].split(","))
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "recent-video",
                            "snippet": {
                                "title": "Recent video",
                                "description": "",
                                "publishedAt": _youtube_time(now - timedelta(hours=1)),
                                "thumbnails": {},
                                "liveBroadcastContent": "none",
                            },
                            "contentDetails": {"duration": "PT2M"},
                            "statistics": {"viewCount": "10"},
                            "status": {"uploadStatus": "processed", "privacyStatus": "public"},
                        }
                    ]
                },
            )
        return httpx.Response(404)

    async def run() -> None:
        with harness.session() as session:
            quota = QuotaService(session, harness.settings)
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                batch = await YouTubeOfficialProvider(
                    api_key="test-key",
                    quota=quota,
                    client=client,
                    initial_lookback_hours=24,
                ).collect(
                    youtube_channel_id="UC_CUTOFF",
                    uploads_playlist_id=None,
                    cursor=None,
                )

        assert requested_page_tokens == [None]
        assert detail_ids == ["recent-video"]
        assert [video.youtube_video_id for video in batch.videos] == ["recent-video"]
        assert batch.next_cursor == "video:recent-video"
        assert batch.videos[0].raw_audit["discovery"]["initial_cutoff"] is not None

    asyncio.run(run())


def test_official_provider_restarts_at_newest_and_walks_to_high_water(
    harness: AppHarness,
) -> None:
    requested_page_tokens: list[str | None] = []

    def playlist_item(video_id: str) -> dict[str, object]:
        return {
            "etag": f"etag-{video_id}",
            "snippet": {
                "title": video_id,
                "description": "",
                "publishedAt": "2026-07-29T06:00:00Z",
                "thumbnails": {},
            },
            "contentDetails": {
                "videoId": video_id,
                "videoPublishedAt": "2026-07-29T06:00:00Z",
            },
        }

    def video_item(video_id: str) -> dict[str, object]:
        return {
            "id": video_id,
            "etag": f"video-{video_id}",
            "snippet": {
                "title": video_id,
                "description": "",
                "publishedAt": "2026-07-29T06:00:00Z",
                "categoryId": "25",
                "liveBroadcastContent": "none",
                "thumbnails": {},
            },
            "contentDetails": {"duration": "PT1M"},
            "statistics": {"viewCount": "10"},
            "status": {"uploadStatus": "processed", "privacyStatus": "public"},
        }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/channels"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "UC_OFFICIAL",
                            "snippet": {"title": "Official Test Channel"},
                            "contentDetails": {"relatedPlaylists": {"uploads": "UU_UPLOADS"}},
                            "statistics": {},
                        }
                    ]
                },
            )
        if request.url.path.endswith("/playlistItems"):
            page_token = request.url.params.get("pageToken")
            requested_page_tokens.append(page_token)
            if page_token is None:
                return httpx.Response(
                    200,
                    json={
                        "nextPageToken": "transient-page-2",
                        "items": [playlist_item("new-video")],
                    },
                )
            return httpx.Response(
                200,
                json={"items": [playlist_item("previous-high-water")]},
            )
        if request.url.path.endswith("/videos"):
            ids = request.url.params["id"].split(",")
            return httpx.Response(200, json={"items": [video_item(item) for item in ids]})
        return httpx.Response(404)

    async def run() -> None:
        with harness.session() as session:
            quota = QuotaService(session, harness.settings)
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                provider = YouTubeOfficialProvider(
                    api_key="test-key",
                    quota=quota,
                    client=client,
                )
                batch = await provider.collect(
                    youtube_channel_id="UC_OFFICIAL",
                    uploads_playlist_id="UU_UPLOADS",
                    cursor="video:previous-high-water",
                    refresh_video_ids=["known-refresh"],
                )

        assert requested_page_tokens == [None, "transient-page-2"]
        assert [video.youtube_video_id for video in batch.videos] == [
            "new-video",
            "previous-high-water",
            "known-refresh",
        ]
        assert batch.next_cursor == "video:new-video"
        assert batch.endpoint_usage["playlistItems.list"] == 2
        assert batch.videos[0].raw_audit["discovery"]["boundary_found"] is True

    asyncio.run(run())


def test_official_provider_uses_a_durable_backlog_cursor_before_advancing(
    harness: AppHarness,
) -> None:
    harness.settings.youtube_daily_quota = 1_000
    pages_by_run: list[int] = []
    current_run_pages = 0

    def playlist_item(video_id: str) -> dict[str, object]:
        return {
            "snippet": {
                "title": video_id,
                "description": "",
                "publishedAt": "2026-07-29T06:00:00Z",
                "thumbnails": {},
            },
            "contentDetails": {
                "videoId": video_id,
                "videoPublishedAt": "2026-07-29T06:00:00Z",
            },
        }

    def video_item(video_id: str) -> dict[str, object]:
        return {
            "id": video_id,
            "snippet": {
                "title": video_id,
                "description": "",
                "publishedAt": "2026-07-29T06:00:00Z",
                "thumbnails": {},
                "liveBroadcastContent": "none",
            },
            "contentDetails": {"duration": "PT1M"},
            "statistics": {"viewCount": "10"},
            "status": {"uploadStatus": "processed", "privacyStatus": "public"},
        }

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal current_run_pages
        if request.url.path.endswith("/channels"):
            if current_run_pages:
                pages_by_run.append(current_run_pages)
                current_run_pages = 0
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "UC_BACKLOG",
                            "snippet": {"title": "Backlog channel"},
                            "contentDetails": {"relatedPlaylists": {"uploads": "UU_BACKLOG"}},
                            "statistics": {},
                        }
                    ]
                },
            )
        if request.url.path.endswith("/playlistItems"):
            current_run_pages += 1
            page_token = request.url.params.get("pageToken")
            page_number = int(page_token.removeprefix("page-")) if page_token else 1
            video_id = "previous-high-water" if page_number == 12 else f"new-{page_number}"
            return httpx.Response(
                200,
                json={
                    "nextPageToken": f"page-{page_number + 1}",
                    "items": [playlist_item(video_id)],
                },
            )
        if request.url.path.endswith("/videos"):
            ids = request.url.params["id"].split(",")
            return httpx.Response(
                200,
                json={"items": [video_item(video_id) for video_id in ids]},
            )
        return httpx.Response(404)

    async def run() -> None:
        with harness.session() as session:
            quota = QuotaService(session, harness.settings)
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                provider = YouTubeOfficialProvider(
                    api_key="test-key",
                    quota=quota,
                    client=client,
                )
                partial = await provider.collect(
                    youtube_channel_id="UC_BACKLOG",
                    uploads_playlist_id="UU_BACKLOG",
                    cursor="video:previous-high-water",
                )
                assert partial.next_cursor == ("pending:previous-high-water:new-1:10")
                assert playlist_page_budget(partial.next_cursor) == 20

                complete = await provider.collect(
                    youtube_channel_id="UC_BACKLOG",
                    uploads_playlist_id="UU_BACKLOG",
                    cursor=partial.next_cursor,
                )
        pages_by_run.append(current_run_pages)
        assert pages_by_run == [10, 12]
        assert complete.next_cursor == "video:new-1"
        assert any(video.youtube_video_id == "previous-high-water" for video in complete.videos)

    asyncio.run(run())


def test_official_provider_recovers_a_confirmed_unavailable_cursor_boundary(
    harness: AppHarness,
) -> None:
    boundary_published_at = datetime(2026, 7, 29, 6, tzinfo=UTC)
    requested_page_tokens: list[str | None] = []

    def playlist_item(video_id: str, published_at: datetime) -> dict[str, object]:
        published = _youtube_time(published_at)
        return {
            "snippet": {
                "title": video_id,
                "description": "",
                "publishedAt": published,
                "thumbnails": {},
            },
            "contentDetails": {"videoId": video_id, "videoPublishedAt": published},
        }

    def video_item(video_id: str, published_at: datetime) -> dict[str, object]:
        return {
            "id": video_id,
            "snippet": {
                "title": video_id,
                "description": "",
                "publishedAt": _youtube_time(published_at),
                "thumbnails": {},
                "liveBroadcastContent": "none",
            },
            "contentDetails": {"duration": "PT1M"},
            "statistics": {"viewCount": "10"},
            "status": {"uploadStatus": "processed", "privacyStatus": "public"},
        }

    published_by_id = {
        "new-upload": boundary_published_at + timedelta(hours=2),
        "older-a": boundary_published_at - timedelta(minutes=1),
        "older-b": boundary_published_at - timedelta(minutes=2),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/channels"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "UC_MISSING_BOUNDARY",
                            "snippet": {"title": "Missing boundary channel"},
                            "contentDetails": {
                                "relatedPlaylists": {"uploads": "UU_MISSING_BOUNDARY"}
                            },
                            "statistics": {},
                        }
                    ]
                },
            )
        if request.url.path.endswith("/playlistItems"):
            page_token = request.url.params.get("pageToken")
            requested_page_tokens.append(page_token)
            if page_token is None:
                return httpx.Response(
                    200,
                    json={
                        "nextPageToken": "page-2",
                        "items": [playlist_item("new-upload", published_by_id["new-upload"])],
                    },
                )
            return httpx.Response(
                200,
                json={
                    "nextPageToken": "page-3-must-not-be-requested",
                    "items": [
                        playlist_item("older-a", published_by_id["older-a"]),
                        playlist_item("older-b", published_by_id["older-b"]),
                    ],
                },
            )
        if request.url.path.endswith("/videos"):
            ids = request.url.params["id"].split(",")
            return httpx.Response(
                200,
                json={
                    "items": [video_item(video_id, published_by_id[video_id]) for video_id in ids]
                },
            )
        return httpx.Response(404)

    async def run() -> None:
        with harness.session() as session:
            quota = QuotaService(session, harness.settings)
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                batch = await YouTubeOfficialProvider(
                    api_key="test-key",
                    quota=quota,
                    client=client,
                ).collect(
                    youtube_channel_id="UC_MISSING_BOUNDARY",
                    uploads_playlist_id="UU_MISSING_BOUNDARY",
                    cursor="pending:deleted-boundary:pending-high-water:40",
                    missing_boundary_published_at=boundary_published_at,
                )

        assert requested_page_tokens == [None, "page-2"]
        assert batch.next_cursor == "video:pending-high-water"
        assert {video.youtube_video_id for video in batch.videos} == {
            "new-upload",
            "older-a",
            "older-b",
        }
        assert all(
            video.raw_audit["discovery"]["boundary_recovery"]
            == "confirmed_unavailable_published_at"
            for video in batch.videos
        )

    asyncio.run(run())


def test_scheduled_refresh_missing_from_official_endpoints_emits_tombstone(
    harness: AppHarness,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/channels"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "UC_MISSING_REFRESH",
                            "snippet": {"title": "Missing refresh channel"},
                            "contentDetails": {
                                "relatedPlaylists": {"uploads": "UU_MISSING_REFRESH"}
                            },
                            "statistics": {},
                        }
                    ]
                },
            )
        if request.url.path.endswith("/playlistItems"):
            return httpx.Response(200, json={"items": []})
        if request.url.path.endswith("/videos"):
            return httpx.Response(200, json={"items": []})
        return httpx.Response(404)

    async def run() -> None:
        with harness.session() as session:
            quota = QuotaService(session, harness.settings)
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                batch = await YouTubeOfficialProvider(
                    api_key="test-key",
                    quota=quota,
                    client=client,
                ).collect(
                    youtube_channel_id="UC_MISSING_REFRESH",
                    uploads_playlist_id="UU_MISSING_REFRESH",
                    cursor="video:known-video",
                    refresh_video_ids=["known-video"],
                )

        assert len(batch.videos) == 1
        missing = batch.videos[0]
        assert missing.youtube_video_id == "known-video"
        assert missing.availability_status == AvailabilityStatus.UNAVAILABLE
        assert "both videos.list" in missing.raw_audit["reason"]

    asyncio.run(run())


def test_official_provider_classifies_completed_livestream_and_preserves_live_details(
    harness: AppHarness,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/channels"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "UC_LIVE",
                            "snippet": {"title": "Live Test Channel"},
                            "contentDetails": {"relatedPlaylists": {"uploads": "UU_LIVE"}},
                            "statistics": {},
                        }
                    ]
                },
            )
        if request.url.path.endswith("/playlistItems"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "snippet": {
                                "title": "Completed bulletin",
                                "description": "",
                                "publishedAt": "2026-07-30T14:00:00Z",
                                "thumbnails": {},
                            },
                            "contentDetails": {
                                "videoId": "completed-live",
                                "videoPublishedAt": "2026-07-30T14:00:00Z",
                            },
                        }
                    ]
                },
            )
        if request.url.path.endswith("/videos"):
            fields = request.url.params.get("fields", "")
            assert "actualStartTime" in fields
            assert "actualEndTime" in fields
            assert "scheduledStartTime" in fields
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "completed-live",
                            "snippet": {
                                "title": "Completed bulletin",
                                "description": "",
                                "publishedAt": "2026-07-30T14:00:00Z",
                                "liveBroadcastContent": "none",
                                "thumbnails": {},
                            },
                            "contentDetails": {"duration": "PT1H"},
                            "statistics": {"viewCount": "5000"},
                            "liveStreamingDetails": {
                                "scheduledStartTime": "2026-07-30T14:00:00Z",
                                "actualStartTime": "2026-07-30T14:02:00Z",
                                "actualEndTime": "2026-07-30T15:01:00Z",
                            },
                            "status": {
                                "uploadStatus": "processed",
                                "privacyStatus": "public",
                            },
                        }
                    ]
                },
            )
        return httpx.Response(404)

    async def run() -> None:
        with harness.session() as session:
            quota = QuotaService(session, harness.settings)
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                provider = YouTubeOfficialProvider(
                    api_key="test-key",
                    quota=quota,
                    client=client,
                    derived_analytics_approved=True,
                )
                batch = await provider.collect(
                    youtube_channel_id="UC_LIVE",
                    uploads_playlist_id=None,
                    cursor=None,
                )

        video = batch.videos[0]
        assert video.video_type == VideoType.LIVE_EVENT_UNCONFIRMED
        assert video.live_status == "completed"
        assert video.event_type_review_required is True
        assert video.raw_audit["format_classification"]["format"] == ("completed_live_event")
        assert video.raw_audit["youtube_lifecycle"]["actualEndTime"] == ("2026-07-30T15:01:00Z")

    asyncio.run(run())
