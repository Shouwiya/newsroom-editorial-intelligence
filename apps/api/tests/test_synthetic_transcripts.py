from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import event, func, select

from app.enums import Provenance, Role
from app.models import (
    Channel,
    Organization,
    Transcript,
    TranscriptSegment,
    Video,
    VideoStatisticSnapshot,
)
from app.services.transcripts import SegmentInput, TranscriptInput, ingest_synthetic_transcript
from app.synthetic_transcripts import main, seed_corpus

from .conftest import AppHarness, create_organization, create_user, login


def content(text: str = "SYNTHETIC original evidence.", end: int = 1000) -> TranscriptInput:
    return TranscriptInput(segments=[SegmentInput(start_ms=0, end_ms=end, text=text)])


def test_corpus_and_tenant_scoped_read(harness: AppHarness) -> None:
    harness.settings.demo_mode = True
    with harness.session() as session, session.begin():
        manifest = seed_corpus(session, harness.settings)
        organization = session.get(Organization, manifest[0]["organization_id"])
        assert organization is not None
        create_user(
            session, organization=organization, email="corpus@example.test", role=Role.VIEWER
        )
        other = create_organization(session, slug="other")
        create_user(
            session, organization=other, email="other@example.test", role=Role.ADMINISTRATOR
        )
    with harness.session() as session:
        assert session.scalar(select(func.count(Transcript.id))) == 100
        assert session.scalar(select(func.count(TranscriptSegment.id))) == 1000
        assert session.scalar(select(func.count(VideoStatisticSnapshot.id))) == 0
        assert len({m["content_hash"] for m in manifest}) == 100
        assert sum(m["correction_segment"] is not None for m in manifest) == 20
        assert all(m["questions"][1]["answer"] is None for m in manifest)
        assert all(
            c.synthetic and not c.is_active and c.provenance == Provenance.DEMO
            for c in session.scalars(select(Channel))
        )
        assert all(
            t.source_type == "synthetic"
            and t.indexing_status == "not_indexed"
            and "SYNTHETIC TRANSCRIPT" in t.raw_text
            for t in session.scalars(select(Transcript))
        )
        with pytest.raises(ValueError, match="empty database"):
            seed_corpus(session, harness.settings)
    path = f"/api/transcripts/{manifest[0]['video_id']}"
    assert harness.client.get(path).status_code == 401
    login(harness.client, "corpus@example.test")
    response = harness.client.get(path)
    assert response.status_code == 200, response.text
    assert response.json()["synthetic"] is True
    assert response.json()["segments"][0]["start_ms"] == 0
    login(harness.client, "other@example.test")
    assert harness.client.get(path).status_code == 404
    login(harness.client, "corpus@example.test")
    harness.settings.demo_mode = False
    assert harness.client.get(path).status_code == 404


def test_ingestion_rejects_real_records_and_foreign_scope(harness: AppHarness) -> None:
    from datetime import UTC, datetime

    demo = harness.settings.model_copy(update={"demo_mode": True})
    with harness.session() as session, session.begin():
        org = create_organization(session)
        channel = Channel(organization_id=org.id, name="Real newsroom", youtube_channel_id="real")
        session.add(channel)
        session.flush()
        video = Video(
            channel_id=channel.id,
            youtube_video_id="real-video",
            title="Keep this title",
            published_at=datetime.now(UTC),
            metadata_hash="unchanged",
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        session.add(video)
        session.flush()
        for synthetic_video, synthetic_channel in [
            (False, False),
            (True, False),
            (False, True),
            (True, True),
        ]:
            video.synthetic = synthetic_video
            channel.synthetic = synthetic_channel
            session.flush()
            with pytest.raises(ValueError, match="real records"):
                ingest_synthetic_transcript(
                    session,
                    settings=demo,
                    organization_id=org.id,
                    video_id=video.id,
                    content=content(),
                )
        video.synthetic = channel.synthetic = False
        with pytest.raises(ValueError, match="organization"):
            ingest_synthetic_transcript(
                session,
                settings=demo,
                organization_id="foreign",
                video_id=video.id,
                content=content(),
            )
        with pytest.raises(ValueError, match="non-production"):
            ingest_synthetic_transcript(
                session,
                settings=harness.settings,
                organization_id=org.id,
                video_id=video.id,
                content=content(),
            )
        assert video.title == "Keep this title" and video.metadata_hash == "unchanged"
        assert session.scalar(select(func.count(Transcript.id))) == 0


def test_hash_idempotency_timestamp_change_and_atomic_failure(harness: AppHarness) -> None:
    demo = harness.settings.model_copy(update={"demo_mode": True})
    with harness.session() as session, session.begin():
        fixture = seed_corpus(session, demo)[0]
    with harness.session() as session, session.begin():

        def ingest(value: TranscriptInput) -> tuple[Transcript, bool]:
            return ingest_synthetic_transcript(
                session,
                settings=demo,
                organization_id=fixture["organization_id"],
                video_id=fixture["video_id"],
                content=value,
            )

        first, changed = ingest(content())
        assert changed
        revision, digest, updated = first.revision, first.content_hash, first.updated_at
        same, changed = ingest(content())
        assert not changed and same.updated_at == updated and same.revision == revision
        changed_time, changed = ingest(content(end=2000))
        assert changed and changed_time.content_hash != digest
        assert changed_time.revision == revision + 1
        before = changed_time.content_hash

        def fail_insert(*args: object) -> None:
            raise RuntimeError("simulated storage failure")

        event.listen(TranscriptSegment, "before_insert", fail_insert)
        try:
            with pytest.raises(RuntimeError, match="storage failure"):
                ingest(content("SYNTHETIC replacement that must roll back."))
        finally:
            event.remove(TranscriptSegment, "before_insert", fail_insert)
        session.expire_all()
        saved = session.get(Transcript, first.id)
        assert saved is not None and saved.content_hash == before
        segments = list(
            session.scalars(
                select(TranscriptSegment).where(TranscriptSegment.transcript_id == first.id)
            )
        )
        assert len(segments) == 1 and segments[0].end_ms == 2000
        assert segments[0].text == content().segments[0].text


@pytest.mark.parametrize(
    "segments",
    [
        [],
        [{"start_ms": 0, "end_ms": 1, "text": "  "}],
        [{"start_ms": 3, "end_ms": 2, "text": "bad"}],
        [{"start_ms": -1, "end_ms": 2, "text": "bad"}],
        [{"start_ms": 0, "end_ms": 3, "text": "a"}, {"start_ms": 2, "end_ms": 4, "text": "b"}],
    ],
)
def test_invalid_segments_rejected(segments: list[dict[str, object]]) -> None:
    with pytest.raises(ValidationError):
        TranscriptInput.model_validate({"segments": segments})


def test_loader_refuses_existing_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    marker = tmp_path / "permanent.sqlite3"
    marker.write_bytes(b"leave intact")
    monkeypatch.setattr("sys.argv", ["synthetic_transcripts", "--output", str(tmp_path)])
    with pytest.raises(FileExistsError):
        main()
    assert marker.read_bytes() == b"leave intact"
