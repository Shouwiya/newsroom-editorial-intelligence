"""Scoped two-uploader Reporters experiment. Never a production or learned rule."""

from __future__ import annotations

import re
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, Field, model_validator

from app.metadata_pilot import aware
from app.services.research_program_identity import (
    RESEARCH_CHANNEL_IDS,
    RESEARCH_SHOW_ALIASES,
    research_show_matches,
)
from app.upload_ml.features import normalize

VERSION = "reporters-crosschannel-v1"
ARY = RESEARCH_CHANNEL_IDS["ARY"]
REPORTERS = "UC35hopk2N0bfT5e6yr9Em3g"
MAIN_LIST = "PLO3q98-xa4M0"
CLIP_LIST = "PL4xQluBTLP-mLeQgF2TUz3i8tmmh2xT14"
FULL_LIST = "PL4xQluBTLP-n3_mNd0BqDT42mZDRyV9pD"
LISTS = {MAIN_LIST: ARY, CLIP_LIST: REPORTERS, FULL_LIST: REPORTERS}
VideoID = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{11}$")]


class SourceList(BaseModel):
    playlist_id: str
    owner: str
    title: str = Field(max_length=500)
    observed_at: AwareDatetime
    complete: Literal[True]
    item_count: int = Field(ge=0, le=10000)
    member_ids: list[VideoID] = Field(max_length=10000)

    @model_validator(mode="after")
    def scoped(self) -> SourceList:
        if LISTS.get(self.playlist_id) != self.owner or self.item_count != len(self.member_ids):
            raise ValueError("Reporters source ownership/completeness mismatch")
        if "the reporters" not in normalize(self.title):
            raise ValueError("Reporters show-list identity required")
        if self.playlist_id == CLIP_LIST and "clips" not in normalize(self.title).split():
            raise ValueError("Dedicated clip source required")
        if self.playlist_id == FULL_LIST and "full" not in normalize(self.title).split():
            raise ValueError("Dedicated full source required")
        return self


class SourceVideo(BaseModel):
    video_id: VideoID
    channel_id: Literal["UCMmpLL2ucRHAXbNHiCPyIyg", "UC35hopk2N0bfT5e6yr9Em3g"]
    title: str = Field(min_length=1, max_length=500)
    description: str = Field(max_length=5000)
    published_at: AwareDatetime
    observed_at: AwareDatetime
    duration_seconds: int | None = Field(ge=0)
    view_count: int | None = Field(ge=0)
    live_status: Literal["none", "live", "upcoming"]
    premiere_end: AwareDatetime | None = None

    @model_validator(mode="after")
    def chronology(self) -> SourceVideo:
        if (
            self.published_at > self.observed_at
            or self.premiere_end
            and not (self.published_at <= self.premiere_end <= self.observed_at)
        ):
            raise ValueError("Scheduled/inconsistent source times cannot be observed anchors")
        return self


class ReportersSources(BaseModel):
    format: Literal["reporters-crosschannel-v1"]
    api_requests: int = Field(ge=0, le=100)
    lists: list[SourceList] = Field(min_length=3, max_length=3)
    videos: list[SourceVideo] = Field(max_length=500)

    @model_validator(mode="after")
    def identities(self) -> ReportersSources:
        if {s.playlist_id for s in self.lists} != set(LISTS):
            raise ValueError("All three approved Reporters sources are required")
        if len({v.video_id for v in self.videos}) != len(self.videos):
            raise ValueError("Duplicate source video ID")
        now = datetime.now(UTC)
        if any(not now - timedelta(days=30) < s.observed_at <= now for s in self.lists):
            raise ValueError("Reporters playlist evidence expired or future-dated")
        if any(not now - timedelta(days=30) < v.observed_at <= now for v in self.videos):
            raise ValueError("Reporters video evidence expired or future-dated")
        for v in self.videos:
            allowed = [s for s in self.lists if s.owner == v.channel_id]
            if not any(v.video_id in s.member_ids for s in allowed):
                raise ValueError("Video lacks same-owner approved membership")
        return self


def show_date(video: SourceVideo) -> tuple[str | None, str, bool]:
    from tools.private_classifier_demo import episode_candidate

    title_show = bool(re.search(r"\bthe reporters?\b", normalize(video.title)))
    title_day, title_reason = (
        episode_candidate(video.title, video.published_at)
        if title_show
        else (None, "No unique explicit")
    )
    headers = [
        line
        for line in video.description.splitlines()
        if re.match(r"(?i)^\s*the reporters?\s*[|:–—-]", line) and len(line) <= 400
    ]
    parsed = [episode_candidate(line, video.published_at) for line in headers]
    dates = {d for d, _ in parsed if d}
    invalid = not title_reason.startswith("No unique explicit") and not title_day
    invalid |= any(not d and not reason.startswith("No unique explicit") for d, reason in parsed)
    if title_day:
        return title_day, "explicit_title", invalid or bool(dates - {title_day})
    if invalid or len(dates) > 1:
        return None, "unresolved", True
    if len(dates) == 1:
        return next(iter(dates)), "reporters_description_header", False
    return None, "unresolved", False


def completed(video: SourceVideo) -> bool:
    words = set(normalize(video.title).split())
    return bool(
        video.live_status == "none"
        and video.duration_seconds is not None
        and video.duration_seconds > 0
        and not words & {"short", "shorts", "reel", "reels", "teaser"}
    )


def full_candidate(video: SourceVideo) -> bool:
    """Programme playlist plus own show title; duration alone never determines type."""
    words = set(normalize(video.title).split())
    return (
        completed(video)
        and bool(re.search(r"\bthe reporters?\b", normalize(video.title)))
        and not (words & {"clip", "clips", "highlights", "promo", "vlog"})
    )


def derive(items: list[dict[str, Any]], sources: ReportersSources) -> list[dict[str, Any]]:
    """Recompute decisions from original source snapshots, never saved predictions."""
    lists = {s.playlist_id: set(s.member_ids) for s in sources.lists}
    videos = {v.video_id: v for v in sources.videos}
    dates = {v.video_id: show_date(v) for v in sources.videos}
    main_boundaries = [
        v
        for v in sources.videos
        if v.channel_id == ARY and v.video_id in lists[MAIN_LIST] and full_candidate(v)
    ]
    mains = [
        v
        for v in sources.videos
        if v.channel_id == ARY
        and v.video_id in lists[MAIN_LIST]
        and dates[v.video_id][0]
        and not dates[v.video_id][2]
        and full_candidate(v)
    ]
    mirrors = [
        v
        for v in sources.videos
        if v.channel_id == REPORTERS
        and v.video_id in lists[FULL_LIST]
        and v.video_id not in lists[CLIP_LIST]
        and dates[v.video_id][0]
        and not dates[v.video_id][2]
        and full_candidate(v)
    ]
    day_counts = Counter(dates[v.video_id][0] for v in mains)
    pairs = []
    for main in mains:
        matches = [
            m
            for m in mirrors
            if dates[m.video_id][0] == dates[main.video_id][0]
            and normalize(m.title) == normalize(main.title)
            and m.duration_seconds == main.duration_seconds
            and (main.premiere_end or main.published_at) < m.published_at
            and m.published_at - main.published_at <= timedelta(hours=36)
        ]
        if len(matches) == 1 and day_counts[dates[main.video_id][0]] == 1:
            pairs.append((main, matches[0]))
    result = []
    for original in items:
        video = videos.get(original["video_id"])
        if video is None:
            if original.get("reporters_version"):
                raise ValueError("Reporters decision has no original source video")
            result.append(original)
            continue
        if original["channel"] != "ARY":
            raise ValueError("Reporters source cannot change another reporting group")
        if (
            aware(original["published_at"]) != video.published_at
            or original["duration_seconds"] != video.duration_seconds
            or original["title"] != video.title
            and video.channel_id == REPORTERS
            or video.channel_id == REPORTERS
            and aware(original["observed_at"]) != video.observed_at
            or video.channel_id == REPORTERS
            and original["view_count"] != video.view_count
        ):
            raise ValueError("Upload differs from its actual source observation")
        row = dict(original)
        day, method, conflict = dates[video.video_id]
        info = {
            "version": VERSION,
            "metadata_title": video.title,
            "metadata_observed_at": video.observed_at.isoformat(),
            "publisher_type": None,
            "exclude_reason": None,
            "canonical_video_id": None,
            "mirror_video_id": None,
            "date_conflict": conflict,
            "status": "No unique paired publication window; episode unresolved",
        }
        row.update(
            reporters_version=VERSION,
            source_channel_id=video.channel_id,
            source_channel_name="ARY News" if video.channel_id == ARY else "The Reporters",
            program="The Reporters",
            program_basis="Approved ARY/The Reporters source association; actual uploader retained",
            episode_date=day,
            episode_method=method,
            anchor_video_id=None,
            next_anchor_video_id=None,
            date_basis="Explicit show title/description date"
            if day
            else "No unambiguous episode date; no previous-day subtraction",
        )
        if conflict:
            row["date_basis"] += "; conflicting/invalid date evidence retained"
        if conflict:
            info["exclude_reason"] = "Conflicting or invalid explicit show dates; unresolved"
            row.update(episode_date=None, episode_method="unresolved")
        elif any(
            research_show_matches("ARY", p, video.title)
            for p in RESEARCH_SHOW_ALIASES["ARY"]
            if p != "The Reporters"
        ):
            info["exclude_reason"] = (
                "Conflicting programme title; publisher playlist is not sufficient"
            )
            row.update(episode_date=None, episode_method="unresolved")
        elif video.channel_id == ARY:
            pair = next((p for p in pairs if p[0].video_id == video.video_id), None)
            if video in mains and day_counts[day] == 1:
                info.update(
                    publisher_type="full_program",
                    canonical_video_id=video.video_id,
                    mirror_video_id=pair[1].video_id if pair else None,
                    status=(
                        "ARY preferred full; title/date/duration agree with secondary copy, "
                        "not content proof"
                        if pair
                        else "Unique dated ARY programme-list candidate; "
                        "no corroborated secondary copy"
                    ),
                )
            elif day_counts[day] > 1:
                info["exclude_reason"] = (
                    "Multiple ARY full candidates for this date; no canonical full selected"
                )
            else:
                info["exclude_reason"] = "ARY source lacks unambiguous full-programme metadata"
        elif video.video_id in lists[FULL_LIST]:
            info["exclude_reason"] = (
                "Secondary-channel full candidate excluded: ARY is the preferred full source"
            )
            pair = next((p for p in pairs if p[1].video_id == video.video_id), None)
            if pair:
                info.update(canonical_video_id=pair[0].video_id, mirror_video_id=video.video_id)
        elif video.video_id in lists[CLIP_LIST] and completed(video):
            info["publisher_type"] = "clip"
            if not day and not conflict:
                windows = [
                    (a, m)
                    for a, m in pairs
                    if (a.premiere_end or a.published_at) < video.published_at < m.published_at
                    and not any(
                        a.published_at < b.published_at <= video.published_at
                        for b in main_boundaries
                    )
                ]
                if len(windows) == 1:
                    main, mirror = windows[0]
                    row.update(
                        episode_date=dates[main.video_id][0],
                        episode_method="reporters_crosschannel_window",
                        anchor_video_id=main.video_id,
                        next_anchor_video_id=mirror.video_id,
                        date_basis=(
                            "Provisional paired-source window: after ARY availability, before its "
                            "uniquely matched Reporters full copy; <=36h; "
                            "not verified content membership"
                        ),
                    )
                    info.update(
                        canonical_video_id=main.video_id,
                        mirror_video_id=mirror.video_id,
                        status=(
                            "Unique closed ARY-to-Reporters publication window; "
                            "late clips can still be wrong"
                        ),
                    )
        else:
            info["exclude_reason"] = (
                "Unverified format, Shorts or unfinished premiere; no automatic report inclusion"
            )
        row["reporters_evidence"] = info
        result.append(row)
    return result


def report_policy(row: dict[str, Any], basis: str) -> dict[str, Any] | None:
    info = row.get("reporters_evidence") or {}
    kind = info.get("publisher_type")
    if (
        info.get("version") != VERSION
        or info.get("exclude_reason")
        or kind not in {"clip", "full_program"}
    ):
        return None
    if basis == "episode":
        if not row.get("episode_date"):
            return None
        day, method = row["episode_date"], row["episode_method"]
    elif basis == "publication":
        from zoneinfo import ZoneInfo

        day = aware(row["published_at"]).astimezone(ZoneInfo("Asia/Karachi")).date().isoformat()
        method = "upload_date_pkt"
    else:
        return None
    return {
        "classification": kind,
        "method": "reporters_publisher_rule",
        "report_date": day,
        "date_method": method,
        "reason": (
            f"ARY programme reporting group; actual uploader {row['source_channel_name']} "
            f"({row['source_channel_id']}). {row['date_basis']}. {info['status']}. "
            "Publisher convention, not a model confidence; original prediction unchanged."
        ),
    }
