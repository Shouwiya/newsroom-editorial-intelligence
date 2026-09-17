"""Produce public metadata separately from private supervision. Not an app dependency."""

from __future__ import annotations

import json
import random
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.upload_ml.features import Metadata, ProgramContext

from tools.upload_benchmark import style_a, style_b, style_c

NAMES = {
    "train": [
        "Civic Lens",
        "Evening Ledger",
        "Public Square",
        "City Questions",
        "National Window",
        "Day Review",
        "Open Desk",
        "People Speak",
        "The Assembly",
        "Policy Hour",
        "News Circuit",
        "Across Town",
    ],
    "validation": [
        "Candid Round",
        "The Docket",
        "Common Ground",
        "Night Dispatch",
        "Public Record",
        "Turning Point",
    ],
    "test": [
        "Citizen Watch",
        "Clear Inquiry",
        "Evening Compass",
        "Town Exchange",
        "News Horizon",
    ],
}


def generate(split: str, size: int) -> tuple[list[dict], list[dict]]:
    rng = random.Random({"train": 4101, "validation": 7279, "test": 9151}[split])
    writer = {"train": style_a, "validation": style_b, "test": style_c}[split]
    names = NAMES[split]
    channels = [str(uuid.UUID(int=rng.getrandbits(128))) for _ in names]
    records, labels = [], []
    previous = None
    for i in range(size):
        episode, upload = divmod(i, 6)
        ci = episode % len(names)
        program = names[ci]
        group = str(uuid.uuid5(uuid.NAMESPACE_URL, f"benchmark/{split}/{episode}"))
        kind = rng.choices(["clip", "full_program", "unknown"], [5, 3, 2])[0]
        # Shared support, overlapping distributions. No duration establishes a class.
        center = {"clip": 900, "full_program": 2450, "unknown": 1450}[kind]
        duration = max(25, int(rng.gauss(center, 1150)))
        if rng.random() < 0.22:
            duration = rng.randint(35, 5500)
        anchor = datetime(2026, 7, 1, 14, tzinfo=UTC) + timedelta(
            days=episode // len(names)
        )
        delay = rng.choice([rng.gauss(50, 110), rng.uniform(-300, 2000)])
        published = anchor + timedelta(minutes=delay)
        day = (anchor + timedelta(days=rng.choice([0, 0, 0, -1, 2]))).strftime(
            "%d %b %Y"
        )
        alias = "".join(word[0] for word in program.split())
        rendered = rng.choice(
            [program, program, alias, program.lower(), program.replace("e", "", 1)]
        )
        title = writer.title(rng, rendered, day, episode)
        # Language/noise applied independently of class; same probabilities in all classes.
        if rng.random() < 0.10:
            title = {
                "train": f"{rendered} | آج اہم سوال، عوام کا جواب؟",
                "validation": f"{rendered} — فیصلے پر بحث کیوں؟",
                "test": f"{rendered}: تازہ خبر اور عوامی رائے",
            }[split]
        elif rng.random() < 0.18:
            title = {
                "train": f"{rendered}: aaj ka sawal, faisla kis ka? {day}",
                "validation": f"{rendered} ki baat — jawab dein {day}",
                "test": f"{rendered}: guftagu ka naya rukh {day}",
            }[split]
        if rng.random() < 0.12:
            title = title.upper()
        playlist = rng.choice(
            ["missing", "mixed", "conflicting", "episodes", "segments"]
        )
        if rng.random() < 0.48:
            playlist = {
                "clip": "segments",
                "full_program": "episodes",
                "unknown": "mixed",
            }[kind]
        metadata = Metadata(
            title=title,
            duration_seconds=None if rng.random() < 0.08 else duration,
            published_at=published,
            observed_at=published + timedelta(minutes=rng.randint(1, 90)),
            channel=channels[ci],
            programs=[
                ProgramContext(
                    name=program,
                    aliases=[alias],
                    slot_minutes=None if rng.random() < 0.08 else 19 * 60,
                ),
                ProgramContext(
                    name=f"{program} Weekend", aliases=[], slot_minutes=22 * 60
                ),
            ],
            playlist=playlist,
        )
        reason = "Overlapping metadata distributions; intended content is not directly observable."
        # A repost remains with its source episode/split and has the same actual content.
        if upload == 5 and rng.random() < 0.25 and previous is not None:
            metadata = Metadata.model_validate(previous[0])
            metadata.published_at += timedelta(minutes=31)
            metadata.observed_at += timedelta(minutes=31)
            kind = previous[1]
            reason = "Reposted content; duplicate grouped with original upload."
        rid = str(uuid.UUID(int=rng.getrandbits(128)))
        public = metadata.model_dump(mode="json")
        records.append({"id": rid, "metadata": public})
        language = (
            "urdu"
            if any("\u0600" <= c <= "\u06ff" for c in title)
            else "roman_urdu"
            if any(w in title.lower() for w in ["aaj", " ki ", " se ", "guftagu"])
            else "english"
        )
        labels.append(
            {
                "id": rid,
                "truth": kind,
                "group": group,
                "language": language,
                "reason": reason,
                "style": split,
                "metadata_identifiable": False,
            }
        )
        previous = (public, kind)
    return records, labels


def write(root: Path) -> None:
    from tools.upload_benchmark.adversarial import generate_adversarial

    if root.exists():
        raise ValueError(
            "Refusing to overwrite a frozen corpus; choose a new version directory"
        )
    for split, size in [
        ("train", 6000),
        ("validation", 1800),
        ("test", 1200),
        ("adversarial", 200),
    ]:
        records, labels = (
            generate(split, size) if split != "adversarial" else generate_adversarial()
        )
        public, private = root / "metadata", root / "evaluation-private"
        public.mkdir(parents=True, exist_ok=True)
        private.mkdir(parents=True, exist_ok=True)
        (public / f"{split}.json").write_text(
            json.dumps(records, ensure_ascii=False), encoding="utf-8"
        )
        (private / f"{split}.json").write_text(
            json.dumps(labels, ensure_ascii=False), encoding="utf-8"
        )
