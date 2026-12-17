"""Collect the user's eight real November examples without changing the October intake."""

from __future__ import annotations

import argparse
import copy
import json
import os
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
from app.config import get_settings
from app.providers.youtube import parse_duration_seconds
from app.services.beta_classifier_review import load_results
from app.services.research_off_record import NAMES, VERSION, OffRecordSources, derive

from tools.collect_research_week import OfficialReader
from tools.private_classifier_demo import build_report, write_report

ROOT = Path(__file__).resolve().parents[1]
# Collection selectors from the user's examples, NOT class labels/features or classification rules.
EXAMPLE_IDS = (
    "QSfhMEkWMg8",
    "Bj0TXVIXg2A",
    "IZRq7dqZyvo",
    "-AVf0h7nOaA",
    "qI1Qb9UMFEA",
    "QVEYrLCuVtU",
    "T-yvhe_lf1M",
    "kEpvEnbAsaA",
)


def collect(
    reader: OfficialReader, identifiers: list[str], sample_date: date
) -> OffRecordSources:
    if not 1 <= len(identifiers) <= 50 or len(set(identifiers)) != len(identifiers):
        raise ValueError("Use at most 50 unique real video IDs")
    before = reader.requests
    channels = reader.get("channels", id=",".join(NAMES), part="snippet")["items"]
    stamp = datetime.now(UTC).isoformat()
    channel_records = [
        {"channel_id": c["id"], "title": c["snippet"]["title"], "observed_at": stamp}
        for c in channels
    ]
    details = reader.get(
        "videos",
        id=",".join(identifiers),
        part="snippet,contentDetails,statistics,liveStreamingDetails",
    )["items"]
    if {v["id"] for v in details} != set(identifiers) or len(details) != len(
        identifiers
    ):
        raise ValueError(
            "Example details missing or duplicated; no complete sample published"
        )
    observed = datetime.now(UTC).isoformat()
    videos = []
    for v in details:
        s = v["snippet"]
        value = v.get("statistics", {}).get("viewCount")
        videos.append(
            {
                "video_id": v["id"],
                "channel_id": s["channelId"],
                "title": s["title"],
                "description": s.get("description", ""),
                "published_at": s["publishedAt"],
                "observed_at": observed,
                "duration_seconds": parse_duration_seconds(
                    v.get("contentDetails", {}).get("duration")
                ),
                "view_count": int(value) if value is not None else None,
                "live_status": s.get("liveBroadcastContent", "none"),
                "premiere_end": v.get("liveStreamingDetails", {}).get("actualEndTime"),
            }
        )
    return OffRecordSources.model_validate(
        {
            "format": VERSION,
            "api_requests": reader.requests - before,
            "sample_date": sample_date,
            "channels": channel_records,
            "videos": videos,
        }
    )


def extend(
    baseline: dict[str, Any], sources: OffRecordSources, classifier: Any
) -> dict[str, Any]:
    if baseline.get("synthetic") is not False or baseline.get("off_record_sources"):
        raise ValueError("Use the unchanged real pre-Off-the-Record baseline")
    if classifier.manifest["model_sha256"] != baseline["model"]["model_sha256"]:
        raise ValueError("Use the same frozen model")
    inputs = [
        {
            "video_id": v.video_id,
            "channel": "ARY",
            "channel_id": v.channel_id,
            "title": v.title,
            "duration_seconds": v.duration_seconds,
            "published_at": v.published_at.isoformat(),
            "observed_at": v.observed_at.isoformat(),
            "view_count": v.view_count,
            "source": "youtube_api",
        }
        for v in sources.videos
    ]
    sample = build_report(inputs, classifier)["items"]
    result = copy.deepcopy(baseline)
    result["off_record_sources"] = sources.model_dump(mode="json")
    result["off_record_sample_items"] = derive(sample, sources)
    # November samples are deliberately not appended to the October rows/groups/date scope.
    if any(
        v.video_id in {r["video_id"] for r in baseline["items"]} for v in sources.videos
    ):
        raise ValueError(
            "This sample must stay separate from the original report scope"
        )
    result["generated_at"] = datetime.now(UTC).isoformat()
    assert (
        result["items"] == baseline["items"] and result["groups"] == baseline["groups"]
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--collect", action="store_true")
    parser.add_argument(
        "--sample-date", type=date.fromisoformat, default=date(2026, 11, 5)
    )
    args = parser.parse_args()
    if (
        args.output.exists()
        or args.output.resolve().parent
        != (ROOT / "data/private-classifier-demo").resolve()
    ):
        raise ValueError("Only a new isolated beta run may be published")
    if args.baseline.is_symlink() or (args.baseline / "predictions.json").is_symlink():
        raise ValueError("Baseline cannot be a symlink")
    baseline = json.loads(
        (args.baseline / "predictions.json").read_text(encoding="utf-8")
    )
    if args.collect:
        if args.evidence.exists():
            raise ValueError("Existing evidence is never overwritten")
        with httpx.Client(timeout=25, follow_redirects=False) as client:
            reader = OfficialReader(
                client, get_settings().youtube_api_key or "", budget=10
            )
            sources = collect(reader, list(EXAMPLE_IDS), args.sample_date)
        args.evidence.mkdir(parents=True, exist_ok=False)
        (args.evidence / "sources.json").write_text(
            sources.model_dump_json(), encoding="utf-8"
        )
    if args.evidence.is_symlink() or (args.evidence / "sources.json").is_symlink():
        raise ValueError("Source file cannot be a symlink")
    sources = OffRecordSources.model_validate_json(
        (args.evidence / "sources.json").read_text(encoding="utf-8")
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
    stage = ROOT / "data/off-record-staging" / uuid4().hex
    run = stage / args.output.name
    write_report(result, run)
    validated = load_results(stage)
    run.rename(args.output.resolve())
    sample = validated["off_record_research"]
    print(
        json.dumps(
            {
                "sample_uploads": len(sample["items"]),
                "clips": sample["clip_candidates"],
                "full": sample["full_candidates"],
                "api_requests": sources.api_requests,
                "original_report_rows_changed": 0,
            }
        )
    )


if __name__ == "__main__":
    main()
