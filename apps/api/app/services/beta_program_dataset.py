"""Versioned program fixtures persisted ONLY by the isolated beta factory."""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, time, timedelta
from hashlib import sha256
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.enums import Provenance
from app.metrics import ensure_utc
from app.models import (
    Channel,
    Organization,
    Program,
    ProgramAlias,
    ProgramMatchRule,
    ProgramSchedule,
    UploadClassificationRule,
    Video,
    VideoProgramMatch,
    VideoStatisticSnapshot,
    VideoUploadClassification,
)
from app.services.beta_program_report import (
    PROGRAMS,
    build_beta_program_report,
    eligibility,
    episode_date_from_title,
)
from app.services.program_matching import evaluate_video_match, normalize_match_text
from app.services.upload_classification import evaluate_upload_classification

DATASET = "program-behavior-v2"
PKT = ZoneInfo("Asia/Karachi")


def seed_program_dataset(db: Session, organization_id: str, *, now: datetime) -> None:
    """Atomic, additive, once per beta DB. Caller verifies BETA_ONLY marker and owns transaction."""
    channels = list(
        db.scalars(
            select(Channel).where(Channel.organization_id == organization_id).order_by(Channel.name)
        )
    )
    if len(channels) != 5 or any(
        not c.synthetic or c.provenance != Provenance.DEMO for c in channels
    ):
        raise ValueError("Program fixtures require five exclusively synthetic beta channels")
    videos = list(
        db.scalars(select(Video).join(Channel).where(Channel.organization_id == organization_id))
    )
    if any(not v.synthetic or v.provenance != Provenance.DEMO for v in videos):
        raise ValueError("Refusing to seed a workspace containing real videos")
    if any(v.source_audit.get("dataset") == DATASET for v in videos):
        return
    template = build_beta_program_report()
    anchor = now.astimezone(PKT).date() - timedelta(days=1)
    for slot_index, (slot, names) in enumerate(PROGRAMS):
        for channel_index, name in enumerate(names):
            channel = channels[channel_index]
            # Reuse an existing identity if present, never create duplicate program names.
            program = db.scalar(
                select(Program).where(
                    Program.channel_id == channel.id,
                    Program.normalized_name == normalize_match_text(name),
                )
            )
            if program is not None:
                raise ValueError(
                    "Existing program conflicts with beta fixture; no records overwritten"
                )
            program = Program(
                organization_id=organization_id,
                channel_id=channel.id,
                canonical_name=name,
                normalized_name=normalize_match_text(name),
                notes=f"{DATASET}:{slot}",
            )
            db.add(program)
            db.flush()
            db.add(
                ProgramAlias(
                    program_id=program.id, alias=name, normalized_alias=normalize_match_text(name)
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
            db.add(
                ProgramSchedule(
                    program_id=program.id,
                    broadcast_time=time((19, 20, 22)[slot_index]),
                    broadcast_days=[
                        "monday",
                        "tuesday",
                        "wednesday",
                        "thursday",
                        "friday",
                        "saturday",
                        "sunday",
                    ],
                    timezone="Asia/Karachi",
                    notes="Synthetic daily schedule",
                )
            )
            for marker, kind in (("Full Program", "full_program"), ("Clip", "clip")):
                db.add(
                    UploadClassificationRule(
                        program_id=program.id,
                        classification=kind,
                        evidence_type="title_contains",
                        pattern=marker,
                        normalized_pattern=normalize_match_text(marker),
                    )
                )
            db.flush()
            column = template["slots"][slot_index]["columns"][channel_index]
            examples = column["clips"] + column["full"] + column["review"]
            for days_ago in range(7):
                episode = anchor - timedelta(days=days_ago)
                broadcast = datetime.combine(
                    episode, time((19, 20, 22)[slot_index]), PKT
                ).astimezone(UTC)
                for index, example in enumerate(examples):
                    key = f"BETA_PROGRAM_V2_{slot_index}_{channel_index}_{days_ago}_{index}"
                    seed = int(sha256(key.encode()).hexdigest()[:8], 16)
                    # Vary the number of clips by day without deleting any prior fixture rows.
                    if days_ago and example["classification"] == "clip" and seed % 7 == 0:
                        continue
                    title = example["title"].replace("20 June 2024", episode.strftime("%d %B %Y"))
                    title = title.replace(
                        "19 June 2024", (episode - timedelta(days=1)).strftime("%d %B %Y")
                    )
                    delay = (
                        (30 + seed % 230)
                        if example["classification"] == "full_program"
                        else (8 + seed % 440)
                    )
                    published = broadcast + timedelta(minutes=delay)
                    if published > now:
                        continue
                    duration = example["duration_seconds"]
                    if duration and duration > 60:
                        duration += seed % 73
                    curve = ("early_burst", "slow_burn", "late_pickup", "plateau")[seed % 4]
                    video = Video(
                        channel_id=channel.id,
                        youtube_video_id=key,
                        title=title,
                        description="Synthetic program upload. No real footage or transcript.",
                        published_at=published,
                        duration_seconds=duration,
                        synthetic=True,
                        provenance=Provenance.DEMO,
                        metadata_hash=sha256(title.encode()).hexdigest(),
                        first_discovered_at=published + timedelta(minutes=5),
                        source_audit={"dataset": DATASET, "curve": curve, "seed": seed},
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
                    db.add(
                        VideoUploadClassification(
                            video_id=video.id,
                            program_id=decision.program_id,
                            classification=decision.classification,
                            method=decision.method,
                            confidence=decision.confidence,
                            evidence=decision.evidence,
                            review_status=decision.review_status,
                            classified_at=published,
                        )
                    )
                    ceiling = 1500 + seed % 120000
                    for step, minutes in enumerate(
                        (5, 20, 60, 180, 360, 720, 1440, 2880, 4320, 8640)
                    ):
                        observed = published + timedelta(minutes=minutes)
                        if (
                            observed > now
                            or seed % 17 == 0
                            or (seed % 11 == 0 and step in (3, 4, 5))
                        ):
                            continue  # Never backfill a deliberately missing observation.
                        hours = minutes / 60
                        if curve == "early_burst":
                            fraction = 0.85 * (1 - math.exp(-hours / 2)) + 0.15 * (
                                1 - math.exp(-hours / 48)
                            )
                        elif curve == "slow_burn":
                            fraction = 1 - math.exp(-hours / 36)
                        elif curve == "late_pickup":
                            fraction = 0.1 * (1 - math.exp(-hours / 3)) + 0.9 * (
                                1 - math.exp(-max(0, hours - 18) / 12)
                            )
                        else:
                            fraction = min(0.32, 0.32 * (1 - math.exp(-hours / 1.5)))
                        views = int(ceiling * fraction)
                        db.add(
                            VideoStatisticSnapshot(
                                video_id=video.id,
                                observed_at=observed,
                                observation_window_start=observed,
                                view_count=views,
                                like_count=int(views * (0.008 + (seed % 18) / 1000)),
                                comment_count=int(views * (0.0005 + (seed % 9) / 10000)),
                                source=Provenance.DEMO,
                                validity_status="valid",
                            )
                        )
                        video.last_metadata_refresh_at = observed
    db.flush()


def stored_program_report(
    db: Session, organization_id: str, report_date: date | None = None, *, ml_only: bool = False
) -> dict[str, Any]:
    programs = list(
        db.scalars(
            select(Program)
            .join(Channel)
            .where(
                Program.organization_id == organization_id,
                Channel.organization_id == organization_id,
                Channel.synthetic.is_(True),
                Channel.provenance == Provenance.DEMO,
            )
            .options(selectinload(Program.channel))
            .order_by(Channel.name)
        )
    )
    rows = list(
        db.execute(
            select(Video, VideoUploadClassification, Program)
            .join(Channel, Video.channel_id == Channel.id)
            .join(VideoUploadClassification, VideoUploadClassification.video_id == Video.id)
            .join(Program, Program.id == VideoUploadClassification.program_id)
            .where(
                Channel.organization_id == organization_id,
                Program.organization_id == organization_id,
                Program.channel_id == Video.channel_id,
                Video.synthetic.is_(True),
                Video.provenance == Provenance.DEMO,
                Channel.synthetic.is_(True),
                Channel.provenance == Provenance.DEMO,
            )
            .options(selectinload(Video.snapshots))
            .order_by(Video.published_at, Video.id)
        )
    )
    if ml_only:
        rows = [row for row in rows if row[1].method == "ml_metadata_v1"]

    def report_day(video: Video) -> date | None:
        # Missing title dates use a clearly labelled publication-day grouping in ML beta.
        title_date = episode_date_from_title(video.title)[0]
        if title_date is not None and ml_only:
            title_date += timedelta(days=video.source_audit.get("demo_date_shift_days", 0))
        return title_date or (
            ensure_utc(video.published_at).astimezone(PKT).date() if ml_only else None
        )

    dates = sorted(
        {d for v, _, _ in rows if (d := report_day(v)) is not None},
        reverse=True,
    )
    selected_date = report_date or (dates[0] if dates else datetime.now(PKT).date())
    cutoff = min(
        datetime.now(UTC),
        datetime.combine(selected_date + timedelta(days=2), time(), PKT).astimezone(UTC),
    )
    slots = []
    organization = db.get(Organization, organization_id)
    custom = organization.branding.get("beta_report_slots", []) if organization else []
    definitions = [{"label": label} for label, _ in PROGRAMS] + custom
    for definition in definitions:
        label = definition["label"]
        columns = []
        for program in programs:
            configured = definition.get("columns")
            if configured is not None:
                if not any(
                    entry["channel_id"] == program.channel_id
                    and normalize_match_text(entry["program"]) == program.normalized_name
                    for entry in configured
                ):
                    continue
            elif program.notes != f"{DATASET}:{label}":
                continue
            evidence = []
            for video, classification, linked in rows:
                if linked.id != program.id:
                    continue
                episode = report_day(video)
                if episode != selected_date and (
                    episode is not None
                    or ensure_utc(video.published_at).astimezone(PKT).date() != selected_date
                ):
                    continue
                snapshots = sorted(
                    [
                        s
                        for s in video.snapshots
                        if ensure_utc(s.observed_at) <= cutoff
                        and s.source == Provenance.DEMO
                        and s.validity_status == "valid"
                    ],
                    key=lambda s: ensure_utc(s.observed_at),
                )
                latest = snapshots[-1] if snapshots else None
                included, reason = eligibility(
                    video.title,
                    video.duration_seconds,
                    classification.classification,
                    selected_date,
                )
                if ml_only:
                    included = classification.classification in {"clip", "full_program"}
                    reason = (
                        "ML prediction; grouped by title date or publication-day fallback "
                        "(not a verified episode identity)"
                    )
                    if not included:
                        decision = classification.evidence.get("decision_type", "unknown")
                        reason = f"ML {decision}; review required"
                    if classification.evidence.get("program_mapping_ambiguous"):
                        included, reason = (
                            False,
                            "Program mapping ambiguous; separate from ML type prediction",
                        )
                if latest is None or latest.view_count is None:
                    included, reason = False, "No stored view observation before cutoff"
                evidence.append(
                    {
                        "id": video.id,
                        "title": video.title,
                        "synthetic": True,
                        "published_at": ensure_utc(video.published_at).isoformat(),
                        "duration_seconds": video.duration_seconds,
                        "views": latest.view_count if latest else None,
                        "observed_at": ensure_utc(latest.observed_at).isoformat()
                        if latest
                        else None,
                        "classification": classification.classification,
                        "included": included,
                        "reason": reason,
                        "method": classification.method,
                        "confidence": classification.confidence,
                        "prediction_details": classification.evidence if ml_only else None,
                        "episode_date": str(episode or "Unresolved"),
                        "history": [
                            {
                                "observed_at": ensure_utc(s.observed_at).isoformat(),
                                "views": s.view_count,
                            }
                            for s in snapshots
                        ],
                        "curve": video.source_audit.get("curve", "unknown"),
                    }
                )
            # Multiple candidates block a canonical choice even if one has missing views.
            full_candidates = [
                r
                for r in evidence
                if r["classification"] == "full_program"
                and (
                    ml_only
                    or eligibility(
                        r["title"], r["duration_seconds"], "full_program", selected_date
                    )[0]
                )
            ]
            if len(full_candidates) > 1:
                for row in full_candidates:
                    row["included"], row["reason"] = (
                        False,
                        "Multiple full candidates; review canonical upload",
                    )
            clips = [r for r in evidence if r["included"] and r["classification"] == "clip"]
            full = [r for r in evidence if r["included"] and r["classification"] == "full_program"]
            clip_views = sum(r["views"] for r in clips) if clips else None
            full_views = full[0]["views"] if full else None
            columns.append(
                {
                    "channel": program.channel.name,
                    "channel_id": program.channel_id,
                    "program": program.canonical_name,
                    "clips": clips,
                    "full": full,
                    "review": [r for r in evidence if not r["included"]],
                    "clip_views": clip_views,
                    "full_views": full_views,
                    "total_views": (clip_views or 0) + (full_views or 0) if clips or full else None,
                    "state": "Full + clips observed"
                    if full
                    else "Clips only; full not observed"
                    if clips
                    else "No included observations",
                }
            )
        if "columns" in definition:
            channels = list(
                db.scalars(
                    select(Channel)
                    .where(
                        Channel.organization_id == organization_id,
                        Channel.synthetic.is_(True),
                        Channel.provenance == Provenance.DEMO,
                    )
                    .order_by(Channel.name)
                )
            )
            by_channel = {column["channel_id"]: column for column in columns}
            titles = {entry["channel_id"]: entry["program"] for entry in definition["columns"]}
            columns = [
                by_channel.get(channel.id)
                or {
                    "channel": channel.name,
                    "channel_id": channel.id,
                    "program": titles.get(channel.id, "Not configured"),
                    "clips": [],
                    "full": [],
                    "review": [],
                    "clip_views": None,
                    "full_views": None,
                    "total_views": None,
                    "state": "No mapped program or classified observations",
                }
                for channel in channels
            ]
        slots.append({"label": label, "columns": columns, "custom": "columns" in definition})
    return {
        "synthetic": True,
        "version": DATASET,
        "classification_source": "calibrated_ml" if ml_only else "legacy_rules_fixture",
        "report_date": str(selected_date),
        "available_dates": [str(d) for d in dates],
        "timezone": "Asia/Karachi",
        "observation_cutoff": cutoff.isoformat(),
        "slots": slots,
    }
