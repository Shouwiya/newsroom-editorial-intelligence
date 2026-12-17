"""Off the Record's isolated, conservative metadata experiment; never production ML."""

from __future__ import annotations

import re
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, Field, model_validator

from app.metadata_pilot import aware
from app.upload_ml.features import normalize

VERSION = "off-record-crosschannel-v1"
ARY = "UCMmpLL2ucRHAXbNHiCPyIyg"
OFF_RECORD = "UCo9zKsIzs0C1ewWnFaYl9hA"
NAMES = {ARY: "ARY News", OFF_RECORD: "OFF THE RECORD - Kashif Abbasi"}
VideoID = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{11}$")]


class SourceVideo(BaseModel):
    video_id: VideoID
    channel_id: Literal["UCMmpLL2ucRHAXbNHiCPyIyg", "UCo9zKsIzs0C1ewWnFaYl9hA"]
    title: str = Field(min_length=1, max_length=500)
    description: str = Field(max_length=5000)
    duration_seconds: int | None = Field(ge=0)
    published_at: AwareDatetime
    observed_at: AwareDatetime
    view_count: int | None = Field(ge=0)
    live_status: Literal["none", "live", "upcoming"]
    premiere_end: AwareDatetime | None = None

    @model_validator(mode="after")
    def chronology(self) -> SourceVideo:
        now = datetime.now(UTC)
        if not now - timedelta(days=30) < self.observed_at <= now:
            raise ValueError("Off the Record source expired or future-dated")
        if self.published_at > self.observed_at or (
            self.premiere_end and not self.published_at <= self.premiere_end <= self.observed_at
        ):
            raise ValueError("Inconsistent source timestamps")
        return self


class SourceChannel(BaseModel):
    channel_id: str
    title: str
    observed_at: AwareDatetime

    @model_validator(mode="after")
    def identity(self) -> SourceChannel:
        if NAMES.get(self.channel_id) != self.title:
            raise ValueError("Unapproved Off the Record uploader")
        if not datetime.now(UTC) - timedelta(days=30) < self.observed_at <= datetime.now(UTC):
            raise ValueError("Uploader identity evidence expired or future-dated")
        return self


class OffRecordSources(BaseModel):
    format: Literal["off-record-crosschannel-v1"]
    api_requests: int = Field(ge=0, le=100)
    channels: list[SourceChannel] = Field(min_length=2, max_length=2)
    videos: list[SourceVideo] = Field(min_length=1, max_length=100)
    sample_date: date

    @model_validator(mode="after")
    def identities(self) -> OffRecordSources:
        if {c.channel_id for c in self.channels} != set(NAMES):
            raise ValueError("Both uploader identities must be verified")
        if len({v.video_id for v in self.videos}) != len(self.videos):
            raise ValueError("Duplicate source video ID")
        full_dates = {show_date(v)[0] for v in self.videos if full_shape(v) and show_date(v)[0]}
        if full_dates and full_dates != {str(self.sample_date)}:
            raise ValueError("Sample label does not match the source programme dates")
        return self


def own_text(video: SourceVideo) -> str:
    return re.split(
        r"(?i)follow the ary news channel|subscribe to our channel|ary news is a leading|"
        r"official facebook|about channel",
        video.description,
        maxsplit=1,
    )[0]


def show_evidence(video: SourceVideo) -> tuple[bool, bool, bool]:
    text = video.title + "\n" + own_text(video)
    proper = bool(re.search(r"\boff[\s_-]+the[\s_-]+record\b|#offtherecord\b", text, re.I))
    typo = bool(re.search(r"#offthereport\b", text, re.I))
    conflict = bool(re.search(r"#thereporters?\b|\bthe reporters\b|\bkhabar.+malick\b", text, re.I))
    return proper, typo, conflict


def show_date(video: SourceVideo) -> tuple[str | None, str, bool]:
    from tools.private_classifier_demo import episode_candidate

    title_has_show = bool(re.search(r"\boff[\s_-]+the[\s_-]+record\b", video.title, re.I))
    title, reason = (
        episode_candidate(video.title, video.published_at)
        if title_has_show
        else (None, "No unique explicit")
    )
    headers = [
        line
        for line in own_text(video).splitlines()
        if re.match(r"(?i)^\s*off[\s_-]+the[\s_-]+record\s*[|:–—-]", line)
    ]
    parsed = [episode_candidate(line, video.published_at) for line in headers]
    dates = {d for d, _ in parsed if d}
    invalid = not title and not reason.startswith("No unique explicit")
    invalid |= any(not d and not r.startswith("No unique explicit") for d, r in parsed)
    if title:
        return title, "explicit_title", invalid or bool(dates - {title})
    if invalid or len(dates) > 1:
        return None, "unresolved", True
    if len(dates) == 1:
        return next(iter(dates)), "off_record_description_header", False
    return None, "unresolved", False


def completed(video: SourceVideo) -> bool:
    words = set(normalize(video.title + " " + own_text(video)).split())
    return bool(
        video.live_status == "none"
        and video.duration_seconds
        and not words & {"short", "shorts", "ytshorts", "reel", "reels", "teaser", "promo"}
    )


def full_shape(video: SourceVideo) -> bool:
    fields = [normalize(p) for p in re.split(r"[|]", video.title) if p.strip()]
    return bool(
        completed(video)
        and len(fields) >= 3
        and fields[0] == "off the record"
        and fields[1] in {"ashfaq ishaq satti", "kashif abbasi"}
        and not set(normalize(video.title).split()) & {"clip", "clips", "highlights", "vlog"}
    )


def derive(items: list[dict[str, Any]], sources: OffRecordSources) -> list[dict[str, Any]]:
    """Dates/types are proposals. No video-ID-specific labels or model-score rewriting."""
    videos = {v.video_id: v for v in sources.videos}
    dates = {v.video_id: show_date(v) for v in sources.videos}
    boundaries = [v for v in sources.videos if v.channel_id == ARY and full_shape(v)]
    mains = [v for v in boundaries if dates[v.video_id][0] and not dates[v.video_id][2]]
    day_counts = Counter(dates[v.video_id][0] for v in mains)
    copies = [
        v
        for v in sources.videos
        if v.channel_id == OFF_RECORD
        and full_shape(v)
        and dates[v.video_id][0]
        and not dates[v.video_id][2]
    ]
    pairs = []
    for main in mains:
        matched = [
            v
            for v in copies
            if dates[v.video_id][0] == dates[main.video_id][0]
            and normalize(v.title) == normalize(main.title)
            and v.duration_seconds == main.duration_seconds
            and (main.premiere_end or main.published_at) < v.published_at
            and v.published_at - main.published_at <= timedelta(hours=36)
        ]
        if len(matched) == 1 and day_counts[dates[main.video_id][0]] == 1:
            pairs.append((main, matched[0]))
    rows = []
    for original in items:
        video = videos.get(original["video_id"])
        if not video:
            if original.get("off_record_version"):
                raise ValueError("Off the Record row lacks original evidence")
            rows.append(original)
            continue
        if original["channel"] != "ARY" or original.get("reporters_version"):
            raise ValueError("Off the Record cannot cross reporting groups/shows")
        for key in ("title", "duration_seconds", "view_count"):
            if original[key] != getattr(video, key):
                raise ValueError("Off the Record row differs from its source observation")
        if (
            aware(original["published_at"]) != video.published_at
            or aware(original["observed_at"]) != video.observed_at
        ):
            raise ValueError("Off the Record source timestamps differ")
        proper, typo, conflict = show_evidence(video)
        day, method, date_conflict = dates[video.video_id]
        info: dict[str, Any] = dict(
            version=VERSION,
            publisher_type=None,
            exclude_reason=None,
            canonical_video_id=None,
            mirror_video_id=None,
            preferred_video_id=None,
            paired_clip_id=None,
            status="No unique corroborated episode interval",
            typo_hashtag=typo,
        )
        row = {
            **original,
            "off_record_version": VERSION,
            "source_channel_id": video.channel_id,
            "source_channel_name": NAMES[video.channel_id],
            "program": "Off the Record",
            "program_basis": "Own-video show marker and approved uploader; not topic similarity",
            "episode_date": day,
            "episode_method": method,
            "anchor_video_id": None,
            "next_anchor_video_id": None,
            "date_basis": "Explicit show date" if day else "Episode unresolved; no date carry",
        }
        if conflict or date_conflict or not completed(video):
            info["exclude_reason"] = "Conflicting show/date or unsupported/unfinished format"
            row.update(episode_date=None, episode_method="unresolved")
        elif full_shape(video):
            pair = next(
                (p for p in pairs if video.video_id in {p[0].video_id, p[1].video_id}), None
            )
            if pair:
                info.update(canonical_video_id=pair[0].video_id, mirror_video_id=pair[1].video_id)
                if video.channel_id == ARY:
                    info.update(
                        publisher_type="full_program",
                        preferred_video_id=video.video_id,
                        status="Paired dated full metadata; ARY is preferred, not content-verified",
                    )
                else:
                    info["exclude_reason"] = (
                        "Secondary full copy candidate omitted by ARY source preference"
                    )
            else:
                info["exclude_reason"] = (
                    "Unpaired/duplicate full candidate; independent corroboration missing"
                )
        elif proper or typo:
            windows = [
                (a, m)
                for a, m in pairs
                if a.published_at < video.published_at < m.published_at
                and not any(
                    a.published_at < b.published_at <= video.published_at for b in boundaries
                )
            ]
            if len(windows) == 1:
                main, mirror = windows[0]
                expected = dates[main.video_id][0]
                if day and day != expected:
                    info["exclude_reason"] = (
                        "Explicit clip date conflicts with the publication interval"
                    )
                    row.update(episode_date=None, episode_method="unresolved")
                elif (video.duration_seconds or 0) >= (main.duration_seconds or 0):
                    info["exclude_reason"] = (
                        "Clip candidate is not shorter than its proposed full programme"
                    )
                else:
                    row.update(
                        episode_date=day or expected,
                        episode_method=method if day else "off_record_crosschannel_window",
                        anchor_video_id=main.video_id,
                        next_anchor_video_id=mirror.video_id,
                        date_basis=(
                            "Provisional window after ARY publication/start (not premiere "
                            "end), before matched secondary full; <=36h; content unverified"
                        ),
                    )
                    info.update(canonical_video_id=main.video_id, mirror_video_id=mirror.video_id)
            else:
                info["exclude_reason"] = "No unique closed paired-full interval; review required"
        else:
            info["exclude_reason"] = (
                "Own-video show identity missing; uploader/topic proximity is insufficient"
            )
            row.update(episode_date=None, episode_method="unresolved")
        row["off_record_evidence"] = info
        rows.append(row)
    # Cross-channel clip matches are metadata candidates, not proof of identical media.
    eligible = [
        r
        for r in rows
        if r.get("off_record_evidence")
        and not full_shape(videos[r["video_id"]])
        and not r["off_record_evidence"]["exclude_reason"]
        and r["episode_date"]
    ]
    for row in eligible:
        video = videos[row["video_id"]]
        matches = [
            r
            for r in eligible
            if r["source_channel_id"] != video.channel_id
            and r["episode_date"] == row["episode_date"]
            and normalize(r["title"]) == normalize(row["title"])
            and r["duration_seconds"] == row["duration_seconds"]
        ]
        own_duplicates = [
            r
            for r in eligible
            if r["source_channel_id"] == video.channel_id
            and r["episode_date"] == row["episode_date"]
            and normalize(r["title"]) == normalize(row["title"])
            and r["duration_seconds"] == row["duration_seconds"]
        ]
        info = row["off_record_evidence"]
        if len(matches) == 1 and len(own_duplicates) == 1:
            other = matches[0]
            if all(r["classification"]["prediction"] == "clip" for r in (row, other)):
                preferred = row if video.channel_id == ARY else other
                info.update(
                    paired_clip_id=other["video_id"], preferred_video_id=preferred["video_id"]
                )
                if video.channel_id == ARY:
                    info.update(
                        publisher_type="clip",
                        status=(
                            "Two uploader metadata matches and ML clip agreement; "
                            "provisional episode link"
                        ),
                    )
                else:
                    info["exclude_reason"] = (
                        "Secondary metadata-matched clip omitted by ARY source preference; "
                        "views not combined"
                    )
            else:
                info["exclude_reason"] = (
                    "Frozen model type disagreement/abstention; no automatic clip inclusion"
                )
        else:
            info["exclude_reason"] = (
                "Missing or ambiguous secondary clip corroboration; review required"
            )
    return rows


FIELDS = (
    "off_record_version",
    "source_channel_id",
    "source_channel_name",
    "program",
    "program_basis",
    "episode_date",
    "episode_method",
    "date_basis",
    "anchor_video_id",
    "next_anchor_video_id",
)


def revalidate(items: list[dict[str, Any]], sources: OffRecordSources) -> list[dict[str, Any]]:
    expected = derive(items, sources)
    for saved, actual in zip(items, expected, strict=True):
        if "off_record_evidence" in actual:
            if any(saved.get(key) != actual.get(key) for key in FIELDS):
                raise ValueError("Off the Record decision differs from source evidence")
        elif saved.get("source_channel_id") == OFF_RECORD or saved.get("episode_method") in {
            "off_record_description_header",
            "off_record_crosschannel_window",
        }:
            raise ValueError("Off the Record fields lack source evidence")
    return expected


def report_policy(row: dict[str, Any], basis: str) -> dict[str, Any] | None:
    info = row.get("off_record_evidence") or {}
    if (
        info.get("version") != VERSION
        or info.get("exclude_reason")
        or not info.get("publisher_type")
    ):
        return None
    if basis == "episode" and row.get("episode_date"):
        day, method = row["episode_date"], row["episode_method"]
    elif basis == "publication":
        from zoneinfo import ZoneInfo

        day = aware(row["published_at"]).astimezone(ZoneInfo("Asia/Karachi")).date().isoformat()
        method = "upload_date_pkt"
    else:
        return None
    return dict(
        classification=info["publisher_type"],
        method="off_record_publisher_rule",
        report_date=day,
        date_method=method,
        reason=f"Off the Record research proposal. Actual uploader {row['source_channel_name']}. "
        f"{row['date_basis']}. {info['status']}. Not verified clip content "
        "or measured real-data accuracy.",
    )


def sample_summary(rows: list[dict[str, Any]], sources: OffRecordSources) -> dict[str, Any]:
    included = [
        r
        for r in rows
        if r.get("report_policy")
        and r["episode_date"] == str(sources.sample_date)
        and r["view_count"] is not None
    ]
    return dict(
        sample_date=str(sources.sample_date),
        api_requests=sources.api_requests,
        sample_only=True,
        accuracy=None,
        items=rows,
        included_ids=[r["video_id"] for r in included],
        full_candidates=sum(
            r["report_policy"]["classification"] == "full_program" for r in included
        ),
        clip_candidates=sum(r["report_policy"]["classification"] == "clip" for r in included),
        saved_view_total=sum(r["view_count"] for r in included) if included else None,
        scope="User-supplied example uploads only; not complete day/week coverage. "
        "Separate from the October worksheet. No content verification or measured accuracy.",
    )
