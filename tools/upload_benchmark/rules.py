"""Run the real existing rule evaluator in a disposable in-memory database."""

from datetime import time

from app.db import Database
from app.enums import ChannelKind, Provenance
from app.models import (
    Channel,
    Organization,
    Program,
    ProgramAlias,
    ProgramSchedule,
    UploadClassificationRule,
    Video,
    VideoPlaylistMembership,
)
from app.services.program_matching import apply_automatic_match, normalize_match_text
from app.services.upload_classification import evaluate_upload_classification
from app.upload_ml.features import Metadata


def predict(records: list[Metadata]) -> list[str]:
    database = Database("sqlite://")
    database.create_schema()
    result = []
    try:
        with database.session() as db:
            org = Organization(name="Offline benchmark", slug="offline-benchmark")
            db.add(org)
            db.flush()
            channels = {}
            for index, r in enumerate(records):
                if r.channel not in channels:
                    channel = Channel(
                        organization_id=org.id,
                        youtube_channel_id=r.channel,
                        name=r.channel,
                        kind=ChannelKind.COMPETITOR,
                        provenance=Provenance.DEMO,
                        synthetic=True,
                    )
                    db.add(channel)
                    db.flush()
                    channels[r.channel] = channel
                    for p in r.programs:
                        program = Program(
                            organization_id=org.id,
                            channel_id=channel.id,
                            canonical_name=p.name,
                            normalized_name=normalize_match_text(p.name),
                        )
                        db.add(program)
                        db.flush()
                        for alias in [p.name, *p.aliases]:
                            db.add(
                                ProgramAlias(
                                    program_id=program.id,
                                    alias=alias,
                                    normalized_alias=normalize_match_text(alias),
                                )
                            )
                        if p.slot_minutes is not None:
                            hour = p.slot_minutes // 60
                            db.add(
                                ProgramSchedule(
                                    program_id=program.id,
                                    broadcast_time=time(hour),
                                    broadcast_days=[
                                        "monday",
                                        "tuesday",
                                        "wednesday",
                                        "thursday",
                                        "friday",
                                        "saturday",
                                        "sunday",
                                    ],
                                    expected_upload_start=time((hour - 1) % 24),
                                    expected_upload_end=time((hour + 3) % 24),
                                    timezone=r.timezone,
                                )
                            )
                        for marker, kind in [
                            ("Full Program", "full_program"),
                            ("Clip", "clip"),
                        ]:
                            db.add(
                                UploadClassificationRule(
                                    program_id=program.id,
                                    classification=kind,
                                    evidence_type="title_contains",
                                    pattern=marker,
                                    normalized_pattern=normalize_match_text(marker),
                                )
                            )
                        for label, kind in [
                            ("episodes", "full_program"),
                            ("segments", "clip"),
                        ]:
                            db.add(
                                UploadClassificationRule(
                                    program_id=program.id,
                                    classification=kind,
                                    evidence_type="playlist",
                                    pattern=label,
                                    normalized_pattern=label,
                                )
                            )
                    db.flush()
                video = Video(
                    channel_id=channels[r.channel].id,
                    youtube_video_id=str(index),
                    title=r.title,
                    published_at=r.published_at,
                    duration_seconds=r.duration_seconds,
                    synthetic=True,
                    provenance=Provenance.DEMO,
                    metadata_hash="offline-rule-benchmark",
                    first_discovered_at=r.observed_at,
                )
                db.add(video)
                db.flush()
                if r.playlist in {"episodes", "segments"}:
                    db.add(
                        VideoPlaylistMembership(
                            video_id=video.id,
                            playlist_id=r.playlist,
                            source="synthetic",
                            observed_at=r.observed_at,
                        )
                    )
                    db.flush()
                apply_automatic_match(db, video)
                db.flush()
                result.append(evaluate_upload_classification(db, video).classification)
    finally:
        database.engine.dispose()
    return result
