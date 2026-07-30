from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from numbers import Real
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.enums import ChannelKind, Provenance
from app.errors import AppError, NotFoundError
from app.metrics import ensure_utc
from app.models import Channel, OwnedAnalyticsSnapshot, Video
from app.services.oauth import get_valid_youtube_access_token

YOUTUBE_ANALYTICS_REPORTS_URL = "https://youtubeanalytics.googleapis.com/v2/reports"
YOUTUBE_REPORTING_TIMEZONE = ZoneInfo("America/Los_Angeles")
OWNED_METRIC_SCOPE = "video_daily_activity_v1"
OWNED_ANALYTICS_METRICS = (
    "estimatedMinutesWatched",
    "averageViewDuration",
    "averageViewPercentage",
    "subscribersGained",
    "subscribersLost",
)
MAX_VIDEOS_PER_RUN = 50
MAX_LOOKBACK_DAYS = 28
PAGE_SIZE = 200
HTTP_TIMEOUT = httpx.Timeout(15.0, connect=5.0)


def _provider_reason(response: httpx.Response) -> str | None:
    try:
        payload: Any = response.json()
    except ValueError:
        return None
    if not isinstance(payload, dict):
        return None
    error = payload.get("error")
    if not isinstance(error, dict):
        return None
    errors = error.get("errors")
    if not isinstance(errors, list) or not errors:
        return None
    first = errors[0]
    if not isinstance(first, dict):
        return None
    reason = first.get("reason")
    return reason[:120] if isinstance(reason, str) and reason else None


def _fetch_report_page(
    *,
    access_token: str,
    params: dict[str, str | int],
) -> dict[str, Any]:
    try:
        with httpx.Client(
            timeout=HTTP_TIMEOUT,
            follow_redirects=False,
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {access_token}",
            },
        ) as client:
            response = client.get(YOUTUBE_ANALYTICS_REPORTS_URL, params=params)
    except httpx.HTTPError as exc:
        raise AppError(
            "owned_analytics_provider_unavailable",
            "YouTube Analytics could not be reached. Try again later.",
            status_code=502,
        ) from exc

    provider_reason = _provider_reason(response)
    details = {
        "provider_status": response.status_code,
        "provider_reason": provider_reason,
    }
    if response.status_code == 401:
        raise AppError(
            "oauth_reauthorization_required",
            "YouTube rejected the stored authorization. Reconnect the account.",
            status_code=409,
            details=details,
        )
    if response.status_code == 403:
        raise AppError(
            "owned_analytics_access_denied",
            "YouTube did not permit Analytics access for the configured owned "
            "channel. Verify that the connected account owns the channel and "
            "granted both required read-only scopes.",
            status_code=409,
            details=details,
        )
    if response.status_code == 429 or response.status_code >= 500:
        raise AppError(
            "owned_analytics_provider_unavailable",
            "YouTube Analytics is temporarily unavailable. Try again later.",
            status_code=503,
            details=details,
        )
    if not 200 <= response.status_code < 300:
        raise AppError(
            "owned_analytics_query_rejected",
            "YouTube Analytics rejected the supported owned-video report query.",
            status_code=502,
            details=details,
        )
    try:
        payload: Any = response.json()
    except ValueError as exc:
        raise AppError(
            "owned_analytics_invalid_response",
            "YouTube Analytics returned an invalid report response.",
            status_code=502,
        ) from exc
    if not isinstance(payload, dict):
        raise AppError(
            "owned_analytics_invalid_response",
            "YouTube Analytics returned an invalid report response.",
            status_code=502,
        )
    return dict(payload)


def _number(
    value: object,
    *,
    column: str,
    integer: bool = False,
) -> int | float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, Real):
        raise AppError(
            "owned_analytics_invalid_response",
            f"YouTube Analytics returned an invalid {column} value.",
            status_code=502,
        )
    numeric = float(value)
    if numeric < 0:
        raise AppError(
            "owned_analytics_invalid_response",
            f"YouTube Analytics returned an invalid {column} value.",
            status_code=502,
        )
    if integer:
        if not numeric.is_integer():
            raise AppError(
                "owned_analytics_invalid_response",
                f"YouTube Analytics returned an invalid {column} value.",
                status_code=502,
            )
        return int(numeric)
    return numeric


def _parse_report_page(payload: dict[str, Any]) -> list[dict[str, object]]:
    raw_headers = payload.get("columnHeaders")
    if not isinstance(raw_headers, list):
        raise AppError(
            "owned_analytics_invalid_response",
            "YouTube Analytics returned a report without column headers.",
            status_code=502,
        )
    headers: list[str] = []
    for raw_header in raw_headers:
        if not isinstance(raw_header, dict):
            raise AppError(
                "owned_analytics_invalid_response",
                "YouTube Analytics returned invalid report headers.",
                status_code=502,
            )
        name = raw_header.get("name")
        if not isinstance(name, str) or not name:
            raise AppError(
                "owned_analytics_invalid_response",
                "YouTube Analytics returned invalid report headers.",
                status_code=502,
            )
        headers.append(name)
    required = {"day", "video", *OWNED_ANALYTICS_METRICS}
    if not required.issubset(headers):
        raise AppError(
            "owned_analytics_invalid_response",
            "YouTube Analytics omitted required owned-video report columns.",
            status_code=502,
            details={"missing_columns": sorted(required - set(headers))},
        )

    raw_rows = payload.get("rows", [])
    if not isinstance(raw_rows, list):
        raise AppError(
            "owned_analytics_invalid_response",
            "YouTube Analytics returned invalid report rows.",
            status_code=502,
        )
    parsed: list[dict[str, object]] = []
    for raw_row in raw_rows:
        if not isinstance(raw_row, list) or len(raw_row) != len(headers):
            raise AppError(
                "owned_analytics_invalid_response",
                "YouTube Analytics returned an invalid report row.",
                status_code=502,
            )
        values = dict(zip(headers, raw_row, strict=True))
        raw_day = values["day"]
        raw_video_id = values["video"]
        if not isinstance(raw_day, str) or not isinstance(raw_video_id, str):
            raise AppError(
                "owned_analytics_invalid_response",
                "YouTube Analytics returned invalid report dimensions.",
                status_code=502,
            )
        try:
            activity_date = date.fromisoformat(raw_day)
        except ValueError as exc:
            raise AppError(
                "owned_analytics_invalid_response",
                "YouTube Analytics returned an invalid activity date.",
                status_code=502,
            ) from exc
        parsed.append(
            {
                "activity_date": activity_date,
                "youtube_video_id": raw_video_id,
                "watch_time_minutes": _number(
                    values["estimatedMinutesWatched"],
                    column="estimatedMinutesWatched",
                ),
                "average_view_duration_seconds": _number(
                    values["averageViewDuration"],
                    column="averageViewDuration",
                ),
                "average_percentage_viewed": _number(
                    values["averageViewPercentage"],
                    column="averageViewPercentage",
                ),
                "subscribers_gained": _number(
                    values["subscribersGained"],
                    column="subscribersGained",
                    integer=True,
                ),
                "subscribers_lost": _number(
                    values["subscribersLost"],
                    column="subscribersLost",
                    integer=True,
                ),
            }
        )
    return parsed


def _activity_bucket(activity_date: date) -> datetime:
    return datetime.combine(
        activity_date,
        time.min,
        tzinfo=YOUTUBE_REPORTING_TIMEZONE,
    ).astimezone(UTC)


def _report_rows(
    *,
    access_token: str,
    youtube_channel_id: str,
    youtube_video_ids: list[str],
    start_date: date,
    end_date: date,
) -> list[dict[str, object]]:
    base_params: dict[str, str | int] = {
        "ids": f"channel=={youtube_channel_id}",
        "startDate": start_date.isoformat(),
        "endDate": end_date.isoformat(),
        "metrics": ",".join(OWNED_ANALYTICS_METRICS),
        "dimensions": "day,video",
        "filters": f"video=={','.join(youtube_video_ids)}",
        "sort": "day,video",
        "maxResults": PAGE_SIZE,
    }
    maximum_rows = len(youtube_video_ids) * ((end_date - start_date).days + 1)
    rows: list[dict[str, object]] = []
    start_index = 1
    while True:
        payload = _fetch_report_page(
            access_token=access_token,
            params={**base_params, "startIndex": start_index},
        )
        page = _parse_report_page(payload)
        rows.extend(page)
        if len(rows) > maximum_rows:
            raise AppError(
                "owned_analytics_invalid_response",
                "YouTube Analytics returned more daily video rows than requested.",
                status_code=502,
            )
        if len(page) < PAGE_SIZE:
            break
        start_index += len(page)

    seen: set[tuple[date, str]] = set()
    for row in rows:
        activity_date = row["activity_date"]
        youtube_video_id = row["youtube_video_id"]
        if not isinstance(activity_date, date) or not isinstance(youtube_video_id, str):
            raise AppError(
                "owned_analytics_invalid_response",
                "YouTube Analytics returned invalid report dimensions.",
                status_code=502,
            )
        if not start_date <= activity_date <= end_date:
            raise AppError(
                "owned_analytics_invalid_response",
                "YouTube Analytics returned an activity date outside the "
                "requested reporting window.",
                status_code=502,
            )
        key = (activity_date, youtube_video_id)
        if key in seen:
            raise AppError(
                "owned_analytics_invalid_response",
                "YouTube Analytics returned duplicate daily video rows.",
                status_code=502,
            )
        seen.add(key)
    return rows


def _owned_channels(
    session: Session,
    *,
    organization_id: str,
    channel_id: str | None,
) -> list[Channel]:
    statement = select(Channel).where(
        Channel.organization_id == organization_id,
        Channel.kind == ChannelKind.OWNED,
        Channel.is_active.is_(True),
    )
    if channel_id is not None:
        statement = statement.where(Channel.id == channel_id)
    channels = list(session.scalars(statement.order_by(Channel.id)).all())
    if channel_id is not None and not channels:
        raise NotFoundError("Active owned channel", channel_id)
    if not channels:
        raise AppError(
            "owned_channel_required",
            "Configure at least one active organization-owned YouTube channel "
            "before collecting authorized analytics.",
            status_code=409,
        )
    return channels


def _snapshot_values(
    *,
    row: dict[str, object],
    channel: Channel,
    start_date: date,
    end_date: date,
) -> dict[str, object]:
    activity_date = row["activity_date"]
    youtube_video_id = row["youtube_video_id"]
    assert isinstance(activity_date, date)
    assert isinstance(youtube_video_id, str)
    return {
        "observed_at": _activity_bucket(activity_date),
        "impressions": None,
        "impression_click_through_rate": None,
        "watch_time_minutes": row["watch_time_minutes"],
        "average_view_duration_seconds": row["average_view_duration_seconds"],
        "average_percentage_viewed": row["average_percentage_viewed"],
        "subscribers_gained": row["subscribers_gained"],
        "subscribers_lost": row["subscribers_lost"],
        "dimensions": {
            "activity_date": activity_date.isoformat(),
            "activity_timezone": "America/Los_Angeles",
            "youtube_channel_id": channel.youtube_channel_id,
            "youtube_video_id": youtube_video_id,
            "requested_start_date": start_date.isoformat(),
            "requested_end_date": end_date.isoformat(),
            "report": "youtube_analytics_v2_channel_video_daily",
        },
        "source": Provenance.GNN_AUTHORIZED,
    }


def collect_owned_analytics(
    session: Session,
    settings: Settings,
    *,
    organization_id: str,
    channel_id: str | None = None,
    lookback_days: int = MAX_LOOKBACK_DAYS,
    video_limit: int = MAX_VIDEOS_PER_RUN,
    now: datetime | None = None,
) -> dict[str, Any]:
    if not 1 <= lookback_days <= MAX_LOOKBACK_DAYS:
        raise ValueError(f"lookback_days must be between 1 and {MAX_LOOKBACK_DAYS}")
    if not 1 <= video_limit <= MAX_VIDEOS_PER_RUN:
        raise ValueError(f"video_limit must be between 1 and {MAX_VIDEOS_PER_RUN}")

    collected_at = ensure_utc(now or datetime.now(UTC))
    pacific_today = collected_at.astimezone(YOUTUBE_REPORTING_TIMEZONE).date()
    end_date = pacific_today - timedelta(days=1)
    start_date = end_date - timedelta(days=lookback_days - 1)
    channels = _owned_channels(
        session,
        organization_id=organization_id,
        channel_id=channel_id,
    )

    total_videos = 0
    total_rows = 0
    created = 0
    updated = 0
    unchanged = 0
    channel_results: list[dict[str, object]] = []
    for channel in channels:
        available_videos = list(
            session.scalars(
                select(Video)
                .where(Video.channel_id == channel.id)
                .order_by(Video.published_at.desc(), Video.id.desc())
                .limit(video_limit + 1)
            ).all()
        )
        videos = available_videos[:video_limit]
        truncated = len(available_videos) > video_limit
        if not videos:
            channel_results.append(
                {
                    "channel_id": channel.id,
                    "youtube_channel_id": channel.youtube_channel_id,
                    "videos_requested": 0,
                    "rows_received": 0,
                    "truncated_to_recent_videos": False,
                    "status": "no_known_videos",
                }
            )
            continue

        access_token = get_valid_youtube_access_token(
            session,
            settings,
            organization_id=organization_id,
        )
        youtube_video_ids = [video.youtube_video_id for video in videos]
        video_by_youtube_id = {video.youtube_video_id: video for video in videos}
        rows = _report_rows(
            access_token=access_token,
            youtube_channel_id=channel.youtube_channel_id,
            youtube_video_ids=youtube_video_ids,
            start_date=start_date,
            end_date=end_date,
        )
        unexpected_video_ids = sorted(
            {
                str(row["youtube_video_id"])
                for row in rows
                if row["youtube_video_id"] not in video_by_youtube_id
            }
        )
        if unexpected_video_ids:
            raise AppError(
                "owned_analytics_invalid_response",
                "YouTube Analytics returned videos outside the requested "
                "organization-owned channel scope.",
                status_code=502,
                details={"unexpected_video_ids": unexpected_video_ids[:10]},
            )

        video_ids = [video.id for video in videos]
        existing_rows = session.scalars(
            select(OwnedAnalyticsSnapshot).where(
                OwnedAnalyticsSnapshot.organization_id == organization_id,
                OwnedAnalyticsSnapshot.video_id.in_(video_ids),
                OwnedAnalyticsSnapshot.metric_scope == OWNED_METRIC_SCOPE,
                OwnedAnalyticsSnapshot.observed_at >= _activity_bucket(start_date),
                OwnedAnalyticsSnapshot.observed_at <= _activity_bucket(end_date),
            )
        ).all()
        existing_by_key = {
            (snapshot.video_id, ensure_utc(snapshot.observed_at)): snapshot
            for snapshot in existing_rows
        }
        for row in rows:
            youtube_video_id = str(row["youtube_video_id"])
            video = video_by_youtube_id[youtube_video_id]
            values = _snapshot_values(
                row=row,
                channel=channel,
                start_date=start_date,
                end_date=end_date,
            )
            observed_at = values["observed_at"]
            assert isinstance(observed_at, datetime)
            snapshot = existing_by_key.get((video.id, observed_at))
            if snapshot is None:
                snapshot = OwnedAnalyticsSnapshot(
                    organization_id=organization_id,
                    video_id=video.id,
                    metric_scope=OWNED_METRIC_SCOPE,
                    **values,
                )
                session.add(snapshot)
                existing_by_key[(video.id, observed_at)] = snapshot
                created += 1
                continue
            changed = any(
                (
                    ensure_utc(snapshot.observed_at) != value
                    if field == "observed_at"
                    else getattr(snapshot, field) != value
                )
                for field, value in values.items()
            )
            if changed:
                for field, value in values.items():
                    setattr(snapshot, field, value)
                updated += 1
            else:
                unchanged += 1

        total_videos += len(videos)
        total_rows += len(rows)
        channel_results.append(
            {
                "channel_id": channel.id,
                "youtube_channel_id": channel.youtube_channel_id,
                "videos_requested": len(videos),
                "rows_received": len(rows),
                "truncated_to_recent_videos": truncated,
                "status": "collected",
            }
        )

    session.flush()
    return {
        "status": "succeeded",
        "data_scope": "authorized_first_party_only",
        "provenance": Provenance.GNN_AUTHORIZED.value,
        "separate_from_public_metrics": True,
        "metric_scope": OWNED_METRIC_SCOPE,
        "requested_start_date": start_date.isoformat(),
        "requested_end_date": end_date.isoformat(),
        "activity_timezone": "America/Los_Angeles",
        "channels": channel_results,
        "videos_requested": total_videos,
        "rows_received": total_rows,
        "snapshots_created": created,
        "snapshots_updated": updated,
        "snapshots_unchanged": unchanged,
        "limitations": {
            "locally_known_videos_only": True,
            "maximum_recent_videos_per_channel": MAX_VIDEOS_PER_RUN,
            "maximum_lookback_days": MAX_LOOKBACK_DAYS,
            "thumbnail_impressions_collected": False,
            "thumbnail_impression_ctr_collected": False,
            "reason": (
                "Thumbnail reach metrics are not available in this targeted "
                "YouTube Analytics API report."
            ),
        },
    }
