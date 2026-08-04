from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import AvailabilityStatus
from app.metrics import ensure_utc
from app.models import AppSetting, Channel, Organization, Program, ProgramAlias, User, Video
from app.search import normalize_search_text

CANDIDATE_METHOD = "repeated_exact_title_segment_v1"
CANDIDATE_WINDOW_DAYS = 7
CANDIDATE_MIN_OCCURRENCES = 2
CANDIDATE_VIDEO_LIMIT = 2_000
CANDIDATE_RESULT_LIMIT = 20
IGNORED_CANDIDATES_SETTING = "ignored_program_candidates_v1"
_TITLE_SEPARATOR = re.compile(r"\s*(?:\||—|–)\s*|(?<!\d)\s*:\s*(?!\d)")
_URL_MARKER = re.compile(r"https?://|www\.", re.IGNORECASE)
_DATE_MARKER = re.compile(
    r"(?:\b\d{1,2}(?:st|nd|rd|th)?\s+"
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|"
    r"dec(?:ember)?)\s+\d{4}\b)|(?:\b\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b)",
    re.IGNORECASE,
)
_GENERIC_SEGMENTS = {
    "breaking news",
    "headlines",
    "latest news",
    "live",
    "news",
    "news bulletin",
    "news headlines",
    "news update",
    "pakistan news",
    "today news",
}


@dataclass(frozen=True, slots=True)
class ProgramCandidate:
    id: str
    channel_id: str
    channel_name: str
    likely_name: str
    likely_slot: str | None
    occurrence_count: int
    distinct_days: int
    first_seen_at: datetime
    last_seen_at: datetime
    sample_videos: tuple[dict[str, object], ...]

    def public(self) -> dict[str, object]:
        return {
            "id": self.id,
            "channel_id": self.channel_id,
            "channel_name": self.channel_name,
            "likely_name": self.likely_name,
            "likely_slot": self.likely_slot,
            "occurrence_count": self.occurrence_count,
            "distinct_days": self.distinct_days,
            "first_seen_at": self.first_seen_at,
            "last_seen_at": self.last_seen_at,
            "method": CANDIDATE_METHOD,
            "sample_videos": list(self.sample_videos),
        }


def _display_text(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).split()).strip(" -|:—–")


def _segments(title: str, channel: Channel) -> list[tuple[str, str]]:
    seen: set[str] = set()
    results: list[tuple[str, str]] = []
    channel_markers = {
        normalize_search_text(channel.name),
        normalize_search_text(channel.handle or ""),
    }
    for raw_segment in _TITLE_SEPARATOR.split(title):
        display = _display_text(raw_segment)
        normalized = normalize_search_text(display)
        words = normalized.split()
        if (
            not normalized
            or normalized in seen
            or normalized in channel_markers
            or normalized in _GENERIC_SEGMENTS
            or len(normalized) < 4
            or len(display) > 80
            or len(words) > 10
            or normalized.isdecimal()
            or "#" in display
            or _URL_MARKER.search(display)
            or _DATE_MARKER.search(display)
        ):
            continue
        seen.add(normalized)
        results.append((normalized, display))
    return results


def _candidate_id(organization_id: str, channel_id: str, normalized_name: str) -> str:
    source = f"{CANDIDATE_METHOD}|{organization_id}|{channel_id}|{normalized_name}"
    return hashlib.sha256(source.encode("utf-8")).hexdigest()[:32]


def _organization_timezone(db: Session, organization_id: str) -> ZoneInfo:
    timezone_name = (
        db.scalar(select(Organization.timezone).where(Organization.id == organization_id))
        or "Asia/Karachi"
    )
    try:
        return ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        return ZoneInfo("Asia/Karachi")


def _likely_slot(videos: list[Video], timezone: ZoneInfo) -> str | None:
    if not videos:
        return None
    slots: Counter[int] = Counter()
    for video in videos:
        local = ensure_utc(video.published_at).astimezone(timezone)
        rounded_minutes = ((local.hour * 60 + local.minute + 15) // 30 * 30) % (24 * 60)
        slots[rounded_minutes] += 1
    count = max(slots.values())
    if count < 2 or count / len(videos) < 0.4:
        return None
    minute = min(slot for slot, frequency in slots.items() if frequency == count)
    return f"{minute // 60:02d}:{minute % 60:02d}"


def _ignored_ids(db: Session, organization_id: str) -> set[str]:
    value = db.scalar(
        select(AppSetting.value).where(
            AppSetting.organization_id == organization_id,
            AppSetting.key == IGNORED_CANDIDATES_SETTING,
        )
    )
    if not isinstance(value, list):
        return set()
    return {item for item in value if isinstance(item, str)}


def list_program_candidates(
    db: Session,
    *,
    organization_id: str,
    include_ignored: bool = False,
    now: datetime | None = None,
) -> list[ProgramCandidate]:
    observed_at = ensure_utc(now or datetime.now(UTC))
    cutoff = observed_at - timedelta(days=CANDIDATE_WINDOW_DAYS)
    videos = list(
        db.scalars(
            select(Video)
            .join(Channel)
            .where(
                Channel.organization_id == organization_id,
                Video.published_at >= cutoff,
                Video.published_at <= observed_at,
                Video.availability_status == AvailabilityStatus.AVAILABLE,
            )
            .order_by(Video.published_at.desc(), Video.id.desc())
            .limit(CANDIDATE_VIDEO_LIMIT)
        ).all()
    )
    if not videos:
        return []
    channels = {
        channel.id: channel
        for channel in db.scalars(
            select(Channel).where(Channel.organization_id == organization_id)
        ).all()
    }
    existing_rows = db.execute(
        select(
            Program.channel_id, Program.search_name_normalized, ProgramAlias.search_alias_normalized
        )
        .outerjoin(ProgramAlias, ProgramAlias.program_id == Program.id)
        .where(Program.organization_id == organization_id)
    ).all()
    existing: dict[str, set[str]] = defaultdict(set)
    for channel_id, program_name, alias in existing_rows:
        existing[channel_id].add(program_name)
        if alias:
            existing[channel_id].add(alias)

    grouped: dict[tuple[str, str], list[tuple[Video, str]]] = defaultdict(list)
    for video in videos:
        channel = channels.get(video.channel_id)
        if channel is None:
            continue
        for normalized, display in _segments(video.title, channel):
            if normalized not in existing[channel.id]:
                grouped[(channel.id, normalized)].append((video, display))

    timezone = _organization_timezone(db, organization_id)
    ignored = set() if include_ignored else _ignored_ids(db, organization_id)
    candidates: list[ProgramCandidate] = []
    for (channel_id, normalized), records in grouped.items():
        unique_videos = {video.id: (video, display) for video, display in records}
        if len(unique_videos) < CANDIDATE_MIN_OCCURRENCES:
            continue
        ordered = sorted(
            unique_videos.values(), key=lambda item: (item[0].published_at, item[0].id)
        )
        candidate_id = _candidate_id(organization_id, channel_id, normalized)
        if candidate_id in ignored:
            continue
        display_counts = Counter(display for _video, display in ordered)
        likely_name = sorted(
            display_counts,
            key=lambda display: (-display_counts[display], len(display), display.casefold()),
        )[0]
        channel = channels[channel_id]
        samples = tuple(
            {
                "video_id": video.id,
                "youtube_video_id": video.youtube_video_id,
                "title": video.title,
                "published_at": video.published_at,
                "source_url": f"https://www.youtube.com/watch?v={video.youtube_video_id}",
            }
            for video, _display in reversed(ordered[-3:])
        )
        candidates.append(
            ProgramCandidate(
                id=candidate_id,
                channel_id=channel_id,
                channel_name=channel.name,
                likely_name=likely_name,
                likely_slot=_likely_slot([video for video, _display in ordered], timezone),
                occurrence_count=len(ordered),
                distinct_days=len(
                    {
                        ensure_utc(video.published_at).astimezone(timezone).date()
                        for video, _display in ordered
                    }
                ),
                first_seen_at=ensure_utc(ordered[0][0].published_at),
                last_seen_at=ensure_utc(ordered[-1][0].published_at),
                sample_videos=samples,
            )
        )
    return sorted(
        candidates,
        key=lambda candidate: (
            -candidate.occurrence_count,
            candidate.channel_name.casefold(),
            candidate.likely_name.casefold(),
            candidate.id,
        ),
    )[:CANDIDATE_RESULT_LIMIT]


def get_program_candidate(
    db: Session, *, organization_id: str, candidate_id: str
) -> ProgramCandidate | None:
    return next(
        (
            candidate
            for candidate in list_program_candidates(
                db,
                organization_id=organization_id,
                include_ignored=True,
            )
            if candidate.id == candidate_id
        ),
        None,
    )


def ignore_program_candidate(
    db: Session, *, actor: User, candidate_id: str
) -> ProgramCandidate | None:
    candidate = get_program_candidate(
        db, organization_id=actor.organization_id, candidate_id=candidate_id
    )
    if candidate is None:
        return None
    row = db.scalar(
        select(AppSetting).where(
            AppSetting.organization_id == actor.organization_id,
            AppSetting.key == IGNORED_CANDIDATES_SETTING,
        )
    )
    ignored = _ignored_ids(db, actor.organization_id)
    ignored.add(candidate_id)
    value = sorted(ignored)[-1_000:]
    if row is None:
        row = AppSetting(
            organization_id=actor.organization_id,
            key=IGNORED_CANDIDATES_SETTING,
            value=value,
            updated_by_id=actor.id,
        )
        db.add(row)
    else:
        row.value = value
        row.updated_by_id = actor.id
    db.flush()
    return candidate
