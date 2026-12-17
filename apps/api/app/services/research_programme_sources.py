"""Monthly show-playlist discovery for the isolated beta, never classification.

The canonical programmes/channel IDs come from the existing research registry.
String similarity proposes sources; sampled video metadata corroborates SHOW
identity only. It never proves that every member is a full broadcast episode.
"""

from __future__ import annotations

import hashlib
import re
from difflib import SequenceMatcher
from typing import Any, Protocol

from app.providers.youtube import parse_duration_seconds
from app.services.program_matching import normalize_match_text
from app.services.research_program_identity import RESEARCH_CHANNEL_IDS, RESEARCH_SHOW_ALIASES

EXCLUDED = {
    "clip",
    "clips",
    "chunk",
    "chunks",
    "short",
    "shorts",
    "reel",
    "reels",
    "vlog",
    "vlogs",
    "teaser",
    "teasers",
    "highlights",
}
MONTHS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "septemeber": 9,
    "septmeber": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "novermber": 11,
    "novemeber": 11,
    "dec": 12,
    "december": 12,
}


class Reader(Protocol):
    requests: int
    budget: int

    def get(self, endpoint: str, **params: Any) -> dict[str, Any]: ...


def playlist_month(title: str) -> tuple[int, int] | None:
    words = normalize_match_text(title).split()
    found = {
        (int(b), MONTHS[a])
        for a, b in zip(words, words[1:], strict=False)
        if a in MONTHS and re.fullmatch(r"20\d{2}", b)
    }
    return next(iter(found)) if len(found) == 1 else None


def show_candidates(text: str, channel: str, *, fuzzy: bool) -> list[str]:
    words = normalize_match_text(text).split()
    result = []
    for show, aliases in RESEARCH_SHOW_ALIASES.get(channel, {}).items():
        for alias in aliases:
            name = normalize_match_text(alias).split()
            windows = [words[i : i + len(name)] for i in range(len(words) - len(name) + 1)]
            if (
                name in windows
                or fuzzy
                and any(
                    SequenceMatcher(None, " ".join(name), " ".join(window)).ratio() >= 0.88
                    for window in windows
                )
            ):
                result.append(show)
                break
    return result


def full_playlist_candidate(
    title: str, channel: str, months: set[tuple[int, int]]
) -> dict[str, Any] | None:
    words = set(normalize_match_text(title).split())
    month = playlist_month(title)
    if (
        "full" not in words
        or words & EXCLUDED
        or "long form" in normalize_match_text(title)
        or month is None
        or month not in months
    ):
        return None
    matches = show_candidates(title, channel, fuzzy=True)
    if len(matches) != 1:
        return None
    return {
        "program": matches[0],
        "kind": "full",
        "year": month[0],
        "month": month[1],
        "match_method": "exact_alias"
        if show_candidates(title, channel, fuzzy=False)
        else "typo_tolerant_candidate",
    }


def monthly_playlist_candidate(
    title: str, channel: str, months: set[tuple[int, int]]
) -> dict[str, Any] | None:
    """Format-specific candidates, not verified video classes or episode dates.

    Host-only collections are accepted solely for the explicitly approved Khanzada
    long-form/vlog family or its TV Clips label, never as full-programme sources.
    """
    if channel != "Geo":
        return None
    value = normalize_match_text(title)
    words = set(value.split())
    month = playlist_month(title)
    if (
        month is None
        or month not in months
        or words
        & {
            "short",
            "shorts",
            "reel",
            "reels",
            "teaser",
            "teasers",
            "highlights",
        }
    ):
        return None
    full, clips = "full" in words, bool(words & {"clip", "clips", "chunk", "chunks"})
    long_form = "long form" in value or bool(words & {"vlog", "vlogs"})
    if sum((full, clips, long_form)) != 1:
        return None  # Mixed/contradictory format labels are not automatically accepted.
    if full:
        return full_playlist_candidate(title, channel, months)
    exact = show_candidates(title, channel, fuzzy=False)
    matches = show_candidates(title, channel, fuzzy=True)
    host = any(f" {name} " in f" {value} " for name in ("shahzeb khanzada", "shahzaib khanzada"))
    if host and (long_form or "tv clips" in value):
        if set(matches) - {"Shahzaib Khanzada"}:
            return None
        matches = exact = ["Shahzaib Khanzada"]
    if len(matches) != 1 or long_form and matches[0] != "Shahzaib Khanzada":
        return None
    return {
        "program": matches[0],
        "kind": "long_form" if long_form else "clips",
        "year": month[0],
        "month": month[1],
        "match_method": "exact_alias" if exact else "typo_tolerant_candidate",
    }


def video_show_evidence(video: dict[str, Any], channel: str, show: str) -> dict[str, Any]:
    snippet = video.get("snippet", {})
    description = snippet.get("description", "")
    if not isinstance(description, str) or len(description) > 5000:
        raise ValueError("Invalid video description")
    # Never use the publisher footer's directory of unrelated shows as evidence.
    prefix = re.split(
        r"(?im)^\s*(?:Geo News is Pakistan|Do not miss|About (?:the )?Channel|"
        r"Timings|Watch |Follow |For More|For more)",
        description,
        maxsplit=1,
    )[0]
    title = snippet.get("title", "")
    title_shows = show_candidates(title, channel, fuzzy=False)
    header_shows = set()
    for line in prefix.splitlines():
        if len(line) <= 500:
            header_shows.update(show_candidates(line, channel, fuzzy=False))
    matches = set(title_shows) | header_shows
    return {
        "video_id": video["id"],
        "title": title,
        "channel_matches": snippet.get("channelId") == RESEARCH_CHANNEL_IDS[channel],
        "show_matches": matches == {show},
        "conflicting_shows": len(matches) > 1,
        "duration_seconds": parse_duration_seconds(video.get("contentDetails", {}).get("duration")),
        "description_sha256": hashlib.sha256(description.encode()).hexdigest(),
    }


def inspect_candidate(
    reader: Reader, candidate: dict[str, Any], channel: str, months: set[tuple[int, int]]
) -> dict[str, Any]:
    """Complete membership scan, at most five deterministic video-detail checks.

    Neither playlist position nor added time supplies an episode date. Duration
    is reported for inspection, never an automatic 25-minute classification rule.
    """
    identifier, show = candidate["playlist_id"], candidate["program"]
    count = candidate["item_count"]
    base = {**candidate, "state": "needs_review", "samples": [], "member_count": 0}
    if count > 5000 or reader.budget - reader.requests < 2 + max(1, (count + 49) // 50):
        return {**base, "reason": "Membership check exceeds the remaining bounded request budget"}
    token = None
    tokens: set[str] = set()
    members: dict[str, str | None] = {}
    entries = 0
    while True:
        params = {"playlistId": identifier, "part": "snippet,contentDetails", "maxResults": 50}
        if token:
            params["pageToken"] = token
        page = reader.get("playlistItems", **params)
        for item in page["items"]:
            entries += 1
            video_id = item.get("contentDetails", {}).get("videoId")
            if video_id and re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
                owner = item.get("snippet", {}).get("videoOwnerChannelId")
                if video_id in members and members[video_id] != owner:
                    raise ValueError("Conflicting member ownership")
                members[video_id] = owner
        if entries > 5000:
            raise ValueError("Membership bound exceeded")
        token = page.get("nextPageToken")
        if not token:
            break
        if token in tokens:
            raise ValueError("Repeated member page token")
        tokens.add(token)
    current = reader.get("playlists", id=identifier, part="snippet,contentDetails")["items"]
    if len(current) != 1:
        raise ValueError("Playlist disappeared")
    details = current[0]
    identity = monthly_playlist_candidate(details["snippet"]["title"], channel, months)
    if (
        details["id"] != identifier
        or details["snippet"]["channelId"] != RESEARCH_CHANNEL_IDS[channel]
        or not identity
        or any(identity[key] != candidate[key] for key in ("program", "kind", "year", "month"))
        or details["contentDetails"]["itemCount"] != count
        or entries != count
    ):
        raise ValueError("Playlist identity/count changed during scan")
    base.update(title=details["snippet"]["title"], member_count=len(members))
    if not members:
        return {**base, "state": "empty", "reason": "Empty playlist; no video evidence yet"}
    if any(owner != RESEARCH_CHANNEL_IDS[channel] for owner in members.values()):
        return {**base, "reason": "Missing or conflicting member-channel evidence"}
    ids = sorted(members)
    selected = sorted({ids[round(i * (len(ids) - 1) / 4)] for i in range(5)})
    samples = reader.get("videos", id=",".join(selected), part="snippet,contentDetails")["items"]
    if {v["id"] for v in samples} != set(selected) or len(samples) != len(selected):
        return {**base, "reason": "Some sampled videos are unavailable; no substitute used"}
    checked = [video_show_evidence(v, channel, show) for v in samples]
    supported = all(v["channel_matches"] and v["show_matches"] for v in checked)
    return {
        **base,
        "samples": checked,
        "state": "supporting" if supported else "needs_review",
        "reason": (
            "Sampled video metadata supports show identity only; "
            "not proof of video type, TV-excerpt membership or episode date"
        )
        if supported
        else "Sampled video metadata does not consistently support the expected show",
    }
