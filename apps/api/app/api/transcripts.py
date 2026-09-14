"""Read-only, tenant-scoped access to explicitly synthetic transcripts."""

from typing import Any

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.api.dependencies import DbSession, RequestSettings
from app.enums import Provenance
from app.metrics import ensure_utc
from app.models import Channel, Transcript, TranscriptSegment, Video
from app.security import CurrentUser

router = APIRouter(prefix="/transcripts", tags=["synthetic transcripts"])


@router.get("/{video_id}")
def get_transcript(
    video_id: str, db: DbSession, settings: RequestSettings, user: CurrentUser
) -> dict[str, Any]:
    # Live databases need not have the new tables until a later approved migration.
    if not settings.demo_mode or settings.environment == "production":
        raise HTTPException(status_code=404, detail="Synthetic transcript not available")
    transcript = db.scalar(
        select(Transcript)
        .join(Video)
        .join(Channel)
        .where(
            Video.id == video_id,
            Channel.organization_id == user.organization_id,
            Video.synthetic.is_(True),
            Channel.synthetic.is_(True),
            Video.provenance == Provenance.DEMO,
            Channel.provenance == Provenance.DEMO,
        )
    )
    if transcript is None:
        raise HTTPException(status_code=404, detail="Synthetic transcript not available")
    segments = db.scalars(
        select(TranscriptSegment)
        .where(TranscriptSegment.transcript_id == transcript.id)
        .order_by(TranscriptSegment.sequence)
    )
    return {
        "id": transcript.id,
        "video_id": transcript.video_id,
        "synthetic": True,
        "notice": "Original fictional transcript; not actual YouTube captions or a recording.",
        "source_type": transcript.source_type,
        "language": transcript.language,
        "raw_text": transcript.raw_text,
        "content_hash": transcript.content_hash,
        "revision": transcript.revision,
        "indexing_status": transcript.indexing_status,
        "created_at": ensure_utc(transcript.created_at),
        "updated_at": ensure_utc(transcript.updated_at),
        "segments": [
            {
                "id": s.id,
                "sequence": s.sequence,
                "start_ms": s.start_ms,
                "end_ms": s.end_ms,
                "text": s.text,
            }
            for s in segments
        ],
    }
