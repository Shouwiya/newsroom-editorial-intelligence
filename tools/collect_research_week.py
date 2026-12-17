"""Bounded official-API backfill for local research. No ORM or live database writes.

Uses the uploads-playlist approach in the supplied scraper, with explicit PKT
date bounds, a request budget, per-batch observation times and paginated files.
No search.list, yt-dlp fallback, downloaded footage or historical view invention.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from app.config import get_settings
from app.metadata_pilot import MAX_RESEARCH_VIDEOS, aware, normalize_items
from app.services.beta_program_report import CHANNELS

PKT = ZoneInfo("Asia/Karachi")
MAX_RECORDS = MAX_RESEARCH_VIDEOS
MAX_REQUESTS = 400


class CollectionError(ValueError):
    """Safe public message. Never include request URLs, API keys or raw responses."""


class OfficialReader:
    def __init__(self, client: httpx.Client, key: str, budget: int = MAX_REQUESTS):
        if not key or not 1 <= budget <= MAX_REQUESTS:
            raise CollectionError(
                "An API key and a bounded request budget are required"
            )
        self.client, self.key, self.budget, self.requests = client, key, budget, 0

    def get(self, endpoint: str, **params: Any) -> dict[str, Any]:
        if endpoint not in {"channels", "playlists", "playlistItems", "videos"}:
            raise CollectionError("Unsupported API method")
        if self.requests >= self.budget:
            raise CollectionError(
                "Research request budget reached; no further API calls made"
            )
        self.requests += 1  # Attempts count too; there are no automatic retries.
        try:
            response = self.client.get(
                f"https://www.googleapis.com/youtube/v3/{endpoint}",
                params={**params, "key": self.key},
            )
        except httpx.HTTPError:
            raise CollectionError(
                "YouTube request failed; inspect connectivity privately"
            ) from None
        if response.status_code != 200:
            raise CollectionError(
                f"YouTube {endpoint} returned HTTP {response.status_code}; stopped"
            )
        try:
            payload = response.json()
            if not isinstance(payload, dict) or not isinstance(
                payload.get("items"), list
            ):
                raise TypeError
        except (ValueError, TypeError):
            raise CollectionError("Invalid API response; stopped") from None
        return payload


def bounds(start_day: date, end_day: date) -> tuple[datetime, datetime]:
    if (end_day - start_day).days != 6:
        raise CollectionError("Choose exactly seven inclusive PKT calendar dates")
    start = datetime.combine(start_day, time(), PKT).astimezone(UTC)
    end = datetime.combine(end_day + timedelta(days=1), time(), PKT).astimezone(UTC)
    if end > datetime.now(UTC):
        raise CollectionError("Use completed PKT dates, not a partial current day")
    return start, end


def collect_channel(
    reader: OfficialReader,
    channel_id: str,
    start: datetime,
    end: datetime,
    remaining: int,
) -> dict[str, Any]:
    if not re.fullmatch(r"UC[A-Za-z0-9_-]{22}", channel_id):
        raise CollectionError("Invalid configured channel ID")
    channels = reader.get("channels", id=channel_id, part="snippet,contentDetails")[
        "items"
    ]
    if len(channels) != 1 or channels[0]["id"] != channel_id:
        raise CollectionError("Channel identity could not be confirmed")
    channel = channels[0]
    playlist = channel["contentDetails"]["relatedPlaylists"]["uploads"]
    identifiers: dict[str, str] = {}
    page_token = None
    seen_tokens = set()
    old_pages = 0
    reached_boundary = False
    missing_dates = 0
    while True:
        params = {"playlistId": playlist, "part": "contentDetails", "maxResults": 50}
        if page_token:
            params["pageToken"] = page_token
        payload = reader.get("playlistItems", **params)
        published = []
        for item in payload["items"]:
            detail = item["contentDetails"]
            if not detail.get("videoPublishedAt"):
                missing_dates += 1
                continue
            stamp = aware(detail["videoPublishedAt"])
            published.append(stamp)
            if start <= stamp < end:
                identifiers[detail["videoId"]] = stamp.isoformat()
                if len(identifiers) > remaining:
                    raise CollectionError(
                        "10,000-record research bound reached; no complete-week claim"
                    )
        old_pages = (
            old_pages + 1 if published and all(p < start for p in published) else 0
        )
        page_token = payload.get("nextPageToken")
        if not page_token or old_pages >= 2:
            reached_boundary = True
            break
        if page_token in seen_tokens:
            raise CollectionError(
                "Repeated playlist token; refusing an incomplete scan"
            )
        seen_tokens.add(page_token)
    items, observations = [], {}
    missing_details = []
    ids = list(identifiers)
    for offset in range(0, len(ids), 50):
        batch = ids[offset : offset + 50]
        result = reader.get(
            "videos", id=",".join(batch), part="snippet,contentDetails,statistics"
        )
        observed = datetime.now(UTC).isoformat()
        found = set()
        for video in result["items"]:
            identifier = video["id"]
            if identifier not in batch or identifier in found:
                raise CollectionError("Unexpected / duplicate video in API batch")
            found.add(identifier)
            if video["snippet"].get("channelId") != channel_id:
                raise CollectionError("Video belongs to another channel")
            actual_publication = aware(video["snippet"]["publishedAt"])
            if not start <= actual_publication < end:
                missing_details.append(identifier)
                continue
            # Preserve API-shaped records unchanged. Only their observation time is added separately.
            items.append(video)
            observations[identifier] = observed
        missing_details.extend(i for i in batch if i not in found)
    return {
        "channel": channel,
        "items": items,
        "observations": observations,
        "coverage": {
            "scan_reached_boundary": reached_boundary,
            "listed_in_window": len(ids),
            "collected": len(items),
            "unavailable_details": missing_details,
            "playlist_items_without_publication_time": missing_dates,
        },
    }


def run(
    reader: OfficialReader,
    channels_from: Path,
    output: Path,
    start_day: date,
    end_day: date,
) -> dict[str, Any]:
    start, end = bounds(start_day, end_day)
    if output.exists():
        raise CollectionError(
            "Output directory already exists; nothing was overwritten"
        )
    channel_ids = {
        name: json.loads((channels_from / f"{name}.json").read_text(encoding="utf-8"))[
            "channel"
        ]["id"]
        for name in CHANNELS
    }
    if len(set(channel_ids.values())) != 5:
        raise CollectionError("Five distinct reference channels required")
    started = datetime.now(UTC).isoformat()
    staged = []
    total = 0
    for name in CHANNELS:
        print(f"Collecting {name}: {start_day} through {end_day} PKT", flush=True)
        result = collect_channel(
            reader, channel_ids[name], start, end, MAX_RECORDS - total
        )
        total += len(result["items"])
        # Validate every <=500-record chunk before publishing an intake directory.
        files = []
        for offset in range(0, max(1, len(result["items"])), 500):
            chunk = result["items"][offset : offset + 500]
            if not chunk:
                break
            payload = {
                "channel": result["channel"],
                "items": chunk,
                "collection": {
                    "source": "youtube_api",
                    "started_at": started,
                    "completed_at": datetime.now(UTC).isoformat(),
                    "observed_at_by_video": {
                        v["id"]: result["observations"][v["id"]] for v in chunk
                    },
                    "collector": "bounded-official-week-v1",
                },
            }
            normalize_items(
                payload,
                channel=name,
                channel_id=channel_ids[name],
                observed_at=aware(payload["collection"]["completed_at"]),
                source="youtube_api",
                now=datetime.now(UTC),
            )
            files.append((f"{name}-{offset // 500:03d}.json", payload))
        staged.append((name, result, files))
    manifest = {
        "format": "real-report-intake-v2",
        "synthetic": False,
        "source": "youtube_api",
        "window_start": start.isoformat(),
        "window_end": end.isoformat(),
        "start_date": str(start_day),
        "end_date": str(end_day),
        "timezone": "Asia/Karachi",
        "started_at": started,
        "completed_at": datetime.now(UTC).isoformat(),
        "api_requests": reader.requests,
        "total": total,
        "channels": [
            {
                "channel": name,
                "channel_id": result["channel"]["id"],
                "files": [file for file, _ in files],
                **result["coverage"],
            }
            for name, result, files in staged
        ],
        "note": "Public uploads-playlist scan. Unavailable/private/unlisted uploads may be absent. Counts observed now, not historical age-seven-day views.",
    }
    output.mkdir(parents=True, exist_ok=False)
    for _, _, files in staged:
        for filename, payload in files:
            (output / filename).write_text(
                json.dumps(payload, ensure_ascii=False), encoding="utf-8"
            )
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channels-from", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--budget", type=int, default=MAX_REQUESTS)
    args = parser.parse_args()
    try:
        settings = get_settings()
        with httpx.Client(timeout=30, follow_redirects=False) as client:
            reader = OfficialReader(client, settings.youtube_api_key or "", args.budget)
            manifest = run(
                reader, args.channels_from, args.output, args.start, args.end
            )
        print(
            json.dumps(
                {
                    "total": manifest["total"],
                    "api_requests": manifest["api_requests"],
                    "channels": manifest["channels"],
                }
            ),
            flush=True,
        )
    except CollectionError as exc:
        raise SystemExit(str(exc)) from None
    except (OSError, KeyError, ValueError):
        # Never echo provider/transport/config exceptions, which can include credential-bearing URLs.
        raise SystemExit(
            "Backfill stopped. No complete intake was published unless manifest.json exists. Check key restrictions, API quota, date window and output bounds privately."
        ) from None


if __name__ == "__main__":
    main()
