"""Channel-scoped identities for the isolated reference-report experiment only.

These are not production matching rules, training labels or episode assignments.
Canonical names deliberately match the existing reference worksheet.
"""

from __future__ import annotations

import re

from app.services.program_matching import normalize_match_text

RESEARCH_CHANNEL_IDS: dict[str, str] = {
    "GNN": "UC35KuZBNIj4S5Ls0yjY-UHQ",
    "Geo": "UC_vt34wimdCzdkrzVejwX9g",
    "ARY": "UCMmpLL2ucRHAXbNHiCPyIyg",
    "Samaa": "UCJekW1Vj5fCVEGdye_mBN6Q",
    "Dunya": "UCnMBV5Iw4WqKILKue1nP6Hg",
}

# Current workspace-supplied status, not a historical broadcast date or model label.
RESEARCH_PROGRAM_STATUS: dict[tuple[str, str], dict[str, str | None]] = {
    ("Dunya", "Kamran Khan"): {
        "state": "ended",
        "source": "user_reported",
        "reported_on": "2026-11-06",
        "ended_on": None,
    },
}
RESEARCH_SHOW_ALIASES: dict[str, dict[str, tuple[str, ...]]] = {
    "GNN": {
        "Khabar Hai": ("Khabar Hai",),
        "LWDSM": ("Live With Dr Shahid Masood", "Dr Shahid Masood"),
        "News Edge": ("News Edge",),
    },
    "Geo": {
        "Report Card": ("Report Card",),
        "Capital Talk": ("Capital Talk",),
        "Shahzaib Khanzada": (
            "Aaj Shahzeb Khanzada Kay Saath",
            "Aaj Shahzaib Khanzada Kay Saath",
            "Aaj Shahzaib Khanzada Kay Sath",
            "Aaj Shahzeb Khanzada Ke Sath",
            "Aaj Shahzeb Khanzada Kay Sath",
        ),
    },
    "ARY": {
        "The Reporters": ("The Reporters",),
        "Off the Record": ("Off The Record",),
        # 'Khabar' alone also occurs in unrelated headlines/Bakhabar Savera.
        "Khabar": (
            "Khabar Mohammad Malick Kay Saath",
            "Khabar Mohammad Malick Kay Sath",
            "Khabar Muhammad Malick Kay Saath",
            "Khabar Muhammad Malick Ke Saath",
        ),
    },
    "Samaa": {
        "Straight Talk": ("Straight Talk",),
        # A host's name/analysis alone does not establish the TV programme.
        "Nadeem Malik": ("Nadeem Malik Live",),
        "Red Line": ("Red Line With Talat Hussain",),
    },
    "Dunya": {
        "Nuqta e Nazar": (
            "Nuqta e Nazar",
            "Nuqta Nazar",
            "Nukta e Nazar",
            "Nukta Nazar",
            "Nuta e Nazar",
            "Nuta Nazar",
        ),
        "On the Front": ("On the Front",),
        # Retain the alias for historical records; the user marked the show ended.
        "Kamran Khan": ("Kamran Khan",),
    },
}


def research_show_matches(channel: str, program: str, title: str, *, anchor: bool = False) -> bool:
    aliases = RESEARCH_SHOW_ALIASES.get(channel, {}).get(program, ())
    normalized = f" {normalize_match_text(title)} "
    if channel == "Samaa" and program == "Red Line":
        # Accept the observed title suffix/playlist label, not ordinary prose
        # such as 'Government crossed a red line'. Punctuation is meaningful.
        fields = re.split(r"[|\u2013\u2014]", title)
        if any(normalize_match_text(field) == "red line" for field in fields):
            return True
        if re.match(r"^\s*red\s+line\s*(?:-|:)", title, re.IGNORECASE):
            return True
    if anchor and channel == "GNN" and program == "LWDSM":
        aliases = aliases[:1]  # A host alone is not an episode anchor.
    if any(f" {normalize_match_text(alias)} " in normalized for alias in aliases):
        return True
    # Geo's TV excerpts use the host's name instead of the complete show name.
    # Do NOT conflate their vlogs/HD long-form/reels collections with the TV show.
    return (
        not anchor
        and channel == "Geo"
        and program == "Shahzaib Khanzada"
        and " tv clips " in normalized
        and any(f" {name} " in normalized for name in ("shahzeb khanzada", "shahzaib khanzada"))
    )


def research_playlist_kind(title: str) -> str:
    tokens = set(normalize_match_text(title).split())
    kinds = set()
    if tokens & {"short", "shorts", "reel", "reels"}:
        kinds.add("shorts")
    if tokens & {"clip", "clips"}:
        kinds.add("clips")
    if "full" in tokens:
        kinds.add("full")
    return next(iter(kinds)) if len(kinds) == 1 else "mixed"


def research_playlist_month(title: str) -> tuple[int, int] | None:
    """A playlist bucket is a discovery filter, NEVER an upload's episode date."""
    months = {
        "jan": 1,
        "feb": 2,
        "mar": 3,
        "apr": 4,
        "may": 5,
        "jun": 6,
        "jul": 7,
        "aug": 8,
        "sep": 9,
        "oct": 10,
        "nov": 11,
        "dec": 12,
    }
    matches = re.findall(
        r"\b(January|February|March|April|May|June|July|August|September|October|November|"
        r"December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\s+(\d{4})\b",
        normalize_match_text(title),
        flags=re.IGNORECASE,
    )
    values = {(int(year), months[month[:3].lower()]) for month, year in matches}
    return next(iter(values)) if len(values) == 1 else None
