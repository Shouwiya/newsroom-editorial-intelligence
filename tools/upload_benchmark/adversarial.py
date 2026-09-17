"""Frozen, individually authored cases. No imports from generator title inventories.

Format: evaluation class | duration seconds | offset minutes | raw title.
These are author judgments about hypothetical editorial intent, not human-verified videos.
"""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.upload_ml.features import Metadata, ProgramContext

PRIVATE_CASES = (
    Path(__file__).resolve().parents[2] / "evaluation-private/upload-adversarial-v1.txt"
)


def generate_adversarial() -> tuple[list[dict], list[dict]]:
    records, labels = [], []
    lines = PRIVATE_CASES.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 200, len(lines)
    for i, line in enumerate(lines):
        kind, duration, offset, title = line.split("|", 3)
        published = datetime(2026, 8, 1, 16, tzinfo=UTC) + timedelta(
            days=i // 6, minutes=int(offset)
        )
        metadata = Metadata(
            title=title,
            duration_seconds=int(duration) or None,
            published_at=published,
            observed_at=published + timedelta(minutes=5),
            channel=f"adversarial-station-{i % 5}",
            programs=[
                ProgramContext(name="Late Review", aliases=["LR"], slot_minutes=21 * 60)
            ],
        )
        rid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"adversarial-2026/{i}"))
        records.append({"id": rid, "metadata": metadata.model_dump(mode="json")})
        labels.append(
            {
                "id": rid,
                "truth": kind,
                "group": f"adversarial-pair-{i // 3}",
                "language": "urdu"
                if any("\u0600" <= c <= "\u06ff" for c in title)
                else "roman_urdu"
                if any(w in title for w in [" aaj ", " ki ", " ka ", " ya "])
                else "english",
                "reason": "Individually authored challenge: overlapping duration, timing and misleading title; hypothetical editorial intent.",
                "style": "adversarial",
                "metadata_identifiable": kind != "unknown",
            }
        )
    return records, labels
