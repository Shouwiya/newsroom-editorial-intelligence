"""Synthetic-only adapter: sanitized deployment data -> shared inference -> stored predictions.

No imports from offline benchmark tools or access to evaluation storage.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, time, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.enums import Provenance
from app.metrics import ensure_utc
from app.models import (
    Channel,
    Program,
    ProgramAlias,
    ProgramSchedule,
    Video,
    VideoStatisticSnapshot,
    VideoUploadClassification,
)
from app.services.beta_program_report import PROGRAMS
from app.services.program_matching import normalize_match_text
from app.upload_ml.features import Metadata, ProgramContext, context, snapshot_hash

DATASET = "ml-program-metadata-v1"
METHOD = "ml_metadata_v1"


def programs(db: Session, organization: str) -> list[Program]:
    channels = list(
        db.scalars(
            select(Channel).where(Channel.organization_id == organization).order_by(Channel.name)
        )
    )
    if len(channels) != 5 or any(
        not c.synthetic or c.provenance != Provenance.DEMO for c in channels
    ):
        raise ValueError("ML beta requires five exclusively synthetic channels")
    for si, (slot, names) in enumerate(PROGRAMS):
        for ci, name in enumerate(names):
            existing = db.scalar(
                select(Program).where(
                    Program.channel_id == channels[ci].id,
                    Program.normalized_name == normalize_match_text(name),
                )
            )
            if existing:
                continue
            p = Program(
                organization_id=organization,
                channel_id=channels[ci].id,
                canonical_name=name,
                normalized_name=normalize_match_text(name),
                notes=f"program-behavior-v2:{slot}",
            )
            p.aliases = [ProgramAlias(alias=name, normalized_alias=normalize_match_text(name))]
            p.schedules = [
                ProgramSchedule(
                    broadcast_time=time((19, 20, 22)[si]),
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
                )
            ]
            db.add(p)
    db.flush()
    return list(
        db.scalars(
            select(Program)
            .where(Program.organization_id == organization)
            .options(selectinload(Program.aliases), selectinload(Program.schedules))
        )
    )


def import_metadata(db: Session, organization: str, public_file: Path) -> None:
    configured = programs(db, organization)
    if not public_file.exists():
        raise ValueError("Deploy the frozen classifier and public metadata before starting ML beta")
    rows = json.loads(public_file.read_text(encoding="utf-8"))
    clean = [Metadata.model_validate(row["metadata"]) for row in rows]
    identities = sorted({r.channel for r in clean})
    channels = list(
        db.scalars(
            select(Channel).where(Channel.organization_id == organization).order_by(Channel.name)
        )
    )
    for i, (row, r) in enumerate(zip(rows, clean, strict=True)):
        key = f"ML_BETA_{row['id']}"
        if db.scalar(select(Video.id).where(Video.youtube_video_id == key)):
            continue
        channel = channels[identities.index(r.channel) % len(channels)]
        si = i % 3
        desired = PROGRAMS[si][1][channels.index(channel)]
        p = next(
            p for p in configured if p.channel_id == channel.id and p.canonical_name == desired
        )
        title = r.title
        for old in r.programs:
            for alias in sorted([old.name, *old.aliases], key=len, reverse=True):
                title = re.sub(
                    r"(?<!\w)" + re.escape(alias) + r"(?!\w)",
                    p.canonical_name,
                    title,
                    flags=re.I,
                )
        v = Video(
            channel_id=channel.id,
            youtube_video_id=key,
            title=title,
            published_at=r.published_at,
            first_discovered_at=r.observed_at,
            duration_seconds=r.duration_seconds,
            synthetic=True,
            provenance=Provenance.DEMO,
            description="Fictional ML benchmark upload; no real footage.",
            metadata_hash=sha256(title.encode()).hexdigest(),
            source_audit={"dataset": DATASET, "playlist_evidence": r.playlist},
        )
        db.add(v)
        db.flush()
        # Independent simulated counts; no labels, hidden episode IDs or class-based growth.
        for step in [1, 3, 12, 24]:
            observed = r.observed_at + timedelta(hours=step)
            if observed > datetime.now(UTC):
                continue
            views = (int(sha256(key.encode()).hexdigest()[:8], 16) % 40000 + 100) * step // 24
            db.add(
                VideoStatisticSnapshot(
                    video_id=v.id,
                    observed_at=observed,
                    observation_window_start=observed,
                    view_count=views,
                    like_count=views // 50,
                    comment_count=views // 250,
                    source=Provenance.DEMO,
                    validity_status="valid",
                )
            )
    db.flush()


def refresh_predictions(db: Session, organization: str, classifier: Any) -> int:
    configured = programs(db, organization)
    videos = list(
        db.scalars(
            select(Video)
            .join(Channel)
            .where(Channel.organization_id == organization)
            .order_by(Video.first_discovered_at, Video.id)
        )
    )
    if any(not v.synthetic or v.provenance != Provenance.DEMO for v in videos):
        raise ValueError("Real videos are forbidden in the ML beta adapter")
    records = []
    targets = []
    for v in videos:
        if v.source_audit.get("dataset") != DATASET:
            continue
        contexts = [
            ProgramContext(
                name=p.canonical_name,
                aliases=[a.alias for a in p.aliases],
                slot_minutes=(
                    p.schedules[0].broadcast_time.hour * 60 + p.schedules[0].broadcast_time.minute
                )
                if p.schedules
                else None,
            )
            for p in configured
            if p.channel_id == v.channel_id
        ]
        records.append(
            Metadata(
                title=v.title,
                duration_seconds=v.duration_seconds,
                published_at=ensure_utc(v.published_at),
                observed_at=ensure_utc(v.first_discovered_at),
                channel=v.channel_id,
                programs=contexts,
                playlist=v.source_audit.get("playlist_evidence", "missing"),
            )
        )
        targets.append(v)
    stored = {
        c.video_id: c
        for c in db.scalars(
            select(VideoUploadClassification)
            .join(Video)
            .join(Channel)
            .where(Channel.organization_id == organization)
        )
    }
    version = classifier.manifest["model_sha256"][:16]
    indices = [
        i
        for i, v in enumerate(targets)
        if v.id not in stored
        or stored[v.id].method != METHOD
        or stored[v.id].evidence.get("feature_hash") != snapshot_hash(records[i], records)
        or stored[v.id].evidence.get("model_version") != version
    ]
    if not indices:
        return 0
    decisions = classifier.predict([records[i] for i in indices], history=records)
    for i, decision in zip(indices, decisions, strict=True):
        video = targets[i]
        selected, _, lexical, ambiguous = context(records[i])
        p = next(
            (
                p
                for p in configured
                if selected
                and p.channel_id == video.channel_id
                and p.canonical_name == selected.name
            ),
            None,
        )
        decision["program_mapping_ambiguous"] = ambiguous or lexical < 0.12
        record = stored.get(video.id)
        if record is None:
            record = VideoUploadClassification(video_id=video.id)
            db.add(record)
        record.program_id = p.id if p else None
        record.classification = decision["prediction"]
        record.confidence = decision["confidence"]
        record.method = METHOD
        record.evidence = decision
        record.classified_at = datetime.fromisoformat(decision["predicted_at"])
        record.review_status = (
            "pending_review" if decision["prediction"] == "unknown" else "auto_classified"
        )
    db.flush()
    return len(indices)
