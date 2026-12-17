"""Geo metadata conventions for the isolated research beta, not ML training labels.

Show identity, upload type and episode date remain separate. A copied description
can be wrong. Approved Khanzada long-form uploads may enter the Chunks reporting
bucket, but remain labelled YouTube formats, never confirmed TV excerpts.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

from app.metadata_pilot import aware
from app.services.research_nuqta_sequence import sequence_window
from app.services.research_program_identity import (
    RESEARCH_SHOW_ALIASES,
    research_playlist_kind,
    research_show_matches,
)
from app.services.research_programme_sources import monthly_playlist_candidate, playlist_month
from app.upload_ml.features import normalize

VERSION = "geo-show-header-v1"


def khanzada_long_form_source(source: dict[str, Any]) -> bool:
    """User-approved monthly publisher family; upstream must verify ownership.

    No fixed October/November IDs: an official December collection can use the
    same family. Month identifies a source bucket, never a video's show date.
    """
    title = source.get("title", "")
    month = playlist_month(title)
    candidate = monthly_playlist_candidate(title, "Geo", {month} if month else set())
    return bool(
        source.get("program") == "Shahzaib Khanzada"
        and re.fullmatch(r"PL[A-Za-z0-9_-]+", source.get("playlist_id", ""))
        and candidate
        and candidate["kind"] == "long_form"
        and candidate["program"] == "Shahzaib Khanzada"
    )


BOILERPLATE = re.compile(
    r"(?im)^\s*(?:Geo News is Pakistan|Do not miss an important|The show is based|"
    r"A program that combines|Timings\b|For More Videos|Watch More Videos|"
    r"Watch (?:Geo News Live|Livestream)|Visit our|About (?:the )?Channel)"
)
HASHTAGS = {
    "Report Card": ("reportcard",),
    "Capital Talk": ("capitaltalk", "hamidmircapitaltalk"),
    "Shahzaib Khanzada": ("aajshahzebkhanzadakaysaath", "aajshahzaibkhanzadakaysaath"),
}
MONTH_WORDS = set(
    "january february march april may june july august september october november december "
    "jan feb mar apr jun jul aug sep sept oct nov dec "
    "جنوری فروری مارچ اپریل مئی جون جولائی اگست ستمبر اکتوبر نومبر دسمبر".split()
)


def description_prefix(description: str) -> str:
    if not isinstance(description, str) or len(description) > 5000:
        raise ValueError("Bounded original YouTube description required")
    return BOILERPLATE.split(description, maxsplit=1)[0].strip()


def _shows(text: str) -> set[str]:
    return {
        program
        for program in RESEARCH_SHOW_ALIASES["Geo"]
        if research_show_matches("Geo", program, text, anchor=True)
    }


def _header_show(line: str) -> set[str]:
    value = normalize(line)
    return {
        program
        for program in _shows(line)
        if any(
            value.startswith(normalize(alias)) for alias in RESEARCH_SHOW_ALIASES["Geo"][program]
        )
        or program == "Capital Talk"
        and value.startswith("hamid mir capital talk")
    }


def _date_only(field: str) -> bool:
    words = normalize(field).split()
    return bool(words) and all(
        word in MONTH_WORDS or re.fullmatch(r"\d+(?:st|nd|rd|th)?", word) for word in words
    )


def _title_date(title: str, published: str) -> tuple[str | None, bool]:
    from tools.private_classifier_demo import episode_candidate

    if not _shows(title):
        return None, False  # An unrelated story/event date is not a show date.
    dates = set()
    invalid = False
    for field in title.split("|"):
        if not _header_show(field) and not _date_only(field):
            continue
        day, reason = episode_candidate(field, aware(published))
        if day:
            dates.add(day)
        elif not reason.startswith("No unique explicit"):
            invalid = True
    return (next(iter(dates)) if len(dates) == 1 and not invalid else None), (
        invalid or len(dates) > 1
    )


def geo_metadata(
    row: dict[str, Any],
    prefix: str,
    sources: list[dict[str, Any]],
    *,
    report_card_sequence: bool = False,
    programme_sequence: bool = False,
) -> dict[str, Any]:
    """Reproducible metadata decision, independent of prior proposals/ground truth.

    Sources must be actual official memberships for THIS video, validated by the
    caller. Generic host names, playlist month/order and duration do not supply dates.
    """
    from tools.private_classifier_demo import episode_candidate

    prefix = description_prefix(prefix)
    title_shows = _shows(row["title"])
    headers = [
        line.strip()
        for line in prefix.splitlines()
        if len(line.strip()) <= 400 and _header_show(line)
    ]
    description_shows = set().union(*(_header_show(line) for line in headers))
    description_shows |= {
        program
        for program, tags in HASHTAGS.items()
        if any(re.search(rf"(?i)(?<!\w)#{tag}\b", prefix) for tag in tags)
    }
    playlist_shows = {source["program"] for source in sources}
    own_shows = title_shows | description_shows
    all_shows = own_shows | playlist_shows
    conflict = len(all_shows) > 1
    program = next(iter(all_shows)) if len(all_shows) == 1 else None
    kinds = {research_playlist_kind(source["title"]) for source in sources}
    typed = kinds & {"full", "clips"}
    title_tokens = set(normalize(row["title"]).split())
    source_tokens = set(normalize(" ".join(s["title"] for s in sources)).split())
    short = bool((title_tokens | source_tokens) & {"short", "shorts", "reel", "reels"})
    vlog = bool((title_tokens | source_tokens) & {"vlog", "vlogs"})
    non_programme = vlog or any(
        "long form" in normalize(source["title"]) and not khanzada_long_form_source(source)
        for source in sources
    )
    title_full = bool(
        re.search(r"\bfull\s+(?:program(?:me)?|episode|show)\b", normalize(row["title"]))
    )
    title_clip = bool(title_tokens & {"clip", "clips", "chunk", "chunks"})
    type_conflict = (
        len(typed) > 1 or title_full and "clips" in typed or title_clip and "full" in typed
    )
    long_form = bool(
        row.get("channel") == "Geo"
        and program == "Shahzaib Khanzada"
        and own_shows == {program}
        and any(khanzada_long_form_source(s) for s in sources)
        and "full" not in typed
        and not (title_full or conflict or type_conflict or short)
    )
    # A broad long-form collection can overlap the actual TV full/clip lists.
    # Never turn a supported TV full into a chunk or count overlapping memberships twice.
    content_format = (
        "youtube_exclusive"
        if long_form and vlog
        else "youtube_long_form"
        if long_form and not typed
        else None
    )
    if any(khanzada_long_form_source(s) for s in sources) and not long_form and not typed:
        non_programme = True  # Ambiguous collection member cannot fall through to raw ML totals.
    if long_form:
        non_programme = False  # Included by explicit reporting policy, not TV-excerpt truth.
    published = aware(row["published_at"]).astimezone(ZoneInfo("Asia/Karachi"))
    publisher_playlist_rule = bool(
        (programme_sequence or report_card_sequence and program == "Report Card")
        and program in HASHTAGS
        and typed == {"clips"}
        and any(playlist_month(s["title"]) == (published.year, published.month) for s in sources)
        and not (conflict or type_conflict or short or non_programme)
    )
    # Playlist + independent own-video show evidence supplies a labelled publisher
    # convention, never a model probability. Missing playlists retain ML uncertainty.
    report_type = None
    if content_format:
        report_type = "clip"  # Compatibility bucket for the reference worksheet's Chunks.
    if (
        program
        and (own_shows == {program} or publisher_playlist_rule)
        and not (conflict or type_conflict or short or non_programme)
    ):
        report_type = report_type or (
            "full_program" if typed == {"full"} else "clip" if typed == {"clips"} else None
        )
    title_day, invalid_title = _title_date(row["title"], row["published_at"])
    description_dates = set()
    invalid_description = False
    for header in headers:
        day, reason = episode_candidate(header, aware(row["published_at"]))
        if day:
            description_dates.add(day)
        elif not reason.startswith("No unique explicit"):
            invalid_description = True
    date_conflict = bool(title_day and description_dates - {title_day})
    day, method = None, "unresolved"
    if program and not (conflict or short or non_programme):
        if title_day:
            day, method = title_day, "explicit_title"
        elif not invalid_title and len(description_dates) == 1 and not invalid_description:
            day, method = next(iter(description_dates)), "geo_description_header"
        elif not invalid_title and not invalid_description and not description_dates:
            # Only a supported FULL upload receives the user's publication-date
            # fallback. An undated clip is not silently joined to today's episode.
            if report_type == "full_program":
                day = (
                    aware(row["published_at"])
                    .astimezone(ZoneInfo("Asia/Karachi"))
                    .date()
                    .isoformat()
                )
                method = "geo_publication_fallback"
    evidence = {
        "version": VERSION,
        "headers": headers,
        "title_programs": sorted(title_shows),
        "description_programs": sorted(description_shows),
        "playlist_programs": sorted(playlist_shows),
        "own_show_supported": bool(program and own_shows == {program}),
        "report_show_supported": bool(program and own_shows == {program})
        or publisher_playlist_rule,
        "publisher_playlist_rule": publisher_playlist_rule,
        "report_card_playlist_rule": publisher_playlist_rule and program == "Report Card",
        "full_source_seen": "full" in typed,
        "title_date": title_day,
        "description_dates": sorted(description_dates),
        "invalid_date": invalid_title or invalid_description or len(description_dates) > 1,
        "date_conflict": date_conflict,
        "playlist_check": "conflicting"
        if conflict or type_conflict
        else "supported"
        if sources
        else "missing",
        "publisher_type": report_type,
        "non_programme": non_programme,
        "content_format": content_format,
    }
    date_basis = {
        "explicit_title": "Explicit show-linked title date takes priority; broadcast unverified",
        "geo_description_header": (
            "Explicit Geo show/date header in original description; "
            "copied metadata, not content verification"
        ),
        "geo_publication_fallback": (
            "PKT publication-date fallback for a supported full upload; not verified broadcast date"
        ),
        "unresolved": "No unambiguous show-linked episode date; no upload-order guess",
    }[method]
    if date_conflict:
        date_basis += "; conflicting description date retained; title priority applied"
    if content_format:
        date_basis += "; YouTube long-form show/date reporting context, not TV episode membership"
    return {
        "program": None if conflict else program,
        "program_basis": (
            "Conflicting Geo show evidence; review required"
            if conflict
            else "Geo own-video title/description/playlist show proposal; not verified"
            if program
            else "No explicit Geo reference-show evidence"
        ),
        "episode_date": day,
        "episode_method": method,
        "date_basis": date_basis,
        "description_show_conflict": conflict,
        "description_scope_exclusion": "non_programme"
        if non_programme
        else "short_form"
        if short
        else None,
        "playlist_type_conflict": type_conflict,
        "geo_evidence": evidence,
    }


def _sequence_program(row: dict[str, Any]) -> str | None:
    if not (row.get("geo_sequence") or row.get("geo_report_card_sequence")):
        return None
    program = row.get("program")
    if (
        row.get("channel") != "Geo"
        or program not in HASHTAGS
        or row.get("geo_report_card_sequence")
        and program != "Report Card"
    ):
        raise ValueError("Geo sequence cannot cross show/channel boundaries")
    return str(program)


def link_geo_programmes(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Apply the user-approved playlist -> preceding full -> next full convention.

    Uses actual video publication times, not playlist positions. Closed unique
    intervals <=36h are provisional metadata links, never content verification.
    No open/latest interval is silently assigned to the most recent programme.
    """
    enabled = {r["video_id"]: _sequence_program(r) for r in items}
    anchors = [
        {
            "video_id": r["video_id"],
            "published_at": r["published_at"],
            "report_date": r["episode_date"],
            "program": r["program"],
        }
        for r in items
        if enabled[r["video_id"]]
        and r.get("geo_evidence", {}).get("publisher_type") == "full_program"
        and r["episode_date"]
        and not r.get("description_show_conflict")
        and not r.get("description_scope_exclusion")
        and not r.get("playlist_type_conflict")
    ]
    anchor_ids = {a["video_id"] for a in anchors}
    blocked = [
        r
        for r in items
        if r.get("channel") == "Geo"
        and r.get("geo_evidence", {}).get("full_source_seen")
        and r["video_id"] not in anchor_ids
    ]
    result = []
    for original in items:
        program = enabled[original["video_id"]]
        if not program:
            result.append(original)
            continue
        row = {**original, "geo_evidence": dict(original.get("geo_evidence") or {})}
        info = row["geo_evidence"]
        row.update(anchor_video_id=None, next_anchor_video_id=None)
        if row["episode_date"]:
            info["sequence_status"] = "Explicit/full-upload date retained; no sequence override"
        elif info.get("content_format"):
            info["sequence_status"] = (
                "YouTube-exclusive/long-form upload requires an explicit show date; "
                "no TV upload-order link"
            )
        elif info.get("publisher_type") != "clip" or info.get("invalid_date"):
            info["sequence_status"] = "Upload type/date evidence does not permit a sequence link"
        else:
            previous, following, reason = sequence_window(
                row["published_at"], [a for a in anchors if a["program"] == program]
            )
            if (
                previous
                and following
                and (
                    date.fromisoformat(following["report_date"])
                    - date.fromisoformat(previous["report_date"])
                ).days
                != 1
            ):
                # A short upload interval can still span a missing episode when
                # a channel is catching up. Never bridge that day using an older full.
                previous, following, reason = (
                    None,
                    None,
                    "Non-consecutive programme dates; missing episode boundary; no automatic link",
                )
            if (
                previous
                and following
                and any(
                    aware(previous["published_at"])
                    <= aware(b["published_at"])
                    <= aware(following["published_at"])
                    for b in blocked
                    if program in b.get("geo_evidence", {}).get("playlist_programs", [])
                )
            ):
                previous, following, reason = (
                    None,
                    None,
                    "Conflicting full boundary; no automatic link",
                )
            info["sequence_status"] = reason
            if previous and following:
                row.update(
                    episode_date=previous["report_date"],
                    episode_method="geo_upload_sequence",
                    anchor_video_id=previous["video_id"],
                    next_anchor_video_id=following["video_id"],
                    date_basis=(
                        f"Provisional Geo {program} upload-order convention: official clip "
                        f"playlist member published after full {previous['video_id']} and before "
                        f"full {following['video_id']}; previous full report date "
                        f"{previous['report_date']}. Closed unique interval <=36h. "
                        "Late/reordered uploads can break this rule; content membership unverified."
                    ),
                )
            else:
                row["date_basis"] += f"; {reason}"
        result.append(row)
    return result


def link_report_card(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compatibility entry point for existing Report Card-only saved beta runs."""
    return link_geo_programmes(items)


def geo_report_policy(row: dict[str, Any], basis: str) -> dict[str, Any] | None:
    evidence = row.get("geo_evidence") or {}
    prediction = evidence.get("publisher_type")
    if evidence.get("version") != VERSION or prediction not in {"clip", "full_program"}:
        return None
    if basis == "episode":
        if not row.get("episode_date") or (
            row.get("episode_method") == "geo_publication_fallback" and prediction != "full_program"
        ):
            return None
        day, method = row["episode_date"], row["episode_method"]
    elif basis == "publication":
        day = aware(row["published_at"]).astimezone(ZoneInfo("Asia/Karachi")).date().isoformat()
        method = "upload_date_pkt"
    else:
        return None
    return {
        "classification": prediction,
        "method": "geo_youtube_long_form_rule"
        if evidence.get("content_format")
        else "geo_publisher_playlist_rule",
        "playlist_ids": row.get("playlist_ids", []),
        "report_date": day,
        "date_method": method,
        "reason": (
            (
                "User-approved Khanzada YouTube-exclusive/long-form upload counted in Chunks; "
                "not a confirmed TV programme excerpt. "
                if evidence.get("content_format")
                else f"User-approved Geo {row['program']} monthly clip-playlist convention. "
                if evidence.get("publisher_playlist_rule")
                else "Geo publisher playlist designation cross-checked against own show metadata. "
            )
            + "Not independently verified clip/full content or a model confidence. "
            + f"{row['date_basis']}. Original ML prediction unchanged."
        ),
    }
