from __future__ import annotations

import csv
import html
import smtplib
import ssl
from datetime import UTC, date, datetime, time, timedelta
from email.message import EmailMessage
from io import StringIO
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings
from app.enums import (
    DeliveryStatus,
    Provenance,
    RecommendationStatus,
    ReportStatus,
)
from app.errors import AppError, CredentialRequiredError, NotFoundError
from app.metrics import ensure_utc
from app.models import Alert, Channel, Recommendation, Report, Video
from app.services.collection import organization_live_derivation_allowed
from app.services.stored_reports import (
    REPORT_VERSION,
    SNAPSHOT_SCHEMA_VERSION,
    build_stored_report_snapshot,
    render_stored_report_html,
    stored_report_csv,
)

REPORT_HOURS = {"daily": 24, "48_hour": 48, "weekly": 24 * 7}
ACTIONABLE_RECOMMENDATION_STATUSES = (
    RecommendationStatus.RECOMMENDED,
    RecommendationStatus.ACCEPTED,
    RecommendationStatus.IN_PRODUCTION,
)
POLICY_INDEPENDENT_PROVENANCES = {
    Provenance.DEMO.value,
    Provenance.MANUAL.value,
}


def _provenance_requires_live_policy(value: object) -> bool:
    if isinstance(value, Provenance):
        normalized = value.value
    elif isinstance(value, str):
        normalized = value
    else:
        return False
    return normalized not in POLICY_INDEPENDENT_PROVENANCES


def _evidence_requires_live_policy(evidence: object) -> bool:
    if not isinstance(evidence, dict):
        return False
    if _provenance_requires_live_policy(evidence.get("provenance")):
        return True
    examples = evidence.get("examples", [])
    return isinstance(examples, list) and any(
        isinstance(item, dict) and _provenance_requires_live_policy(item.get("provenance"))
        for item in examples
    )


def _is_basic_stored_report(report: Report) -> bool:
    methodology = report.content.get("methodology")
    return bool(
        report.snapshot_schema_version == SNAPSHOT_SCHEMA_VERSION
        and report.content.get("report_mode") == "basic_stored_data"
        and isinstance(methodology, dict)
        and methodology.get("requires_live_youtube_policy") is False
        and methodology.get("provider_requests_during_generation") == 0
    )


def report_requires_live_policy(report: Report) -> bool:
    methodology = report.content.get("methodology", {})
    explicitly_policy_independent = False
    if isinstance(methodology, dict):
        explicit = methodology.get("requires_live_youtube_policy")
        if explicit is True:
            return True
        explicitly_policy_independent = explicit is False
    if _is_basic_stored_report(report) and explicitly_policy_independent:
        return False
    classified_provenance = False
    unclassified_data_row = False
    for key in ("video_table", "top_videos", "competitor_scoreboard"):
        rows = report.content.get(key, [])
        if not isinstance(rows, list):
            unclassified_data_row = True
            continue
        for item in rows:
            if not isinstance(item, dict) or not isinstance(item.get("provenance"), str):
                unclassified_data_row = True
                continue
            classified_provenance = True
            if _provenance_requires_live_policy(item["provenance"]):
                return True
    actions = report.content.get("recommended_actions", [])
    if isinstance(actions, list) and any(
        isinstance(item, dict) and _evidence_requires_live_policy(item.get("evidence"))
        for item in actions
    ):
        return True
    if explicitly_policy_independent or (classified_provenance and not unclassified_data_row):
        return False
    if (
        "coverage_window" in report.content
        and report.content.get("video_table") == []
        and report.content.get("competitor_scoreboard") == []
        and report.content.get("recommended_actions") == []
        and report.content.get("active_alerts") == []
    ):
        return False
    # Legacy or externally created content without a source classification is
    # intentionally unavailable until an operator regenerates or classifies it.
    return True


def require_report_policy_access(
    session: Session,
    *,
    settings: Settings,
    report: Report,
) -> None:
    if not report_requires_live_policy(report):
        return
    if organization_live_derivation_allowed(
        session,
        organization_id=report.organization_id,
        provenance=Provenance.YOUTUBE_PUBLIC,
        settings=settings,
    ):
        return
    raise AppError(
        "report_live_data_policy_blocked",
        "This report contains calculations over live YouTube API Data. "
        "Runtime permission and current organization policy acceptance are required.",
        status_code=409,
        details={
            "requires_runtime_permission": True,
            "requires_organization_acceptance": True,
        },
    )


def _latest_valid_views(video: Video, coverage_end: datetime) -> int | None:
    eligible = [
        snapshot
        for snapshot in video.snapshots
        if snapshot.validity_status == "valid"
        and snapshot.source == video.provenance
        and snapshot.view_count is not None
        and ensure_utc(snapshot.observed_at) <= ensure_utc(coverage_end)
    ]
    if not eligible:
        return None
    return max(eligible, key=lambda item: ensure_utc(item.observed_at)).view_count


def _render_html(content: dict[str, Any]) -> str:
    developments = (
        "".join(
            "<li>"
            f"<strong>{html.escape(str(item['title']))}</strong> — "
            f"{html.escape(str(item['views']))} observed views "
            f"({html.escape(str(item['provenance']))})"
            "</li>"
            for item in content["top_videos"]
        )
        or "<li>No qualifying videos in this window.</li>"
    )
    actions = (
        "".join(
            f"<li>{html.escape(str(item['action']))} "
            f"<small>Confidence: {html.escape(str(item['confidence']))}</small></li>"
            for item in content["recommended_actions"]
        )
        or "<li>No active recommendation met the evidence threshold.</li>"
    )
    source_warning = (
        "<p style='border:2px solid #7b1e25;padding:10px'><strong>Source warning:</strong> "
        + html.escape(str(content["synthetic_data"]["warning"]))
        + "</p>"
        if content["synthetic_data"].get("warning")
        else ""
    )
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<title>Newsroom Editorial Intelligence report</title>"
        "<style>body{font:16px/1.5 system-ui;max-width:900px;margin:40px auto;"
        "padding:0 20px;color:#171717}h1{border-bottom:3px solid #7b1e25}"
        "table{border-collapse:collapse;width:100%}td,th{padding:8px;"
        "border-bottom:1px solid #ccc;text-align:left}small{color:#555}"
        "@media print{body{margin:0;max-width:none}}</style></head><body>"
        "<h1>Newsroom Editorial Intelligence</h1>"
        f"{source_warning}"
        f"<p>{html.escape(str(content['report_type']))} report · "
        f"{html.escape(str(content['coverage_window']['start']))} to "
        f"{html.escape(str(content['coverage_window']['end']))}</p>"
        "<h2>Executive briefing</h2>"
        f"<p>{html.escape(str(content['executive_briefing']))}</p>"
        "<h2>Top monitored videos</h2><ol>"
        f"{developments}</ol><h2>Recommended actions</h2><ol>{actions}</ol>"
        "<h2>Methodology and limitations</h2><p>"
        f"{html.escape(' '.join(content['methodology']['limitations']))}</p>"
        "</body></html>"
    )


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f"{path.suffix}.tmp")
    temporary.write_text(content, encoding="utf-8", newline="\n")
    temporary.replace(path)


def _store_local_artifacts(
    session: Session,
    report: Report,
    settings: Settings,
) -> None:
    if not settings.report_storage_path:
        return
    root = Path(settings.report_storage_path).expanduser().resolve()
    report_directory = root / report.organization_id / report.id
    html_path = report_directory / "report.html"
    csv_path = report_directory / "evidence.csv"
    _atomic_write_text(html_path, report.html_content)
    _atomic_write_text(
        csv_path,
        report_csv(report, session=session, settings=settings),
    )
    report.html_location = str(html_path)
    content = dict(report.content)
    content["artifacts"] = {
        "html": str(html_path),
        "csv": str(csv_path),
        "storage": "local_filesystem",
    }
    report.content = content


def _generate_report_v1(
    session: Session,
    *,
    settings: Settings,
    organization_id: str,
    report_type: str,
    coverage_end: datetime | None = None,
) -> Report:
    hours = REPORT_HOURS.get(report_type)
    if hours is None:
        raise ValueError("Unsupported report type")
    end = ensure_utc(coverage_end or datetime.now(UTC))
    start = end - timedelta(hours=hours)
    channels = session.scalars(
        select(Channel)
        .where(Channel.organization_id == organization_id, Channel.is_active.is_(True))
        .order_by(Channel.name)
    ).all()
    videos = (
        session.scalars(
            select(Video)
            .join(Channel)
            .where(
                Channel.organization_id == organization_id,
                Channel.is_active.is_(True),
                Video.published_at >= start,
                Video.published_at <= end,
            )
            .options(selectinload(Video.snapshots), selectinload(Video.derived_metrics))
            .order_by(Video.published_at.desc())
        )
        .unique()
        .all()
    )
    recommendations = session.scalars(
        select(Recommendation)
        .where(
            Recommendation.organization_id == organization_id,
            Recommendation.generated_at <= end,
            Recommendation.valid_until >= start,
            Recommendation.status.in_(ACTIONABLE_RECOMMENDATION_STATUSES),
        )
        .order_by(Recommendation.generated_at.desc())
        .limit(10)
    ).all()
    alerts = session.scalars(
        select(Alert)
        .where(
            Alert.organization_id == organization_id,
            Alert.created_at >= start,
            Alert.created_at <= end,
        )
        .order_by(Alert.created_at.desc())
    ).all()
    requires_live_policy = (
        any(_provenance_requires_live_policy(channel.provenance) for channel in channels)
        or any(_provenance_requires_live_policy(video.provenance) for video in videos)
        or any(
            _evidence_requires_live_policy(recommendation.evidence)
            for recommendation in recommendations
        )
        or any(_evidence_requires_live_policy(alert.evidence) for alert in alerts)
    )
    if requires_live_policy and not organization_live_derivation_allowed(
        session,
        organization_id=organization_id,
        provenance=Provenance.YOUTUBE_PUBLIC,
        settings=settings,
    ):
        raise AppError(
            "report_live_data_policy_blocked",
            "Report generation would calculate over live YouTube API Data. "
            "Runtime permission and current organization policy acceptance are required.",
            status_code=409,
            details={
                "requires_runtime_permission": True,
                "requires_organization_acceptance": True,
            },
        )

    video_rows: list[dict[str, Any]] = []
    channel_summary: dict[str, dict[str, Any]] = {
        channel.id: {
            "channel_id": channel.id,
            "channel_name": channel.name,
            "upload_count": 0,
            "observed_views": 0,
            "missing_view_snapshots": 0,
            "provenance": channel.provenance.value,
        }
        for channel in channels
    }
    channel_by_id = {channel.id: channel for channel in channels}
    for video in videos:
        views = _latest_valid_views(video, end)
        summary = channel_summary[video.channel_id]
        summary["upload_count"] += 1
        if views is None:
            summary["missing_view_snapshots"] += 1
        else:
            summary["observed_views"] += views
        video_rows.append(
            {
                "video_id": video.id,
                "youtube_video_id": video.youtube_video_id,
                "title": video.title,
                "channel_id": video.channel_id,
                "channel_name": channel_by_id[video.channel_id].name,
                "published_at": ensure_utc(video.published_at).isoformat(),
                "views": views,
                "provenance": video.provenance.value,
                "synthetic": video.synthetic,
            }
        )
    top_videos = sorted(
        video_rows,
        key=lambda item: (item["views"] if item["views"] is not None else -1, item["video_id"]),
        reverse=True,
    )[:10]
    refresh_times = [
        ensure_utc(channel.last_successfully_refreshed_at)
        for channel in channels
        if channel.last_successfully_refreshed_at is not None
    ]
    oldest_refresh = min(refresh_times).isoformat() if refresh_times else None
    synthetic_present = any(item["synthetic"] for item in video_rows)
    live_present = any(not item["synthetic"] for item in video_rows)
    mixed_sources = synthetic_present and live_present
    content: dict[str, Any] = {
        "report_type": report_type,
        "coverage_window": {"start": start.isoformat(), "end": end.isoformat()},
        "executive_briefing": (
            f"{len(videos)} monitored uploads were published by {len(channels)} active "
            f"channels. {len(alerts)} alerts and {len(recommendations)} evidence-backed "
            "recommendations intersect this period."
        ),
        "competitor_scoreboard": list(channel_summary.values()),
        "top_videos": top_videos,
        "video_table": video_rows,
        "recommended_actions": [
            {
                "recommendation_id": item.id,
                "action": item.suggested_action,
                "confidence": item.confidence,
                "deadline": ensure_utc(item.valid_until).isoformat(),
                "status": item.status.value,
                "evidence_sample": item.evidence.get("sample", {}),
            }
            for item in recommendations
        ],
        "active_alerts": [
            {
                "alert_id": item.id,
                "type": item.alert_type,
                "severity": item.severity.value,
                "trigger": item.trigger_value,
                "recommended_action": item.recommended_action,
            }
            for item in alerts
            if item.resolved_at is None
        ],
        "methodology": {
            "version": "report-v1",
            "views_definition": (
                "Latest valid snapshot matching each video's canonical provenance, "
                "observed no later than report end; not period-increment views."
            ),
            "limitations": [
                "Configured channels are not all of YouTube.",
                "Competitor impressions, CTR, retention, and watch time are unavailable.",
                "Missing snapshots are not interpolated.",
                "Correlation is not causation.",
            ],
            "live_youtube_derivation_permitted": (settings.live_youtube_derivation_permitted),
            "requires_live_youtube_policy": requires_live_policy,
        },
        "synthetic_data": {
            "present": synthetic_present,
            "label": "Synthetic Demo Data" if synthetic_present else None,
            "mixed_with_live": mixed_sources,
            "warning": (
                "This report contains both synthetic demonstration rows and non-synthetic "
                "rows. Do not use aggregate totals for editorial decisions."
                if mixed_sources
                else (
                    "Every row in this report is synthetic demonstration data."
                    if synthetic_present
                    else None
                )
            ),
        },
    }
    report = Report(
        organization_id=organization_id,
        report_type=report_type,
        coverage_start=start,
        coverage_end=end,
        generated_at=datetime.now(UTC),
        content=content,
        data_freshness={
            "oldest_channel_refresh": oldest_refresh,
            "active_channels": len(channels),
            "channels_never_refreshed": sum(
                channel.last_successfully_refreshed_at is None for channel in channels
            ),
        },
        status=ReportStatus.READY,
        html_content=_render_html(content),
        version="report-v1",
    )
    session.add(report)
    session.flush()
    _store_local_artifacts(session, report, settings)
    return report


def generate_report(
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
    source_report_id: str | None = None,
) -> Report:
    """Persist an immutable basic report snapshot built only from stored records."""
    start, end, configuration, content, data_freshness = build_stored_report_snapshot(
        session,
        settings=settings,
        organization_id=organization_id,
        report_type=report_type,
        coverage_start=coverage_start,
        coverage_end=coverage_end,
        report_date=report_date,
        broadcast_slot=broadcast_slot,
        channel_ids=channel_ids,
        checkpoint=checkpoint,
    )
    report = Report(
        organization_id=organization_id,
        report_type=report_type,
        coverage_start=start,
        coverage_end=end,
        generated_at=datetime.now(UTC),
        configuration=configuration,
        content=content,
        data_freshness=data_freshness,
        status=ReportStatus.READY,
        html_content=render_stored_report_html(content),
        version=REPORT_VERSION,
        snapshot_schema_version=SNAPSHOT_SCHEMA_VERSION,
        source_report_id=source_report_id,
        approval_status="draft",
    )
    session.add(report)
    session.flush()
    _store_local_artifacts(session, report, settings)
    return report


def regenerate_report(
    session: Session,
    *,
    settings: Settings,
    report: Report,
) -> Report:
    configuration = report.configuration or report.content.get("configuration", {})
    if not configuration:
        raise AppError(
            "report_not_regenerable",
            "This legacy report does not contain a stored generation configuration.",
            status_code=409,
        )

    def parse_datetime(value: object) -> datetime | None:
        return datetime.fromisoformat(value) if isinstance(value, str) and value else None

    def parse_date(value: object) -> date | None:
        return date.fromisoformat(value) if isinstance(value, str) and value else None

    def parse_time(value: object) -> time | None:
        return time.fromisoformat(value) if isinstance(value, str) and value else None

    return generate_report(
        session,
        settings=settings,
        organization_id=report.organization_id,
        report_type=str(configuration.get("report_type") or report.report_type),
        coverage_start=parse_datetime(configuration.get("coverage_start"))
        if report.report_type == "custom"
        else None,
        coverage_end=parse_datetime(configuration.get("coverage_end")),
        report_date=parse_date(configuration.get("report_date")),
        broadcast_slot=parse_time(configuration.get("broadcast_slot")),
        channel_ids=[str(item) for item in configuration.get("channel_ids", [])],
        checkpoint=str(configuration.get("checkpoint") or "current"),
        source_report_id=report.id,
    )


def set_report_approval(
    report: Report,
    *,
    action: str,
    actor_user_id: str,
) -> Report:
    if action == "approve":
        report.approval_status = "approved"
        report.approved_at = datetime.now(UTC)
        report.approved_by_id = actor_user_id
    elif action == "reopen":
        report.approval_status = "draft"
        report.approved_at = None
        report.approved_by_id = None
    else:
        raise AppError(
            "invalid_report_approval_action",
            "Report approval action must be approve or reopen.",
            status_code=422,
        )
    return report


def get_report(
    session: Session,
    organization_id: str,
    report_id: str,
    *,
    settings: Settings,
) -> Report:
    report = session.scalar(
        select(Report).where(Report.id == report_id, Report.organization_id == organization_id)
    )
    if report is None:
        raise NotFoundError("Report", report_id)
    require_report_policy_access(session, settings=settings, report=report)
    return report


def report_csv(
    report: Report,
    *,
    session: Session | None = None,
    settings: Settings | None = None,
) -> str:
    if _is_basic_stored_report(report):
        return stored_report_csv(report.content)
    if report_requires_live_policy(report):
        if session is None or settings is None:
            raise AppError(
                "report_live_data_policy_blocked",
                "Current organization policy acceptance is required before exporting "
                "a report that contains calculations over live YouTube API Data.",
                status_code=409,
            )
        require_report_policy_access(session, settings=settings, report=report)

    def safe_cell(value: Any) -> Any:
        if not isinstance(value, str):
            return value
        if value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        [
            "video_id",
            "youtube_video_id",
            "title",
            "channel_name",
            "published_at",
            "observed_views",
            "provenance",
            "synthetic",
        ]
    )
    for item in report.content.get("video_table", report.content.get("top_videos", [])):
        writer.writerow(
            [
                safe_cell(item.get("video_id")),
                safe_cell(item.get("youtube_video_id")),
                safe_cell(item.get("title")),
                safe_cell(item.get("channel_name")),
                safe_cell(item.get("published_at")),
                safe_cell(item.get("views")),
                safe_cell(item.get("provenance")),
                safe_cell(item.get("synthetic")),
            ]
        )
    return output.getvalue()


def deliver_report(
    session: Session,
    *,
    settings: Settings,
    report: Report,
    recipients: list[str],
) -> Report:
    require_report_policy_access(session, settings=settings, report=report)
    missing = [
        name
        for name, value in {
            "SMTP_HOST": settings.smtp_host,
            "SMTP_FROM_ADDRESS": settings.smtp_from_address,
        }.items()
        if not value
    ]
    if missing:
        raise CredentialRequiredError("SMTP report delivery", missing)
    assert settings.smtp_host is not None
    assert settings.smtp_from_address is not None
    message = EmailMessage()
    message["Subject"] = f"Newsroom Editorial Intelligence — {report.report_type} report"
    message["From"] = settings.smtp_from_address
    message["To"] = ", ".join(recipients)
    message.set_content("This report requires an HTML-capable mail client.")
    message.add_alternative(report.html_content, subtype="html")
    report.recipients = recipients
    report.delivery_status = DeliveryStatus.PENDING
    session.commit()
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as client:
            if settings.smtp_use_tls:
                client.starttls(context=ssl.create_default_context())
            if settings.smtp_username and settings.smtp_password:
                client.login(settings.smtp_username, settings.smtp_password)
            client.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        report.delivery_status = DeliveryStatus.FAILED
        session.commit()
        raise AppError(
            "report_delivery_failed",
            "The report was stored, but the email provider did not accept delivery.",
            status_code=502,
            details={"delivery_status": DeliveryStatus.FAILED.value},
        ) from exc
    report.delivery_status = DeliveryStatus.DELIVERED
    session.commit()
    session.refresh(report)
    return report
