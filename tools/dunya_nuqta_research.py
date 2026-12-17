"""Audited Dunya-show proposals from original, retained official API observations.

No model calls, transcripts, labels, ORM/database writes or production rule changes.
Descriptions are matching evidence, never input to the frozen clip/full classifier.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from app.metadata_pilot import MAX_INPUT_BYTES, aware
from app.services.research_dunya_programs import DUNYA_PROGRAMS
from app.services.research_nuqta_sequence import sequence_window
from app.services.research_program_identity import (
    RESEARCH_CHANNEL_IDS,
    research_show_matches,
)
from app.services.research_report_policy import publisher_report_policy
from app.upload_ml.features import normalize

from tools.private_classifier_demo import episode_candidate, group_items, load_intake

PROGRAM = "Nuqta e Nazar"
BOILERPLATE = re.compile(
    r"(?im)^\s*(?:\.{5,}|About\s+(?:the\s+)?Channel\s*:|"
    r"Welcome to the official channel\b|Home to some of the most popular\b|"
    r"Dunya News Live Stream\b|Follow (?:our|us)\b|Dunya\s*\|)"
)


def description_evidence(
    description: str, *, program: str = PROGRAM
) -> dict[str, str | None]:
    """Only the show-specific prefix; never the channel's list of all its shows.

    An exact, substantive episode synopsis is a reproducible metadata fingerprint,
    not an audio fingerprint or proof the video contains the referenced material.
    """
    config = DUNYA_PROGRAMS[program]
    prefix = BOILERPLATE.split(description, maxsplit=1)[0]
    intro = re.search(rf"(?im)^\s*In this episode of\s+{config.show_pattern}\b", prefix)
    marker = (
        "description_show_intro"
        if intro
        else "description_hashtag"
        if re.search(config.hashtag_pattern, prefix)
        else None
    )
    # On the Front uses a generic 'In this episode, ...' paragraph. It can
    # corroborate an already established show, but never establish one itself.
    if program == "On the Front" and not intro:
        intro = re.search(r"(?im)^\s*In this episode\s*[, :]", prefix)
    synopsis = None
    if intro:
        paragraph = re.split(r"\n\s*\n", prefix[intro.start() :].strip(), maxsplit=1)[0]
        words = normalize(paragraph).split()
        # Conservative experiment bounds, not learned/calibrated confidence.
        if len(words) >= 40 and len(set(words)) >= 25:
            synopsis = hashlib.sha256(" ".join(words).encode()).hexdigest()
    return {
        "marker": marker,
        "description_sha256": hashlib.sha256(description.encode()).hexdigest(),
        "synopsis_sha256": synopsis,
        "prefix": prefix,
    }


def load_descriptions(
    intake: Path, report: dict[str, Any], *, channel: str = "Dunya"
) -> dict[str, str]:
    """Match original source records, not new API data joined to old view counts."""
    clean = load_intake(intake, datetime.now(UTC))
    by_id = {r["video_id"]: r for r in clean}
    if len(by_id) != len(report["items"]):
        raise ValueError("Description intake must match the complete original report")
    for row in report["items"]:
        original = by_id.get(row["video_id"])
        if not original or any(row.get(k) != v for k, v in original.items()):
            raise ValueError(
                "Description source differs from original metadata/observation"
            )
    manifest = json.loads((intake / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("format") != "real-report-intake-v2":
        raise ValueError("Paginated original official-API intake required")
    entry = next(c for c in manifest["channels"] if c["channel"] == channel)
    descriptions = {}
    for filename in entry[
        "files"
    ]:  # Paths/ownership/times already checked by load_intake.
        with (intake / filename).open("rb") as stream:
            raw = stream.read(MAX_INPUT_BYTES + 1)
        if len(raw) > MAX_INPUT_BYTES:
            raise ValueError("Description source exceeds the bounded intake size")
        for item in json.loads(raw)["items"]:
            description = item["snippet"].get("description", "")
            if not isinstance(description, str) or len(description) > 5000:
                raise ValueError("Invalid official description metadata")
            descriptions[item["id"]] = description
    return descriptions


def propose_from_descriptions(
    report: dict[str, Any],
    descriptions: dict[str, str],
    *,
    sequence_anchors: list[dict[str, str]] | None = None,
    program: str = PROGRAM,
) -> dict[str, Any]:
    """Caller supplies ONLY source-validated descriptions; predictions stay frozen."""
    config = DUNYA_PROGRAMS[program]
    label, prefix, full_playlist = (
        config.label,
        config.sequence_prefix,
        config.full_playlist,
    )
    if any(
        r.get("description_sha256") and r["program"] == program for r in report["items"]
    ):
        raise ValueError("Rebuild description proposals from the original baseline")
    summaries = report.get("playlist_research", [])
    summary = next(
        (s for s in summaries if s["channel"] == "Dunya" and s["program"] == program),
        None,
    )
    if not summary or full_playlist not in {
        summary["playlist_id"],
        *(p["playlist_id"] for p in summary.get("playlists", [])),
    }:
        raise ValueError(f"{label} needs its verified full-programme playlist first")
    result = copy.deepcopy(report)
    evidence = {}
    counts: Counter[str] = Counter()
    for row in result["items"]:
        if row["channel"] != "Dunya":
            continue
        if row["channel_id"] != RESEARCH_CHANNEL_IDS["Dunya"]:
            raise ValueError("Description evidence cannot cross channel boundaries")
        if row["video_id"] not in descriptions:
            raise ValueError("Missing original Dunya description")
        if row.get("description_show_conflict"):
            continue
        info = description_evidence(descriptions[row["video_id"]], program=program)
        if not info["marker"] and row["program"] != program:
            continue
        if row["program"] not in {None, program} or any(
            re.search(other.hashtag_pattern, str(info["prefix"]))
            for name, other in DUNYA_PROGRAMS.items()
            if name != program
        ):
            row.update(
                episode_date=None,
                episode_method="unresolved",
                description_show_conflict=True,
                program_basis=(
                    f"Conflicting show title/playlist and {label} description; review required"
                ),
            )
            counts["conflicting_show"] += 1
            continue
        counts["description_show_matches"] += bool(info["marker"])
        row.update(
            program=program,
            description_sha256=info["description_sha256"],
            synopsis_sha256=info["synopsis_sha256"],
        )
        if info["marker"]:
            row["program_basis"] += (
                f"; {label}-specific {info['marker']} before channel boilerplate; "
                "show proposal only"
            )
        if re.search(r"(?i)#(?:shorts?|shortvideo|shortsfeed|reels)\b", row["title"]):
            row["description_scope_exclusion"] = "short_form"
        # A political topic can contain an event date (e.g. Kashmir in 1947).
        # Without a show-name heading that date is NOT an episode date.
        if full_playlist not in row.get("playlist_ids", []) and row["episode_date"]:
            if not research_show_matches("Dunya", program, row["title"]):
                row.update(
                    episode_date=None,
                    episode_method="unresolved",
                    date_basis="Topic-title event date is not an explicit show episode heading",
                )
        evidence[row["video_id"]] = info
        # Only full-playlist members get a date from a dated show heading.
        # Historical event dates in the synopsis/hashtags are never parsed.
        if full_playlist in row.get("playlist_ids", []):
            if set(row.get("playlist_kinds", [])) >= {"full", "clips"}:
                row.update(
                    episode_date=None,
                    episode_method="unresolved",
                    playlist_type_conflict=True,
                    date_basis="Conflicting full/clip playlist designations; no episode anchor",
                )
                counts["description_unresolved"] += 1
                continue
            headings = [
                line.strip()
                for line in str(info["prefix"]).splitlines()
                if re.match(rf"^\s*{config.show_pattern}\b", line, re.I)
            ]
            dates = [
                episode_candidate(line, aware(row["published_at"])) for line in headings
            ]
            explicit = {day for day, _ in dates if day}
            if len(explicit) == 1:
                day = next(iter(explicit))
                if row["episode_date"] and row["episode_date"] != day:
                    row.update(
                        episode_date=None,
                        episode_method="unresolved",
                        date_basis="Conflicting title and description show-header dates",
                    )
                elif not row["episode_date"]:
                    row.update(
                        episode_date=day,
                        episode_method="explicit_description",
                        date_basis=(
                            f"Explicit date in the {label} show heading of the original "
                            "description; "
                            "broadcast unverified"
                        ),
                    )
                    counts["description_dates"] += 1
            elif len(explicit) > 1:
                row.update(
                    episode_date=None,
                    episode_method="unresolved",
                    date_basis=f"Conflicting {label} description show-header dates",
                )
    # Check ALL loaded full members, not just today's nearest upload. A reused
    # synopsis or duplicate full upload defeats uniqueness and must abstain.
    anchors: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in result["items"]:
        if (
            row["channel"] == "Dunya"
            and row["program"] == program
            and full_playlist in row.get("playlist_ids", [])
            and not row.get("description_show_conflict")
            and not set(row.get("playlist_kinds", [])) >= {"full", "clips"}
            and row.get("synopsis_sha256")
        ):
            anchors[row["synopsis_sha256"]].append(row)
    for row in result["items"]:
        if row["video_id"] not in evidence or full_playlist in row.get(
            "playlist_ids", []
        ):
            continue
        synopsis = row.get("synopsis_sha256")
        choices = anchors.get(synopsis, []) if synopsis else []
        # User-approved priority: establish the show first, then chronology.
        # An exact synopsis is corroboration, not a prerequisite for this rule.
        previous, following, sequence_reason = sequence_window(
            row["published_at"], sequence_anchors or []
        )
        policy = publisher_report_policy(row) if program == "On the Front" else None
        report_type = (
            policy["classification"] if policy else row["classification"]["prediction"]
        )
        boundary_ids = {a["video_id"] for a in (previous, following) if a}
        blocked_boundary = any(
            r["video_id"] in boundary_ids
            and (
                r["program"] != program
                or r.get("description_show_conflict")
                or set(r.get("playlist_kinds", [])) >= {"full", "clips"}
                or r.get("description_scope_exclusion")
            )
            for r in result["items"]
        )
        can_link = (
            not row.get("description_scope_exclusion")
            and report_type == "clip"
            and not (set(row.get("playlist_kinds", [])) >= {"full", "clips"})
            and not blocked_boundary
        )
        invalid_date = any(
            word in row["date_basis"].lower()
            for word in ("conflicting", "invalid", "ambiguous", "future")
        )
        if previous and following and can_link and not invalid_date:
            check = "unavailable"
            if len(choices) == 1:
                check = (
                    "supported"
                    if choices[0]["video_id"] == previous["video_id"]
                    else "conflict"
                )
            elif len(choices) > 1:
                check = "ambiguous"
            elif synopsis:
                check = "different"
            previous_row = next(
                (r for r in result["items"] if r["video_id"] == previous["video_id"]),
                None,
            )
            date_conflict = bool(
                row["episode_date"] and row["episode_date"] != previous["report_date"]
            ) or bool(
                previous_row
                and previous_row["episode_date"]
                and previous_row["episode_date"] != previous["report_date"]
            )
            if check == "conflict" or date_conflict:
                row.update(
                    episode_date=None,
                    episode_method="unresolved",
                    episode_check="conflict",
                    date_basis="Publication interval conflicts with explicit date or exact "
                    "synopsis evidence; no automatic episode link",
                )
                counts[f"{prefix}_sequence_conflicts"] += 1
                counts["description_unresolved"] += 1
                continue
            row.update(
                episode_date=previous["report_date"],
                episode_method=config.sequence_method,
                anchor_video_id=previous["video_id"],
                next_anchor_video_id=following["video_id"],
                episode_check=check,
                date_basis=(
                    f"Tentative {label} publication-order proposal: show-identified clip published "
                    f"after full {previous['video_id']} and before full {following['video_id']}; "
                    f"assigned {previous['report_date']} from the previous full's PKT upload date. "
                    f"Closed interval within 36h; synopsis check: {check}. "
                    "Late uploads can violate this convention; not verified content membership."
                ),
            )
            counts[f"{prefix}_sequence_proposals"] += 1
            counts[f"{prefix}_sequence_supported"] += check == "supported"
            continue
        reason = "No unique substantive synopsis match to a dated full-programme source"
        if len(choices) == 1 and choices[0]["episode_date"]:
            anchor = choices[0]
            delta = aware(row["published_at"]) - aware(anchor["published_at"])
            if row.get("description_scope_exclusion"):
                reason = "Explicit short-form upload; not a normal programme clip"
            elif not can_link:
                reason = "Upload type or conflicting boundary evidence does not permit a clip link"
            elif row["episode_date"] and row["episode_date"] != anchor["episode_date"]:
                reason = "Title-date evidence conflicts with synopsis anchor; no automatic link"
            elif not -timedelta(hours=6) <= delta <= timedelta(hours=36):
                reason = "Matching synopsis outside the explicit -6/+36 hour experiment bound"
            elif (
                row["episode_date"]
                or row["date_basis"]
                == "No unique explicit title date; publication is not episode date"
            ):
                row.update(
                    episode_date=anchor["episode_date"],
                    episode_method="description_match",
                    anchor_video_id=anchor["video_id"],
                    date_basis="Tentative exact episode-synopsis match "
                    "to full-programme playlist member "
                    f"{anchor['video_id']}; unique in loaded intake, within -6/+36h. "
                    "Not verified content membership; copied descriptions can be wrong.",
                )
                counts["description_episode_proposals"] += 1
                continue
            else:
                reason = (
                    "Invalid/conflicting title-date syntax; no description fallback"
                )
        row["date_basis"] += f"; {reason}. Publication-order check: {sequence_reason}."
        counts["description_unresolved"] += 1
    target = next(
        s
        for s in result["playlist_research"]
        if s["channel"] == "Dunya" and s["program"] == program
    )
    target.update(
        {
            key: counts[key]
            for key in (
                "description_show_matches",
                "description_dates",
                "description_episode_proposals",
                "description_unresolved",
            )
        }
    )
    target.update(
        {
            f"{prefix}_sequence_enabled": bool(sequence_anchors),
            f"{prefix}_sequence_anchors": sequence_anchors or [],
            f"{prefix}_sequence_proposals": counts[f"{prefix}_sequence_proposals"],
            f"{prefix}_sequence_supported": counts[f"{prefix}_sequence_supported"],
            f"{prefix}_sequence_conflicts": counts[f"{prefix}_sequence_conflicts"],
        }
    )
    result["groups"] = group_items(result["items"])
    result["limitations"].append(
        f"Dunya {label} uses show identity then bounded full-to-next-full publication order, "
        "with synopsis corroboration/conflict checks and exact-synopsis fallback. "
        "Sequence dates are provisional; late uploads can be assigned incorrectly. "
        "Generic channel boilerplate does not establish a show. "
        "No content verification or real-data accuracy claim."
    )
    assert [r["classification"] for r in result["items"]] == [
        r["classification"] for r in report["items"]
    ]
    return result


def full_sequence_anchors(
    report: dict[str, Any], sources: list[dict[str, Any]], *, program: str = PROGRAM
) -> list[dict[str, str]]:
    """Reuse verified complete membership, including immediate out-of-week boundaries.

    Boundary metadata is not a new video/statistics observation or model prediction.
    """
    from tools.program_playlist_research import merge_program_evidence

    config = DUNYA_PROGRAMS[program]
    selected = [
        s
        for s in sources
        if s.get("channel") == "Dunya"
        and s.get("program") == program
        and s.get("playlist_id") == config.full_playlist
    ]
    if len(selected) != 1:
        raise ValueError(
            f"Exactly one verified {config.label} full-programme source is required"
        )
    source = merge_program_evidence(selected)
    conflicting_ids: set[str] = set()
    if config.clips_playlist:
        all_evidence = merge_program_evidence(
            [
                s
                for s in sources
                if s.get("channel") == "Dunya" and s.get("program") == program
            ]
        )
        conflicting_ids = {
            m["video_id"]
            for m in all_evidence["members"]
            if set(m["playlist_ids"]) >= {config.full_playlist, config.clips_playlist}
        }
    rows = [r for r in report["items"] if r["channel"] == "Dunya"]
    if not rows:
        raise ValueError("Dunya source observations required")
    by_id = {r["video_id"]: r for r in rows}
    anchors = []
    for member in source["members"]:
        if member["video_id"] in conflicting_ids:
            continue
        if member["video_owner_channel_id"] != RESEARCH_CHANNEL_IDS["Dunya"]:
            continue
        if not member.get("video_published_at"):
            continue
        stamp = aware(member["video_published_at"])
        if stamp > aware(source["observed_at"]):
            continue
        original = by_id.get(member["video_id"])
        if original and aware(original["published_at"]) != stamp:
            raise ValueError(
                "Full boundary publication conflicts with original video observation"
            )
        anchors.append(
            {
                "video_id": member["video_id"],
                "published_at": stamp.isoformat(),
                "report_date": stamp.astimezone(ZoneInfo("Asia/Karachi"))
                .date()
                .isoformat(),
            }
        )
    anchors.sort(key=lambda a: (a["published_at"], a["video_id"]))
    times = [aware(a["published_at"]) for a in anchors]
    first = min(aware(r["published_at"]) for r in rows)
    last = max(aware(r["published_at"]) for r in rows)
    bounded = anchors[
        max(0, bisect_left(times, first) - 1) : bisect_right(times, last) + 1
    ]
    if len(bounded) > 64:
        raise ValueError("Too many full boundaries for the bounded Dunya experiment")
    return bounded


def enrich_descriptions(
    report: dict[str, Any],
    intake: Path,
    *,
    sources: list[dict[str, Any]],
    program: str = PROGRAM,
) -> dict[str, Any]:
    descriptions = load_descriptions(intake, report)
    return propose_from_descriptions(
        report,
        descriptions,
        sequence_anchors=full_sequence_anchors(report, sources, program=program),
        program=program,
    )
