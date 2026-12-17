"""Disposable source snapshots; no API, weights or application DB writes."""

import copy
import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from tools.private_classifier_demo import group_items

from app.services.beta_classifier_review import load_results
from app.services.research_daily_report import daily_report
from app.services.research_reporters import (
    ARY,
    CLIP_LIST,
    FULL_LIST,
    LISTS,
    MAIN_LIST,
    REPORTERS,
    VERSION,
    ReportersSources,
    derive,
    show_date,
)


@pytest.fixture
def case():
    now = datetime.now(UTC)
    start = (now - timedelta(days=10)).replace(hour=15, minute=0, second=0, microsecond=0)
    day = start.date().isoformat()
    title = f"Discussion | The Reporters | {start:%d %B %Y} | ARY News"
    common = dict(
        title=title,
        description="The Reporters | ARY News is a comprehensive current affairs show",
        observed_at=now.isoformat(),
        duration_seconds=1278,
        view_count=100,
        live_status="none",
        premiere_end=None,
    )
    videos = [
        dict(
            common,
            video_id="mainfull001",
            channel_id=ARY,
            published_at=start.isoformat(),
            premiere_end=(start + timedelta(minutes=22)).isoformat(),
        ),
        dict(
            common,
            video_id="mirrorxx001",
            channel_id=REPORTERS,
            published_at=(start + timedelta(hours=15)).isoformat(),
            view_count=9000,
        ),
        dict(
            common,
            video_id="clipxxxx001",
            channel_id=REPORTERS,
            title="Huzaifa compares managing governors to Newton",
            duration_seconds=588,
            published_at=(start + timedelta(hours=12)).isoformat(),
            view_count=18,
        ),
    ]
    memberships = {
        MAIN_LIST: ["mainfull001"],
        FULL_LIST: ["mirrorxx001"],
        CLIP_LIST: ["clipxxxx001"],
    }
    sources = dict(
        format=VERSION,
        api_requests=10,
        videos=videos,
        lists=[
            dict(
                playlist_id=p,
                owner=owner,
                title="The Reporters "
                + ("Show Clips" if p == CLIP_LIST else "Full Show" if p == FULL_LIST else ""),
                observed_at=now.isoformat(),
                complete=True,
                item_count=len(memberships[p]),
                member_ids=memberships[p],
            )
            for p, owner in LISTS.items()
        ],
    )
    prediction = dict(
        prediction="full_program",
        confidence=0.7,
        probabilities=dict(clip=0.2, full_program=0.7, unknown=0.1),
        decision_type="predicted",
        model_version="frozen-test",
    )
    rows = [
        dict(
            video_id=v["video_id"],
            channel="ARY",
            title=v["title"],
            duration_seconds=v["duration_seconds"],
            published_at=v["published_at"],
            observed_at=v["observed_at"],
            source="youtube_api",
            view_count=v["view_count"],
            classification=copy.deepcopy(prediction),
            program=None,
            program_basis="none",
            episode_date=None,
            date_basis="none",
        )
        for v in videos
    ]
    return rows, sources, day


def resolved(case):
    rows, raw, day = case
    return derive(rows, ReportersSources.model_validate(raw)), day


def test_cross_channel_window_preserves_ml_actual_uploader_and_deduplicates_full(case):
    original = copy.deepcopy(case)
    rows, day = resolved(case)
    main, mirror, clip = rows
    assert clip["episode_date"] == day
    assert clip["episode_method"] == "reporters_crosschannel_window"
    assert clip["anchor_video_id"] == main["video_id"]
    assert clip["next_anchor_video_id"] == mirror["video_id"]
    assert clip["source_channel_id"] == REPORTERS
    assert clip["source_channel_name"] == "The Reporters" and clip["channel"] == "ARY"
    assert "generic" not in clip["date_basis"] and "Provisional" in clip["date_basis"]
    source = dict(
        items=rows,
        model={},
        collection_scope=dict(
            start_date=day, end_date=str(datetime.fromisoformat(day).date() + timedelta(days=6))
        ),
    )
    daily = daily_report(source, datetime.fromisoformat(day).date())
    column = daily["slots"][0]["columns"][2]
    assert column["clip_views"] == 18 and column["full_views"] == 100
    assert column["total_views"] == 118 and len(column["review"]) == 1
    assert column["clips"][0]["confidence"] is None
    assert column["clips"][0]["model_prediction"] == "full_program"
    assert column["clips"][0]["source_channel_name"] == "The Reporters"
    assert "Secondary-channel" in column["review"][0]["reason"]
    assert daily["sequence_proposals"] == 1
    assert all(r["classification"] == case[0][i]["classification"] for i, r in enumerate(rows))
    assert original == case
    next_day = daily_report(source, datetime.fromisoformat(day).date() + timedelta(days=1))
    assert next_day["slots"][0]["columns"][2]["total_views"] is None


@pytest.mark.parametrize(
    "damage",
    [
        "missing",
        "duration",
        "title",
        "date",
        "upcoming",
        "live",
        "too_late",
        "before_main",
        "after_mirror",
        "during_premiere",
        "duplicate_main",
        "duplicate_mirror",
        "undated_intervening_main",
    ],
)
def test_ambiguous_or_unclosed_windows_never_assign_clips(case, damage):
    rows, raw, _ = case
    main, mirror, clip = raw["videos"]
    if damage == "missing":
        raw["videos"].pop(1)
    elif damage == "duration":
        mirror["duration_seconds"] += 1
    elif damage == "title":
        mirror["title"] = "Different " + mirror["title"]
    elif damage == "date":
        mirror["title"] = "The Reporters | 31 February 2026"
    elif damage in {"live", "upcoming"}:
        mirror["live_status"] = damage
    elif damage == "too_late":
        mirror["published_at"] = (
            datetime.fromisoformat(main["published_at"]) + timedelta(hours=37)
        ).isoformat()
    elif damage in {"before_main", "during_premiere", "after_mirror"}:
        boundary = datetime.fromisoformat(
            mirror["published_at"] if damage == "after_mirror" else main["published_at"]
        )
        clip["published_at"] = (
            boundary + timedelta(minutes=1 if damage != "before_main" else -1)
        ).isoformat()
        rows[2]["published_at"] = clip["published_at"]
    else:
        is_main = damage in {"duplicate_main", "undated_intervening_main"}
        duplicate = copy.deepcopy(main if is_main else mirror)
        duplicate["video_id"] = "duplicate01"
        if damage == "undated_intervening_main":
            duplicate["title"] = "Discussion | The Reporters"
            duplicate["published_at"] = (
                datetime.fromisoformat(main["published_at"]) + timedelta(hours=2)
            ).isoformat()
            duplicate["premiere_end"] = None
        raw["videos"].append(duplicate)
        playlist = next(
            p for p in raw["lists"] if p["playlist_id"] == (MAIN_LIST if is_main else FULL_LIST)
        )
        playlist["member_ids"].append(duplicate["video_id"])
        playlist["item_count"] += 1
    if damage in {"duration", "title", "date", "too_late"}:
        for key in ("duration_seconds", "title", "published_at"):
            rows[1][key] = mirror[key]
    result = derive(rows, ReportersSources.model_validate(raw))
    assert result[2]["episode_date"] is None
    assert result[2]["episode_method"] == "unresolved"


def test_explicit_clip_date_takes_precedence_without_moving_it_to_nearest_program(case):
    rows, raw, day = case
    explicit = str(datetime.fromisoformat(day).date() - timedelta(days=2))
    raw["videos"][2]["description"] = f"The Reporters | {explicit}"
    result = derive(rows, ReportersSources.model_validate(raw))
    assert result[2]["episode_date"] == explicit
    assert result[2]["episode_method"] == "reporters_description_header"
    assert result[2]["anchor_video_id"] is None


@pytest.mark.parametrize(
    "damage", ["count", "owner", "list_id", "partial", "future", "expired", "duplicate_id"]
)
def test_source_evidence_is_scoped_complete_and_fresh(case, damage):
    _, raw, _ = case
    source = raw["lists"][0]
    if damage == "count":
        source["item_count"] += 1
    elif damage == "owner":
        source["owner"] = REPORTERS
    elif damage == "list_id":
        source["playlist_id"] = "PLunapproved"
    elif damage == "partial":
        source["complete"] = False
    elif damage == "duplicate_id":
        raw["videos"].append(raw["videos"][0])
    else:
        source["observed_at"] = (
            datetime.now(UTC) + timedelta(days=1 if damage == "future" else -31)
        ).isoformat()
    with pytest.raises(ValidationError):
        ReportersSources.model_validate(raw)


def test_conflicts_and_shorts_do_not_become_report_rows(case):
    rows, raw, _ = case
    raw["videos"][2]["title"] = rows[2]["title"] = "Shorts discussion"
    result = derive(rows, ReportersSources.model_validate(raw))
    assert result[2]["reporters_evidence"]["exclude_reason"]
    raw["videos"][2]["title"] = rows[2]["title"] = raw["videos"][0]["title"]
    raw["videos"][2]["description"] = "The Reporters | 31 February 2026"
    assert show_date(ReportersSources.model_validate(raw).videos[2])[2]
    # Invalid description cannot silently override a valid title or create a timing link.


@pytest.mark.parametrize(
    "damage", [None, "episode_date", "source_channel_id", "anchor_video_id", "raw_evidence"]
)
def test_loader_recomputes_source_evidence_and_rejects_forged_links(case, tmp_path, damage):
    rows, raw, _ = case
    derived = derive(rows, ReportersSources.model_validate(raw))
    if damage == "raw_evidence":
        derived[1]["reporters_evidence"] = {
            "publisher_type": "full_program",
            "exclude_reason": None,
        }
    elif damage:
        derived[2][damage] = {
            "episode_date": "2000-01-01",
            "source_channel_id": ARY,
            "anchor_video_id": "falsemain01",
        }[damage]
    report = dict(
        format="private-classifier-research-v1",
        synthetic=False,
        generated_at=datetime.now(UTC).isoformat(),
        model=dict(family="test", model_sha256="a" * 64, threshold=0.6),
        items=derived,
        groups=group_items(derived),
        reporters_sources=raw,
    )
    run = tmp_path / "run"
    run.mkdir()
    (run / "PRIVATE_RESEARCH_ONLY").write_text("Private offline classifier research v1\n")
    (run / "predictions.json").write_text(json.dumps(report))
    if damage and damage != "raw_evidence":
        with pytest.raises(HTTPException) as error:
            load_results(tmp_path)
        assert error.value.status_code == 409
    else:
        result = load_results(tmp_path)
        assert result["reporters_research"]["supplemental_uploads"] == 2
        assert result["items"][1]["reporters_evidence"]["exclude_reason"]


def test_cross_group_and_observation_tampering_rejected(case):
    rows, raw, _ = case
    rows[2]["channel"] = "Geo"
    with pytest.raises(ValueError):
        derive(rows, ReportersSources.model_validate(raw))
    rows[2]["channel"] = "ARY"
    rows[2]["view_count"] += 1
    with pytest.raises(ValueError):
        derive(rows, ReportersSources.model_validate(raw))


def test_bounded_collector_uses_actual_video_times_not_playlist_position(case):
    from tools.reporters_crosschannel_research import collect

    _, raw, day = case

    class Reader:
        requests = 0

        def get(self, endpoint, **params):
            self.requests += 1
            if endpoint == "playlists":
                source = next(s for s in raw["lists"] if s["playlist_id"] == params["id"])
                return {
                    "items": [
                        dict(
                            id=source["playlist_id"],
                            snippet=dict(channelId=source["owner"], title=source["title"]),
                            contentDetails=dict(itemCount=source["item_count"]),
                        )
                    ]
                }
            if endpoint == "playlistItems":
                source = next(s for s in raw["lists"] if s["playlist_id"] == params["playlistId"])
                return {
                    "items": [
                        dict(
                            contentDetails=dict(
                                videoId=v["video_id"], videoPublishedAt=v["published_at"]
                            ),
                            snippet=dict(videoOwnerChannelId=v["channel_id"]),
                        )
                        for v in reversed(raw["videos"])
                        if v["video_id"] in source["member_ids"]
                    ]
                }
            assert endpoint == "videos"
            return {
                "items": [
                    dict(
                        id=v["video_id"],
                        snippet=dict(
                            channelId=v["channel_id"],
                            title=v["title"],
                            description=v["description"],
                            publishedAt=v["published_at"],
                            liveBroadcastContent=v["live_status"],
                        ),
                        contentDetails=dict(duration=f"PT{v['duration_seconds']}S"),
                        statistics=dict(viewCount=str(v["view_count"])),
                        liveStreamingDetails=dict(actualEndTime=v["premiere_end"]),
                    )
                    for v in raw["videos"]
                ]
            }

    start = datetime.fromisoformat(day).date()
    source = ReportersSources.model_validate(collect(Reader(), start, start + timedelta(days=6)))
    assert source.api_requests == 10
    assert len(source.videos) == 3
    assert {v.video_id: v.published_at.isoformat() for v in source.videos} == {
        v["video_id"]: v["published_at"] for v in raw["videos"]
    }
    assert source.videos[2].view_count == 18


def test_extend_reuses_frozen_model_and_preserves_existing_and_other_channels(case, monkeypatch):
    from tools import reporters_crosschannel_research as tool

    rows, raw, day = case
    other = dict(rows[0], video_id="othergeo001", channel="Geo")
    baseline = dict(
        synthetic=False,
        model=dict(model_sha256="a" * 64),
        collection_scope=dict(
            start_date=day, end_date=str(datetime.fromisoformat(day).date() + timedelta(days=6))
        ),
        items=[rows[0], other],
    )
    frozen = copy.deepcopy(baseline)

    class Classifier:
        manifest = dict(model_sha256="a" * 64)

    def predict(added, classifier):
        assert all(r["channel_id"] == REPORTERS for r in added)
        assert not any("ground_truth" in r for r in added)
        return {"items": rows[1:]}

    monkeypatch.setattr(tool, "build_report", predict)
    result = tool.extend(baseline, ReportersSources.model_validate(raw), Classifier())
    assert len(result["items"]) == 4
    assert result["items"][1] == other
    assert result["items"][0]["classification"] == rows[0]["classification"]
    assert baseline == frozen
    Classifier.manifest = dict(model_sha256="b" * 64)
    with pytest.raises(ValueError, match="frozen model"):
        tool.extend(baseline, ReportersSources.model_validate(raw), Classifier())
