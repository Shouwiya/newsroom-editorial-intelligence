"""An allowlisted, chronological feature pipeline shared by training and beta inference."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import defaultdict
from datetime import datetime
from difflib import SequenceMatcher
from typing import Any, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator

VERSION = "upload-metadata-v1"
CLASSES = ["clip", "full_program", "unknown"]


class ProgramContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    aliases: list[str] = []
    slot_minutes: int | None = Field(default=None, ge=0, lt=1440)


class Metadata(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(max_length=500)
    duration_seconds: int | None = Field(default=None, ge=0)
    published_at: datetime
    observed_at: datetime
    channel: str
    timezone: str = "Asia/Karachi"
    programs: list[ProgramContext] = []
    playlist: Literal["episodes", "segments", "mixed", "missing", "conflicting"] = "missing"

    @field_validator("published_at", "observed_at")
    @classmethod
    def aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("Timezone-aware timestamps required")
        return value


def normalize(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", text.casefold()).split())


def snapshot_hash(record: Metadata, history: list[Metadata]) -> str:
    payload = [
        record.model_dump(mode="json"),
        [r.model_dump(mode="json") for r in prior(record, history)],
    ]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def prior(record: Metadata, history: list[Metadata]) -> list[Metadata]:
    # Discovery, not just publication, controls observability. Same-time records excluded.
    return sorted(
        [
            r
            for r in history
            if r.channel == record.channel
            and r.observed_at < record.observed_at
            and r.published_at <= record.observed_at
        ],
        key=lambda r: (r.observed_at, r.title),
    )[-100:]


def context(record: Metadata) -> tuple[ProgramContext | None, float, float, bool]:
    title = normalize(record.title)
    ranked = []
    local = record.published_at.astimezone(ZoneInfo(record.timezone))
    minute = local.hour * 60 + local.minute
    for p in record.programs:
        aliases = [normalize(a) for a in [p.name, *p.aliases]]
        similarity = max((SequenceMatcher(None, title, a).ratio() for a in aliases), default=0.0)
        contains = any(a and f" {a} " in f" {title} " for a in aliases)
        offset = ((minute - p.slot_minutes + 720) % 1440 - 720) if p.slot_minutes is not None else 0
        ranked.append((float(contains) + similarity, -abs(offset), p, offset, similarity))
    ranked.sort(key=lambda x: (x[0], x[1]), reverse=True)
    if not ranked:
        return None, 0.0, 0.0, False
    best = ranked[0]
    ambiguous = len(ranked) > 1 and abs(best[0] - ranked[1][0]) < 0.05
    return best[2], float(best[3]), best[4], ambiguous


def structured(record: Metadata, history: list[Metadata]) -> list[float]:
    p, offset, lexical, ambiguous = context(record)
    local = record.published_at.astimezone(ZoneInfo(record.timezone))
    hour = local.hour + local.minute / 60
    duration = record.duration_seconds
    earlier = prior(record, history)
    durations = sorted(r.duration_seconds for r in earlier if r.duration_seconds is not None)
    offsets = [
        context(r)[1] for r in earlier if any(p.slot_minutes is not None for p in r.programs)
    ]

    def mean(values: list[Any]) -> float:
        return sum(values) / len(values) if values else 0.0

    span = (
        (earlier[-1].observed_at - earlier[0].observed_at).total_seconds() / 3600
        if len(earlier) > 1
        else 0
    )
    return [
        (duration or 0) / 3600,
        math.log1p(duration or 0),
        float(duration is None),
        offset / 720,
        abs(offset) / 720,
        float(p is not None and p.slot_minutes is not None),
        float(ambiguous),
        math.sin(hour * math.pi / 12),
        math.cos(hour * math.pi / 12),
        math.sin(local.weekday() * 2 * math.pi / 7),
        math.cos(local.weekday() * 2 * math.pi / 7),
        lexical,
        *[
            float(record.playlist == x)
            for x in ["episodes", "segments", "mixed", "missing", "conflicting"]
        ],
        mean(durations) / 3600,
        (durations[len(durations) // 2] if durations else 0) / 3600,
        mean(offsets) / 720,
        len(earlier) / max(span, 1),
        float(bool(earlier)),
    ]


class FeaturePipeline:
    def __init__(self, encoder: Any, channels: list[str], mode: str = "combined"):
        self.encoder, self.channels, self.mode = encoder, channels, mode

    def transform(self, records: list[Metadata], history: list[Metadata] | None = None) -> Any:
        import numpy as np

        if not records:
            raise ValueError("No metadata")
        titles = list(dict.fromkeys(r.title for r in records))
        names = list(
            dict.fromkeys(a for r in records for p in r.programs for a in [p.name, *p.aliases])
        )
        texts = list(dict.fromkeys(titles + names))
        vectors = dict(zip(texts, self.encoder.encode(texts), strict=True))
        grouped: dict[str, list[Metadata]] = defaultdict(list)
        for r in history if history is not None else records:
            grouped[r.channel].append(r)
        rows = []
        for r in records:
            embedding = vectors[r.title]
            semantic = max(
                (float(embedding @ vectors[a]) for p in r.programs for a in [p.name, *p.aliases]),
                default=0.0,
            )
            numeric = structured(r, grouped[r.channel]) + [semantic]
            identity = [float(r.channel == c) for c in self.channels] + [
                float(r.channel not in self.channels)
            ]
            if self.mode == "title":
                row = list(embedding)
            elif self.mode == "structured":
                row = numeric + identity
            else:
                row = list(embedding) + numeric + (identity if self.mode == "combined" else [])
            rows.append(row)
        return np.asarray(rows, dtype=np.float64)
