import copy
import json
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException
from tools.geo_program_research import enrich_geo
from tools.private_classifier_demo import MARKER

from app.services.beta_classifier_review import load_results
from app.services.research_daily_report import daily_report
from app.services.research_geo_programs import (
    VERSION,
    description_prefix,
    geo_metadata,
    khanzada_long_form_source,
    link_geo_programmes,
)
from app.services.research_program_identity import RESEARCH_CHANNEL_IDS
from app.services.research_report_policy import publisher_report_policy


def row(title="How Will US Election Results Impact Pakistan?", prediction="clip"):
    return {
        "video_id": "abcdefghij0",
        "channel": "Geo",
        "channel_id": RESEARCH_CHANNEL_IDS["Geo"],
        "title": title,
        "published_at": "2026-11-05T15:00:00Z",
        "observed_at": "2026-11-06T15:00:00Z",
        "source": "youtube_api",
        "duration_seconds": 300,
        "view_count": 3217,
        "program": None,
        "program_basis": "No explicit reference-name phrase",
        "episode_date": None,
        "episode_method": "unresolved",
        "date_basis": "No explicit date",
        "classification": {
            "prediction": prediction,
            "confidence": 0.8,
            "probabilities": {"clip": 0.8, "full_program": 0.1, "unknown": 0.1},
            "decision_type": "predicted",
            "model_version": "frozen",
        },
    }


def source(program="Report Card", kind="clips", identifier="PLReportClips", members=None):
    return {
        "format": "program-playlist-research-v1",
        "source": "youtube_api",
        "channel": "Geo",
        "channel_id": RESEARCH_CHANNEL_IDS["Geo"],
        "program": program,
        "playlist_id": identifier,
        "title": f"{program} {kind} November 2026",
        "item_count": len(members or []),
        "members": members or [],
        "pages": 1,
        "api_requests": 3,
        "scan_complete": True,
        "observed_at": datetime.now(UTC).isoformat(),
    }


@pytest.mark.parametrize(
    "header,program",
    [
        ("Report Card | 4th November 2026", "Report Card"),
        ("Hamid Mir – Capital Talk – Geo News | 4th November 2026", "Capital Talk"),
        ("Aaj Shahzeb Khanzada Kay Saath - Geo News | 4th November 2026", "Shahzaib Khanzada"),
        ("Aaj Shahzaib Khanzada Kay Sath | ۴ نومبر ۲۰۲۶", "Shahzaib Khanzada"),
    ],
)
def test_own_description_identifies_show_and_previous_day_without_playlist(header, program):
    decision = geo_metadata(row(), header, [])
    assert decision["program"] == program
    assert decision["episode_date"] == "2026-11-04"
    assert decision["episode_method"] == "geo_description_header"
    assert decision["geo_evidence"]["publisher_type"] is None  # Date != clip classification.
    assert decision["geo_evidence"]["playlist_check"] == "missing"


def test_ignored_channel_boilerplate_host_and_news_event_dates():
    for text in [
        "#HamidMir #ShahzebKhanzada\nIran war on 4 November 2026",
        "Geo News is Pakistan's channel.\nReport Card | 4 November 2026",
        "Timings\nMonday @ 10:05 PM\nAaj Shahzeb Khanzada Kay Saath | 4 November 2026",
        "Watch our programmes Capital Talk and Report Card. 4 November 2026",
    ]:
        result = geo_metadata(row(), description_prefix(text), [])
        assert result["program"] is None and result["episode_date"] is None
    result = geo_metadata(row("Kashmir Black Day | 27 October 1947"), "#ReportCard", [])
    assert result["program"] == "Report Card" and result["episode_date"] is None


@pytest.mark.parametrize("duration", [300, 1600, 3600, None])
def test_duration_never_decides_type_and_duplicate_playlist_members_are_not_votes(duration):
    item = row()
    item["duration_seconds"] = duration
    decision = geo_metadata(
        item, "Report Card | 4 November 2026", [source(), source(identifier="PLPanelist")]
    )
    assert decision["geo_evidence"]["publisher_type"] == "clip"
    full = geo_metadata(item, "Report Card | 4 November 2026", [source(kind="Full")])
    assert full["geo_evidence"]["publisher_type"] == "full_program"
    assert full["episode_date"] == decision["episode_date"]  # Header shared by both types.


@pytest.mark.parametrize(
    "title",
    ["New analysis | Shahzeb Khanzada Vlog", "New analysis #Shorts", "New analysis | Reels"],
)
def test_vlog_and_reels_copied_tv_description_never_enter_episode(title):
    decision = geo_metadata(row(title), "Aaj Shahzeb Khanzada Kay Saath | 4 November 2026", [])
    assert decision["description_scope_exclusion"]
    assert decision["episode_date"] is None and decision["geo_evidence"]["publisher_type"] is None


def test_monthly_long_form_family_has_a_separate_reporting_format():
    decision = geo_metadata(
        row(),
        "Aaj Shahzeb Khanzada Kay Saath | 4 November 2026",
        [
            {
                **source("Shahzaib Khanzada"),
                "title": "Shahzeb Khanzada All HD Long Form Videos November 2026",
            }
        ],
    )
    assert decision["description_scope_exclusion"] is None
    assert decision["geo_evidence"]["content_format"] == "youtube_long_form"
    assert decision["geo_evidence"]["publisher_type"] == "clip"


def test_title_date_priority_preserves_conflicting_description_date():
    decision = geo_metadata(
        row("Report Card | 5th November 2026"), "Report Card | 4th November 2026", []
    )
    assert (
        decision["episode_date"] == "2026-11-05" and decision["episode_method"] == "explicit_title"
    )
    assert decision["geo_evidence"]["date_conflict"] is True
    assert decision["geo_evidence"]["description_dates"] == ["2026-11-04"]


@pytest.mark.parametrize(
    "header",
    [
        "Report Card | 31 November 2026",
        "Report Card | 04/11/2026",
        "Report Card | 6 November 2026",
        "Report Card | 4–5 November 2026",
        "Report Card | 3 November 2026\nReport Card | 4 November 2026",
    ],
)
def test_invalid_ambiguous_future_or_multiple_dates_do_not_fallback(header):
    decision = geo_metadata(row("Report Card"), header, [source(kind="Full")])
    assert decision["episode_date"] is None and decision["geo_evidence"]["invalid_date"]


@pytest.mark.parametrize(
    "program,name",
    [
        ("Report Card", "Report Card"),
        ("Capital Talk", "Capital Talk"),
        ("Shahzaib Khanzada", "Aaj Shahzeb Khanzada Kay Saath"),
    ],
)
def test_missing_date_fallback_is_labelled_and_only_for_supported_full_uploads(program, name):
    clip = geo_metadata(row(), name, [source(program=program)])
    assert clip["episode_date"] is None
    item = row(name)
    decision = geo_metadata(item, "", [source(program=program, kind="Full")])
    assert decision["episode_method"] == "geo_publication_fallback"
    item.update(decision, playlist_ids=["PLReportClips"])
    fallback = publisher_report_policy(item, basis="episode")
    assert fallback["classification"] == "full_program"
    assert fallback["date_method"] == "geo_publication_fallback"
    assert "not verified broadcast date" in fallback["reason"]
    assert publisher_report_policy(item, basis="publication")["classification"] == "full_program"


def test_khanzada_late_upload_stays_on_description_episode_and_vlogs_stay_out():
    item = row("Netanyahu vs Military Leadership! | Shahzeb Khanzad", prediction="full_program")
    item["published_at"] = "2026-10-26T19:09:09Z"  # 27 October, 00:09 PKT.
    header = "Aaj Shahzeb Khanzada Kay Saath - Geo News | 26th October 2026"
    decision = geo_metadata(item, header, [source(program="Shahzaib Khanzada", kind="Full")])
    assert decision["episode_date"] == "2026-10-26"
    assert decision["episode_method"] == "geo_description_header"
    item.update(decision, playlist_ids=["PLKhanzada"])
    assert publisher_report_policy(item, basis="episode")["report_date"] == "2026-10-26"
    assert publisher_report_policy(item, basis="publication")["report_date"] == "2026-10-27"
    explicit = geo_metadata(
        {**item, "title": "Aaj Shahzeb Khanzada Kay Saath | 25 October 2026"}, header, []
    )
    assert explicit["episode_date"] == "2026-10-25" and explicit["geo_evidence"]["date_conflict"]
    vlog = geo_metadata(
        {**item, "title": "Trump-Netanyahu Deal? | Shahzeb Khanzada Vlog"}, header, []
    )
    assert vlog["episode_date"] is None and vlog["description_scope_exclusion"] == "non_programme"
    assert vlog["geo_evidence"]["publisher_type"] is None


def test_khanzada_chunks_follow_description_dates_not_midnight_upload_days():
    from datetime import date

    rows = []
    examples = [
        (
            "M-88VYGiOm0",
            "Will Tehran's Joint Statement Change Regional Politics?",
            "2026-10-26T19:37:39Z",
            "2026-10-26",
            "26th",
        ),
        (
            "9wkI4EP4HSs",
            "Batting flop, humiliating defeat at the hands of Sri Lanka",
            "2026-10-27T20:08:51Z",
            "2026-10-27",
            "27th",
        ),
    ]
    for identifier, title, published, day, ordinal in examples:
        item = {**row(title), "video_id": identifier, "published_at": published}
        info = geo_metadata(
            item,
            f"Aaj Shahzeb Khanzada Kay Saath | {ordinal} October 2026",
            [source(program="Shahzaib Khanzada")],
        )
        item.update(info, playlist_ids=["PLKhanzadaClips"])
        assert item["episode_date"] == day and item["episode_method"] == "geo_description_header"
        rows.append(item)
    report = {
        "items": rows,
        "collection_scope": {"start_date": "2026-10-22", "end_date": "2026-10-28"},
        "model": {},
    }
    for day, ids in [
        ("2026-10-26", ["M-88VYGiOm0"]),
        ("2026-10-27", ["9wkI4EP4HSs"]),
        ("2026-10-28", []),
    ]:
        data = daily_report(report, date.fromisoformat(day), basis="episode")
        col = next(
            c
            for s in data["slots"]
            for c in s["columns"]
            if c["channel"] == "Geo" and c["program"] == "Shahzaib Khanzada"
        )
        assert [r["id"] for r in col["clips"]] == ids


def test_other_shows_full_clip_conflicts_and_full_statement_phrase():
    conflict = geo_metadata(row(), "Report Card | 4 November 2026", [source("Capital Talk")])
    assert conflict["program"] is None and conflict["description_show_conflict"]
    conflict = geo_metadata(row(), "Report Card | 4 November 2026", [source(), source(kind="Full")])
    assert conflict["playlist_type_conflict"] and conflict["geo_evidence"]["publisher_type"] is None
    statement = geo_metadata(
        row("Full statement on elections"), "Report Card | 4 November 2026", [source()]
    )
    assert statement["geo_evidence"]["publisher_type"] == "clip"
    teaser = geo_metadata(
        row("Full show tonight | Report Card"), "Report Card | 4 November 2026", [source()]
    )
    assert teaser["playlist_type_conflict"]


@pytest.fixture
def enriched(tmp_path):
    item = row()
    now = datetime.now(UTC)
    item.update(published_at=(now - timedelta(hours=24)).isoformat(), observed_at=now.isoformat())
    day = (now - timedelta(hours=24)).astimezone(ZoneInfo("Asia/Karachi")).date()
    header = f"Report Card | {day:%d %B %Y}"
    gnn = {
        **row("GNN unchanged"),
        "video_id": "abcdefghij1",
        "channel": "GNN",
        "channel_id": RESEARCH_CHANNEL_IDS["GNN"],
        "published_at": item["published_at"],
        "observed_at": item["observed_at"],
    }
    member = {
        "video_id": item["video_id"],
        "video_owner_channel_id": RESEARCH_CHANNEL_IDS["Geo"],
        "video_published_at": item["published_at"],
    }
    sources = [source(members=[member]), source(identifier="PLPanelist", members=[member])]
    summary = {k: v for k, v in sources[0].items() if k not in {"format", "source", "members"}}
    summary.update(
        matched_uploads=1,
        new_program_matches=1,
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
        "items": [item, gnn],
        "groups": [],
        "playlist_research": [summary],
        "model": {"family": "lightgbm", "model_sha256": "a" * 64, "threshold": 0.8},
        "collection_scope": {
            "format": "real-report-intake-v2",
            "start_date": str(day),
            "end_date": str(day + timedelta(days=6)),
            "api_requests": 10,
        },
    }
    before = copy.deepcopy(report)
    result = enrich_geo(report, {item["video_id"]: header}, sources)
    assert report == before and result["items"][1] == gnn
    assert result["items"][0]["classification"] == item["classification"]
    parent = tmp_path / "runs"
    run = parent / "new"
    run.mkdir(parents=True)
    (run / "PRIVATE_RESEARCH_ONLY").write_text(MARKER)
    path = run / "predictions.json"
    path.write_text(json.dumps(result))
    return parent, path, result, day


def test_reader_recomputes_geo_evidence_and_report_deduplicates_clip(enriched):
    parent, _, _, day = enriched
    result = load_results(parent)
    item = result["items"][0]
    assert item["geo_evidence"]["version"] == VERSION
    assert "geo_description_prefix" not in item
    assert item["report_policy"]["classification"] == "clip"
    column = daily_report(result, day, basis="episode")["slots"][0]["columns"][1]
    assert len(column["clips"]) == 1 and column["clip_views"] == 3217
    assert column["clips"][0]["confidence"] is None  # Publisher rule is not model confidence.
    assert column["clips"][0]["episode_method"] == "geo_description_header"


@pytest.mark.parametrize(
    "damage", ["date", "channel", "source", "prefix", "version", "prediction_injection"]
)
def test_tampered_geo_evidence_fails_closed(enriched, damage):
    parent, path, result, _ = enriched
    item = result["items"][0]
    if damage == "date":
        item["episode_date"] = "2001-01-01"
    elif damage == "channel":
        item["channel"] = "GNN"
    elif damage == "source":
        item["geo_playlist_ids"] = ["PLNotInSavedSources"]
    elif damage == "prefix":
        item["geo_description_prefix"] = "Capital Talk | 4 November 2026"
    elif damage == "version":
        item["geo_metadata_version"] = None
    else:
        item["geo_evidence"]["publisher_type"] = "full_program"
        path.write_text(json.dumps(result))
        assert load_results(parent)["items"][0]["report_policy"]["classification"] == "clip"
        return
    path.write_text(json.dumps(result))
    with pytest.raises(HTTPException) as error:
        load_results(parent)
    assert error.value.status_code == 409


def test_unknown_member_owner_never_becomes_publisher_validator(enriched):
    _, _, report, day = enriched
    original = copy.deepcopy(report)
    for item in original["items"]:
        for key in list(item):
            if key.startswith("geo_"):
                del item[key]
    item = original["items"][0]
    member = {
        "video_id": item["video_id"],
        "video_owner_channel_id": None,
        "video_published_at": item["published_at"],
    }
    decision = enrich_geo(
        original,
        {item["video_id"]: f"Report Card | {day:%d %B %Y}"},
        [source(members=[member]), source(identifier="PLPanelist", members=[member])],
    )["items"][0]
    assert decision["episode_date"] == str(day)
    assert decision["geo_evidence"]["publisher_type"] is None and decision["geo_playlist_ids"] == []


def test_monthly_geo_discovery_matches_full_and_clip_typos_but_not_generic_host_collections():
    from tools.program_playlist_research import playlist_show_matches

    assert playlist_show_matches("Report Card", "Repor Card Clips November 2026", "Geo")
    assert playlist_show_matches("Report Card", "Reema Omer - Report Card - Clips NOV 2026", "Geo")
    assert playlist_show_matches(
        "Capital Talk", "Capital Talk - Hamid Mir - Full Programs November 2026", "Geo"
    )
    assert playlist_show_matches(
        "Shahzaib Khanzada", "Shahzeb Khanzada | TV Clips | November 2026", "Geo"
    )
    assert playlist_show_matches(
        "Shahzaib Khanzada", "Shahzeb Khanzada All HD Long Form Videos November 2026", "Geo"
    )
    assert not playlist_show_matches("Report Card", "Umar Cheema Analysis November 2026", "Geo")


def long_form_source(identifier="PLe0qsaTDMuMI", members=None):
    return {
        **source("Shahzaib Khanzada", identifier=identifier, members=members),
        "title": "Shahzeb Khanzada All HD Long Form Videos (Oct 2026)",
    }


@pytest.mark.parametrize("identifier", ["PLe0qsaTDMuMI", "PLbfhQGWz3Af0"])
@pytest.mark.parametrize("vlog", [True, False])
def test_approved_long_form_enters_chunks_not_tv_truth_or_frozen_ml(identifier, vlog):
    item = row("Political analysis | Shahzeb Khanzada" + (" Vlog" if vlog else ""), "unknown")
    frozen = copy.deepcopy(item["classification"])
    item.update(
        geo_metadata(
            item, "Aaj Shahzeb Khanzada Kay Saath | 4 November 2026", [long_form_source(identifier)]
        )
    )
    assert item["episode_date"] == "2026-11-04"  # Uploaded on the 5th.
    assert item["description_scope_exclusion"] is None
    assert item["geo_evidence"]["content_format"] == (
        "youtube_exclusive" if vlog else "youtube_long_form"
    )
    policy = publisher_report_policy(item, basis="episode")
    assert policy["classification"] == "clip"
    assert policy["method"] == "geo_youtube_long_form_rule"
    assert "not a confirmed TV programme excerpt" in policy["reason"]
    assert item["classification"] == frozen
    assert publisher_report_policy(item, basis="publication")["report_date"] == "2026-11-05"


@pytest.mark.parametrize("damage", ["id", "title", "program", "owner"])
def test_long_form_approval_is_scoped_and_official_source_validation_remains(damage):
    from tools.program_playlist_research import merge_program_evidence

    item = long_form_source()
    if damage == "id":
        item["playlist_id"] = "NotAPlaylistId"
    elif damage == "title":
        item["title"] = "Shahzeb Khanzada Vlogs"
    elif damage == "program":
        item["program"] = "Capital Talk"
    else:
        item["channel_id"] = RESEARCH_CHANNEL_IDS["GNN"]
    with pytest.raises(ValueError, match="consistent verified identities"):
        merge_program_evidence([item])
    if damage != "owner":
        assert not khanzada_long_form_source(item)


@pytest.mark.parametrize("title", ["Analysis #Shorts", "Analysis Reels", "Full Programme tonight"])
def test_approved_collection_does_not_bypass_short_or_conflicting_full_exclusion(title):
    item = row(title, "full_program")
    decision = geo_metadata(
        item, "Aaj Shahzeb Khanzada Kay Saath | 4 November 2026", [long_form_source()]
    )
    assert decision["geo_evidence"]["publisher_type"] is None
    assert decision["description_scope_exclusion"]
    assert decision["episode_date"] is None


def test_long_form_needs_own_show_evidence_and_never_uses_tv_sequence_or_duration():
    for prefix in ["#ShahzebKhanzada", "", "Capital Talk | 4 November 2026"]:
        decision = geo_metadata(row(), prefix, [long_form_source()])
        assert decision["geo_evidence"]["publisher_type"] is None
    for duration in [300, 2100, 4000]:
        item = {**row(), "duration_seconds": duration}
        item.update(geo_metadata(item, "Aaj Shahzeb Khanzada Kay Saath", [long_form_source()]))
        item["geo_sequence"] = True
        linked = link_geo_programmes([item])[0]
        assert linked["episode_date"] is None
        assert linked["anchor_video_id"] is None
        assert linked["geo_evidence"]["publisher_type"] == "clip"
        assert "requires an explicit show date" in linked["geo_evidence"]["sequence_status"]
        assert publisher_report_policy(linked, basis="episode") is None


@pytest.mark.parametrize(
    "header",
    ["31 November 2026", "4 November 2026\nAaj Shahzeb Khanzada Kay Saath | 3 November 2026"],
)
def test_exclusive_invalid_or_multiple_dates_remain_unresolved(header):
    decision = geo_metadata(
        row(), f"Aaj Shahzeb Khanzada Kay Saath | {header}", [long_form_source()]
    )
    assert decision["episode_date"] is None and decision["geo_evidence"]["invalid_date"]


def test_overlapping_tv_lists_preserve_fulls_regular_clips_and_reject_vlog_full_conflict():
    header = "Aaj Shahzeb Khanzada Kay Saath | 4 November 2026"
    for kind, expected in [("Full", "full_program"), ("clips", "clip")]:
        decision = geo_metadata(
            row(), header, [long_form_source(), source("Shahzaib Khanzada", kind)]
        )
        assert decision["geo_evidence"]["publisher_type"] == expected
        assert decision["geo_evidence"]["content_format"] is None
    decision = geo_metadata(
        row("Analysis | Shahzeb Khanzada Vlog"),
        header,
        [long_form_source(), source("Shahzaib Khanzada", "Full")],
    )
    assert decision["description_scope_exclusion"] == "non_programme"
    assert decision["geo_evidence"]["publisher_type"] is None


def test_long_form_roundtrip_deduplicates_memberships_and_cannot_tamper_format(enriched):
    parent, path, original, day = enriched
    baseline = copy.deepcopy(original)
    for item in baseline["items"]:
        for key in list(item):
            if key.startswith("geo_"):
                del item[key]
    baseline["playlist_research"][0]["program"] = "Shahzaib Khanzada"
    item = baseline["items"][0]
    item["title"] = "Analysis | Shahzeb Khanzada Vlog"
    member = {
        "video_id": item["video_id"],
        "video_owner_channel_id": RESEARCH_CHANNEL_IDS["Geo"],
        "video_published_at": item["published_at"],
    }
    sources = [long_form_source(members=[member]), long_form_source("PLbfhQGWz3Af0", [member])]
    result = enrich_geo(
        baseline,
        {item["video_id"]: f"Aaj Shahzeb Khanzada Kay Saath | {day:%d %B %Y}"},
        sources,
        all_geo_sequences=True,
    )
    assert result["items"][0]["classification"] == item["classification"]
    assert result["items"][1] == baseline["items"][1]  # GNN unchanged.
    result["items"][0]["geo_evidence"]["content_format"] = "injected_tv_truth"
    path.write_text(json.dumps(result))
    loaded = load_results(parent)
    data = daily_report(loaded, day, basis="episode")
    column = data["slots"][2]["columns"][1]
    assert len(column["clips"]) == 1 and not column["full"]
    evidence = column["clips"][0]
    assert evidence["content_format"] == "youtube_exclusive"
    assert evidence["confidence"] is None
    assert "not a confirmed TV programme excerpt" in evidence["reason"]
    assert column["clip_views"] == item["view_count"]


def test_new_december_long_form_id_uses_explicit_show_date_not_playlist_month_or_upload_day():
    item = {
        **row("Important analysis | Shahzeb Khanzada Vlog", "unknown"),
        "published_at": "2026-12-02T01:00:00Z",
    }
    playlist = {
        **long_form_source("PLNewDecemberCollection"),
        "title": "Shahzeb Khanzada All HD Long Form Videos (December 2026)",
    }
    item.update(geo_metadata(item, "Aaj Shahzeb Khanzada Kay Saath | 30 November 2026", [playlist]))
    assert item["episode_date"] == "2026-11-30"
    assert item["geo_evidence"]["content_format"] == "youtube_exclusive"
    assert publisher_report_policy(item, basis="episode")["report_date"] == "2026-11-30"
    assert item["classification"]["prediction"] == "unknown"
