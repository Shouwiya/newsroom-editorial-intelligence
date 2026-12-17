import copy
from datetime import date

import pytest

from app.services.research_daily_report import daily_report
from app.services.research_report_policy import (
    NUQTA_FULL_PLAYLIST,
    STRAIGHT_TALK_FULL_PLAYLIST,
    publisher_report_policy,
)


def upload():
    return {
        "video_id": "abcdefghijk",
        "channel": "Samaa",
        "program": "Straight Talk",
        "playlist_ids": [STRAIGHT_TALK_FULL_PLAYLIST],
        "playlist_kinds": ["full"],
        "playlist_type_conflict": True,
        "published_at": "2026-10-26T19:15:08Z",
        "observed_at": "2026-10-29T05:00:00Z",
        "title": "Political debate | Straight Talk",
        "duration_seconds": 2064,
        "view_count": 1234,
        "classification": {"prediction": "clip", "confidence": 0.65},
        "episode_date": None,
        "episode_method": "unresolved",
        "date_basis": "No explicit date",
    }


def report(*rows):
    return {
        "items": list(rows),
        "model": {},
        "collection_scope": {"start_date": "2026-10-22", "end_date": "2026-10-28"},
    }


def test_user_approved_publisher_type_uses_pkt_report_date_not_episode_or_model_labels():
    row = upload()
    before = copy.deepcopy(row)
    policy = publisher_report_policy(row)
    assert policy["classification"] == "full_program" and policy["report_date"] == "2026-10-27"
    column = daily_report(report(row), date(2026, 10, 27), basis="publication")["slots"][0][
        "columns"
    ][3]
    assert column["clips"] == [] and len(column["full"]) == 1 and column["full_views"] == 1234
    result = column["full"][0]
    assert result["method"] == "publisher_playlist_rule" and result["confidence"] is None
    assert result["model_prediction"] == "clip" and result["episode_date"] is None
    assert "upload date in PKT" in result["reason"] and "ML predicted clip" in result["reason"]
    assert row == before
    assert (
        daily_report(report(row), date(2026, 10, 27), basis="episode")["slots"][0]["columns"][3][
            "full"
        ]
        == []
    )
    assert (
        daily_report(report(row), date(2026, 10, 26), basis="publication")["slots"][0]["columns"][
            3
        ]["full"]
        == []
    )


@pytest.mark.parametrize(
    "change",
    [
        {"channel": "Geo"},
        {"program": "Red Line"},
        {"playlist_ids": ["PLother"]},
        {"playlist_ids": []},
        {"playlist_kinds": []},
        {"playlist_kinds": ["full", "clips"]},
        {"playlist_kinds": ["full", "shorts"]},
    ],
)
def test_policy_cannot_expand_to_other_channels_shows_sources_or_conflicting_lists(change):
    assert publisher_report_policy(upload() | change) is None


def test_duplicate_publisher_full_uploads_are_not_arbitrarily_selected():
    row = upload()
    duplicate = row | {"video_id": "abcdefghij2", "view_count": 9000}
    column = daily_report(report(row, duplicate), date(2026, 10, 27), basis="publication")["slots"][
        0
    ]["columns"][3]
    assert column["full"] == [] and column["full_views"] is None
    assert len(column["review"]) == 2 and all(
        "Multiple full candidates" in r["reason"] for r in column["review"]
    )


def test_user_example_outside_saved_week_is_not_fabricated_into_old_report():
    row = upload() | {"video_id": "Ur-aT7M68OM", "published_at": "2026-11-02T19:15:08Z"}
    assert publisher_report_policy(row)["report_date"] == "2026-11-03"
    column = daily_report(report(row), date(2026, 10, 27), basis="publication")["slots"][0][
        "columns"
    ][3]
    assert column["clips"] == column["full"] == []


def test_nuqta_exact_approved_source_works_without_full_in_playlist_title():
    row = upload() | {
        "channel": "Dunya",
        "program": "Nuqta e Nazar",
        "playlist_ids": [NUQTA_FULL_PLAYLIST],
        "playlist_kinds": ["mixed"],
        "episode_date": "2026-10-26",
        "episode_method": "explicit_description",
    }
    before = copy.deepcopy(row)
    policy = publisher_report_policy(row)
    assert policy["classification"] == "full_program" and policy["report_date"] == "2026-10-27"
    episode = publisher_report_policy(row, basis="episode")
    assert (
        episode["report_date"] == "2026-10-26" and episode["date_method"] == "explicit_description"
    )
    for basis, day in [("publication", 27), ("episode", 26)]:
        column = daily_report(report(row), date(2026, 10, day), basis=basis)["slots"][0]["columns"][
            4
        ]
        assert len(column["full"]) == 1 and column["clips"] == []
        assert column["full"][0]["confidence"] is None
    assert row == before
    for changes in [
        {"channel": "GNN"},
        {"program": "On the Front"},
        {"playlist_ids": []},
        {"playlist_kinds": ["mixed", "clips"]},
        {"playlist_kinds": ["shorts"]},
    ]:
        assert publisher_report_policy(row | changes) is None
    assert publisher_report_policy(row | {"episode_date": None}, basis="episode") is None


def test_nuqta_short_form_excluded_from_normal_clip_totals():
    row = upload() | {
        "channel": "Dunya",
        "program": "Nuqta e Nazar",
        "playlist_ids": [],
        "playlist_kinds": [],
        "description_scope_exclusion": "short_form",
    }
    column = daily_report(report(row), date(2026, 10, 27), basis="publication")["slots"][0][
        "columns"
    ][4]
    assert not column["clips"] and not column["full"]
    assert len(column["review"]) == 1 and "short-form" in column["review"][0]["reason"]
