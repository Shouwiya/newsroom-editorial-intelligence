"""Bounded, offline API-metadata staging. Never connects to the application database.

No collection, predictions, training, transcript indexing, or label ingestion occurs here.
The user must supply an official-API export and its actual observation timestamp.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from app.providers.youtube import parse_duration_seconds
from app.services.beta_program_report import CHANNELS, PROGRAMS
from app.upload_ml.features import Metadata, ProgramContext

SQL_BATCH_SIZE = 500
MAX_VIDEOS_PER_CHANNEL = 500
MAX_VIDEOS = len(CHANNELS) * MAX_VIDEOS_PER_CHANNEL
# Separate offline research bound. The original SQLite pilot's 2,500-row cap is unchanged.
MAX_RESEARCH_VIDEOS = 10_000
MAX_INPUT_BYTES = 20 * 1024 * 1024
RETENTION_DAYS = 30
MARKER = "Newsroom metadata pilot v1\nNot the live or synthetic application database.\n"
APPLICATION_ID = 0x4E454950
ROW_COLUMNS = (
    "video_id",
    "channel",
    "channel_id",
    "title",
    "published_at",
    "duration_seconds",
    "view_count",
    "like_count",
    "comment_count",
    "observed_at",
    "source",
    "record_hash",
)


def aware(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Timestamps must include a timezone")
    return parsed.astimezone(UTC)


def reference_programs(channel: str) -> list[dict[str, Any]]:
    """Exact reference labels, not proof of a video's show or a current schedule."""
    index = CHANNELS.index(channel)
    return [
        {"name": names[index], "reference_slot": slot, "schedule_confirmed": False}
        for slot, names in PROGRAMS
    ]


def count(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not re.fullmatch(r"\d{1,18}", str(value)):
        raise ValueError("Statistics must be nonnegative integers or null")
    return int(value)


def normalize_items(
    payload: Any,
    *,
    channel: str,
    channel_id: str,
    observed_at: datetime,
    source: str,
    now: datetime,
) -> list[dict[str, Any]]:
    if channel not in CHANNELS or not re.fullmatch(r"UC[\w-]{22}", channel_id, re.ASCII):
        raise ValueError("Choose a reference channel and its confirmed YouTube channel ID")
    if source != "youtube_api":
        raise ValueError(
            "Only declared official YouTube API exports are accepted; no scraper fallback"
        )
    if observed_at.tzinfo is None or now.tzinfo is None:
        raise ValueError("Timezone-aware observation and current timestamps required")
    observed_at = observed_at.astimezone(UTC)
    now = now.astimezone(UTC)
    if not now - timedelta(days=RETENTION_DAYS) < observed_at <= now:
        raise ValueError(
            "Use an actual observation from the last 30 days, not a new file-copy time"
        )
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
        raise ValueError("Expected an API-shaped JSON object with an items array")
    if not payload["items"] or len(payload["items"]) > MAX_VIDEOS_PER_CHANNEL:
        raise ValueError("Import between 1 and 500 items per channel; split large source exports")
    rows: dict[str, dict[str, Any]] = {}
    for item in payload["items"]:
        if not isinstance(item, dict):
            raise ValueError("Every item must be a video object")
        identifier = item.get("id")
        if not isinstance(identifier, str) or not re.fullmatch(r"[\w-]{11}", identifier, re.ASCII):
            raise ValueError("Every video needs its 11-character YouTube ID")
        snippet = item.get("snippet") or {}
        details = item.get("contentDetails") or {}
        stats = item.get("statistics") or {}
        if not all(isinstance(x, dict) for x in (snippet, details, stats)):
            raise ValueError("Video snippet, contentDetails and statistics must be objects")
        if snippet.get("channelId", channel_id) != channel_id:
            raise ValueError("Video channelId conflicts with the declared channel")
        title = snippet.get("title")
        if not isinstance(title, str) or not title.strip() or len(title) > 500:
            raise ValueError("A nonblank video title of at most 500 characters is required")
        published = snippet.get("publishedAt")
        published_at = aware(published) if isinstance(published, str) else None
        if published is not None and published_at is None:
            raise ValueError("publishedAt must be a timestamp or null")
        if published_at and published_at > observed_at:
            raise ValueError(
                "Publication cannot be after observation; do not guess an earlier date"
            )
        duration = details.get("duration")
        if duration is not None and not isinstance(duration, str):
            raise ValueError("Duration must be ISO 8601 text or null")
        seconds = parse_duration_seconds(duration)
        if duration is not None and (seconds is None or duration == "PT"):
            raise ValueError("Invalid ISO 8601 video duration")
        if seconds is not None and seconds > 2**63 - 1:
            raise ValueError("Duration exceeds the SQLite integer range")
        # Explicit allowlist: tags, hidden labels, IDs/templates and arbitrary extras
        # never become classifier features. Missing counts remain null, not zero.
        row = dict(
            video_id=identifier,
            channel=channel,
            channel_id=channel_id,
            title=title,
            published_at=published_at.isoformat() if published_at else None,
            duration_seconds=seconds,
            view_count=count(stats.get("viewCount")),
            like_count=count(stats.get("likeCount")),
            comment_count=count(stats.get("commentCount")),
            observed_at=observed_at.isoformat(),
            source=source,
        )
        row["record_hash"] = hashlib.sha256(
            json.dumps(row, ensure_ascii=False, sort_keys=True).encode()
        ).hexdigest()
        if identifier in rows and rows[identifier] != row:
            raise ValueError("Conflicting duplicate video IDs within an export")
        rows[identifier] = row
    return list(rows.values())


@contextmanager
def pilot_connection(root: Path, *, create: bool = False) -> Iterator[sqlite3.Connection]:
    root = root.resolve()
    marker = root / "METADATA_PILOT_ONLY"
    database = root / "metadata-pilot.sqlite3"
    if not root.exists() and create:
        root.mkdir(parents=True, exist_ok=False)
        marker.write_text(MARKER, encoding="utf-8")
        new = True
    else:
        new = False
        if not marker.is_file() or marker.read_text(encoding="utf-8") != MARKER:
            raise ValueError("Not a marked metadata pilot directory; existing data was not touched")
        if not database.is_file():
            raise ValueError("Pilot database is missing; refusing to create a replacement")
    if database.is_symlink() or database.resolve().parent != root:
        raise ValueError("Pilot database must stay inside its isolated directory")
    connection = sqlite3.connect(
        f"{database.as_uri()}?mode={'rwc' if new else 'rw'}",
        uri=True,
        timeout=10,
    )
    connection.row_factory = sqlite3.Row
    try:
        if new:
            connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
            connection.execute(
                "CREATE TABLE metadata (video_id TEXT PRIMARY KEY, channel TEXT NOT NULL, "
                "channel_id TEXT NOT NULL, title TEXT NOT NULL, published_at TEXT, "
                "duration_seconds INTEGER, view_count INTEGER, like_count INTEGER, "
                "comment_count INTEGER, observed_at TEXT NOT NULL, source TEXT NOT NULL, "
                "record_hash TEXT NOT NULL)"
            )
            connection.commit()
        elif connection.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
            raise ValueError("Not a metadata pilot database; refusing to modify it")
        yield connection
    finally:
        connection.close()


def purge_expired(connection: sqlite3.Connection, now: datetime) -> int:
    cutoff = (now.astimezone(UTC) - timedelta(days=RETENTION_DAYS)).isoformat()
    return connection.execute("DELETE FROM metadata WHERE observed_at <= ?", (cutoff,)).rowcount


def import_export(
    root: Path,
    input_file: Path,
    *,
    channel: str,
    channel_id: str,
    observed_at: datetime,
    source: str,
    now: datetime | None = None,
) -> dict[str, int]:
    now = now or datetime.now(UTC)
    with input_file.open("rb") as stream:
        raw = stream.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise ValueError("JSON export exceeds the 20 MiB input limit")
    # Validate the entire file before any DB write or directory creation.
    rows = normalize_items(
        json.loads(raw.decode("utf-8-sig")),
        channel=channel,
        channel_id=channel_id,
        observed_at=observed_at,
        source=source,
        now=now,
    )
    with pilot_connection(root, create=True) as db, db:
        # Acquire the writer lock before reading the cap, including simultaneous importers.
        db.execute("BEGIN IMMEDIATE")
        expired = purge_expired(db, now)
        stored = {r["video_id"]: dict(r) for r in db.execute("SELECT * FROM metadata")}
        if any(r["channel"] == channel and r["channel_id"] != channel_id for r in stored.values()):
            raise ValueError("This reference channel is already mapped to another YouTube ID")
        if any(r["channel_id"] == channel_id and r["channel"] != channel for r in stored.values()):
            raise ValueError("This YouTube ID is already mapped to another reference channel")
        for row in rows:
            existing = stored.get(row["video_id"])
            if existing:
                if existing["channel_id"] != channel_id:
                    raise ValueError("A video cannot be moved to a different channel")
                if row["observed_at"] < existing["observed_at"]:
                    raise ValueError("An older import cannot replace a newer observation")
                if (
                    row["observed_at"] == existing["observed_at"]
                    and row["record_hash"] != existing["record_hash"]
                ):
                    raise ValueError("Conflicting observations have the same timestamp")
        prospective = stored | {r["video_id"]: r for r in rows}
        if (
            len(prospective) > MAX_VIDEOS
            or sum(r["channel"] == channel for r in prospective.values()) > MAX_VIDEOS_PER_CHANNEL
        ):
            raise ValueError(
                "Pilot cap is 500 unique videos per channel, 2,500 overall; no truncation"
            )
        placeholders = ",".join("?" * len(ROW_COLUMNS))
        statement = (
            f"INSERT INTO metadata ({','.join(ROW_COLUMNS)}) VALUES ({placeholders}) "
            "ON CONFLICT(video_id) DO UPDATE SET "
            + ",".join(f"{c}=excluded.{c}" for c in ROW_COLUMNS if c != "video_id")
        )
        for offset in range(0, len(rows), SQL_BATCH_SIZE):
            db.executemany(
                statement,
                [
                    tuple(row[c] for c in ROW_COLUMNS)
                    for row in rows[offset : offset + SQL_BATCH_SIZE]
                ],
            )
    return {
        "imported": len(rows),
        "new": sum(r["video_id"] not in stored for r in rows),
        "total": len(prospective),
        "expired_removed": expired,
    }


def csv_safe(value: Any) -> Any:
    # Prevent source titles from becoming formulas when CSV is opened in Excel.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def export_pilot(root: Path, output: Path, *, now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(UTC)
    with pilot_connection(root) as db, db:
        expired = purge_expired(db, now)
        rows = [
            dict(r)
            for r in db.execute("SELECT * FROM metadata ORDER BY channel, published_at, video_id")
        ]
    if not rows:
        raise ValueError("No unexpired metadata to export")
    # Never overwrite an existing export or a user's completed annotation sheet.
    output.mkdir(parents=True, exist_ok=False)
    columns = [c for c in ROW_COLUMNS if c != "record_hash"] + ["youtube_url"]
    with (output / "videos.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {c: csv_safe(row.get(c)) for c in columns}
                | {"youtube_url": f"https://www.youtube.com/watch?v={row['video_id']}"}
            )
    with (output / "labels-to-review.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        fields = [
            "video_id",
            "youtube_url",
            "confirmed_label",
            "confirmed_program",
            "episode_date",
            "reviewer",
            "notes",
        ]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(
            {
                "video_id": csv_safe(r["video_id"]),
                "youtube_url": f"https://www.youtube.com/watch?v={r['video_id']}",
            }
            for r in rows
        )
    features = []
    for row in rows:
        if row["published_at"] is None:
            continue  # Keep raw record; do not invent a missing feature timestamp.
        metadata = Metadata(
            title=row["title"],
            duration_seconds=row["duration_seconds"],
            published_at=aware(row["published_at"]),
            observed_at=aware(row["observed_at"]),
            channel=row["channel_id"],
            programs=[ProgramContext(name=p["name"]) for p in reference_programs(row["channel"])],
        )
        features.append({"video_id": row["video_id"], "metadata": metadata.model_dump(mode="json")})
    (output / "metadata.json").write_text(
        json.dumps(features, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    manifest = {
        "kind": "real_metadata_pilot_not_a_trained_model",
        "source": "caller_declared_youtube_api",
        "exported_at": now.isoformat(),
        "records": len(rows),
        "feature_records": len(features),
        "expires_at": min(
            aware(r["observed_at"]) + timedelta(days=RETENTION_DAYS) for r in rows
        ).isoformat(),
        "reference": "SM Analytics.xlsx / M - Th / 20 June 2024 / headers B1:F1, B21:F21, B39:F39",
        "programs": {c: reference_programs(c) for c in CHANNELS},
        "limitations": [
            "Historical program names only. Current schedules, aliases and playlist roles "
            "are unconfirmed.",
            "No predictions or labels are generated. All annotation cells start blank.",
            "No training/inference approval is implied. Existing production policy gates "
            "are unchanged.",
            "Counts are one observation per video, not view history. Re-import replaces it "
            "only with a newer observation.",
            "Metadata and labels require refresh or deletion by expires_at, "
            "including copied exports.",
            "No random train/test split: group episodes, duplicates, dates, programs and "
            "channels before evaluation.",
        ],
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return {"exported": len(rows), "feature_records": len(features), "expired_removed": expired}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data/report-metadata-pilot"))
    actions = parser.add_subparsers(dest="action", required=True)
    ingest = actions.add_parser("import")
    ingest.add_argument("input", type=Path)
    ingest.add_argument("--channel", choices=CHANNELS, required=True)
    ingest.add_argument("--channel-id", required=True)
    ingest.add_argument("--observed-at", type=aware, required=True)
    ingest.add_argument("--source", choices=["youtube_api"], required=True)
    export = actions.add_parser("export")
    export.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "import":
            result = import_export(
                args.root,
                args.input,
                channel=args.channel,
                channel_id=args.channel_id,
                observed_at=args.observed_at,
                source=args.source,
            )
        else:
            result = export_pilot(args.root, args.output)
        print(json.dumps(result))
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.exit(1, f"Metadata pilot: {exc}\n")


if __name__ == "__main__":
    main()
