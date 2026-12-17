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


def test_video_links_follow_each_channel_and_custom_slot_without_linking_totals_or_synthetic():
    clip = {"id": "abcdefghij0", "synthetic": False, "included": True, "views": 0}
    full = {**clip, "id": "abcdefghij1", "views": 10}
    excluded = {**clip, "id": "abcdefghij2", "included": False}
    empty = {"clips": [], "full": [], "review": []}
    report = {
        "synthetic": False,
        "research_only": True,
        "slots": [
            {
                "label": "10PM",
                "columns": [
                    {"clips": [clip], "full": [full], "review": [excluded]},
                    empty,
                    empty,
                    empty,
                    empty,
                ],
            },
            {
                "label": "9:30AM",
                "custom": True,
                "columns": [
                    empty,
                    {"clips": [full], "full": [], "review": []},
                    empty,
                    empty,
                    empty,
                ],
            },
        ],
    }
    assert exporter._video_cell_links(report) == {
        1: {"B40": "abcdefghij0", "B50": "abcdefghij1"},
        3: {"C2": "abcdefghij1"},
    }
    assert exporter._video_cell_links({**report, "synthetic": True}) == {}
    assert exporter._video_cell_links({**report, "research_only": False}) == {}


@pytest.mark.parametrize("damage", ["invalid_id", "fake", "url"])
def test_excel_link_inputs_reject_fabricated_or_untrusted_destinations(damage):
    clip = {"id": "abcdefghij0", "synthetic": False, "included": True, "views": 1}
    if damage == "fake":
        clip["synthetic"] = True
    else:
        clip["id"] = "not-a-video-id" if damage == "invalid_id" else 'https://example.test/?x="'
    report = {
        "synthetic": False,
        "research_only": True,
        "slots": [{"label": "7PM", "columns": [{"clips": [clip], "full": [], "review": []}]}],
    }
    with pytest.raises(HTTPException) as error:
        exporter._video_cell_links(report)
    assert error.value.status_code == 422
