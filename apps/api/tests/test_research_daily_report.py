import copy
from datetime import date

import pytest
from fastapi import HTTPException

from app.services.research_daily_report import daily_report


def corpus():
    base = {
        "channel": "GNN",
        "program": "Khabar Hai",
        "episode_date": "2026-10-22",
        "published_at": "2026-10-22T15:00:00Z",
        "observed_at": "2026-10-29T05:00:00Z",
        "title": "Program discussion",
        "duration_seconds": 300,
        "view_count": 100,
        "classification": {"prediction": "clip", "confidence": 0.7},
    }
    rows = [
        {**base, "video_id": "abcdefghij0"},
        {
            **base,
            "video_id": "abcdefghij1",
            "view_count": 200,
            "classification": {"prediction": "full_program", "confidence": 0.8},
        },
        {**base, "video_id": "abcdefghij2", "episode_date": None, "view_count": 9000},
        {**base, "video_id": "abcdefghij3", "program": None, "view_count": 9000},
        {**base, "video_id": "abcdefghij4", "channel": "Geo", "view_count": 9000},
        {
            **base,
            "video_id": "abcdefghij5",
            "classification": {"prediction": "unknown", "confidence": 0.4},
        },
        {
            **base,
            "video_id": "abcdefghij6",
            "published_at": "2026-10-23T15:00:00Z",
            "view_count": 50,
        },
        {**base, "video_id": "abcdefghij7", "view_count": None},
    ]
    return {
        "items": rows,
        "model": {"model_sha256": "test"},
        "collection_scope": {
            "start_date": "2026-10-22",
            "end_date": "2026-10-28",
            "api_requests": 241,
        },
    }


def test_reference_daily_report_keeps_unknowns_blanks_late_clips_and_tenants_separate():
    result = daily_report(corpus(), date(2026, 10, 22))
    assert result["synthetic"] is False and result["research_only"] is True
    assert len(result["available_dates"]) == 7
    assert [s["label"] for s in result["slots"]] == ["7PM", "8PM", "10PM"]
    gnn = result["slots"][0]["columns"][0]
    assert gnn["total_views"] == 350 and gnn["clip_views"] == 150 and gnn["full_views"] == 200
    assert len(gnn["clips"]) == 2 and len(gnn["full"]) == 1 and len(gnn["review"]) == 2
    assert result["slots"][0]["columns"][1]["total_views"] is None
    assert all(row["synthetic"] is False for row in gnn["clips"] + gnn["full"])
    assert gnn["clips"][-1]["published_at"].startswith("2026-10-23")
    assert result["unresolved_on_date"] == 2
    assert result["observation_cutoff"].startswith("2026-10-29")  # Not a fake historical cutoff.
    next_day = daily_report(corpus(), date(2026, 10, 23))
    assert all(c["total_views"] is None for s in next_day["slots"] for c in s["columns"])


def test_duplicate_full_candidates_are_excluded_not_chosen_by_views():
    source = corpus()
    source["items"].append({**source["items"][1], "video_id": "abcdefghij8", "view_count": 50000})
    column = daily_report(source, date(2026, 10, 22))["slots"][0]["columns"][0]
    assert column["full"] == [] and column["full_views"] is None
    assert column["total_views"] == 150
    assert len([r for r in column["review"] if r["classification"] == "full_program"]) == 2


@pytest.mark.parametrize("basis,remaining", [("episode", 50), ("publication", 9000)])
def test_playlist_model_conflicts_never_enter_daily_totals_or_overwrite_predictions(
    basis, remaining
):
    source = corpus()
    source["items"][0]["playlist_type_conflict"] = True
    source["items"][1]["playlist_type_conflict"] = True
    before = copy.deepcopy(source)
    column = daily_report(source, date(2026, 10, 22), basis=basis)["slots"][0]["columns"][0]
    assert column["total_views"] == remaining and column["full"] == []
    conflicts = [r for r in column["review"] if r["id"] in {"abcdefghij0", "abcdefghij1"}]
    assert len(conflicts) == 2
    assert all("Publisher playlist type conflicts" in r["reason"] for r in conflicts)
    assert source == before


def test_sequence_evidence_remains_explicitly_provisional_in_daily_report():
    source = corpus()
    source["items"][0].update(
        episode_method="upload_sequence",
        program_basis="Verified official playlist membership",
        date_basis="Tentative upload-sequence association",
    )
    result = daily_report(source, date(2026, 10, 22))
    assert result["sequence_proposals"] == 1
    row = result["slots"][0]["columns"][0]["clips"][0]
    assert row["episode_method"] == "upload_sequence"
    assert "Tentative" in row["reason"] and "Unverified" in row["reason"]


def test_ended_programme_status_is_current_user_reported_and_preserves_historical_evidence():
    source = corpus()
    source["items"] = [source["items"][0] | {"channel": "Dunya", "program": "Kamran Khan"}]
    before = copy.deepcopy(source)
    result = daily_report(source, date(2026, 10, 22))
    column = result["slots"][2]["columns"][4]
    assert column["program_status"] == {
        "state": "ended",
        "source": "user_reported",
        "reported_on": "2026-11-06",
        "ended_on": None,
    }
    assert len(column["clips"]) == 1 and column["total_views"] == 100
    assert column["clips"][0]["classification"] == "clip" and source == before
    empty = daily_report(source, date(2026, 10, 23))["slots"][2]["columns"][4]
    assert empty["program_status"]["state"] == "ended" and empty["total_views"] is None
    assert result["slots"][1]["columns"][4]["program_status"] is None


@pytest.mark.parametrize("basis", ["episode", "publication"])
def test_nuqta_interval_and_secondary_check_reach_daily_report_without_rewriting_ml(basis):
    source = corpus()
    source["items"] = [source["items"][0]]
    source["items"][0].update(
        channel="Dunya",
        program="Nuqta e Nazar",
        episode_method="nuqta_upload_sequence",
        episode_check="unavailable",
        anchor_video_id="previous001",
        next_anchor_video_id="following01",
        date_basis="Tentative Nuqta publication-order proposal; synopsis unavailable",
    )
    before = copy.deepcopy(source)
    result = daily_report(source, date(2026, 10, 22), basis=basis)
    row = result["slots"][0]["columns"][4]["clips"][0]
    assert result["sequence_proposals"] == 1
    assert row["episode_method"] == "nuqta_upload_sequence"
    assert row["episode_check"] == "unavailable"
    assert row["anchor_video_id"] == "previous001"
    assert row["next_anchor_video_id"] == "following01"
    assert row["classification"] == "clip" and row["confidence"] == 0.7
    assert row["views"] == 100 and "Tentative" in row["reason"]
    assert source == before


def test_publication_report_shows_undated_uploads_without_manufacturing_episode_dates():
    source = corpus()
    before = copy.deepcopy(source)
    result = daily_report(source, date(2026, 10, 22), basis="publication")
    gnn = result["slots"][0]["columns"][0]
    assert gnn["total_views"] == 9300 and gnn["clip_views"] == 9100
    assert len(gnn["clips"]) == 2 and len(gnn["full"]) == 1
    undated = next(r for r in gnn["clips"] if r["id"] == "abcdefghij2")
    assert undated["episode_date"] is None and undated["episode_method"] == "unresolved"
    assert undated["report_date"] == "2026-10-22"
    assert undated["report_basis"] == result["report_basis"] == "publication"
    assert "not a clip-to-episode assignment" in undated["reason"]
    assert all(r["id"] != "abcdefghij6" for r in gnn["clips"])
    assert gnn["coverage"]["missing_episode_date"] == 1
    assert gnn["coverage"]["saved_for_program"] == 6
    assert result["slots"][0]["columns"][1]["total_views"] is None
    assert len(gnn["review"]) == 2  # Unknown type / missing views still cannot enter totals.
    assert source == before
    assert daily_report(source, date(2026, 10, 22))["slots"][0]["columns"][0]["total_views"] == 350


def test_geo_publication_dates_use_pkt_and_do_not_relabel_broadcast_episodes():
    source = corpus()
    source["items"] = [
        {
            **source["items"][1],
            "channel": "Geo",
            "program": "Shahzaib Khanzada",
            "published_at": "2026-10-22T19:10:00Z",
            "episode_date": None,
        }
    ]
    before_midnight = daily_report(source, date(2026, 10, 22), basis="publication")
    after_midnight = daily_report(source, date(2026, 10, 23), basis="publication")
    assert before_midnight["slots"][2]["columns"][1]["total_views"] is None
    geo = after_midnight["slots"][2]["columns"][1]
    assert geo["full_views"] == 200 and geo["full"][0]["episode_date"] is None
    assert geo["coverage"]["missing_episode_date"] == 1
    assert all(
        c["total_views"] is None
        for s in daily_report(source, date(2026, 10, 23))["slots"]
        for c in s["columns"]
    )


def test_publication_mode_retains_duplicate_full_exclusion_and_validates_basis():
    source = corpus()
    source["items"].append({**source["items"][1], "video_id": "abcdefghij8"})
    column = daily_report(source, date(2026, 10, 22), basis="publication")["slots"][0]["columns"][0]
    assert column["full_views"] is None and column["total_views"] == 9100
    with pytest.raises(HTTPException) as error:
        daily_report(source, basis="silently_guess")
    assert error.value.status_code == 422


def test_all_three_gnn_shows_fill_only_their_reference_slot_with_provisional_evidence():
    source = corpus()
    source["items"] = []
    for i, program in enumerate(["Khabar Hai", "LWDSM", "News Edge"]):
        source["items"].append(
            {
                **corpus()["items"][0],
                "video_id": f"show{i}video1",
                "program": program,
                "view_count": 100 + i,
                "episode_method": "upload_sequence",
                "date_basis": "Tentative upload-sequence association",
            }
        )
    result = daily_report(source, date(2026, 10, 22))
    assert result["sequence_proposals"] == 3
    for i, slot in enumerate(result["slots"]):
        gnn = slot["columns"][0]
        assert gnn["clip_views"] == 100 + i and len(gnn["clips"]) == 1
        assert gnn["clips"][0]["id"] == f"show{i}video1"
        assert gnn["full_views"] is None
        assert "Tentative" in gnn["clips"][0]["reason"]


def test_rejects_days_outside_collected_week():
    with pytest.raises(HTTPException) as error:
        daily_report(corpus(), date(2026, 10, 21))
    assert error.value.status_code == 422


def test_research_export_keeps_the_synthetic_export_guard(monkeypatch):
    from app.services import beta_report_export

    monkeypatch.setattr(beta_report_export, "_export_workbook", lambda report: b"test-workbook")
    report = daily_report(corpus())
    assert beta_report_export.export_research_workbook(report) == b"test-workbook"
    with pytest.raises(ValueError):
        beta_report_export.export_program_workbook(report)
    with pytest.raises(ValueError):
        beta_report_export.export_research_workbook({**report, "research_only": False})


@pytest.mark.parametrize("prefix", ["", "x:"])
def test_research_evidence_styles_keep_numeric_dates_and_leave_main_sheet_unchanged(prefix):
    from xml.etree import ElementTree as E

    from app.services.beta_report_template import S, _research_evidence_styles

    parts = {
        "xl/styles.xml": (
            f'<styleSheet xmlns="{S[1:-1]}"><fonts count="1"><font/></fonts>'
            '<fills count="1"><fill/></fills><cellXfs count="1"><xf/></cellXfs></styleSheet>'
        ).encode(),
        "xl/worksheets/sheet1.xml": b"untouched original reference grid",
        "xl/worksheets/sheet2.xml": (
            f'<{prefix}worksheet xmlns{":x" if prefix else ""}="{S[1:-1]}">'
            f'<{prefix}sheetData><{prefix}row r="5" ht="48">'
            f'<{prefix}c r="F5" s="0"><{prefix}v>46317.5</{prefix}v></{prefix}c>'
            f'<{prefix}c r="H5"><{prefix}v>123</{prefix}v></{prefix}c>'
            f'<{prefix}c r="I5" t="d"><{prefix}v>2026-10-22T12:00:00.000Z</{prefix}v></{prefix}c>'
            f"</{prefix}row></{prefix}sheetData></{prefix}worksheet>"
        ).encode(),
    }
    _research_evidence_styles(parts)
    assert parts["xl/worksheets/sheet1.xml"] == b"untouched original reference grid"
    styles = E.fromstring(parts["xl/styles.xml"])
    sheet = E.fromstring(parts["xl/worksheets/sheet2.xml"])
    cells = list(sheet.iter(S + "c"))
    assert cells[0].findtext(S + "v") == "46317.5"
    assert cells[1].findtext(S + "v") == "123"
    assert cells[2].get("t") == "n"
    assert float(cells[2].findtext(S + "v")) == 46317.5
    assert cells[2].get("s") == cells[0].get("s")
    assert next(sheet.iter(S + "row")).get("ht") == "90"
    assert cells[1].get("s") != "0"  # Even cells without an existing style get one.
    xf = list(styles.find(S + "cellXfs"))[int(cells[0].get("s"))]
    assert xf.get("numFmtId") == "22"  # Native date + time, not plain serial text.
    assert xf.find(S + "alignment").get("wrapText") == "1"
