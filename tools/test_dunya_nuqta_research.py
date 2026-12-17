"""Nuqta-only evidence experiment; fake fixtures, no network/model/database calls."""

import copy
import json
from datetime import UTC, datetime, timedelta

import pytest
from app.services.research_program_identity import RESEARCH_CHANNEL_IDS
from app.services.research_report_policy import NUQTA_FULL_PLAYLIST

from tools.dunya_nuqta_research import (
    description_evidence,
    full_sequence_anchors,
    load_descriptions,
    propose_from_descriptions,
)
from tools.private_classifier_demo import program_candidate

SYNOPSIS = (
    "In this episode of Nuqta Nazar, anchor Salman Hassan and analyst Mujeeb ur Rehman Shami "
    "discuss a proposed education budget, regional transport links, a parliamentary committee "
    "hearing and the latest funding proposals. The discussion examines competing claims from "
    "officials about school repairs, rural bus routes, public consultation and plans for "
    "an independent review of procurement decisions next month."
)
BOILER = (
    "\n................................\nAbout Channel:\n"
    "Home to Nuqta Nazar and On The Front\n#NuqtaNazar"
)


def example():
    # Positive fixtures need the same UTC/PKT calendar day. After 19:00 UTC,
    # formatting UTC for the header while using PKT for anchors otherwise creates
    # an unintended date conflict. Conflict cases are exercised separately below.
    stamp = (datetime.now(UTC) - timedelta(days=3)).replace(
        hour=12, minute=0, second=0, microsecond=0
    )
    rows = []
    for i in range(2):
        rows.append(
            {
                "video_id": f"abcdefghij{i}",
                "channel": "Dunya",
                "channel_id": RESEARCH_CHANNEL_IDS["Dunya"],
                "title": "Nuqta Nazar discussion" if not i else "Minister announces funding review",
                "published_at": (stamp + timedelta(hours=i)).isoformat(),
                "observed_at": (stamp + timedelta(days=1)).isoformat(),
                "classification": {"prediction": "clip", "confidence": 0.7},
                "program": "Nuqta e Nazar" if not i else None,
                "program_basis": "Title proposal",
                "episode_date": None,
                "date_basis": "No unique explicit title date; publication is not episode date",
                "episode_method": "unresolved",
                "playlist_kinds": ["mixed"] if not i else [],
                "playlist_ids": [NUQTA_FULL_PLAYLIST] if not i else [],
            }
        )
    report = {
        "items": rows,
        "limitations": [],
        "playlist_research": [
            {
                "channel": "Dunya",
                "program": "Nuqta e Nazar",
                "playlist_id": NUQTA_FULL_PLAYLIST,
            }
        ],
    }
    descriptions = {
        rows[0][
            "video_id"
        ]: f"#NuqtaNazar\n\nNuqta e Nazar | {stamp:%d %B %Y} | Dunya News\n\n{SYNOPSIS}{BOILER}",
        rows[1]["video_id"]: f"#NuqtaNazar\n\nAn unrelated clickbait title\n\n{SYNOPSIS}{BOILER}",
    }
    return report, descriptions


@pytest.mark.parametrize(
    "title",
    ["Nuqta e Nazar", "Nuqta Nazar", "Nuta e Nazar", "Nuta Nazar", "Nukta-e-Nazar"],
)
def test_spelling_variants_are_channel_scoped(title):
    assert program_candidate(title, "Dunya")[0] == "Nuqta e Nazar"
    assert program_candidate(title, "Samaa")[0] is None
    assert program_candidate("Nazar gives an interview", "Dunya")[0] is None
    assert program_candidate("On the Front", "Dunya")[0] == "On the Front"
    assert program_candidate("Kamran Khan", "Dunya")[0] == "Kamran Khan"


@pytest.mark.parametrize(
    "description",
    [
        BOILER,
        "News story\nAbout Channel:\nIn this episode of Nuqta Nazar",
        "#NuqtaNazarExtra",
        "Salman Hassan and Shami discuss policy",
    ],
)
def test_channel_boilerplate_or_host_names_cannot_assign_show(description):
    info = description_evidence(description)
    assert info["marker"] is None and info["synopsis_sha256"] is None


def test_description_hash_ignores_video_headline_but_not_episode_synopsis():
    report, descriptions = example()
    info = [description_evidence(value) for value in descriptions.values()]
    assert info[0]["synopsis_sha256"] == info[1]["synopsis_sha256"]
    assert info[0]["description_sha256"] != info[1]["description_sha256"]
    before = copy.deepcopy(report)
    result = propose_from_descriptions(report, descriptions)
    full, clip = result["items"]
    assert full["episode_method"] == "explicit_description"
    assert clip["episode_method"] == "description_match"
    assert clip["episode_date"] == full["episode_date"]
    assert clip["anchor_video_id"] == full["video_id"]
    assert "not verified" in clip["date_basis"].lower()
    assert report == before
    assert [r["classification"] for r in result["items"]] == [
        r["classification"] for r in report["items"]
    ]
    with pytest.raises(ValueError, match="original baseline"):
        propose_from_descriptions(result, descriptions)


@pytest.mark.parametrize(
    "damage",
    [
        "hashtag_only",
        "different_synopsis",
        "duplicate_full",
        "late_clip",
        "model_unknown",
        "shorts",
        "date_conflict",
        "title_conflict",
        "invalid_date",
    ],
)
def test_difficult_cases_abstain_without_forcing_class_or_date(damage):
    report, descriptions = example()
    full, clip = report["items"]
    if damage == "hashtag_only":
        descriptions[clip["video_id"]] = "#NuqtaNazar\nMinister announces policy" + BOILER
    elif damage == "different_synopsis":
        descriptions[clip["video_id"]] = descriptions[clip["video_id"]].replace(
            "education", "healthcare"
        )
    elif damage == "duplicate_full":
        duplicate = copy.deepcopy(full) | {"video_id": "abcdefghij2"}
        report["items"].append(duplicate)
        descriptions[duplicate["video_id"]] = descriptions[full["video_id"]]
    elif damage == "late_clip":
        clip["published_at"] = (
            datetime.fromisoformat(full["published_at"]) + timedelta(hours=40)
        ).isoformat()
    elif damage == "model_unknown":
        clip["classification"]["prediction"] = "unknown"
    elif damage == "shorts":
        clip["title"] += " #shorts"
    elif damage == "date_conflict":
        clip.update(title="Nuqta Nazar | Yesterday", episode_date="2001-01-01")
    elif damage == "title_conflict":
        clip["program"] = "On the Front"
    elif damage == "invalid_date":
        clip["date_basis"] = "Conflicting or invalid date"
    result = propose_from_descriptions(report, descriptions)
    candidate = result["items"][1]
    assert candidate["episode_method"] != "description_match"
    assert "anchor_video_id" not in candidate
    assert candidate["classification"] == clip["classification"]


def test_upload_order_not_required_but_bounded_and_topic_event_date_not_an_episode():
    report, descriptions = example()
    full, clip = report["items"]
    clip["published_at"] = (
        datetime.fromisoformat(full["published_at"]) - timedelta(hours=1)
    ).isoformat()
    result = propose_from_descriptions(report, descriptions)
    assert result["items"][1]["episode_method"] == "description_match"
    clip.update(title="What happened in Kashmir in October 27, 1947?", episode_date="1947-10-27")
    result = propose_from_descriptions(report, descriptions)
    assert result["items"][1]["episode_date"] is None


def test_source_comparison_rejects_mixed_snapshots_before_reading_description(
    tmp_path, monkeypatch
):
    report, _ = example()
    monkeypatch.setattr(
        "tools.dunya_nuqta_research.load_intake",
        lambda *args: [
            {"video_id": r["video_id"], "title": r["title"] + " changed"} for r in report["items"]
        ],
    )
    with pytest.raises(ValueError, match="differs from original"):
        load_descriptions(tmp_path, report)


def test_raw_description_is_allowlisted_and_does_not_read_labels(tmp_path, monkeypatch):
    report, descriptions = example()
    monkeypatch.setattr(
        "tools.dunya_nuqta_research.load_intake",
        lambda *args: copy.deepcopy(report["items"]),
    )
    (tmp_path / "manifest.json").write_text(
        json.dumps(
            {
                "format": "real-report-intake-v2",
                "channels": [{"channel": "Dunya", "files": ["Dunya-000.json"]}],
            }
        )
    )
    (tmp_path / "Dunya-000.json").write_text(
        json.dumps(
            {
                "items": [
                    {
                        "id": key,
                        "snippet": {"description": value},
                        "ground_truth": "secret",
                    }
                    for key, value in descriptions.items()
                ]
            }
        )
    )
    before = (tmp_path / "Dunya-000.json").read_bytes()
    loaded = load_descriptions(tmp_path, report)
    assert loaded == descriptions and "secret" not in str(loaded)
    assert (tmp_path / "Dunya-000.json").read_bytes() == before


def test_cross_channel_or_missing_verified_full_source_fails():
    report, descriptions = example()
    report["items"][0]["channel_id"] = RESEARCH_CHANNEL_IDS["GNN"]
    with pytest.raises(ValueError, match="cross channel"):
        propose_from_descriptions(report, descriptions)
    report["playlist_research"] = []
    with pytest.raises(ValueError, match="verified full"):
        propose_from_descriptions(report, descriptions)


def ordered_example():
    from zoneinfo import ZoneInfo

    report, descriptions = example()
    first = report["items"][0]
    stamp = datetime.fromisoformat(first["published_at"])
    following = copy.deepcopy(first) | {
        "video_id": "nextfull001",
        "published_at": (stamp + timedelta(days=1)).isoformat(),
    }
    report["items"].append(following)
    descriptions[following["video_id"]] = (
        f"#NuqtaNazar\n\nNuqta e Nazar | {stamp + timedelta(days=1):%d %B %Y}\n\n"
        + SYNOPSIS.replace("education", "healthcare")
        + BOILER
    )
    anchors = [
        {
            "video_id": r["video_id"],
            "published_at": r["published_at"],
            "report_date": datetime.fromisoformat(r["published_at"])
            .astimezone(ZoneInfo("Asia/Karachi"))
            .date()
            .isoformat(),
        }
        for r in (first, following)
    ]
    return report, descriptions, anchors


@pytest.mark.parametrize("check", ["supported", "unavailable", "different", "ambiguous"])
def test_upload_order_is_primary_not_gated_by_identical_synopsis(check):
    report, descriptions, anchors = ordered_example()
    clip = report["items"][1]
    if check == "unavailable":
        descriptions[clip["video_id"]] = "#NuqtaNazar\nA generic headline" + BOILER
    elif check == "different":
        descriptions[clip["video_id"]] = descriptions[clip["video_id"]].replace(
            "education", "transport"
        )
    elif check == "ambiguous":
        descriptions["nextfull001"] = descriptions["nextfull001"].replace("healthcare", "education")
    before = copy.deepcopy(report)
    result = propose_from_descriptions(
        report, descriptions, sequence_anchors=list(reversed(anchors))
    )
    candidate = result["items"][1]
    assert candidate["episode_method"] == "nuqta_upload_sequence"
    assert candidate["episode_date"] == anchors[0]["report_date"]
    assert candidate["episode_check"] == check
    assert candidate["anchor_video_id"] == anchors[0]["video_id"]
    assert candidate["next_anchor_video_id"] == anchors[1]["video_id"]
    assert "Late uploads" in candidate["date_basis"]
    assert report == before and candidate["classification"] == clip["classification"]


@pytest.mark.parametrize(
    "damage",
    [
        "missing_show",
        "before_first",
        "after_last",
        "wide_gap",
        "equal_time",
        "duplicate_day",
        "unknown",
        "shorts",
        "synopsis_conflict",
        "explicit_date_conflict",
    ],
)
def test_ordering_abstains_on_unsafe_boundaries_or_positive_conflicting_evidence(damage):
    report, descriptions, anchors = ordered_example()
    full, clip, following = report["items"]
    # Avoid fallback masking a rejected primary ordering rule.
    descriptions[clip["video_id"]] = "#NuqtaNazar\nA generic headline" + BOILER
    if damage == "missing_show":
        descriptions[clip["video_id"]] = "A generic headline" + BOILER
    elif damage == "before_first":
        clip["published_at"] = (
            datetime.fromisoformat(full["published_at"]) - timedelta(hours=1)
        ).isoformat()
    elif damage == "after_last":
        clip["published_at"] = (
            datetime.fromisoformat(following["published_at"]) + timedelta(hours=1)
        ).isoformat()
    elif damage == "wide_gap":
        anchors[1]["published_at"] = (
            datetime.fromisoformat(full["published_at"]) + timedelta(days=4)
        ).isoformat()
    elif damage == "equal_time":
        clip["published_at"] = full["published_at"]
    elif damage == "duplicate_day":
        anchors.append(anchors[0] | {"video_id": "duplicate01"})
    elif damage == "unknown":
        clip["classification"]["prediction"] = "unknown"
    elif damage == "shorts":
        clip["title"] += " #shorts"
    elif damage == "synopsis_conflict":
        descriptions[clip["video_id"]] = descriptions[following["video_id"]]
    elif damage == "explicit_date_conflict":
        clip.update(title="Nuqta Nazar | conflicting episode", episode_date="2000-01-01")
    result = propose_from_descriptions(report, descriptions, sequence_anchors=anchors)
    row = result["items"][1]
    assert row["episode_method"] not in {"nuqta_upload_sequence", "description_match"}
    if damage in {"synopsis_conflict", "explicit_date_conflict"}:
        assert row["episode_check"] == "conflict" and row["episode_date"] is None


def test_boundary_source_keeps_out_of_intake_neighbours_without_inventing_video_stats():
    from tools.program_playlist_research import FORMAT

    report, _, anchors = ordered_example()
    source = {
        "format": FORMAT,
        "source": "youtube_api",
        "channel": "Dunya",
        "channel_id": RESEARCH_CHANNEL_IDS["Dunya"],
        "program": "Nuqta e Nazar",
        "title": "Nuqta e Nazar",
        "playlist_id": NUQTA_FULL_PLAYLIST,
        "observed_at": datetime.now(UTC).isoformat(),
        "scan_complete": True,
        "pages": 1,
        "api_requests": 3,
        "item_count": len(anchors),
        "members": [
            {
                "video_id": a["video_id"],
                "video_published_at": a["published_at"],
                "video_owner_channel_id": RESEARCH_CHANNEL_IDS["Dunya"],
                "title": "Nuqta Nazar",
            }
            for a in anchors
        ],
    }
    # The following full exists only in membership evidence, not the video intake.
    report["items"].pop()
    before = copy.deepcopy(report)
    assert full_sequence_anchors(report, [source]) == anchors
    assert report == before
    source["members"][0]["video_published_at"] = (
        datetime.fromisoformat(anchors[0]["published_at"]) - timedelta(minutes=1)
    ).isoformat()
    with pytest.raises(ValueError, match="conflicts with original"):
        full_sequence_anchors(report, [source])
