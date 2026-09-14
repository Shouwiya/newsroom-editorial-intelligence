"""Explicit synthetic ingestion; never called by the YouTube collector."""

from __future__ import annotations

import hashlib
import json

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.enums import Provenance
from app.models import Channel, Transcript, TranscriptSegment, Video


class SegmentInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=10_000)


class TranscriptInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    language: str = Field(default="en", min_length=2, max_length=24)
    segments: list[SegmentInput] = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def validate_segments(self) -> TranscriptInput:
        previous_end = 0
        for segment in self.segments:
            if (
                segment.start_ms < previous_end
                or segment.end_ms <= segment.start_ms
                or not segment.text.strip()
            ):
                raise ValueError("Segments must be nonblank, ordered and nonoverlapping")
            previous_end = segment.end_ms
        return self

    def digest(self) -> str:
        payload = json.dumps(
            self.model_dump(), sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def ingest_synthetic_transcript(
    session: Session,
    *,
    settings: Settings,
    organization_id: str,
    video_id: str,
    content: TranscriptInput,
) -> tuple[Transcript, bool]:
    """Caller owns commit; savepoint makes replacements all-or-nothing."""
    if not settings.demo_mode or settings.environment == "production":
        raise ValueError("Transcript ingestion requires a non-production synthetic instance")
    # Validate again at the write boundary; callers may have mutated a parsed object.
    content = TranscriptInput.model_validate(content.model_dump())
    target = session.execute(
        select(Video, Channel)
        .join(Channel)
        .where(
            Video.id == video_id,
            Channel.organization_id == organization_id,
        )
    ).first()
    if target is None:
        raise ValueError("Video not available in this organization")
    video, channel = target
    if not (
        video.synthetic
        and channel.synthetic
        and video.provenance == Provenance.DEMO
        and channel.provenance == Provenance.DEMO
    ):
        raise ValueError("Synthetic transcripts cannot be attached to real records")
    if (
        video.duration_seconds is not None
        and content.segments[-1].end_ms > video.duration_seconds * 1000
    ):
        raise ValueError("Transcript exceeds video duration")
    digest = content.digest()
    transcript = session.scalar(select(Transcript).where(Transcript.video_id == video_id))
    if transcript is not None and transcript.content_hash == digest:
        return transcript, False
    with session.begin_nested():
        if transcript is None:
            transcript = Transcript(video_id=video_id, revision=1)
            session.add(transcript)
        else:
            transcript.revision += 1
            session.execute(
                delete(TranscriptSegment).where(TranscriptSegment.transcript_id == transcript.id)
            )
        transcript.source_type = "synthetic"
        transcript.language = content.language
        transcript.raw_text = "\n".join(segment.text for segment in content.segments)
        transcript.content_hash = digest
        transcript.indexing_status = "not_indexed"
        session.flush()
        session.add_all(
            [
                TranscriptSegment(transcript_id=transcript.id, sequence=i, **segment.model_dump())
                for i, segment in enumerate(content.segments)
            ]
        )
        session.flush()
    return transcript, True
