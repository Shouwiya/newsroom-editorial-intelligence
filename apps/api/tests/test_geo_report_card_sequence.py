import copy
import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException
from tools.geo_program_research import enrich_geo
from tools.private_classifier_demo import MARKER

from app.services.beta_classifier_review import load_results
from app.services.research_daily_report import daily_report
from app.services.research_geo_programs import geo_metadata, link_report_card
from app.services.research_program_identity import RESEARCH_CHANNEL_IDS


def metadata(identifier, title, published, prefix="", kind="Clips"):
    source = {
        "playlist_id": "PLSource",
        "program": "Report Card",
        "title": f"Report Card {kind} November 2026",
    }
    row = {
        "video_id": identifier,
        "title": title,
        "channel": "Geo",
        "published_at": published,
        "geo_report_card_sequence": True,
    }
    row.update(geo_metadata(row, prefix, [source], report_card_sequence=True))
    return row


def trio():
    return [
        metadata(
            "abcdefghij0", "Report Card | 27 October 2026", "2026-11-01T15:00:00Z", kind="Full"
        ),
        metadata(
            "abcdefghij1",
            "Revenge Politics in Brazil? | Umar Cheema Analysis",
            "2026-11-01T16:00:00Z",
        ),
        metadata(
            "abcdefghij2", "Report Card | 28 October 2026", "2026-11-02T15:00:00Z", kind="Full"
        ),
    ]


def test_monthly_clip_playlist_can_identify_report_card_without_a_description_header():
    clip = trio()[1]
    assert not clip["geo_evidence"]["own_show_supported"]
    assert clip["geo_evidence"]["report_show_supported"]
    assert clip["geo_evidence"]["publisher_type"] == "clip"
    assert clip["episode_date"] is None
    result = link_report_card(trio())
    assert result[1]["episode_date"] == "2026-10-27"  # Previous full's date, not clip upload day.
    assert result[1]["episode_method"] == "geo_upload_sequence"
    assert result[1]["anchor_video_id"] == "abcdefghij0"
    assert result[1]["next_anchor_video_id"] == "abcdefghij2"
    assert "unverified" in result[1]["date_basis"]


@pytest.mark.parametrize(
    "damage", ["open", "wide", "duplicate_date", "same_time", "blocked_full", "backwards_dates"]
)
def test_missing_duplicate_or_conflicting_boundaries_are_not_silently_bridged(damage):
    rows = trio()
    if damage == "open":
        rows.pop()
    elif damage == "wide":
        rows[-1]["published_at"] = "2026-11-03T15:00:00Z"
    elif damage == "duplicate_date":
        rows[-1]["episode_date"] = rows[0]["episode_date"]
    elif damage == "same_time":
        rows[1]["published_at"] = rows[0]["published_at"]
    elif damage == "backwards_dates":
        rows[0]["episode_date"] = "2026-10-29"
    else:
        blocked = copy.deepcopy(rows[0])
        blocked.update(
            video_id="abcdefghij3",
            published_at="2026-11-01T15:30:00Z",
            episode_date=None,
            geo_report_card_sequence=False,
            program=None,
        )
        blocked["geo_evidence"]["publisher_type"] = None
        rows.append(blocked)
    result = next(r for r in link_report_card(rows) if r["video_id"] == "abcdefghij1")
    assert result["episode_date"] is None and result["anchor_video_id"] is None


def test_explicit_clip_date_wins_and_a_late_upload_is_not_moved_to_a_new_episode():
    rows = trio()
    rows[1] = metadata(
        "abcdefghij1", "Analysis", "2026-11-01T16:00:00Z", "Report Card | 26 October 2026"
    )
    result = link_report_card(rows)[1]
    assert (
        result["episode_date"] == "2026-10-26"
        and result["episode_method"] == "geo_description_header"
    )
    assert result["anchor_video_id"] is None


def test_other_shows_formats_and_mismatched_month_do_not_inherit_report_card_rule():
    item = {
        "video_id": "abcdefghij0",
        "title": "Umar Cheema Analysis",
        "published_at": "2026-11-05T15:00:00Z",
    }
    old = {
        "program": "Report Card",
        "title": "Report Card Clips October 2026",
        "playlist_id": "PLSource",
    }
    assert (
        geo_metadata(item, "", [old], report_card_sequence=True)["geo_evidence"]["publisher_type"]
        is None
    )
    current = {**old, "title": "Report Card Clips November 2026"}
    for title in ("Analysis Vlog", "Analysis #Shorts", "Full Programme | Report Card"):
        assert (
            geo_metadata({**item, "title": title}, "", [current], report_card_sequence=True)[
                "geo_evidence"
            ]["publisher_type"]
            is None
        )
    result = geo_metadata(
        item,
        "",
        [{**current, "program": "Capital Talk", "title": "Capital Talk Clips November 2026"}],
        report_card_sequence=True,
    )
    assert result["geo_evidence"]["publisher_type"] is None


@pytest.fixture(params=["legacy", "Report Card", "Capital Talk", "Shahzaib Khanzada"])
def linked(tmp_path, request):
    program = "Report Card" if request.param == "legacy" else request.param
    show_title = "Aaj Shahzeb Khanzada Kay Saath" if program == "Shahzaib Khanzada" else program
    now = datetime.now(UTC)
    clip_time = now - timedelta(hours=24)
    prediction = {
        "prediction": "clip",
        "confidence": 0.8,
        "probabilities": {"clip": 0.8, "full_program": 0.1, "unknown": 0.1},
        "decision_type": "predicted",
        "model_version": "frozen",
    }
    rows = []
    for i, (title, stamp) in enumerate(
        [
            (show_title, clip_time - timedelta(hours=1)),
            ("Analysis", clip_time),
            (show_title, clip_time + timedelta(hours=23)),
        ]
    ):
        rows.append(
            {
                "video_id": f"abcdefghij{i}",
                "channel": "Geo",
                "channel_id": RESEARCH_CHANNEL_IDS["Geo"],
                "title": title,
                "published_at": stamp.isoformat(),
                "observed_at": now.isoformat(),
                "source": "youtube_api",
                "duration_seconds": 300,
                "view_count": 100,
                "classification": copy.deepcopy(prediction),
                "program": None,
                "program_basis": "",
                "episode_date": None,
                "episode_method": "unresolved",
                "date_basis": "",
            }
        )
    sources = []
    for kind, indexes in [("Full", [0, 2]), ("Clips", [1]), ("Clips", [1])]:
        sources.append(
            {
                "format": "program-playlist-research-v1",
                "source": "youtube_api",
                "channel": "Geo",
                "channel_id": RESEARCH_CHANNEL_IDS["Geo"],
                "program": program,
                "playlist_id": f"PLSource{len(sources)}",
                "title": f"{show_title} {kind} {clip_time:%B %Y}",
                "observed_at": now.isoformat(),
                "item_count": len(indexes),
                "pages": 1,
                "api_requests": 3,
                "scan_complete": True,
                "members": [
                    {
                        "video_id": rows[i]["video_id"],
                        "video_owner_channel_id": RESEARCH_CHANNEL_IDS["Geo"],
                        "video_published_at": rows[i]["published_at"],
                    }
                    for i in indexes
                ],
            }
        )
    summary = {k: v for k, v in sources[0].items() if k not in {"format", "source", "members"}}
    summary.update(
        matched_uploads=3,
        new_program_matches=3,
        sequence_proposals=0,
        conflicts=0,
        dated_anchor_candidates=0,
        max_interval_hours=36,
        classifications_changed=0,
        sequence_enabled=False,
        unresolved_reasons={},
        playlists=[
            {k: s[k] for k in ("playlist_id", "title", "item_count", "api_requests", "observed_at")}
            for s in sources
        ],
    )
    report = {
        "format": "private-classifier-research-v1",
        "synthetic": False,
        "items": rows,
        "groups": [],
        "playlist_research": [summary],
        "model": {"family": "test", "model_sha256": "a" * 64, "threshold": 0.8},
    }
    before = copy.deepcopy(report)
    result = enrich_geo(
        report,
        {r["video_id"]: "" for r in rows},
        sources,
        report_card_sequence=request.param == "legacy",
        all_geo_sequences=request.param != "legacy",
    )
    assert report == before and [r["classification"] for r in result["items"]] == [
        r["classification"] for r in rows
    ]
    parent = tmp_path / "runs"
    run = parent / "new"
    run.mkdir(parents=True)
    (run / "PRIVATE_RESEARCH_ONLY").write_text(MARKER)
    path = run / "predictions.json"
    path.write_text(json.dumps(result))
    return parent, path, result


def test_reader_revalidates_sequence_and_duplicate_clip_memberships_enter_totals_once(linked):
    parent, _, _ = linked
    report = load_results(parent)
    clip = report["items"][1]
    assert (
        clip["episode_method"] == "geo_upload_sequence" and clip["anchor_video_id"] == "abcdefghij0"
    )
    from datetime import date

    data = daily_report(report, date.fromisoformat(clip["episode_date"]), basis="episode")
    column = next(
        c for slot in data["slots"] for c in slot["columns"] if c["channel"] == "Geo" and c["clips"]
    )
    assert len(column["clips"]) == 1 and column["clip_views"] == 100 and len(column["full"]) == 1
    assert data["sequence_proposals"] == 1 and column["clips"][0]["confidence"] is None


@pytest.mark.parametrize(
    "damage", ["anchor", "next", "date", "disabled", "cross_show", "version", "summary"]
)
def test_tampered_sequence_fails_closed(linked, damage):
    parent, path, report = linked
    row = report["items"][1]
    if damage == "anchor":
        row["anchor_video_id"] = "abcdefghij9"
    elif damage == "next":
        row["next_anchor_video_id"] = "abcdefghij9"
    elif damage == "date":
        row["episode_date"] = "2001-01-01"
    elif damage == "disabled":
        row["geo_report_card_sequence"] = False
        row["geo_sequence"] = False
    elif damage == "version":
        row["geo_metadata_version"] = None
    elif damage == "summary":
        report["playlist_research"][0]["geo_sequence_enabled"] = False
    else:
        row["program"] = "Report Card" if row["program"] == "Capital Talk" else "Capital Talk"
    path.write_text(json.dumps(report))
    with pytest.raises(HTTPException) as error:
        load_results(parent)
    assert error.value.status_code == 409


def test_report_card_collection_selects_only_target_show_and_keeps_budget_preflight(
    tmp_path, monkeypatch
):
    from datetime import date

    from tools import program_playlist_research as module
    from tools.collect_research_week import CollectionError

    class Reader:
        requests = 0
        budget = 6

    candidates = [
        {
            "playlist_id": "PLFull",
            "title": "Report Card Full October 2026",
            "program": "Report Card",
            "item_count": 2,
            "kind": "full",
        },
        {
            "playlist_id": "PLClips",
            "title": "Report Card Clips October 2026",
            "program": "Report Card",
            "item_count": 2,
            "kind": "clips",
        },
        {
            "playlist_id": "PLOther",
            "title": "Capital Talk Full October 2026",
            "program": "Capital Talk",
            "item_count": 2000,
            "kind": "full",
        },
    ]
    monkeypatch.setattr(
        module,
        "discover",
        lambda *a, **k: {"candidates": candidates, "missing_programs": ["Shahzaib Khanzada"]},
    )
    calls = []

    def collect(reader, directory, identifier, program, **kwargs):
        calls.append((identifier, program))
        directory.mkdir()

    monkeypatch.setattr(module, "collect", collect)
    result = module.collect_geo(
        Reader(),
        tmp_path / "complete",
        date(2026, 10, 22),
        date(2026, 10, 28),
        programs={"Report Card"},
    )
    assert result["program_scope"] == ["Report Card"] and calls == [
        ("PLFull", "Report Card"),
        ("PLClips", "Report Card"),
    ]
    reader = Reader()
    reader.budget = 5
    with pytest.raises(CollectionError, match="budget insufficient"):
        module.collect_geo(
            reader,
            tmp_path / "overbudget",
            date(2026, 10, 22),
            date(2026, 10, 28),
            programs={"Report Card"},
        )
    assert not (tmp_path / "overbudget").exists() and len(calls) == 2
