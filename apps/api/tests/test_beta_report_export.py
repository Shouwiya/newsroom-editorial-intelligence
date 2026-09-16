import pytest
from fastapi import HTTPException

from app.services import beta_report_export as exporter


def test_export_rejects_real_data_and_releases_lock_when_runtime_missing(monkeypatch):
    with pytest.raises(ValueError, match="synthetic"):
        exporter.export_program_workbook({"synthetic": False})
    monkeypatch.setattr(exporter.shutil, "which", lambda _: None)
    for _ in range(2):
        with pytest.raises(HTTPException) as error:
            exporter.export_program_workbook({"synthetic": True})
        assert error.value.status_code == 503


def test_export_concurrency_is_bounded():
    exporter._EXPORT_LOCK.acquire()
    try:
        with pytest.raises(HTTPException) as error:
            exporter.export_program_workbook({"synthetic": True})
        assert error.value.status_code == 429
    finally:
        exporter._EXPORT_LOCK.release()
