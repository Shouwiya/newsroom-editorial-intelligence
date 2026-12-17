"""Loopback-only real API metadata demo. No synthetic seed, model, or collector worker.

The production application/tenant/retention/policy services are reused. Report
entries remain unassigned: importing metadata never authorizes derived analysis.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from io import StringIO
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.dependencies import DbSession
from app.config import Settings
from app.db import Database
from app.enums import ChannelKind, Provenance, Role
from app.metadata_pilot import aware, csv_safe, normalize_items, reference_programs
from app.metrics import ensure_utc
from app.models import Channel, Organization, Program, User, Video, VideoStatisticSnapshot
from app.security import CurrentUser, hash_password
from app.services.beta_program_report import CHANNELS
from app.services.program_matching import normalize_match_text

MARKER = "Real API metadata only. No synthetic seed or derived classification.\n"
SLUG = "real-metadata-pilot"
PKT = ZoneInfo("Asia/Karachi")


def demo_settings(root: Path) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        demo_mode=False,
        redis_url="",
        database_url=f"sqlite:///{(root / 'real.sqlite3').as_posix()}",
        secret_key=os.environ.get("NEI_METADATA_DEMO_SECRET", "loopback-only-real-demo-" * 3),
        auto_create_schema=False,
        youtube_api_key="",
        trusted_hosts=["127.0.0.1", "127.0.0.4", "testserver"],
        cors_origins=["http://127.0.0.4:4431"],
        public_app_url="http://127.0.0.4:4431",
        youtube_derived_analytics_external_approval=False,
        advanced_derived_metrics=False,
    )


def prepare(root: Path, intake: Path) -> dict[str, int]:
    """Create a NEW database only, validating all files before creating any records."""
    root, intake = root.resolve(), intake.resolve()
    clean = []
    now = datetime.now(UTC)
    for name in CHANNELS:
        payload = json.loads((intake / f"{name}.json").read_text(encoding="utf-8"))
        collection = payload["collection"]
        if collection["source"] != "youtube_api":
            raise ValueError("Official API intake required; no scraper fallback")
        rows = normalize_items(
            payload,
            channel=name,
            channel_id=payload["channel"]["id"],
            observed_at=aware(collection["completed_at"]),
            source="youtube_api",
            now=now,
        )
        for row in rows:
            actual = aware(collection["observed_at_by_video"][row["video_id"]])
            if not now - timedelta(days=30) < actual <= now:
                raise ValueError("A source observation is expired or in the future")
            if row["published_at"] is None or aware(row["published_at"]) > actual:
                raise ValueError("Missing or inconsistent publication evidence")
            row["observed_at"] = actual.isoformat()
        clean.append((name, payload, rows))
    if len({payload["channel"]["id"] for _, payload, _ in clean}) != len(CHANNELS):
        raise ValueError("Each reference channel must have a distinct API identity")
    root.mkdir(parents=True, exist_ok=False)
    database = Database(demo_settings(root).database_url)
    try:
        database.create_schema()
        with database.session() as db, db.begin():
            org = Organization(
                name="Newsroom real-data pilot",
                slug=SLUG,
                timezone="Asia/Karachi",
                branding={"name": "GNN Pilot", "synthetic_demo": False},
            )
            db.add(org)
            db.flush()
            db.add(
                User(
                    organization_id=org.id,
                    name="Local pilot administrator",
                    email="admin@demo.gnn.local",
                    password_hash=hash_password("DemoPassword!123"),
                    role=Role.ADMINISTRATOR,
                )
            )
            for name, payload, rows in clean:
                sn = payload["channel"]["snippet"]
                channel = Channel(
                    organization_id=org.id,
                    youtube_channel_id=payload["channel"]["id"],
                    name=sn["title"],
                    handle=sn.get("customUrl"),
                    thumbnail_url=sn.get("thumbnails", {}).get("default", {}).get("url"),
                    kind=ChannelKind.OWNED if name == "GNN" else ChannelKind.COMPETITOR,
                    synthetic=False,
                    provenance=Provenance.YOUTUBE_PUBLIC,
                    last_successfully_refreshed_at=max(aware(r["observed_at"]) for r in rows),
                )
                db.add(channel)
                db.flush()
                for p in reference_programs(name):
                    db.add(
                        Program(
                            organization_id=org.id,
                            channel_id=channel.id,
                            canonical_name=p["name"],
                            normalized_name=normalize_match_text(p["name"]),
                            notes="Historical reference context; current schedule unconfirmed.",
                        )
                    )
                for row in rows:
                    observed = aware(row["observed_at"])
                    video = Video(
                        channel_id=channel.id,
                        youtube_video_id=row["video_id"],
                        title=row["title"],
                        published_at=aware(row["published_at"]),
                        duration_seconds=row["duration_seconds"],
                        synthetic=False,
                        provenance=Provenance.YOUTUBE_PUBLIC,
                        first_discovered_at=observed,
                        last_metadata_refresh_at=observed,
                        compliance_refresh_due_at=observed + timedelta(days=30),
                        metadata_hash=sha256(json.dumps(row, sort_keys=True).encode()).hexdigest(),
                        source_audit={
                            "collector": "provided-scraper-official-api",
                            "dataset": SLUG,
                            "observed_at": row["observed_at"],
                            "type_unconfirmed": True,
                            "scraper_sha256": payload["collection"].get("scraper_sha256"),
                        },
                    )
                    db.add(video)
                    db.flush()
                    db.add(
                        VideoStatisticSnapshot(
                            video_id=video.id,
                            observed_at=observed,
                            observation_window_start=observed,
                            view_count=row["view_count"],
                            like_count=row["like_count"],
                            comment_count=row["comment_count"],
                            source=Provenance.YOUTUBE_PUBLIC,
                            validity_status="valid",
                        )
                    )
        (root / "REAL_METADATA_ONLY").write_text(MARKER, encoding="utf-8")
        return {"channels": len(clean), "videos": sum(len(r) for _, _, r in clean)}
    finally:
        database.engine.dispose()


def report_data(
    db: DbSession,
    organization: str,
    channel_id: str | None,
    report_date: date | None,
    offset: int = 0,
    limit: int = 50,
) -> dict[str, Any]:
    channels = list(
        db.scalars(
            select(Channel)
            .where(
                Channel.organization_id == organization,
                Channel.synthetic.is_(False),
                Channel.provenance == Provenance.YOUTUBE_PUBLIC,
            )
            .order_by(Channel.name)
        )
    )
    if channel_id and channel_id not in {c.id for c in channels}:
        raise HTTPException(404, "Channel unavailable")
    videos = list(
        db.scalars(
            select(Video)
            .join(Channel)
            .where(
                Channel.organization_id == organization,
                Channel.synthetic.is_(False),
                Channel.provenance == Provenance.YOUTUBE_PUBLIC,
                Video.synthetic.is_(False),
                Video.provenance == Provenance.YOUTUBE_PUBLIC,
                Video.compliance_refresh_due_at > datetime.now(UTC),
            )
            .options(selectinload(Video.snapshots))
            .order_by(Video.published_at.desc(), Video.youtube_video_id)
        )
    )
    dates = sorted(
        {ensure_utc(v.published_at).astimezone(PKT).date().isoformat() for v in videos},
        reverse=True,
    )
    scope = [
        v
        for v in videos
        if (not channel_id or v.channel_id == channel_id)
        and (not report_date or ensure_utc(v.published_at).astimezone(PKT).date() == report_date)
    ]
    items = []
    for v in scope[offset : offset + limit]:
        valid = [
            s
            for s in v.snapshots
            if s.source == Provenance.YOUTUBE_PUBLIC and s.validity_status == "valid"
        ]
        latest = max(valid, key=lambda s: ensure_utc(s.observed_at)) if valid else None
        items.append(
            {
                "id": v.id,
                "youtube_id": v.youtube_video_id,
                "title": v.title,
                "channel": next(c.name for c in channels if c.id == v.channel_id),
                "published_at": ensure_utc(v.published_at).isoformat(),
                "duration_seconds": v.duration_seconds,
                "views": latest.view_count if latest else None,
                "likes": latest.like_count if latest else None,
                "comments": latest.comment_count if latest else None,
                "observed_at": ensure_utc(latest.observed_at).isoformat() if latest else None,
                "classification": "unassigned",
                "episode_date": None,
            }
        )
    return {
        "synthetic": False,
        "mode": "real_api_metadata",
        "total": len(scope),
        "dataset_total": len(videos),
        "offset": offset,
        "items": items,
        "available_dates": dates,
        "report_date": report_date.isoformat() if report_date else "",
        "channel_id": channel_id or "",
        "channels": [
            {"id": c.id, "name": c.name, "videos": sum(v.channel_id == c.id for v in videos)}
            for c in channels
        ],
        "classification_enabled": False,
        "timezone": "Asia/Karachi",
    }


def create_real_app() -> FastAPI:
    from app.main import create_app

    root = Path(os.environ["NEI_REAL_METADATA_ROOT"]).resolve()
    if (root / "REAL_METADATA_ONLY").read_text(encoding="utf-8") != MARKER:
        raise ValueError("Only explicitly prepared real metadata storage is accepted")
    settings = demo_settings(root)
    application = create_app(settings=settings)
    with application.state.database.session() as db:
        organization = db.scalars(select(Organization.id).where(Organization.slug == SLUG)).one()

    @application.get("/api/metadata-demo/report")
    def report(
        user: CurrentUser,
        db: DbSession,
        channel_id: str | None = None,
        report_date: date | None = None,
        offset: int = Query(default=0, ge=0, le=2500),
    ) -> dict[str, Any]:
        if user.organization_id != organization:
            raise HTTPException(404, "Metadata workspace unavailable")
        return report_data(db, organization, channel_id, report_date, offset)

    @application.get("/api/metadata-demo/report.csv")
    def download(
        user: CurrentUser,
        db: DbSession,
        channel_id: str | None = None,
        report_date: date | None = None,
    ) -> Response:
        if user.organization_id != organization:
            raise HTTPException(404, "Metadata workspace unavailable")
        data = report_data(db, organization, channel_id, report_date, limit=2500)
        stream = StringIO(newline="")
        fields = [
            "youtube_url",
            "channel",
            "title",
            "published_at",
            "duration_seconds",
            "views",
            "likes",
            "comments",
            "observed_at",
            "confirmed_class",
            "confirmed_program",
            "confirmed_episode_date",
        ]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for item in data["items"]:
            writer.writerow(
                {k: csv_safe(item.get(k)) for k in fields}
                | {"youtube_url": f"https://www.youtube.com/watch?v={item['youtube_id']}"}
            )
        return Response(
            "\ufeff" + stream.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="real-upload-evidence.csv"',
                "Cache-Control": "private, no-store",
            },
        )

    return application


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", type=Path, required=True)
    parser.add_argument("--intake", type=Path, required=True)
    args = parser.parse_args()
    print(prepare(args.prepare, args.intake))
