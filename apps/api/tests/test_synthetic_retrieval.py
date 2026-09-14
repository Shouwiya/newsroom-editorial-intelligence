"""Core tests need no model download; FAISS tests run in the retrieval extra environment."""

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select

from app.config import Settings
from app.db import Database
from app.enums import Provenance
from app.models import Channel, Organization, Transcript
from app.services.synthetic_retrieval import (
    Retriever,
    build_index,
    chunks_for,
    read_sources,
)
from app.services.transcripts import TranscriptInput, ingest_synthetic_transcript
from app.synthetic_retrieval import evaluate
from app.synthetic_transcripts import seed_corpus


class FixtureEncoder:
    """Deterministic local test double, NOT used for the measured BGE evaluation."""

    identity = "fixture-word-hash-v1"

    def __init__(self) -> None:
        self.embedded = 0
        self.inputs: list[str] = []

    def tokens(self, text: str) -> int:
        return len(text.split())

    def encode(self, texts: list[str], *, query: bool = False) -> Any:
        import numpy as np

        self.inputs.extend(texts)
        if not query:
            self.embedded += len(texts)
        vectors = np.zeros((len(texts), 1024), dtype="float32")
        for i, text in enumerate(texts):
            for word in re.findall(r"\w+", text.lower()):
                bucket = int(hashlib.sha256(word.encode()).hexdigest()[:8], 16) % 1024
                vectors[i, bucket] += 1
        vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors


@pytest.fixture
def corpus(tmp_path: Path):
    path = tmp_path / "synthetic.sqlite3"
    settings = Settings(
        _env_file=None,
        environment="test",
        demo_mode=True,
        database_url=f"sqlite:///{path.as_posix()}",
        redis_url="",
    )
    database = Database(settings.database_url)
    database.create_schema()
    with database.session() as session, session.begin():
        references = seed_corpus(session, settings)
    try:
        yield path, database, settings, references
    finally:
        database.engine.dispose()


@pytest.fixture
def encoder():
    pytest.importorskip("numpy", reason="Install API retrieval extra for vector integration tests")
    pytest.importorskip("faiss", reason="Install API retrieval extra for FAISS integration tests")
    return FixtureEncoder()


def test_chunks_deterministic_complete_and_single_video(corpus) -> None:
    path, _, _, references = corpus
    sources = read_sources(path, references[0]["organization_id"])
    for source in sources:
        chunks = chunks_for(source, FixtureEncoder())
        assert chunks == chunks_for(source, FixtureEncoder())
        assert {c["video_id"] for c in chunks} == {source["video_id"]}
        assert all(c["token_count"] <= 400 for c in chunks)
        assert set(range(len(source["segments"]))) == {
            i for c in chunks for i in range(c["segment_start"], c["segment_end"] + 1)
        }
        for i, chunk in enumerate(chunks):
            assert chunk["sequence"] == i
            assert chunk["start_ms"] == source["segments"][chunk["segment_start"]]["start_ms"]
            assert chunk["end_ms"] == source["segments"][chunk["segment_end"]]["end_ms"]
            if i:
                assert chunk["segment_start"] == chunks[i - 1]["segment_end"]


def test_oversize_segment_is_not_silently_truncated(corpus) -> None:
    path, _, _, refs = corpus
    source = read_sources(path, refs[0]["organization_id"])[0]
    source["segments"][0]["text"] = "word " * 401
    with pytest.raises(ValueError, match="Single segment"):
        chunks_for(source, FixtureEncoder())


def test_tenant_and_real_source_rejected(corpus, tmp_path: Path, encoder) -> None:
    path, database, _, refs = corpus
    org = refs[0]["organization_id"]
    index = tmp_path / "index"
    build_index(path, org, index, encoder)
    with database.session() as session, session.begin():
        other = Organization(name="SYNTHETIC Other", slug="other-synthetic")
        session.add(other)
        session.flush()
        other_id = other.id
    with pytest.raises(ValueError, match="No synthetic"):
        read_sources(path, other_id)
    with pytest.raises(ValueError, match="mismatch"):
        Retriever(path, other_id, index, encoder)
    with pytest.raises(ValueError, match="another tenant"):
        build_index(path, other_id, index, encoder)
    with database.session() as session, session.begin():
        channel = session.scalar(select(Channel))
        channel.synthetic = False
        channel.provenance = Provenance.YOUTUBE_PUBLIC
    with pytest.raises(ValueError, match="entirely synthetic"):
        read_sources(path, org)


def test_cache_stale_invalidation_and_known_fixture_retrieval(corpus, tmp_path: Path, encoder):
    path, database, settings, refs = corpus
    org = refs[0]["organization_id"]
    index = tmp_path / "index"
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    first = build_index(path, org, index, encoder)
    assert first["embedded"] == first["chunks"] > 100
    assert build_index(path, org, index, encoder)["embedded"] == 0
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before
    retriever = Retriever(path, org, index, encoder)
    expected = retriever.manifest["chunks"][0]
    hits = retriever.search(expected["embedding_text"], 3)
    assert hits[0]["chunk_id"] == expected["chunk_id"]
    assert hits[0]["similarity"] == pytest.approx(1, abs=1e-5)
    source = read_sources(path, org)[0]
    content = TranscriptInput(language=source["language"], segments=source["segments"])
    content.segments[0].text += " A revised fictional clarification was issued."
    with database.session() as session, session.begin():
        ingest_synthetic_transcript(
            session,
            settings=settings,
            organization_id=org,
            video_id=source["video_id"],
            content=content,
        )
    with pytest.raises(ValueError, match="Stale index"):
        retriever.search("deadline")
    with pytest.raises(ValueError, match="Stale index"):
        Retriever(path, org, index, encoder)
    updated = build_index(path, org, index, encoder)
    assert 0 < updated["embedded"] < updated["chunks"]
    current = Retriever(path, org, index, encoder)
    changed = [c for c in current.manifest["chunks"] if c["video_id"] == source["video_id"]]
    assert all(c["revision"] == 2 and c["content_hash"] == content.digest() for c in changed)
    assert expected["chunk_id"] not in {c["chunk_id"] for c in current.manifest["chunks"]}
    # Removal also invalidates a previously loaded index and removes active entries on rebuild.
    with database.session() as session, session.begin():
        session.delete(session.get(Transcript, source["transcript_id"]))
    with pytest.raises(ValueError, match="Stale index"):
        current.search("deadline")
    build_index(path, org, index, encoder)
    final = Retriever(path, org, index, encoder)
    assert source["transcript_id"] not in {c["transcript_id"] for c in final.manifest["chunks"]}


def test_reference_separation_and_evaluation(corpus, tmp_path: Path, encoder):
    path, _, _, refs = corpus
    org = refs[0]["organization_id"]
    index = tmp_path / "index"
    references = tmp_path / "reference-manifest.json"
    for entry in refs:
        entry["secret_eval_marker"] = "NEVER_EMBED_THIS_REFERENCE_MARKER"
    references.write_text(json.dumps(refs), encoding="utf-8")
    build_index(path, org, index, encoder)
    assert not any("NEVER_EMBED_THIS" in value for value in encoder.inputs)
    retriever = Retriever(path, org, index, encoder)
    result = evaluate(retriever, references)
    assert result["answerable_questions"] == result["unanswerable_questions"] == 20
    assert result["unanswerable_returned_candidates"] == 20
    assert not result["abstention_implemented"]
    assert all(0 <= value <= 1 for value in result["recall"].values())
    assert not any("NEVER_EMBED_THIS" in value for value in encoder.inputs)
    refs[0]["content_hash"] = "stale"
    references.write_text(json.dumps(refs), encoding="utf-8")
    with pytest.raises(ValueError, match="does not match"):
        evaluate(retriever, references)


def test_tampered_vectors_and_invalid_queries_fail(corpus, tmp_path: Path, encoder):
    path, _, _, refs = corpus
    org = refs[0]["organization_id"]
    index = tmp_path / "index"
    build_index(path, org, index, encoder)
    retriever = Retriever(path, org, index, encoder)
    for question, k in [(" ", 5), ("hello", 0), ("hello", 101)]:
        with pytest.raises(ValueError, match="nonblank"):
            retriever.search(question, k)
    vector_path = index / retriever.manifest["vectors_file"]
    vector_path.write_bytes(b"corrupted test artifact")
    with pytest.raises(ValueError, match="integrity"):
        Retriever(path, org, index, encoder)


def test_two_nonempty_tenants_cannot_share_an_index(corpus, tmp_path: Path, encoder):
    path, database, _, refs = corpus
    org_a = refs[0]["organization_id"]
    with database.session() as session, session.begin():
        other = Organization(name="SYNTHETIC Tenant B", slug="synthetic-b")
        session.add(other)
        session.flush()
        org_b = other.id
        channel = session.scalar(select(Channel))
        channel.organization_id = org_b
    a_sources, b_sources = read_sources(path, org_a), read_sources(path, org_b)
    assert len(a_sources) == 80 and len(b_sources) == 20
    assert not {s["video_id"] for s in a_sources} & {s["video_id"] for s in b_sources}
    for org in (org_a, org_b):
        index = tmp_path / org
        build_index(path, org, index, encoder)
        hits = Retriever(path, org, index, encoder).search("application deadline", 100)
        assert all(hit["organization_id"] == org for hit in hits)
    with pytest.raises(ValueError, match="mismatch"):
        Retriever(path, org_b, tmp_path / org_a, encoder)


def test_source_hash_tampering_is_rejected(corpus):
    path, database, _, refs = corpus
    with database.session() as session, session.begin():
        transcript = session.scalar(select(Transcript))
        transcript.raw_text += " Untracked edit."
    with pytest.raises(ValueError, match="hash/text mismatch"):
        read_sources(path, refs[0]["organization_id"])


def test_failed_rebuild_preserves_previous_index(corpus, tmp_path: Path, encoder):
    path, database, settings, refs = corpus
    org = refs[0]["organization_id"]
    index = tmp_path / "index"
    build_index(path, org, index, encoder)
    manifest = (index / "index.json").read_bytes()
    source = read_sources(path, org)[0]
    content = TranscriptInput(language=source["language"], segments=source["segments"])
    content.segments[0].text += " Changed fictional statement."
    with database.session() as session, session.begin():
        ingest_synthetic_transcript(
            session,
            settings=settings,
            organization_id=org,
            video_id=source["video_id"],
            content=content,
        )

    class BrokenEncoder(FixtureEncoder):
        def encode(self, texts: list[str], *, query: bool = False) -> Any:
            raise RuntimeError("Simulated interrupted embedding")

    with pytest.raises(RuntimeError, match="interrupted"):
        build_index(path, org, index, BrokenEncoder())
    assert (index / "index.json").read_bytes() == manifest
    assert not (index / "build.lock").exists()
    with pytest.raises(ValueError, match="Stale index"):
        Retriever(path, org, index, encoder)
