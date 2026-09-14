"""Offline, tenant-scoped retrieval. No collector, API route, or database writes."""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Protocol

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.enums import Provenance
from app.models import Channel, Transcript, TranscriptSegment, Video
from app.services.transcripts import SegmentInput, TranscriptInput

MODEL = "BAAI/bge-small-en-v1.5"
REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
FORMAT = "synthetic-retrieval-v1"
CHUNKER = "whole-segments-320-max400-overlap1-v1"


def digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


class Encoder(Protocol):
    identity: str

    def tokens(self, text: str) -> int: ...

    def encode(self, texts: list[str], *, query: bool = False) -> Any: ...


class LocalBGE:
    identity = f"{MODEL}@{REVISION}:normalized:query-instruction-v1"

    def __init__(self, cache: Path) -> None:
        # Optional dependencies stay out of the ordinary API import/startup path.
        module = importlib.import_module("sentence_transformers")
        torch = importlib.import_module("torch")
        torch.set_num_threads(min(4, os.cpu_count() or 1))
        self.model = module.SentenceTransformer(
            MODEL,
            revision=REVISION,
            device="cpu",
            cache_folder=str(cache),
            trust_remote_code=False,
            model_kwargs={"use_safetensors": True},
        )

    def tokens(self, text: str) -> int:
        return len(self.model.tokenizer.encode(text, add_special_tokens=True))

    def encode(self, texts: list[str], *, query: bool = False) -> Any:
        values = [QUERY_PREFIX + text if query else text for text in texts]
        if any(self.tokens(text) > self.model.max_seq_length for text in values):
            raise ValueError("Input exceeds model token limit; refusing silent truncation")
        return self.model.encode(
            values,
            normalize_embeddings=True,
            convert_to_numpy=True,
            batch_size=16,
            show_progress_bar=False,
        )


def read_sources(database: Path, organization_id: str) -> list[dict[str, Any]]:
    """Read-only snapshot; reject mixed/live databases, then scope every join by tenant."""
    path = database.resolve(strict=True)
    engine = create_engine(
        "sqlite://",
        creator=lambda: sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True),
    )
    try:
        with Session(engine) as session:
            session.connection().exec_driver_sql("BEGIN")  # Coherent read-only SQLite snapshot.
            # Fail closed even if real records belong to a different tenant.
            if session.scalar(
                select(Channel.id)
                .where((Channel.synthetic.is_(False)) | (Channel.provenance != Provenance.DEMO))
                .limit(1)
            ) or session.scalar(
                select(Video.id)
                .where((Video.synthetic.is_(False)) | (Video.provenance != Provenance.DEMO))
                .limit(1)
            ):
                raise ValueError("Only an isolated, entirely synthetic database may be indexed")
            rows = session.execute(
                select(Transcript, Video, Channel)
                .join(Video, Transcript.video_id == Video.id)
                .join(Channel, Video.channel_id == Channel.id)
                .where(Channel.organization_id == organization_id)
                .order_by(Transcript.id)
            ).all()
            if not rows:
                raise ValueError("No synthetic transcripts available for this organization")
            sources = []
            for transcript, video, channel in rows:
                if transcript.source_type != "synthetic":
                    raise ValueError("Unsupported transcript source")
                segments = session.scalars(
                    select(TranscriptSegment)
                    .where(TranscriptSegment.transcript_id == transcript.id)
                    .order_by(TranscriptSegment.sequence)
                ).all()
                if [s.sequence for s in segments] != list(range(len(segments))):
                    raise ValueError("Invalid segment sequence")
                content = TranscriptInput(
                    language=transcript.language,
                    segments=[
                        SegmentInput(start_ms=s.start_ms, end_ms=s.end_ms, text=s.text)
                        for s in segments
                    ],
                )
                if content.digest() != transcript.content_hash or transcript.raw_text != "\n".join(
                    s.text for s in content.segments
                ):
                    raise ValueError("Transcript hash/text mismatch; repair ingestion first")
                sources.append(
                    {
                        "organization_id": organization_id,
                        "source_type": "synthetic",
                        "transcript_id": transcript.id,
                        "video_id": video.id,
                        "revision": transcript.revision,
                        "content_hash": transcript.content_hash,
                        "channel_id": channel.id,
                        "channel": channel.name,
                        "title": video.title,
                        "language": transcript.language,
                        "segments": [s.model_dump() for s in content.segments],
                    }
                )
            return sources
    finally:
        engine.dispose()


def chunks_for(source: dict[str, Any], encoder: Encoder) -> list[dict[str, Any]]:
    """Whole adjacent segments, one-segment overlap; timestamps are never fabricated."""
    segments = source["segments"]
    context = f"{source['title']}\n{source['channel']}\n"
    chunks: list[dict[str, Any]] = []
    start = 0
    while start < len(segments):
        end = start
        text = ""
        while end < len(segments):
            candidate = "\n".join(s["text"] for s in segments[start : end + 1])
            count = encoder.tokens(context + candidate)
            if count > 400:
                if end == start:
                    raise ValueError("Single segment exceeds 400 tokens; split at ingestion")
                break
            text = candidate
            end += 1
            if count >= 320:
                break
        metadata = {key: value for key, value in source.items() if key != "segments"}
        chunk = {
            **metadata,
            "sequence": len(chunks),
            "segment_start": start,
            "segment_end": end - 1,
            "start_ms": segments[start]["start_ms"],
            "end_ms": segments[end - 1]["end_ms"],
            "text": text,
            "embedding_text": context + text,
            "token_count": encoder.tokens(context + text),
        }
        chunk["chunk_id"] = digest(chunk)
        chunks.append(chunk)
        if end == len(segments):
            break
        start = max(start + 1, end - 1)
    return chunks


def _read_manifest(index: Path) -> dict[str, Any]:
    manifest: dict[str, Any] = json.loads((index / "index.json").read_text(encoding="utf-8"))
    if manifest.get("format") != FORMAT:
        raise ValueError("Unsupported index format")
    if any(
        c["organization_id"] != manifest["organization_id"] or c["source_type"] != "synthetic"
        for c in manifest["chunks"]
    ):
        raise ValueError("Index contains foreign or non-synthetic chunks")
    return manifest


def _vectors(index: Path, manifest: dict[str, Any]) -> Any:
    np = importlib.import_module("numpy")
    name = manifest["vectors_file"]
    if Path(name).name != name or not name.endswith(".npy"):
        raise ValueError("Invalid vector artifact path")
    path = index / name
    if hashlib.sha256(path.read_bytes()).hexdigest() != manifest["vectors_sha256"]:
        raise ValueError("Vector artifact integrity failure")
    values = np.load(path, allow_pickle=False)
    if values.ndim != 2 or len(values) != len(manifest["chunks"]) or not np.isfinite(values).all():
        raise ValueError("Invalid vector artifact")
    return np.ascontiguousarray(values, dtype="float32")


def build_index(
    database: Path, organization_id: str, index: Path, encoder: Encoder
) -> dict[str, int]:
    """Publish vectors + metadata atomically; unchanged transcript chunks reuse cached vectors."""
    np = importlib.import_module("numpy")
    index.mkdir(parents=True, exist_ok=True)
    lock = index / "build.lock"
    # Exclusive create means competing builds cannot publish mismatched generations.
    with lock.open("x") as lock_file:
        lock_file.close()  # The exclusive file's existence is the lock; Windows must close it.
        try:
            old = _read_manifest(index) if (index / "index.json").exists() else None
            if old and (
                old["organization_id"] != organization_id
                or old["database"] != str(database.resolve())
            ):
                raise ValueError("Index belongs to another tenant or corpus")
            sources = read_sources(database, organization_id)
            reusable: dict[str, Any] = {}
            if old and old["encoder"] == encoder.identity and old["chunker"] == CHUNKER:
                old_vectors = _vectors(index, old)
                reusable = {c["chunk_id"]: old_vectors[i] for i, c in enumerate(old["chunks"])}
            chunks = [chunk for source in sources for chunk in chunks_for(source, encoder)]
            missing = [c for c in chunks if c["chunk_id"] not in reusable]
            if missing:
                encoded = encoder.encode([c["embedding_text"] for c in missing])
                if len(encoded) != len(missing):
                    raise ValueError("Encoder returned incorrect row count")
                reusable.update({c["chunk_id"]: encoded[i] for i, c in enumerate(missing)})
            values = np.ascontiguousarray(
                [reusable[c["chunk_id"]] for c in chunks], dtype="float32"
            )
            if not np.isfinite(values).all() or (np.linalg.norm(values, axis=1) == 0).any():
                raise ValueError("Encoder returned invalid vectors")
            values /= np.linalg.norm(values, axis=1, keepdims=True)
            # Detect source edits during embedding; do not publish stale results.
            if digest(read_sources(database, organization_id)) != digest(sources):
                raise ValueError("Corpus changed during build; retry")
            generation = uuid.uuid4().hex
            vector_path = index / f"vectors-{generation}.npy"
            with vector_path.open("xb") as output:
                np.save(output, values, allow_pickle=False)
            manifest = {
                "format": FORMAT,
                "organization_id": organization_id,
                "database": str(database.resolve()),
                "encoder": encoder.identity,
                "chunker": CHUNKER,
                "snapshot": digest(sources),
                "chunks": chunks,
                "vectors_file": vector_path.name,
                "vectors_sha256": hashlib.sha256(vector_path.read_bytes()).hexdigest(),
                "indexing_status": "ready",
                "synthetic": True,
                "search": "FAISS IndexFlatIP; normalized vectors; cosine similarity",
            }
            pending = index / f"manifest-{generation}.json"
            pending.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(pending, index / "index.json")
            return {
                "transcripts": len(sources),
                "chunks": len(chunks),
                "embedded": len(missing),
                "reused": len(chunks) - len(missing),
            }
        finally:
            # Only our own ephemeral exclusive-build lock is removed.
            lock.unlink()


class Retriever:
    def __init__(self, database: Path, organization_id: str, index: Path, encoder: Encoder) -> None:
        self.database, self.organization_id, self.encoder = database, organization_id, encoder
        self.manifest = _read_manifest(index)
        if (
            self.manifest["organization_id"] != organization_id
            or self.manifest["database"] != str(database.resolve())
            or self.manifest["encoder"] != encoder.identity
            or self.manifest["chunker"] != CHUNKER
        ):
            raise ValueError("Index tenant, corpus, or model mismatch; rebuild required")
        self.check_fresh()
        # Safe, inspectable NPY persistence; rebuild exact FAISS structure in memory.
        # Never deserialize an arbitrary native FAISS/pickle artifact.
        faiss = importlib.import_module("faiss")
        faiss.omp_set_num_threads(min(4, os.cpu_count() or 1))
        values = _vectors(index, self.manifest)
        self.index = faiss.IndexFlatIP(values.shape[1])
        self.index.add(values)

    def check_fresh(self) -> None:
        if digest(read_sources(self.database, self.organization_id)) != self.manifest["snapshot"]:
            raise ValueError("Stale index: transcript/identity changed; run build before searching")

    def search(self, question: str, top_k: int = 5) -> list[dict[str, Any]]:
        if not question.strip() or len(question) > 4000 or not 1 <= top_k <= 100:
            raise ValueError(
                "Provide a nonblank question <=4000 characters and top-k from 1 to 100"
            )
        self.check_fresh()
        np = importlib.import_module("numpy")
        vector = np.ascontiguousarray(self.encoder.encode([question], query=True), dtype="float32")
        norm = np.linalg.norm(vector)
        if not np.isfinite(vector).all() or norm == 0:
            raise ValueError("Invalid query vector")
        vector /= norm
        scores, positions = self.index.search(vector, min(top_k, self.index.ntotal))
        self.check_fresh()
        return [
            {**self.manifest["chunks"][int(position)], "similarity": float(score)}
            for score, position in zip(scores[0], positions[0], strict=True)
        ]
