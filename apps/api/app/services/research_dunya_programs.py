"""Explicit per-show sources for isolated research, never production/ML labels."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.services.research_program_identity import research_show_matches

NUQTA_FULL_PLAYLIST = "PLaH3tDQQle4s3FRgpDluBkDoi8ZnM3Ve9"
FRONT_FULL_PLAYLIST = "PLaH3tDQQle4tvfUAWO-JmauO_98HatgaF"
FRONT_CLIPS_PLAYLIST = "PLaH3tDQQle4son29_5q4JN5M8niCDct_t"


@dataclass(frozen=True)
class DunyaProgram:
    name: str
    label: str
    full_playlist: str
    clips_playlist: str | None
    show_pattern: str
    hashtag_pattern: str
    sequence_prefix: str
    sequence_method: str


DUNYA_PROGRAMS = {
    "Nuqta e Nazar": DunyaProgram(
        "Nuqta e Nazar",
        "Nuqta",
        NUQTA_FULL_PLAYLIST,
        None,
        r"(?:nuqta|nukta|nuta)[\s-]+(?:e[\s-]+)?nazar",
        r"(?i)(?<!\w)#(?:nuqta|nukta|nuta)(?:e)?nazar\b",
        "nuqta",
        "nuqta_upload_sequence",
    ),
    "On the Front": DunyaProgram(
        "On the Front",
        "On the Front",
        FRONT_FULL_PLAYLIST,
        FRONT_CLIPS_PLAYLIST,
        r"on[\s-]+the[\s-]+front(?:[\s-]+with[\s-]+kamran[\s-]+shahid)?",
        r"(?i)(?<!\w)#on_?the_?front(?:withkamranshahid)?\b",
        "dunya",
        "dunya_upload_sequence",
    ),
}


def front_type_checks(row: dict[str, Any]) -> dict[str, Any]:
    """Display-only indications. They NEVER supply/override a classification."""
    seconds = row.get("duration_seconds")
    title = research_show_matches("Dunya", "On the Front", row["title"])
    sources = set(row.get("playlist_ids", []))
    roles = []
    if FRONT_FULL_PLAYLIST in sources:
        roles.append("full_program")
    if FRONT_CLIPS_PLAYLIST in sources:
        roles.append("clip")
    return {
        "show_title": title,
        "duration_seconds": seconds,
        "duration_reference_seconds": 25 * 60,
        "duration_indication": "unavailable"
        if seconds is None
        else "25_minutes_or_more"
        if seconds >= 25 * 60
        else "under_25_minutes",
        "possible_full_program": bool(title and seconds is not None and seconds >= 25 * 60),
        "publisher_types": roles,
        "automatic_duration_decision": False,
    }
