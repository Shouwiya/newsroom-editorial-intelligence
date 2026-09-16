"""Reference-shaped, synthetic-only report experiment. No persistent DB or network access.

The existing program and upload rule evaluators run against disposable in-memory records.
Episode dates are a separate, conservative metadata decision, not an ML prediction.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from hashlib import sha256
from typing import Any

from app.db import Database
from app.enums import Provenance
from app.models import (
    Channel,
    Organization,
    Program,
    ProgramAlias,
    ProgramMatchRule,
    UploadClassificationRule,
    Video,
    VideoProgramMatch,
)
from app.services.program_matching import evaluate_video_match, normalize_match_text
from app.services.upload_classification import evaluate_upload_classification

REPORT_DATE = date(2024, 6, 20)
CHANNELS = ("GNN", "Geo", "ARY", "Samaa", "Dunya")
PROGRAMS = (
    ("7PM", ("Khabar Hai", "Report Card", "The Reporters", "Straight Talk", "Nuqta e Nazar")),
    ("8PM", ("LWDSM", "Capital Talk", "Off the Record", "Nadeem Malik", "On the Front")),
    ("10PM", ("News Edge", "Shahzaib Khanzada", "Khabar", "Red Line", "Kamran Khan")),
)


def episode_date_from_title(title: str) -> tuple[date | None, str]:
    """Supported explicit dates only. Never silently substitute publication date."""
    tokens = re.findall(
        r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}(?:st|nd|rd|th)? "
        r"(?:January|February|March|April|May|June|July|August|September|October|November|December"
        r"|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{4})\b",
        title,
        re.IGNORECASE,
    )
    dates = set()
    for token in tokens:
        cleaned = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", token, flags=re.IGNORECASE)
        parsed = None
        for fmt in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y"):
            try:
                parsed = datetime.strptime(cleaned, fmt).date()
                break
            except ValueError:
                pass
        if parsed is None:
            return None, "Invalid explicit date; review required"
        dates.add(parsed)
    if len(dates) != 1:
        return None, "Missing or conflicting episode dates; publication date is not a substitute"
    return dates.pop(), "Explicit title date (metadata evidence, not verified broadcast content)"


def eligibility(
    title: str, duration: int | None, classification: str, report_date: date = REPORT_DATE
) -> tuple[bool, str]:
    """Demo-only consistency checks; duration can veto, never establish, an upload type."""
    episode_date, reason = episode_date_from_title(title)
    if episode_date != report_date:
        return False, reason if episode_date is None else "Title identifies another episode date"
    if classification not in {"clip", "full_program"}:
        return False, "No unambiguous approved upload-type rule"
    if duration is None or duration <= 0:
        return False, "Duration unavailable; review required"
    # Explicitly fixture-specific plausibility bands, NOT universal broadcast thresholds.
    if classification == "full_program" and not 1200 <= duration <= 7200:
        return False, "Full-program label conflicts with demo duration band; review required"
    if classification == "clip" and duration > 1800:
        return False, "Clip label conflicts with demo duration band; review required"
    return True, reason


@lru_cache(maxsize=1)
def build_beta_program_report() -> dict[str, Any]:
    database = Database("sqlite://")
    try:
        database.create_schema()
        with database.session() as db:
            org = Organization(name="SYNTHETIC reference report", slug="synthetic-report")
            db.add(org)
            db.flush()
            channels = []
            for label in CHANNELS:
                channel = Channel(
                    organization_id=org.id,
                    name=f"SYNTHETIC {label}",
                    youtube_channel_id=f"synthetic-report-{label.lower()}",
                    synthetic=True,
                    provenance=Provenance.DEMO,
                )
                db.add(channel)
                channels.append(channel)
            db.flush()
            slots = []
            for slot_index, (slot, names) in enumerate(PROGRAMS):
                columns = []
                for channel_index, name in enumerate(names):
                    channel = channels[channel_index]
                    program = Program(
                        organization_id=org.id,
                        channel_id=channel.id,
                        canonical_name=name,
                        normalized_name=normalize_match_text(name),
                    )
                    db.add(program)
                    db.flush()
                    db.add(
                        ProgramAlias(
                            program_id=program.id,
                            alias=name,
                            normalized_alias=normalize_match_text(name),
                        )
                    )
                    db.add(
                        ProgramMatchRule(
                            program_id=program.id,
                            rule_type="contains",
                            pattern=name,
                            normalized_pattern=normalize_match_text(name),
                        )
                    )
                    for label, kind in (("Full Program", "full_program"), ("Clip", "clip")):
                        db.add(
                            UploadClassificationRule(
                                program_id=program.id,
                                classification=kind,
                                evidence_type="title_contains",
                                pattern=label,
                                normalized_pattern=normalize_match_text(label),
                            )
                        )
                    db.flush()
                    evidence: list[dict[str, Any]] = []
                    # All metadata and counts below are invented, not historical YouTube data.
                    specifications: list[tuple[str, int | None, int | None, int]] = []
                    if not (slot_index == 0 and channel_index == 3):  # No observations.
                        for clip in range(3 + channel_index % 3):
                            specifications.append(
                                (
                                    f"SYNTHETIC | {name} | Clip {clip + 1} | 20 June 2024",
                                    180 + clip * 91,
                                    1300 + slot_index * 411 + channel_index * 653 + clip * 173,
                                    clip * 15,
                                )
                            )
                        # Dunya 7PM deliberately has clips but no full episode.
                        if not (slot_index == 0 and channel_index == 4):
                            specifications.append(
                                (
                                    f"SYNTHETIC | {name} | Full Program | 20 June 2024",
                                    2400 + channel_index * 75,
                                    8400 + channel_index * 777,
                                    350,
                                )
                            )
                        specifications.append(
                            (
                                f"SYNTHETIC | {name} | Debate highlights",
                                480,
                                900,
                                50,
                            )
                        )
                    if slot_index == 1 and channel_index == 0:
                        specifications.append(
                            (
                                f"SYNTHETIC | {name} | Full Program | 20 June 2024",
                                45,
                                300,
                                60,
                            )
                        )
                    if slot_index == 2 and channel_index == 1:
                        specifications.append(
                            (
                                f"SYNTHETIC | {name} | Clip | 19 June 2024",
                                400,
                                1200,
                                70,
                            )
                        )
                    if slot_index == 2 and channel_index == 2:
                        specifications.append(
                            (
                                f"SYNTHETIC | {name} | Full Program | 20 June 2024 | Reupload",
                                2500,
                                650,
                                360,
                            )
                        )
                    for index, (title, duration, views, delay) in enumerate(specifications):
                        published = datetime(
                            2024, 6, 20, (19, 20, 22)[slot_index] - 5, tzinfo=UTC
                        ) + timedelta(minutes=delay)
                        video = Video(
                            channel_id=channel.id,
                            youtube_video_id=f"fixture-{slot}-{channel_index}-{index}",
                            title=title,
                            duration_seconds=duration,
                            published_at=published,
                            synthetic=True,
                            provenance=Provenance.DEMO,
                            metadata_hash=sha256(
                                f"{title}|{duration}|{published}".encode()
                            ).hexdigest(),
                        )
                        db.add(video)
                        db.flush()
                        match = evaluate_video_match(db, video)
                        db.add(
                            VideoProgramMatch(
                                video_id=video.id,
                                program_id=match.program_id,
                                method=match.method,
                                confidence=match.confidence,
                                evidence=match.evidence,
                                review_status=match.review_status,
                                matched_at=published,
                            )
                        )
                        db.flush()
                        decision = evaluate_upload_classification(db, video)
                        included, reason = eligibility(title, duration, decision.classification)
                        evidence.append(
                            {
                                "id": video.youtube_video_id,
                                "title": title,
                                "synthetic": True,
                                "published_at": published.isoformat(),
                                "duration_seconds": duration,
                                "views": views,
                                "observed_at": "2024-06-21T09:00:00+00:00",
                                "classification": decision.classification,
                                "included": included,
                                "reason": reason,
                                "method": decision.method,
                                "episode_date": str(
                                    episode_date_from_title(title)[0] or "Unresolved"
                                ),
                            }
                        )
                    clips = [
                        row
                        for row in evidence
                        if row["included"] and row["classification"] == "clip"
                    ]
                    full = [
                        row
                        for row in evidence
                        if row["included"] and row["classification"] == "full_program"
                    ]
                    # Multiple full uploads must be reviewed, not arbitrarily summed or selected.
                    if len(full) > 1:
                        for row in full:
                            row["included"] = False
                            row["reason"] = (
                                "Multiple full candidates; choose canonical upload in review"
                            )
                        full = []
                    clip_views = sum(row["views"] for row in clips) if clips else None
                    full_views = full[0]["views"] if full else None
                    columns.append(
                        {
                            "channel": channel.name,
                            "program": name,
                            "clips": clips,
                            "full": full,
                            "review": [row for row in evidence if not row["included"]],
                            "clip_views": clip_views,
                            "full_views": full_views,
                            "total_views": (clip_views or 0) + (full_views or 0)
                            if clips or full
                            else None,
                            "state": "Full + clips observed"
                            if full
                            else (
                                "Clips only; full not observed"
                                if clips
                                else "No included observations"
                            ),
                        }
                    )
                slots.append({"label": slot, "columns": columns})
            return {
                "synthetic": True,
                "version": "reference-report-fixture-v1",
                "report_date": REPORT_DATE.isoformat(),
                "timezone": "Asia/Karachi",
                "observation_cutoff": "2024-06-21T09:00:00+00:00",
                "slots": slots,
            }
    finally:
        database.engine.dispose()
