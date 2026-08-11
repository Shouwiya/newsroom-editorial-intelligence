from __future__ import annotations

from typing import Never

from app.errors import AppError
from app.metrics import ensure_utc
from app.models import Report

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
XLSX_EXPORT_AVAILABLE = False
XLSX_EXPORT_REASON = "approved_spreadsheet_runtime_unavailable"


def report_xlsx_filename(report: Report) -> str:
    """Return a deterministic filename containing no user-controlled path fragments."""

    report_day = ensure_utc(report.coverage_end).date().isoformat()
    return f"newsroom-report-{report_day}.xlsx"


def report_xlsx_export_capability(report: Report) -> dict[str, object]:
    """Describe the fail-closed export contract until the approved runtime is present."""

    return {
        "available": XLSX_EXPORT_AVAILABLE,
        "url": f"/api/reports/{report.id}/export.xlsx",
        "filename": report_xlsx_filename(report),
        "source": "immutable_stored_report_snapshot",
        "provider_requests_during_export": 0,
        "reason": XLSX_EXPORT_REASON,
    }


def report_xlsx(_report: Report) -> Never:
    """Fail closed rather than emitting a counterfeit or incompatible XLSX file."""

    raise AppError(
        "xlsx_export_unavailable",
        "Excel export is unavailable because the approved spreadsheet runtime is not installed.",
        status_code=503,
        details={
            "reason": XLSX_EXPORT_REASON,
            "source": "immutable_stored_report_snapshot",
            "provider_requests_during_export": 0,
        },
    )
