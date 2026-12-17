"""On the Front evidence tests. No network, live records, models or database writes."""

import copy
from datetime import date, timedelta

import pytest
from app.services.research_daily_report import daily_report
from app.services.research_dunya_programs import (
    FRONT_CLIPS_PLAYLIST,
    FRONT_FULL_PLAYLIST,
    front_type_checks,
)
from app.services.research_report_policy import publisher_report_policy

from tools.dunya_nuqta_research import description_evidence, propose_from_descriptions
from tools.test_dunya_nuqta_research import ordered_example


def example():
    report, descriptions, anchors = ordered_example()
    for row in report["items"]:
        if row["program"]:
            row["program"] = "On the Front"
        row["title"] = row["title"].replace("Nuqta Nazar", "On the Front with Kamran Shahid")
        row["playlist_ids"] = [FRONT_FULL_PLAYLIST] if row["playlist_ids"] else []
        row["playlist_kinds"] = ["full"] if row["playlist_ids"] else []
        row["duration_seconds"] = 2800 if row["playlist_ids"] else 300
        row["view_count"] = 123
    for key, value in descriptions.items():
        descriptions[key] = (
            value.replace("#NuqtaNazar", "#OnTheFront")
            .replace("Nuqta e Nazar", "On The Front With Kamran Shahid")
            .replace("Nuqta Nazar", "On the Front")
        )
    report["playlist_research"][0].update(program="On the Front", playlist_id=FRONT_FULL_PLAYLIST)
    report["model"] = {}
    return report, descriptions, anchors


def apply(report, descriptions, anchors):
    return propose_from_descriptions(
        report, descriptions, sequence_anchors=anchors, program="On the Front"
    )


@pytest.mark.parametrize(
    "text,expected",
    [
        ("#OnTheFront\nA headline", "description_hashtag"),
        ("#OnTheFrontWithKamranShahid\nA headline", "description_hashtag"),
        ("In this episode of On the Front, we discuss policy", "description_show_intro"),
        ("News\nAbout Channel:\nOn the Front With Kamran Shahid #OnTheFront", None),
        ("News\nHome to some of the most popular shows On The Front #OnTheFront", None),
        ("In this episode, policy is discussed. #KamranShahid", None),
        ("#NuqtaNazar\nAn unrelated headline", None),
    ],
)
def test_only_specific_show_evidence_before_boilerplate_identifies_front(text, expected):
    assert description_evidence(text, program="On the Front")["marker"] == expected


def test_hashtag_identifies_generic_clip_outside_playlists_and_order_remains_primary():
    report, descriptions, anchors = example()
    clip = report["items"][1]
    descriptions[clip["video_id"]] = "#OnTheFront\nA generic headline with no matching synopsis"
    before = copy.deepcopy(report)
    result = apply(report, descriptions, anchors)
    row = result["items"][1]
    assert row["program"] == "On the Front" and row["playlist_ids"] == []
    assert row["episode_method"] == "dunya_upload_sequence"
    assert (
        row["episode_check"] == "unavailable" and row["episode_date"] == anchors[0]["report_date"]
    )
    assert row["classification"] == clip["classification"] and report == before


def test_generic_episode_paragraph_can_corroborate_but_not_identify_show():
    report, descriptions, anchors = example()
    for key in descriptions:
        descriptions[key] = descriptions[key].replace(
            "In this episode of On the Front,", "In this episode,"
        )
    row = apply(report, descriptions, anchors)["items"][1]
    assert row["episode_check"] == "supported"
    descriptions[report["items"][1]["video_id"]] = descriptions[
        report["items"][1]["video_id"]
    ].replace("#OnTheFront", "#KamranShahid")
    assert apply(report, descriptions, anchors)["items"][1]["program"] is None


def test_named_clip_does_not_require_playlist_or_hashtag_and_long_duration_never_forces_full():
    report, descriptions, anchors = example()
    clip = report["items"][1]
    clip.update(
        program="On the Front", title="On the Front | Complete interview", duration_seconds=2100
    )
    descriptions[clip["video_id"]] = "No hashtag or synopsis"
    row = apply(report, descriptions, anchors)["items"][1]
    assert row["classification"]["prediction"] == "clip"
    assert row["episode_method"] == "dunya_upload_sequence" and publisher_report_policy(row) is None
    assert front_type_checks(row)["possible_full_program"] is True


@pytest.mark.parametrize(
    "seconds,possible", [(None, False), (1499, False), (1500, True), (2700, True)]
)
def test_duration_reference_is_indication_not_type_or_probability(seconds, possible):
    report, _, _ = example()
    row = report["items"][1] | {
        "program": "On the Front",
        "title": "On the Front | Discussion",
        "duration_seconds": seconds,
    }
    before = copy.deepcopy(row)
    checks = front_type_checks(row)
    assert (
        checks["possible_full_program"] is possible
        and checks["automatic_duration_decision"] is False
    )
    assert publisher_report_policy(row) is None and row == before
    assert (
        front_type_checks(row | {"title": "Political analysis"})["possible_full_program"] is False
    )


@pytest.mark.parametrize(
    "role,seconds,prediction,expected",
    [
        ("full", 1200, "clip", "full_program"),
        ("clips", 2100, "full_program", "clip"),
    ],
)
def test_exact_publisher_roles_are_separate_report_conventions_not_model_overwrites(
    role, seconds, prediction, expected
):
    report, _, _ = example()
    row = report["items"][1] | {
        "program": "On the Front",
        "duration_seconds": seconds,
        "playlist_ids": [FRONT_FULL_PLAYLIST if role == "full" else FRONT_CLIPS_PLAYLIST],
        "playlist_kinds": [role],
        "classification": {"prediction": prediction, "confidence": 0.7},
    }
    before = copy.deepcopy(row)
    policy = publisher_report_policy(row)
    assert policy["classification"] == expected and row == before
    # The policy itself never reads a ground-truth label or duration threshold.
    assert "confidence" not in policy and "duration" in policy["reason"]


@pytest.mark.parametrize(
    "damage", ["both_lists", "cross_show", "two_show_hashtags", "bad_full_boundary"]
)
def test_positive_conflicts_do_not_become_confirmed_types_or_episode_links(damage):
    report, descriptions, anchors = example()
    full, clip, _ = report["items"]
    if damage == "both_lists":
        full.update(
            playlist_ids=[FRONT_FULL_PLAYLIST, FRONT_CLIPS_PLAYLIST],
            playlist_kinds=["full", "clips"],
        )
    elif damage == "bad_full_boundary":
        full["program"] = "Nuqta e Nazar"
    else:
        clip["program"] = "Nuqta e Nazar" if damage == "cross_show" else None
        if damage == "two_show_hashtags":
            descriptions[clip["video_id"]] = "#NuqtaNazar\n" + descriptions[clip["video_id"]]
    result = apply(report, descriptions, anchors)
    row = result["items"][1]
    assert row["episode_method"] == "unresolved" and row["episode_date"] is None
    if damage in {"cross_show", "two_show_hashtags"}:
        assert row["description_show_conflict"] is True
    if damage == "both_lists":
        assert result["items"][0]["episode_date"] is None
        assert publisher_report_policy(result["items"][0]) is None


@pytest.mark.parametrize("listed", [True, False])
def test_front_clip_provenance_reaches_daily_report_without_changing_original_prediction(listed):
    report, descriptions, anchors = example()
    result = apply(report, descriptions, anchors)
    clip = result["items"][1]
    if listed:
        clip.update(playlist_ids=[FRONT_CLIPS_PLAYLIST], playlist_kinds=["clips"])
    day = date.fromisoformat(clip["episode_date"])
    result["items"] = [clip]
    result["collection_scope"] = {
        "start_date": str(day),
        "end_date": str(day + timedelta(days=6)),
    }
    before = copy.deepcopy(result)
    col = daily_report(result, day)["slots"][1]["columns"][4]
    assert col["clips"][0]["episode_method"] == "dunya_upload_sequence"
    assert col["clips"][0]["anchor_video_id"] == anchors[0]["video_id"]
    assert "Tentative On the Front publication-order" in col["clips"][0]["reason"]
    assert anchors[0]["video_id"] in col["clips"][0]["reason"]
    if listed:
        assert col["clips"][0]["confidence"] is None
        assert col["clips"][0]["model_prediction"] == clip["classification"]["prediction"]
    assert result == before
