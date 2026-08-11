from __future__ import annotations

import csv
import html
from datetime import UTC, date, datetime, time, timedelta
from io import StringIO
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings
from app.enums import Provenance
from app.errors import AppError
from app.metrics import ensure_utc
from app.models import (
    Channel,
    CollectionJob,
    Program,
    Video,
    VideoProgramMatch,
    VideoUploadClassification,
)
from app.observation_metrics import Observation, calculate_observation_metrics
from app.youtube_policy import organization_youtube_derivation_allowed

REPORT_HOURS = {"daily": 24, "48_hour": 48, "weekly": 24 * 7}
REPORT_VERSION = "report-v3"
SNAPSHOT_SCHEMA_VERSION = "stored-report-v3"

RAW_REPORT_STYLE = """
:root {
  color: #1b1b1b;
  background: #f4f2ee;
  font: 14px/1.45 Inter, system-ui, sans-serif;
}
* { box-sizing: border-box; }
body { max-width: 1120px; margin: 0 auto; padding: 36px 28px 64px; }
header {
  padding: 28px;
  background: #fff;
  border-top: 6px solid #7b1e25;
  box-shadow: 0 4px 20px #0000000d;
}
h1 { margin: 4px 0 8px; font: 700 32px/1.1 Georgia, serif; }
h2 { margin: 0 0 8px; font: 700 22px/1.2 Georgia, serif; }
h3 { margin: 0; font-size: 16px; }
p { margin: 6px 0; }
.eyebrow {
  color: #7b1e25;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: .12em;
  text-transform: uppercase;
}
.lede { max-width: 70ch; color: #555; }
.report-section {
  margin-top: 24px;
  padding: 24px;
  background: #fff;
  border: 1px solid #d8d4ce;
}
.summary-grid {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 10px;
  margin-top: 18px;
}
.summary-grid div { padding: 14px; background: #f6f4f0; }
.summary-grid strong { display: block; font-size: 22px; }
.summary-grid span, .section-meta, small { color: #62605d; font-size: 12px; }
table { width: 100%; margin-top: 14px; border-collapse: collapse; }
th, td {
  padding: 9px 8px;
  border-bottom: 1px solid #ddd8d1;
  text-align: left;
  vertical-align: top;
}
thead th {
  color: #5b5650;
  font-size: 11px;
  letter-spacing: .04em;
  text-transform: uppercase;
}
tbody th { font-weight: 650; }
.number { text-align: right; font-variant-numeric: tabular-nums; }
a { color: #5c151b; }
.warning {
  display: block;
  margin-top: 18px;
  padding: 12px 14px;
  border-left: 4px solid #7b1e25;
  background: #fff8eb;
}
.exception-list { margin: 14px 0 0; padding-left: 20px; }
.exception-list li + li { margin-top: 8px; }
.empty { color: #62605d; }
.evidence { overflow-x: auto; }
.methodology { background: #efede9; }
.source-note { margin-top: 14px; color: #555; font-size: 12px; }
@media (max-width: 760px) {
  body { padding: 16px; }
  .summary-grid { grid-template-columns: repeat(2, 1fr); }
  .report-section { padding: 16px; }
  table { font-size: 12px; }
}
@media print {
  @page { size: A4; margin: 13mm; }
  :root { background: #fff; font-size: 9pt; }
  body { max-width: none; padding: 0; }
  header { padding: 0 0 12pt; box-shadow: none; }
  h1 { font-size: 22pt; }
  .report-section { margin-top: 12pt; padding: 0; border: 0; }
  .summary-grid { grid-template-columns: repeat(5, 1fr); }
  thead { display: table-header-group; }
  tr, .summary-grid div, .channel-section { break-inside: avoid; }
  .evidence { overflow: visible; break-before: page; }
  .methodology { background: #fff; break-before: page; }
  a { color: #000; text-decoration: none; }
  th, td { padding: 5pt 4pt; }
  .warning { border: 1pt solid #777; }
}
"""


def _report_window(
    settings: Settings,
    *,
    report_type: str,
    coverage_start: datetime | None,
    coverage_end: datetime | None,
    report_date: date | None,
    broadcast_slot: time | None,
) -> tuple[datetime, datetime]:
    if report_type == "custom":
        if coverage_start is None or coverage_end is None:
            raise AppError(
                "invalid_report_window",
                "Custom reports require a start and end time.",
                status_code=422,
            )
        start = ensure_utc(coverage_start)
        end = ensure_utc(coverage_end)
    elif report_type == "slot":
        if report_date is None or broadcast_slot is None:
            raise AppError(
                "invalid_report_window",
                "Slot reports require a report date and broadcast slot.",
                status_code=422,
            )
        timezone = ZoneInfo(settings.timezone)
        local_start = datetime.combine(report_date, time.min, tzinfo=timezone)
        start = local_start.astimezone(UTC)
        end = (local_start + timedelta(days=1)).astimezone(UTC)
    else:
        hours = REPORT_HOURS.get(report_type)
        if hours is None:
            raise AppError(
                "unsupported_report_type",
                "Unsupported report type.",
                status_code=422,
            )
        end = ensure_utc(coverage_end or datetime.now(UTC))
        start = end - timedelta(hours=hours)
    if start >= end or end - start > timedelta(days=31):
        raise AppError(
            "invalid_report_window",
            "The report window must be positive and no longer than 31 days.",
            status_code=422,
        )
    return start, end


def _schedule_applies(program: Program, report_date: date, broadcast_slot: time) -> bool:
    weekday = report_date.strftime("%A").casefold()
    for schedule in program.schedules:
        if schedule.broadcast_time != broadcast_slot:
            continue
        if schedule.effective_start and report_date < schedule.effective_start:
            continue
        if schedule.effective_end and report_date > schedule.effective_end:
            continue
        if weekday not in {day.casefold() for day in schedule.broadcast_days}:
            continue
        return True
    return False


def _channel_freshness(
    channel: Channel,
    *,
    generated_at: datetime,
    stale_multiplier: float,
) -> dict[str, Any]:
    observed = channel.last_successfully_refreshed_at
    if observed is None:
        return {
            "channel_id": channel.id,
            "channel_name": channel.name,
            "state": "missing",
            "last_success": None,
            "expected_cadence_minutes": channel.collection_frequency_minutes,
            "reason": "No successful collection is recorded for this active channel.",
        }
    observed_utc = ensure_utc(observed)
    overdue_after = timedelta(minutes=channel.collection_frequency_minutes * stale_multiplier)
    overdue = generated_at - observed_utc > overdue_after
    return {
        "channel_id": channel.id,
        "channel_name": channel.name,
        "state": "overdue" if overdue else "fresh",
        "last_success": observed_utc.isoformat(),
        "expected_cadence_minutes": channel.collection_frequency_minutes,
        "reason": (
            "The last success is outside the configured cadence grace threshold."
            if overdue
            else "Updated within the configured cadence grace threshold."
        ),
    }


def _observations(video: Video, coverage_end: datetime) -> list[Observation]:
    return [
        Observation(
            id=snapshot.id,
            observed_at=ensure_utc(snapshot.observed_at),
            views=snapshot.view_count,
            likes=snapshot.like_count,
            comments=snapshot.comment_count,
        )
        for snapshot in video.snapshots
        if snapshot.validity_status == "valid"
        and snapshot.source == video.provenance
        and ensure_utc(snapshot.observed_at) <= coverage_end
    ]


def _metric_value(metric: dict[str, Any] | None) -> int | float | None:
    if not metric or metric.get("status") not in {
        "available",
        "provisional",
        "source_correction",
    }:
        return None
    value = metric.get("value")
    return value if isinstance(value, (int, float)) else None


def _video_row(
    video: Video,
    *,
    channel: Channel,
    program_match: VideoProgramMatch | None,
    program: Program | None,
    classification: VideoUploadClassification | None,
    coverage_end: datetime,
    generated_at: datetime,
    checkpoint: str,
    stale_multiplier: float,
) -> dict[str, Any]:
    observations = _observations(video, coverage_end)
    metrics = calculate_observation_metrics(
        observations,
        published_at=ensure_utc(video.published_at),
        as_of=coverage_end,
    )
    current = metrics["current"]
    selected_metric = (
        {
            "value": current["views"],
            "status": "available" if current["views"] is not None else "unavailable",
            "observed_at": (
                metrics["observation_window"]["to"] if metrics["observation_window"] else None
            ),
        }
        if checkpoint == "current"
        else metrics["checkpoints"][checkpoint]
    )
    last_refreshed = metrics["observation_window"]["to"] if metrics["observation_window"] else None
    if video.availability_status.value != "available":
        freshness = video.availability_status.value
    elif last_refreshed is None:
        freshness = "missing"
    else:
        threshold = timedelta(minutes=channel.collection_frequency_minutes * stale_multiplier)
        freshness = (
            "overdue"
            if generated_at - ensure_utc(datetime.fromisoformat(last_refreshed)) > threshold
            else "fresh"
        )
    six_hour = metrics["metrics"]["views_gained_6h"]
    twenty_four_hour = metrics["metrics"]["views_gained_24h"]
    youtube_url = f"https://www.youtube.com/watch?v={quote(video.youtube_video_id, safe='-_')}"
    return {
        "video_id": video.id,
        "youtube_video_id": video.youtube_video_id,
        "youtube_url": youtube_url,
        "title": video.title,
        "channel_id": channel.id,
        "channel_name": channel.name,
        "program_id": program.id if program else None,
        "program_name": program.canonical_name if program else None,
        "published_at": ensure_utc(video.published_at).isoformat(),
        "current_views": current["views"],
        "views": current["views"],
        "current_likes": current["likes"],
        "current_comments": current["comments"],
        "selected_checkpoint": checkpoint,
        "selected_views": selected_metric.get("value"),
        "selected_checkpoint_status": selected_metric.get("status", "unavailable"),
        "selected_checkpoint_observed_at": selected_metric.get("observed_at"),
        "views_gained_6h": _metric_value(six_hour),
        "views_gained_6h_status": six_hour.get("status"),
        "views_gained_24h": _metric_value(twenty_four_hour),
        "views_gained_24h_status": twenty_four_hour.get("status"),
        "observation_count": metrics["unique_observation_count"],
        "last_refreshed_at": last_refreshed,
        "freshness_status": freshness,
        "collection_timestamp": (
            ensure_utc(video.last_metadata_refresh_at).isoformat()
            if video.last_metadata_refresh_at
            else ensure_utc(video.first_discovered_at).isoformat()
        ),
        "upload_classification": (classification.classification if classification else "unknown"),
        "classification_method": classification.method if classification else None,
        "classification_confidence": classification.confidence if classification else None,
        "classification_review_status": (
            classification.review_status if classification else "pending"
        ),
        "video_type": video.video_type.value,
        "event_state": video.event_state.value,
        "event_type_source": video.event_type_source.value,
        "availability_status": video.availability_status.value,
        "deleted_or_private": video.availability_status.value in {"deleted", "private"},
        "mapping_method": program_match.method if program_match else None,
        "mapping_confidence": program_match.confidence if program_match else None,
        "mapping_review_status": (program_match.review_status if program_match else "unresolved"),
        "provenance": video.provenance.value,
        "synthetic": video.synthetic,
    }


def _raw_video_row(
    video: Video,
    *,
    channel: Channel,
    coverage_end: datetime,
    generated_at: datetime,
    checkpoint: str,
    stale_multiplier: float,
) -> dict[str, Any]:
    observations = calculate_observation_metrics(
        _observations(video, coverage_end),
        published_at=ensure_utc(video.published_at),
        as_of=coverage_end,
    )
    current = observations["current"]
    selected = (
        {
            "value": current["views"],
            "status": "available" if current["views"] is not None else "unavailable",
            "observed_at": (
                observations["observation_window"]["to"]
                if observations["observation_window"]
                else None
            ),
        }
        if checkpoint == "current"
        else observations["checkpoints"][checkpoint]
    )
    last_refreshed = (
        observations["observation_window"]["to"] if observations["observation_window"] else None
    )
    if video.availability_status.value != "available":
        freshness = video.availability_status.value
    elif last_refreshed is None:
        freshness = "missing"
    else:
        threshold = timedelta(minutes=channel.collection_frequency_minutes * stale_multiplier)
        freshness = (
            "overdue"
            if generated_at - ensure_utc(datetime.fromisoformat(last_refreshed)) > threshold
            else "fresh"
        )
    lifecycle = (
        video.source_audit.get("youtube_lifecycle", {})
        if isinstance(video.source_audit.get("youtube_lifecycle"), dict)
        else {}
    )
    movement_6h = observations["metrics"]["views_gained_6h"]
    movement_24h = observations["metrics"]["views_gained_24h"]
    return {
        "video_id": video.id,
        "youtube_video_id": video.youtube_video_id,
        "youtube_url": (
            f"https://www.youtube.com/watch?v={quote(video.youtube_video_id, safe='-_')}"
        ),
        "title": video.title,
        "description": video.description,
        "thumbnail_url": next(
            (
                str(value["url"])
                for key in ("maxres", "standard", "high", "medium", "default")
                if isinstance((value := video.thumbnails.get(key)), dict) and value.get("url")
            ),
            None,
        ),
        "channel_id": channel.id,
        "youtube_channel_id": channel.youtube_channel_id,
        "youtube_channel_url": (
            f"https://www.youtube.com/channel/{quote(channel.youtube_channel_id, safe='-_')}"
        ),
        "channel_name": channel.name,
        "published_at": ensure_utc(video.published_at).isoformat(),
        "duration_seconds": video.duration_seconds,
        "current_views": current["views"],
        "current_likes": current["likes"],
        "current_comments": current["comments"],
        "selected_checkpoint": checkpoint,
        "selected_views": selected.get("value"),
        "selected_checkpoint_status": selected.get("status", "unavailable"),
        "views_gained_6h": _metric_value(movement_6h),
        "views_gained_6h_status": movement_6h.get("status"),
        "views_gained_24h": _metric_value(movement_24h),
        "views_gained_24h_status": movement_24h.get("status"),
        "observation_count": observations["unique_observation_count"],
        "last_refreshed_at": last_refreshed,
        "freshness_status": freshness,
        "collection_timestamp": (
            ensure_utc(video.last_metadata_refresh_at).isoformat()
            if video.last_metadata_refresh_at
            else ensure_utc(video.first_discovered_at).isoformat()
        ),
        "live_broadcast_content": lifecycle.get("live_broadcast_content"),
        "live_status": video.live_status,
        "event_state": video.event_state.value,
        "scheduled_start_time": lifecycle.get("scheduledStartTime"),
        "actual_start_time": lifecycle.get("actualStartTime"),
        "actual_end_time": lifecycle.get("actualEndTime"),
        "availability_status": video.availability_status.value,
        "provenance": video.provenance.value,
        "synthetic": video.synthetic,
    }


def _raw_report_presentation(
    *,
    rows: list[dict[str, Any]],
    channels: list[Channel],
    channel_freshness: list[dict[str, Any]],
    timezone_name: str,
) -> dict[str, Any]:
    """Build a factual, presentation-oriented index over immutable raw rows."""

    ordered_rows = sorted(
        rows,
        key=lambda item: (
            str(item.get("published_at") or ""),
            str(item.get("video_id") or ""),
        ),
        reverse=True,
    )
    freshness_by_channel = {str(item.get("channel_id")): item for item in channel_freshness}
    channel_sections = []
    for channel in sorted(channels, key=lambda item: item.name.casefold()):
        channel_rows = [item for item in ordered_rows if item.get("channel_id") == channel.id]
        freshness = freshness_by_channel.get(channel.id, {})
        channel_sections.append(
            {
                "channel_id": channel.id,
                "youtube_channel_id": channel.youtube_channel_id,
                "youtube_channel_url": (
                    "https://www.youtube.com/channel/"
                    f"{quote(channel.youtube_channel_id, safe='-_')}"
                ),
                "channel_name": channel.name,
                "upload_count": len(channel_rows),
                "freshness_status": freshness.get("state", "missing"),
                "last_success": freshness.get("last_success"),
                "recent_video_ids": [item["video_id"] for item in channel_rows[:5]],
            }
        )

    report_timezone = ZoneInfo(timezone_name)
    activity_by_date: dict[str, dict[str, Any]] = {}
    for row in ordered_rows:
        published_at = row.get("published_at")
        if not isinstance(published_at, str):
            continue
        local_date = (
            ensure_utc(datetime.fromisoformat(published_at)).astimezone(report_timezone).date()
        )
        date_key = local_date.isoformat()
        activity = activity_by_date.setdefault(
            date_key,
            {"date": date_key, "upload_count": 0, "channel_names": set()},
        )
        activity["upload_count"] += 1
        activity["channel_names"].add(str(row.get("channel_name") or "Unknown channel"))
    recent_activity = [
        {
            "date": item["date"],
            "upload_count": item["upload_count"],
            "channel_count": len(item["channel_names"]),
            "channel_names": sorted(item["channel_names"], key=str.casefold),
        }
        for item in sorted(activity_by_date.values(), key=lambda item: item["date"], reverse=True)
    ]

    exceptions: list[dict[str, Any]] = []
    attention_channels = [
        item for item in channel_freshness if item.get("state") in {"overdue", "missing"}
    ]
    for item in attention_channels:
        exceptions.append(
            {
                "code": f"channel_{item.get('state')}",
                "title": f"{item.get('channel_name')} collection {item.get('state')}",
                "detail": item.get("reason"),
                "channel_id": item.get("channel_id"),
            }
        )
    missing_observations = sum((item.get("observation_count") or 0) == 0 for item in rows)
    if missing_observations:
        exceptions.append(
            {
                "code": "missing_observations",
                "title": "Uploads without statistical observations",
                "detail": (
                    f"{missing_observations} upload(s) have no valid stored statistical "
                    "observation at the report cutoff."
                ),
            }
        )
    unavailable_counts = {
        "views": sum(item.get("current_views") is None for item in rows),
        "likes": sum(item.get("current_likes") is None for item in rows),
        "comments": sum(item.get("current_comments") is None for item in rows),
    }
    if any(unavailable_counts.values()):
        exceptions.append(
            {
                "code": "unavailable_statistics",
                "title": "Unavailable public statistics",
                "detail": (
                    f"Views unavailable for {unavailable_counts['views']} upload(s); "
                    f"likes for {unavailable_counts['likes']}; comments for "
                    f"{unavailable_counts['comments']}."
                ),
            }
        )
    unavailable_uploads = sum(item.get("availability_status") != "available" for item in rows)
    if unavailable_uploads:
        exceptions.append(
            {
                "code": "unavailable_uploads",
                "title": "Uploads no longer publicly available",
                "detail": (
                    f"{unavailable_uploads} upload(s) have a source availability state other "
                    "than available."
                ),
            }
        )

    recent_movement_available = sum(
        isinstance(item.get("views_gained_24h"), (int, float))
        or isinstance(item.get("views_gained_6h"), (int, float))
        for item in rows
    )
    return {
        "version": "raw-newsroom-v1",
        "executive_summary": {
            "upload_count": len(rows),
            "monitored_channel_count": len(channels),
            "channels_with_uploads": len({item.get("channel_id") for item in rows}),
            "current_views_available": sum(item.get("current_views") is not None for item in rows),
            "recent_movement_available": recent_movement_available,
            "attention_channel_count": len(attention_channels),
        },
        # Publication time is a source field, so this selection does not create a
        # performance ranking across monitored channel owners.
        "key_upload_ids": [item["video_id"] for item in ordered_rows[:6]],
        "key_upload_order": "published_at_desc",
        "recent_activity": recent_activity,
        "channel_sections": channel_sections,
        "exceptions": exceptions,
    }


def _empty_program_group(program: Program, channel: Channel) -> dict[str, Any]:
    return {
        "channel_id": channel.id,
        "channel_name": channel.name,
        "program_id": program.id,
        "program_name": program.canonical_name,
        "clips": [],
        "full_programs": [],
        "other_uploads": [],
        "clip_count": 0,
        "clip_views": 0,
        "full_program_views": 0,
        "combined_upload_views": 0,
        "missing_selected_views": 0,
        "ranking": None,
    }


def _finalize_program_groups(groups: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    rows = list(groups.values())
    for row in rows:
        row["clip_count"] = len(row["clips"])
        row["clip_views"] = sum(
            item["selected_views"]
            for item in row["clips"]
            if isinstance(item.get("selected_views"), (int, float))
        )
        row["full_program_views"] = sum(
            item["selected_views"]
            for item in row["full_programs"]
            if isinstance(item.get("selected_views"), (int, float))
        )
        all_uploads = row["clips"] + row["full_programs"] + row["other_uploads"]
        values = [
            item["selected_views"]
            for item in all_uploads
            if isinstance(item.get("selected_views"), (int, float))
        ]
        row["combined_upload_views"] = sum(values)
        row["missing_selected_views"] = len(all_uploads) - len(values)
    rows.sort(
        key=lambda item: (
            -item["combined_upload_views"],
            item["channel_name"].casefold(),
            item["program_name"].casefold(),
        )
    )
    rank = 0
    for row in rows:
        if row["clips"] or row["full_programs"] or row["other_uploads"]:
            rank += 1
            row["ranking"] = rank
    return rows


def build_stored_report_snapshot(
    session: Session,
    *,
    settings: Settings,
    organization_id: str,
    report_type: str,
    coverage_start: datetime | None = None,
    coverage_end: datetime | None = None,
    report_date: date | None = None,
    broadcast_slot: time | None = None,
    channel_ids: list[str] | None = None,
    checkpoint: str = "current",
) -> tuple[datetime, datetime, dict[str, Any], dict[str, Any], dict[str, Any]]:
    if not settings.basic_reporting_enabled:
        raise AppError(
            "basic_reporting_disabled",
            "Basic reporting is disabled in runtime configuration.",
            status_code=409,
        )
    generated_at = datetime.now(UTC)
    start, end = _report_window(
        settings,
        report_type=report_type,
        coverage_start=coverage_start,
        coverage_end=coverage_end,
        report_date=report_date,
        broadcast_slot=broadcast_slot,
    )
    requested_channel_ids = list(dict.fromkeys(channel_ids or []))
    channel_statement = select(Channel).where(
        Channel.organization_id == organization_id,
        Channel.is_active.is_(True),
    )
    if requested_channel_ids:
        channel_statement = channel_statement.where(Channel.id.in_(requested_channel_ids))
    channels = list(session.scalars(channel_statement.order_by(Channel.name)).all())
    if requested_channel_ids and {item.id for item in channels} != set(requested_channel_ids):
        raise AppError(
            "invalid_report_channels",
            "Every selected channel must be an active channel in this organization.",
            status_code=422,
        )
    selected_channel_ids = [channel.id for channel in channels]
    channel_by_id = {channel.id: channel for channel in channels}

    derived_enabled = organization_youtube_derivation_allowed(
        session,
        organization_id=organization_id,
        provenance=Provenance.YOUTUBE_PUBLIC,
        settings=settings,
    )
    if not derived_enabled:
        videos = list(
            session.scalars(
                select(Video)
                .where(
                    Video.channel_id.in_(selected_channel_ids or ["__none__"]),
                    Video.published_at >= start,
                    Video.published_at < end,
                )
                .options(selectinload(Video.snapshots))
                .order_by(Video.published_at.desc(), Video.id)
            )
            .unique()
            .all()
        )
        raw_video_rows = [
            _raw_video_row(
                video,
                channel=channel_by_id[video.channel_id],
                coverage_end=end,
                generated_at=generated_at,
                checkpoint=checkpoint,
                stale_multiplier=settings.freshness_stale_multiplier,
            )
            for video in videos
        ]
        channel_freshness = [
            _channel_freshness(
                channel,
                generated_at=generated_at,
                stale_multiplier=settings.freshness_stale_multiplier,
            )
            for channel in channels
        ]
        latest_collection = max(
            (
                ensure_utc(channel.last_successfully_refreshed_at)
                for channel in channels
                if channel.last_successfully_refreshed_at
            ),
            default=None,
        )
        fresh_count = sum(item["state"] == "fresh" for item in channel_freshness)
        overdue_count = sum(item["state"] == "overdue" for item in channel_freshness)
        missing_count = sum(item["state"] == "missing" for item in channel_freshness)
        latest_job = session.scalar(
            select(CollectionJob)
            .where(
                CollectionJob.organization_id == organization_id,
                CollectionJob.finished_at.is_not(None),
            )
            .order_by(CollectionJob.finished_at.desc())
            .limit(1)
        )
        freshness_state = (
            "stale" if overdue_count or missing_count else "fresh" if channels else "unknown"
        )
        data_freshness = {
            "state": freshness_state,
            "message": (
                f"{fresh_count} of {len(channels)} active channels are within schedule."
                if channels
                else "No active monitored channels are available for this report."
            ),
            "generated_at": generated_at.isoformat(),
            "latest_system_collection_activity": (
                ensure_utc(latest_job.finished_at).isoformat()
                if latest_job and latest_job.finished_at
                else None
            ),
            "latest_successful_channel_refresh": (
                latest_collection.isoformat() if latest_collection else None
            ),
            "active_channels": len(channels),
            "fresh_channels": fresh_count,
            "overdue_channels": overdue_count,
            "missing_channels": missing_count,
            "channels": channel_freshness,
        }
        configuration = {
            "report_type": report_type,
            "coverage_start": start.isoformat(),
            "coverage_end": end.isoformat(),
            "report_date": report_date.isoformat() if report_date else None,
            "broadcast_slot": broadcast_slot.isoformat() if broadcast_slot else None,
            "channel_ids": requested_channel_ids,
            "checkpoint": checkpoint,
            "timezone": settings.timezone,
        }
        synthetic_present = any(item["synthetic"] for item in raw_video_rows)
        live_present = any(not item["synthetic"] for item in raw_video_rows)
        raw_content = {
            "report_type": report_type,
            "report_mode": "pre_approval_raw_only",
            "coverage_window": {"start": start.isoformat(), "end": end.isoformat()},
            "data_cutoff": end.isoformat(),
            "configuration": configuration,
            "executive_briefing": (
                f"{len(raw_video_rows)} stored uploads from {len(channels)} active monitored "
                "channels fall within this raw-data report window."
            ),
            "presentation": _raw_report_presentation(
                rows=raw_video_rows,
                channels=channels,
                channel_freshness=channel_freshness,
                timezone_name=settings.timezone,
            ),
            "video_table": raw_video_rows,
            "methodology": {
                "version": REPORT_VERSION,
                "mode": "pre_approval_raw_only",
                "provider_requests_during_generation": 0,
                "requires_live_youtube_policy": False,
                "views_definition": (
                    "Counts are the latest valid stored YouTube observations no later "
                    "than the cutoff; movement is simple subtraction between observations."
                ),
                "limitations": [
                    "Configured channels are not all of YouTube.",
                    "Missing observations are not interpolated.",
                    "No program, format, event-type, topic, ranking, score, recommendation, "
                    "or other derived intelligence is included.",
                ],
            },
            "synthetic_data": {
                "present": synthetic_present,
                "label": "Synthetic Demo Data" if synthetic_present else None,
                "mixed_with_live": synthetic_present and live_present,
                "warning": (
                    "This snapshot mixes synthetic and non-synthetic rows."
                    if synthetic_present and live_present
                    else "Every row in this snapshot is synthetic demonstration data."
                    if synthetic_present
                    else None
                ),
            },
        }
        return start, end, configuration, raw_content, data_freshness

    programs = list(
        session.scalars(
            select(Program)
            .where(
                Program.organization_id == organization_id,
                Program.channel_id.in_(selected_channel_ids or ["__none__"]),
                Program.is_active.is_(True),
            )
            .options(selectinload(Program.schedules))
            .order_by(Program.canonical_name)
        ).all()
    )
    slot_programs = (
        [
            program
            for program in programs
            if report_date is not None
            and broadcast_slot is not None
            and _schedule_applies(program, report_date, broadcast_slot)
        ]
        if report_type == "slot"
        else programs
    )
    slot_program_ids = {program.id for program in slot_programs}

    video_statement = (
        select(Video)
        .where(
            Video.channel_id.in_(selected_channel_ids or ["__none__"]),
            Video.published_at >= start,
            Video.published_at < end,
        )
        .options(selectinload(Video.snapshots))
        .order_by(Video.published_at.desc(), Video.id)
    )
    videos = list(session.scalars(video_statement).unique().all())
    video_ids = [video.id for video in videos]
    matches = {
        item.video_id: item
        for item in session.scalars(
            select(VideoProgramMatch).where(
                VideoProgramMatch.video_id.in_(video_ids or ["__none__"])
            )
        ).all()
    }
    classifications = {
        item.video_id: item
        for item in session.scalars(
            select(VideoUploadClassification).where(
                VideoUploadClassification.video_id.in_(video_ids or ["__none__"])
            )
        ).all()
    }
    program_by_id = {program.id: program for program in programs}

    groups = {
        program.id: _empty_program_group(program, channel_by_id[program.channel_id])
        for program in slot_programs
    }
    video_rows: list[dict[str, Any]] = []
    unassigned: list[dict[str, Any]] = []
    non_slot_upload_count = 0
    for video in videos:
        match = matches.get(video.id)
        program = program_by_id.get(match.program_id) if match and match.program_id else None
        if report_type == "slot" and program and program.id not in slot_program_ids:
            non_slot_upload_count += 1
            continue
        row = _video_row(
            video,
            channel=channel_by_id[video.channel_id],
            program_match=match,
            program=program,
            classification=classifications.get(video.id),
            coverage_end=end,
            generated_at=generated_at,
            checkpoint=checkpoint,
            stale_multiplier=settings.freshness_stale_multiplier,
        )
        video_rows.append(row)
        if program is None or program.id not in groups:
            unassigned.append(row)
            continue
        classification = row["upload_classification"]
        if classification == "clip_chunk":
            groups[program.id]["clips"].append(row)
        elif classification == "full_program":
            groups[program.id]["full_programs"].append(row)
        else:
            groups[program.id]["other_uploads"].append(row)

    program_groups = _finalize_program_groups(groups)
    top_videos = sorted(
        video_rows,
        key=lambda item: (
            -(item["selected_views"] if isinstance(item["selected_views"], (int, float)) else -1),
            item["title"].casefold(),
        ),
    )[:10]

    channel_freshness = [
        _channel_freshness(
            channel,
            generated_at=generated_at,
            stale_multiplier=settings.freshness_stale_multiplier,
        )
        for channel in channels
    ]
    fresh_count = sum(item["state"] == "fresh" for item in channel_freshness)
    overdue_count = sum(item["state"] == "overdue" for item in channel_freshness)
    missing_count = sum(item["state"] == "missing" for item in channel_freshness)
    latest_collection = max(
        (
            ensure_utc(channel.last_successfully_refreshed_at)
            for channel in channels
            if channel.last_successfully_refreshed_at
        ),
        default=None,
    )
    latest_job = session.scalar(
        select(CollectionJob)
        .where(
            CollectionJob.organization_id == organization_id,
            CollectionJob.finished_at.is_not(None),
        )
        .order_by(CollectionJob.finished_at.desc())
        .limit(1)
    )
    if overdue_count or missing_count:
        freshness_state = "stale"
        latest_label = latest_collection.isoformat() if latest_collection else "at an unknown time"
        freshness_message = (
            f"Latest collection completed {latest_label}, but "
            f"{overdue_count + missing_count} of {len(channels)} active channels "
            "are overdue or missing."
        )
    elif channels:
        freshness_state = "fresh"
        freshness_message = (
            f"{fresh_count} of {len(channels)} active channels were updated within schedule."
        )
    else:
        freshness_state = "unknown"
        freshness_message = "No active monitored channels are available for this report."
    data_freshness = {
        "state": freshness_state,
        "message": freshness_message,
        "generated_at": generated_at.isoformat(),
        "latest_system_collection_activity": (
            ensure_utc(latest_job.finished_at).isoformat()
            if latest_job and latest_job.finished_at
            else None
        ),
        "latest_successful_channel_refresh": (
            latest_collection.isoformat() if latest_collection else None
        ),
        "active_channels": len(channels),
        "fresh_channels": fresh_count,
        "overdue_channels": overdue_count,
        "missing_channels": missing_count,
        "channels": channel_freshness,
    }
    configuration = {
        "report_type": report_type,
        "coverage_start": start.isoformat(),
        "coverage_end": end.isoformat(),
        "report_date": report_date.isoformat() if report_date else None,
        "broadcast_slot": broadcast_slot.isoformat() if broadcast_slot else None,
        "channel_ids": requested_channel_ids,
        "checkpoint": checkpoint,
        "timezone": settings.timezone,
    }
    synthetic_present = any(item["synthetic"] for item in video_rows)
    live_present = any(not item["synthetic"] for item in video_rows)
    channel_summary = []
    for channel in channels:
        rows = [item for item in video_rows if item["channel_id"] == channel.id]
        channel_summary.append(
            {
                "channel_id": channel.id,
                "channel_name": channel.name,
                "upload_count": len(rows),
                "observed_views": sum(
                    item["current_views"] for item in rows if isinstance(item["current_views"], int)
                ),
                "missing_view_snapshots": sum(item["current_views"] is None for item in rows),
                "provenance": channel.provenance.value,
            }
        )
    period_comparison: dict[str, Any] | None = None
    if report_type == "48_hour":
        split = end - timedelta(hours=24)
        recent_rows = [
            item
            for item in video_rows
            if ensure_utc(datetime.fromisoformat(item["published_at"])) >= split
        ]
        prior_rows = [
            item
            for item in video_rows
            if ensure_utc(datetime.fromisoformat(item["published_at"])) < split
        ]

        def period_values(rows: list[dict[str, Any]]) -> dict[str, Any]:
            values = [
                item["current_views"] for item in rows if isinstance(item.get("current_views"), int)
            ]
            return {
                "upload_count": len(rows),
                "stored_current_views": sum(values),
                "missing_current_views": len(rows) - len(values),
            }

        recent_values = period_values(recent_rows)
        prior_values = period_values(prior_rows)
        period_comparison = {
            "recent_24h": {
                "start": split.isoformat(),
                "end": end.isoformat(),
                **recent_values,
            },
            "prior_24h": {
                "start": start.isoformat(),
                "end": split.isoformat(),
                **prior_values,
            },
            "changes": {
                "upload_count": recent_values["upload_count"] - prior_values["upload_count"],
                "stored_current_views": recent_values["stored_current_views"]
                - prior_values["stored_current_views"],
            },
            "limitation": (
                "This groups uploads by publication period and compares their stored "
                "lifetime totals at one cutoff; it is not views gained in each 24-hour period."
            ),
        }
    content: dict[str, Any] = {
        "report_type": report_type,
        "report_mode": "basic_stored_data",
        "coverage_window": {"start": start.isoformat(), "end": end.isoformat()},
        "data_cutoff": end.isoformat(),
        "configuration": configuration,
        "executive_briefing": (
            f"{len(video_rows)} stored uploads from {len(channels)} active monitored channels "
            f"fall within this report window. {len(unassigned)} uploads are unassigned."
        ),
        "competitor_scoreboard": channel_summary,
        "period_comparison": period_comparison,
        "program_groups": program_groups,
        "video_table": video_rows,
        "top_videos": top_videos,
        "unassigned_uploads": unassigned,
        "non_slot_upload_count": non_slot_upload_count,
        "recommended_actions": [],
        "active_alerts": [],
        "advanced_intelligence": {
            "available": False,
            "message": "Advanced intelligence is disabled pending configuration or approval.",
            "topic_clustering_enabled": settings.ai_topic_clustering_enabled,
            "video_classification_ai_enabled": settings.ai_video_classification_enabled,
            "recommendation_phrasing_enabled": settings.ai_recommendation_phrasing_enabled,
        },
        "methodology": {
            "version": REPORT_VERSION,
            "mode": "basic_stored_data",
            "provider_requests_during_generation": 0,
            "requires_live_youtube_policy": True,
            "views_definition": (
                "Current views are the latest valid stored public total observed no later "
                "than the data cutoff. Movement is a difference between stored observations."
            ),
            "limitations": [
                "Configured channels are not all of YouTube.",
                "Missing observations are not interpolated.",
                "Combined upload views may count the same viewer across multiple uploads; "
                "they are not unique reach or audience.",
                "Public totals do not provide impressions, retention, watch time, or demographics.",
                "Correlation is not causation.",
            ],
        },
        "synthetic_data": {
            "present": synthetic_present,
            "label": "Synthetic Demo Data" if synthetic_present else None,
            "mixed_with_live": synthetic_present and live_present,
            "warning": (
                "This snapshot mixes synthetic and non-synthetic rows; do not use aggregate totals."
                if synthetic_present and live_present
                else "Every row in this snapshot is synthetic demonstration data."
                if synthetic_present
                else None
            ),
        },
    }
    return start, end, configuration, content, data_freshness


def render_stored_report_html(content: dict[str, Any]) -> str:
    if content.get("report_mode") == "pre_approval_raw_only":
        raw_rows = content.get("video_table", [])
        presentation = content.get("presentation", {})
        summary = presentation.get("executive_summary", {})
        rows_by_id = {str(item.get("video_id")): item for item in raw_rows}

        def raw_display(value: object) -> str:
            return html.escape(str(value if value is not None else "—"))

        def raw_number(value: object) -> str:
            return f"{value:,}" if isinstance(value, (int, float)) else "—"

        def movement(item: dict[str, Any]) -> str:
            for field, label in (("views_gained_24h", "24h"), ("views_gained_6h", "6h")):
                value = item.get(field)
                if isinstance(value, (int, float)):
                    return f"{value:+,} ({label})"
            return "—"

        def source_link(item: dict[str, Any], label: str) -> str:
            url = html.escape(
                str(item.get("youtube_url") or "https://www.youtube.com/"), quote=True
            )
            return f"<a href='{url}'>{html.escape(label)}</a>"

        def title_link(item: dict[str, Any]) -> str:
            return source_link(item, str(item.get("title") or "Untitled video"))

        key_uploads = [
            rows_by_id[str(identifier)]
            for identifier in presentation.get("key_upload_ids", [])
            if str(identifier) in rows_by_id
        ]
        key_rows = (
            "".join(
                "<tr>"
                f"<th scope='row'>{title_link(item)}</th>"
                f"<td>{raw_display(item.get('channel_name'))}</td>"
                f"<td>{raw_display(item.get('published_at'))}</td>"
                f"<td class='number'>{raw_number(item.get('current_views'))}</td>"
                f"<td class='number'>{raw_display(movement(item))}</td>"
                f"<td>{raw_display(item.get('freshness_status'))}<br>"
                f"<small>{source_link(item, 'YouTube source')}</small></td>"
                "</tr>"
                for item in key_uploads
            )
            or "<tr><td colspan='6'>No stored uploads in this window.</td></tr>"
        )
        activity_rows = (
            "".join(
                "<tr>"
                f"<th scope='row'>{raw_display(item.get('date'))}</th>"
                f"<td class='number'>{raw_number(item.get('upload_count'))}</td>"
                f"<td class='number'>{raw_number(item.get('channel_count'))}</td>"
                f"<td>{raw_display(', '.join(item.get('channel_names', [])))}</td>"
                "</tr>"
                for item in presentation.get("recent_activity", [])
            )
            or "<tr><td colspan='4'>No publication activity in this window.</td></tr>"
        )

        channel_sections = []
        for channel in presentation.get("channel_sections", []):
            channel_rows = [
                rows_by_id[str(identifier)]
                for identifier in channel.get("recent_video_ids", [])
                if str(identifier) in rows_by_id
            ]
            channel_video_rows = (
                "".join(
                    "<tr>"
                    f"<th scope='row'>{title_link(item)}</th>"
                    f"<td>{raw_display(item.get('published_at'))}</td>"
                    f"<td class='number'>{raw_number(item.get('current_views'))}</td>"
                    f"<td class='number'>{raw_display(movement(item))}</td>"
                    "</tr>"
                    for item in channel_rows
                )
                or "<tr><td colspan='4'>No uploads in this reporting window.</td></tr>"
            )
            channel_url = html.escape(
                str(channel.get("youtube_channel_url") or "https://www.youtube.com/"), quote=True
            )
            channel_sections.append(
                "<section class='report-section channel-section'>"
                f"<h3><a href='{channel_url}'>{raw_display(channel.get('channel_name'))}</a></h3>"
                "<p class='section-meta'>"
                f"{raw_number(channel.get('upload_count'))} uploads · "
                f"Collection {raw_display(channel.get('freshness_status'))} · Last success "
                f"{raw_display(channel.get('last_success'))}</p>"
                "<table><thead><tr><th>Recent upload</th><th>Published</th>"
                "<th>Current views</th><th>Recent movement</th></tr></thead>"
                f"<tbody>{channel_video_rows}</tbody></table></section>"
            )

        exceptions = presentation.get("exceptions", [])
        exceptions_html = (
            "<ul class='exception-list'>"
            + "".join(
                f"<li><strong>{raw_display(item.get('title'))}</strong> "
                f"{raw_display(item.get('detail'))}</li>"
                for item in exceptions
            )
            + "</ul>"
            if exceptions
            else "<p class='empty'>No reportable collection or data-quality exceptions.</p>"
        )
        evidence_rows = (
            "".join(
                "<tr>"
                f"<th scope='row'>{title_link(item)}</th>"
                f"<td>{raw_display(item.get('channel_name'))}</td>"
                f"<td>{raw_display(item.get('published_at'))}</td>"
                f"<td class='number'>{raw_number(item.get('current_views'))}</td>"
                f"<td class='number'>{raw_number(item.get('current_likes'))}</td>"
                f"<td class='number'>{raw_number(item.get('current_comments'))}</td>"
                f"<td class='number'>{raw_number(item.get('observation_count'))}</td>"
                f"<td>{raw_display(item.get('last_refreshed_at'))}</td>"
                f"<td>{raw_display(item.get('availability_status'))}</td>"
                f"<td>{raw_display(item.get('provenance'))}</td>"
                "</tr>"
                for item in raw_rows
            )
            or "<tr><td colspan='10'>No stored evidence rows in this window.</td></tr>"
        )
        methodology = content.get("methodology", {})
        limitations = "".join(
            f"<li>{html.escape(str(item))}</li>" for item in methodology.get("limitations", [])
        )
        warning = content.get("synthetic_data", {}).get("warning")
        warning_html = (
            "<aside class='warning'><strong>Synthetic Demo Data:</strong> "
            f"{html.escape(str(warning))}</aside>"
            if warning
            else ""
        )
        coverage = content.get("coverage_window", {})
        upload_count = raw_number(summary.get("upload_count"))
        channel_count = raw_number(summary.get("monitored_channel_count"))
        view_count = raw_number(summary.get("current_views_available"))
        movement_count = raw_number(summary.get("recent_movement_available"))
        attention_count = raw_number(summary.get("attention_channel_count"))
        provider_calls = raw_number(methodology.get("provider_requests_during_generation"))
        views_definition = html.escape(str(methodology.get("views_definition") or "Not supplied."))
        channel_sections_html = "".join(channel_sections)
        return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Newsroom raw YouTube report</title>
  <style>{RAW_REPORT_STYLE}</style>
</head>
<body>
  <header>
    <div class="eyebrow">Pre-approval · Raw-only newsroom report</div>
    <h1>Newsroom reporting brief</h1>
    <p class="lede">
      {raw_display(coverage.get("start"))} to {raw_display(coverage.get("end"))}.
      Raw YouTube API observations and independently calculated simple movement only.
    </p>
    {warning_html}
    <h2>Executive summary</h2>
    <div class="summary-grid">
      <div><strong>{upload_count}</strong><span>Uploads</span></div>
      <div><strong>{channel_count}</strong><span>Monitored channels</span></div>
      <div><strong>{view_count}</strong><span>View totals available</span></div>
      <div><strong>{movement_count}</strong><span>Movement observations</span></div>
      <div><strong>{attention_count}</strong><span>Channels needing attention</span></div>
    </div>
    <p class="source-note">
      Data cutoff: {raw_display(content.get("data_cutoff"))}.
      No YouTube request was made during report generation.
    </p>
  </header>
  <section class="report-section">
    <h2>Key uploads</h2>
    <p class="section-meta">
      Newest uploads first; this is not a competitive ranking.
    </p>
    <table>
      <thead><tr><th>Video</th><th>Channel</th><th>Published</th>
      <th>Current views</th><th>Recent movement</th>
      <th>Freshness / source</th></tr></thead>
      <tbody>{key_rows}</tbody>
    </table>
  </section>
  <section class="report-section">
    <h2>Recent activity</h2>
    <p class="section-meta">Factual publication counts by local report date.</p>
    <table>
      <thead><tr><th>Date</th><th>Uploads</th><th>Channels</th>
      <th>Published by</th></tr></thead>
      <tbody>{activity_rows}</tbody>
    </table>
  </section>
  <section class="report-section">
    <h2>Channel sections</h2>
    <p class="section-meta">Channels are shown alphabetically and are not ranked.</p>
  </section>
  {channel_sections_html}
  <section class="report-section">
    <h2>Exceptions and data quality</h2>
    {exceptions_html}
  </section>
  <section class="report-section evidence">
    <h2>Detailed evidence</h2>
    <p class="section-meta">Stored raw observations and source provenance.</p>
    <table>
      <thead><tr><th>Video</th><th>Channel</th><th>Published</th><th>Views</th>
      <th>Likes</th><th>Comments</th><th>Observations</th>
      <th>Last observation</th><th>Availability</th><th>Provenance</th></tr></thead>
      <tbody>{evidence_rows}</tbody>
    </table>
  </section>
  <section class="report-section methodology">
    <h2>Methodology</h2>
    <p>{views_definition}</p>
    <p>
      Source: stored YouTube Data API observations. Snapshot timestamps define freshness.
      Movement is simple subtraction between valid observations.
    </p>
    <ul>{limitations}</ul>
    <p><strong>Provider calls during generation:</strong> {provider_calls}</p>
    <p>
      <a href="https://www.youtube.com/">YouTube source platform</a> ·
      Calculations are created independently by Newsroom Editorial Intelligence.
    </p>
  </section>
</body>
</html>"""

    def display(value: object) -> str:
        return html.escape(str(value if value is not None else "—"))

    def render_video(item: dict[str, Any]) -> str:
        url = html.escape(str(item["youtube_url"]), quote=True)
        title = display(item["title"])
        classification = display(str(item["upload_classification"]).replace("_", " "))
        return (
            "<tr>"
            f"<td>{display(item['channel_name'])}</td>"
            f"<td><a href='{url}'>{title}</a></td>"
            f"<td>{display(item.get('program_name') or 'Unassigned')}</td>"
            f"<td>{classification}</td>"
            f"<td>{display(item['current_views'])}</td>"
            f"<td>{display(item['views_gained_6h'])}</td>"
            f"<td>{display(item['views_gained_24h'])}</td>"
            "</tr>"
        )

    groups = (
        "".join(
            "<tr>"
            f"<td>{html.escape(str(item['ranking'] or '—'))}</td>"
            f"<td>{html.escape(str(item['channel_name']))}</td>"
            f"<td>{html.escape(str(item['program_name']))}</td>"
            f"<td>{item['clip_count']}</td>"
            f"<td>{item['clip_views']:,}</td>"
            f"<td>{item['full_program_views']:,}</td>"
            f"<td>{item['combined_upload_views']:,}</td>"
            "</tr>"
            for item in content.get("program_groups", [])
        )
        or "<tr><td colspan='7'>No mapped program uploads in this window.</td></tr>"
    )
    videos = (
        "".join(render_video(item) for item in content.get("video_table", []))
        or "<tr><td colspan='7'>No stored uploads in this window.</td></tr>"
    )
    warning = content.get("synthetic_data", {}).get("warning")
    warning_html = (
        "<p class='warning'><strong>Source warning — Synthetic Demo Data:</strong> "
        f"{html.escape(str(warning))}</p>"
        if warning
        else ""
    )
    methodology = " ".join(content.get("methodology", {}).get("limitations", []))
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<title>Newsroom stored-data report</title>"
        "<style>body{font:15px/1.5 system-ui;max-width:1100px;margin:32px auto;"
        "padding:0 20px;color:#171717}h1{border-bottom:3px solid #7b1e25}"
        "table{border-collapse:collapse;width:100%;margin:16px 0 28px}"
        "td,th{padding:8px;border:1px solid #ccc;text-align:left;vertical-align:top}"
        ".warning{border:2px solid #7b1e25;padding:10px}small{color:#555}"
        "@media print{body{margin:0;max-width:none}a{color:inherit}}"
        "</style></head><body>"
        "<h1>Newsroom stored-data report</h1>"
        f"{warning_html}<p>{html.escape(str(content['executive_briefing']))}</p>"
        f"<p><strong>Data cutoff:</strong> {html.escape(str(content['data_cutoff']))}. "
        "No YouTube request was made during report generation.</p>"
        "<h2>Program and channel summary</h2><table><thead><tr><th>Rank</th><th>Channel</th>"
        "<th>Program</th><th>Clips</th><th>Clip views</th><th>Full-program views</th>"
        f"<th>Combined upload views</th></tr></thead><tbody>{groups}</tbody></table>"
        "<h2>Stored uploads</h2><table><thead><tr><th>Channel</th><th>Original title</th>"
        "<th>Program</th><th>Type</th><th>Current views</th><th>6h movement</th>"
        f"<th>24h movement</th></tr></thead><tbody>{videos}</tbody></table>"
        f"<h2>Methodology and limitations</h2><p>{html.escape(methodology)}</p>"
        "</body></html>"
    )


def stored_report_csv(content: dict[str, Any]) -> str:
    def safe_cell(value: Any) -> Any:
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    configuration = content.get("configuration", {})
    output = StringIO(newline="")
    writer = csv.writer(output)
    if content.get("report_mode") == "pre_approval_raw_only":
        headers = [
            "report_type",
            "coverage_start",
            "coverage_end",
            "channel_id",
            "channel_name",
            "video_id",
            "youtube_video_id",
            "original_title",
            "description",
            "youtube_url",
            "thumbnail_url",
            "published_at",
            "duration_seconds",
            "current_views",
            "current_likes",
            "current_comments",
            "views_gained_6h",
            "views_gained_24h",
            "observation_count",
            "last_refreshed_at",
            "freshness_status",
            "live_broadcast_content",
            "live_status",
            "event_state",
            "scheduled_start_time",
            "actual_start_time",
            "actual_end_time",
            "availability_status",
            "provenance",
        ]
        writer.writerow(headers)
        for item in content.get("video_table", []):
            writer.writerow(
                [
                    configuration.get("report_type"),
                    configuration.get("coverage_start"),
                    configuration.get("coverage_end"),
                    safe_cell(item.get("channel_id")),
                    safe_cell(item.get("channel_name")),
                    safe_cell(item.get("video_id")),
                    safe_cell(item.get("youtube_video_id")),
                    safe_cell(item.get("title")),
                    safe_cell(item.get("description")),
                    safe_cell(item.get("youtube_url")),
                    safe_cell(item.get("thumbnail_url")),
                    item.get("published_at"),
                    item.get("duration_seconds"),
                    item.get("current_views"),
                    item.get("current_likes"),
                    item.get("current_comments"),
                    item.get("views_gained_6h"),
                    item.get("views_gained_24h"),
                    item.get("observation_count"),
                    item.get("last_refreshed_at"),
                    item.get("freshness_status"),
                    item.get("live_broadcast_content"),
                    item.get("live_status"),
                    item.get("event_state"),
                    item.get("scheduled_start_time"),
                    item.get("actual_start_time"),
                    item.get("actual_end_time"),
                    item.get("availability_status"),
                    safe_cell(item.get("provenance")),
                ]
            )
        return output.getvalue()
    writer.writerow(
        [
            "report_type",
            "coverage_start",
            "coverage_end",
            "report_date",
            "broadcast_slot",
            "checkpoint",
            "channel_id",
            "channel_name",
            "program_id",
            "program_name",
            "video_id",
            "youtube_video_id",
            "original_title",
            "youtube_url",
            "upload_classification",
            "video_type",
            "event_state",
            "availability_status",
            "published_at",
            "current_views",
            "current_likes",
            "current_comments",
            "selected_views",
            "views_gained_6h",
            "views_gained_6h_status",
            "views_gained_24h",
            "views_gained_24h_status",
            "last_refreshed_at",
            "freshness_status",
            "mapping_method",
            "mapping_confidence",
            "mapping_review_status",
            "classification_method",
            "classification_confidence",
            "classification_review_status",
            "provenance",
        ]
    )
    for item in content.get("video_table", []):
        writer.writerow(
            [
                configuration.get("report_type"),
                configuration.get("coverage_start"),
                configuration.get("coverage_end"),
                configuration.get("report_date"),
                configuration.get("broadcast_slot"),
                configuration.get("checkpoint"),
                safe_cell(item.get("channel_id")),
                safe_cell(item.get("channel_name")),
                safe_cell(item.get("program_id")),
                safe_cell(item.get("program_name")),
                safe_cell(item.get("video_id")),
                safe_cell(item.get("youtube_video_id")),
                safe_cell(item.get("title")),
                safe_cell(item.get("youtube_url")),
                item.get("upload_classification"),
                item.get("video_type"),
                item.get("event_state"),
                item.get("availability_status"),
                item.get("published_at"),
                item.get("current_views"),
                item.get("current_likes"),
                item.get("current_comments"),
                item.get("selected_views"),
                item.get("views_gained_6h"),
                item.get("views_gained_6h_status"),
                item.get("views_gained_24h"),
                item.get("views_gained_24h_status"),
                item.get("last_refreshed_at"),
                item.get("freshness_status"),
                item.get("mapping_method"),
                item.get("mapping_confidence"),
                item.get("mapping_review_status"),
                item.get("classification_method"),
                item.get("classification_confidence"),
                item.get("classification_review_status"),
                safe_cell(item.get("provenance")),
            ]
        )
    return output.getvalue()
