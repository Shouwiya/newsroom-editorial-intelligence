"""Bounded official Reporters supplementation; publishes NEW isolated beta runs only."""

from __future__ import annotations

import argparse
import copy
import json
import os
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
from app.config import get_settings
from app.metadata_pilot import aware
from app.providers.youtube import parse_duration_seconds
from app.services.beta_classifier_review import load_results
from app.services.research_reporters import (
    ARY,
    LISTS,
    REPORTERS,
    VERSION,
    ReportersSources,
    derive,
    show_date,
)

from tools.collect_research_week import OfficialReader, bounds
from tools.private_classifier_demo import build_report, group_items, write_report

ROOT = Path(__file__).resolve().parents[1]
PKT = ZoneInfo("Asia/Karachi")


def collect(reader: OfficialReader, start: date, end: date) -> dict[str, Any]:
    bounds(start, end)  # Exactly seven completed PKT calendar dates.
    lower = datetime.combine(start - timedelta(days=2), time(), PKT).astimezone(UTC)
    upper = datetime.combine(end + timedelta(days=3), time(), PKT).astimezone(UTC)
    lists = []
    wanted = set()
    before = reader.requests
    for identifier, owner in LISTS.items():
        entries = reader.get("playlists", id=identifier, part="snippet,contentDetails")[
            "items"
        ]
        if (
            len(entries) != 1
            or entries[0]["id"] != identifier
            or entries[0]["snippet"]["channelId"] != owner
        ):
            raise ValueError("Approved Reporters playlist owner could not be verified")
        first = entries[0]
        members = []
        token = None
        seen = set()
        while True:
            params = {
                "playlistId": identifier,
                "part": "snippet,contentDetails",
                "maxResults": 50,
            }
            if token:
                params["pageToken"] = token
            payload = reader.get("playlistItems", **params)
            for member in payload["items"]:
                detail = member["contentDetails"]
                members.append(detail["videoId"])
                if (
                    member.get("snippet", {}).get("videoOwnerChannelId") == owner
                    and detail.get("videoPublishedAt")
                    and lower <= aware(detail["videoPublishedAt"]) < upper
                ):
                    wanted.add(detail["videoId"])
            if len(members) > 10000:
                raise ValueError("Bounded membership scan exceeded")
            token = payload.get("nextPageToken")
            if not token:
                break
            if token in seen:
                raise ValueError("Repeated playlist token")
            seen.add(token)
        final = reader.get("playlists", id=identifier, part="snippet,contentDetails")[
            "items"
        ]
        if (
            len(final) != 1
            or final[0] != first
            or len(members) != first["contentDetails"]["itemCount"]
        ):
            raise ValueError(
                "Playlist changed during scan; no complete evidence published"
            )
        lists.append(
            {
                "playlist_id": identifier,
                "owner": owner,
                "title": first["snippet"]["title"],
                "observed_at": datetime.now(UTC).isoformat(),
                "complete": True,
                "item_count": len(members),
                "member_ids": members,
            }
        )
    if len(wanted) > 500:
        raise ValueError("Supplement exceeds 500-video bound")
    videos = []
    ids = sorted(wanted)
    for offset in range(0, len(ids), 50):
        batch = ids[offset : offset + 50]
        payload = reader.get(
            "videos",
            id=",".join(batch),
            part="snippet,contentDetails,statistics,liveStreamingDetails",
        )["items"]
        observed = datetime.now(UTC)
        seen = set()
        for video in payload:
            if video["id"] not in batch or video["id"] in seen:
                raise ValueError("Unexpected duplicate detail")
            seen.add(video["id"])
            snippet = video["snippet"]
            if snippet["channelId"] not in {ARY, REPORTERS}:
                raise ValueError("Unexpected video uploader")
            published = aware(snippet["publishedAt"])
            if not lower <= published < upper or published > observed:
                continue
            value = video.get("statistics", {}).get("viewCount")
            videos.append(
                {
                    "video_id": video["id"],
                    "channel_id": snippet["channelId"],
                    "title": snippet["title"],
                    "description": snippet.get("description", ""),
                    "published_at": published.isoformat(),
                    "observed_at": observed.isoformat(),
                    "duration_seconds": parse_duration_seconds(
                        video.get("contentDetails", {}).get("duration")
                    ),
                    "view_count": int(value) if value is not None else None,
                    "live_status": snippet.get("liveBroadcastContent", "none"),
                    "premiere_end": video.get("liveStreamingDetails", {}).get(
                        "actualEndTime"
                    ),
                }
            )
    return ReportersSources.model_validate(
        {
            "format": VERSION,
            "api_requests": reader.requests - before,
            "lists": lists,
            "videos": videos,
        }
    ).model_dump(mode="json")


def extend(
    report: dict[str, Any], sources: ReportersSources, classifier: Any
) -> dict[str, Any]:
    if report.get("reporters_sources") or report.get("synthetic") is not False:
        raise ValueError("Use the original pre-Reporters real beta baseline")
    if classifier.manifest["model_sha256"] != report["model"]["model_sha256"]:
        raise ValueError("Reuse the same frozen model, not a replacement")
    scope = report["collection_scope"]
    start, end = (
        date.fromisoformat(scope["start_date"]),
        date.fromisoformat(scope["end_date"]),
    )
    ids = {r["video_id"] for r in report["items"]}
    added = []
    for v in sources.videos:
        if v.video_id in ids:
            continue
        published = v.published_at.astimezone(PKT).date()
        day, _, _ = show_date(v)
        in_episode = day is not None and str(start) <= day <= str(end)
        in_window = start <= published <= end + timedelta(days=1)
        if not in_episode and (v.channel_id != REPORTERS or not in_window):
            continue
        added.append(
            {
                "video_id": v.video_id,
                "channel": "ARY",
                "channel_id": v.channel_id,
                "title": v.title,
                "published_at": v.published_at.isoformat(),
                "observed_at": v.observed_at.isoformat(),
                "duration_seconds": v.duration_seconds,
                "view_count": v.view_count,
                "source": "youtube_api",
            }
        )
    if len(report["items"]) + len(added) > 10000:
        raise ValueError("Research dataset bound exceeded")
    extra = build_report(added, classifier)["items"] if added else []
    result = copy.deepcopy(report)
    result["items"] = derive(result["items"] + extra, sources)
    result["reporters_sources"] = sources.model_dump(mode="json")
    result["groups"] = group_items(result["items"])
    result["generated_at"] = datetime.now(UTC).isoformat()
    result.setdefault("limitations", []).append(
        "ARY programme-group totals combine approved uploaders, not ARY-main-only performance. Extra source observations include a one-day late-upload margin; original observations and model predictions remain unchanged. Reporters full copies are excluded; timing links are provisional."
    )
    assert [r for r in result["items"] if r["channel"] != "ARY"] == [
        r for r in report["items"] if r["channel"] != "ARY"
    ]
    for previous in report["items"]:
        current = next(
            r for r in result["items"] if r["video_id"] == previous["video_id"]
        )
        assert current["classification"] == previous["classification"]
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--collect", action="store_true")
    args = parser.parse_args()
    if args.baseline.is_symlink() or (args.baseline / "predictions.json").is_symlink():
        raise ValueError("Baseline must be an original local research directory")
    if (
        args.output.exists()
        or args.output.resolve().parent
        != (ROOT / "data/private-classifier-demo").resolve()
    ):
        raise ValueError("Publish only a NEW isolated beta run")
    baseline = json.loads(
        (args.baseline / "predictions.json").read_text(encoding="utf-8")
    )
    if args.collect:
        if args.evidence.exists():
            raise ValueError("Existing source evidence is never overwritten")
        with httpx.Client(timeout=25, follow_redirects=False) as client:
            reader = OfficialReader(
                client, get_settings().youtube_api_key or "", budget=80
            )
            payload = collect(
                reader,
                date.fromisoformat(baseline["collection_scope"]["start_date"]),
                date.fromisoformat(baseline["collection_scope"]["end_date"]),
            )
        args.evidence.mkdir(parents=True, exist_ok=False)
        (args.evidence / "sources.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )
    if args.evidence.is_symlink() or (args.evidence / "sources.json").is_symlink():
        raise ValueError("Source evidence must stay inside its directory")
    sources = ReportersSources.model_validate(
        json.loads((args.evidence / "sources.json").read_text(encoding="utf-8"))
    )
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    from app.services.synthetic_retrieval import LocalBGE
    from app.upload_ml.inference import Classifier

    classifier = Classifier(
        ROOT / "data/ai-website-beta/ml/artifact",
        LocalBGE(ROOT / "data/synthetic-retrieval-model"),
    )
    result = extend(baseline, sources, classifier)
    stage = ROOT / "data/reporters-staging" / uuid4().hex
    run = stage / args.output.name
    write_report(result, run)
    validated = load_results(stage)
    run.rename(args.output.resolve())
    print(
        json.dumps(
            {
                "run": str(args.output),
                "videos": len(validated["items"]),
                "reporters": validated["reporters_research"],
            }
        )
    )


if __name__ == "__main__":
    main()
