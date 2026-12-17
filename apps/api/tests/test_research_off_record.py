import copy
import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.services.beta_classifier_review import load_results
from app.services.research_daily_report import daily_report
from app.services.research_off_record import (
    ARY,
    NAMES,
    OFF_RECORD,
    VERSION,
    OffRecordSources,
    derive,
    report_policy,
)


@pytest.fixture
def evidence():
    now = datetime.now(UTC)
    start = (now - timedelta(days=4)).replace(hour=16, minute=8, second=54, microsecond=0)
    full_title = f"Off The Record | Ashfaq Ishaq Satti || {start:%d %b %Y} - ARY News"
    videos = []
    for channel, offset in [(ARY, 0), (OFF_RECORD, 15)]:
        for i, title in enumerate(
            [
                full_title,
                "Rana Ehsan criticises Maulana | Off the Record",
                "Old video played about accountability",
                "Rana Sanaullah statement",
            ]
        ):
            stamp = start + timedelta(hours=offset, minutes=0 if i == 0 else 6 * i)
            if channel == OFF_RECORD and i:
                stamp -= timedelta(hours=4)
            videos.append(
                dict(
                    video_id=f"vid{len(videos):08d}",
                    channel_id=channel,
                    title=title,
                    description="#offtherecord"
                    if i < 2
                    else "#offthereport\nFollow the ARY News channel",
                    duration_seconds=[2533, 407, 575, 483][i],
                    published_at=stamp.isoformat(),
                    observed_at=now.isoformat(),
                    view_count=100 if channel == ARY else 9999,
                    live_status="none",
                    premiere_end=(start + timedelta(minutes=45)).isoformat()
                    if channel == ARY and not i
                    else None,
                )
            )
    sources = OffRecordSources.model_validate(
        dict(
            format=VERSION,
            api_requests=2,
            sample_date=start.date(),
            videos=videos,
            channels=[dict(channel_id=k, title=v, observed_at=now) for k, v in NAMES.items()],
        )
    )
    rows = []
    for i, v in enumerate(videos):
        kind = "full_program" if i % 4 == 0 else "clip"
        rows.append(
            dict(
                video_id=v["video_id"],
                channel="ARY",
                title=v["title"],
                duration_seconds=v["duration_seconds"],
                published_at=v["published_at"],
                observed_at=v["observed_at"],
                view_count=v["view_count"],
                source="youtube_api",
                classification=dict(
                    prediction=kind,
                    confidence=0.8,
                    probabilities={
                        "clip": 0.8 if kind == "clip" else 0.1,
                        "full_program": 0.8 if kind == "full_program" else 0.1,
                        "unknown": 0.1,
                    },
                    decision_type="predicted",
                    model_version="frozen-test",
                ),
                program=None,
                program_basis="none",
                episode_date=None,
                date_basis="none",
            )
        )
    return rows, sources


def test_clips_during_premiere_and_typos_need_cross_channel_corroboration(evidence):
    rows, sources = evidence
    original = copy.deepcopy(rows)
    result = derive(rows, sources)
    included = [r for r in result if report_policy(r, "episode")]
    assert len(included) == 4
    assert all(r["source_channel_id"] == ARY for r in included)
    assert all(r["episode_date"] == str(sources.sample_date) for r in included)
    assert all(r["off_record_evidence"]["exclude_reason"] for r in result[4:])
    assert all(r["off_record_evidence"]["typo_hashtag"] for r in result[2:4])
    assert all(r["episode_method"] == "off_record_crosschannel_window" for r in result[1:4])
    assert all(r["classification"] == original[i]["classification"] for i, r in enumerate(result))
    assert rows == original
    report = dict(
        items=result,
        model={},
        collection_scope=dict(
            start_date=str(sources.sample_date),
            end_date=str(sources.sample_date + timedelta(days=6)),
        ),
    )
    column = daily_report(report, sources.sample_date)["slots"][1]["columns"][2]
    assert column["clip_views"] == 300 and column["full_views"] == 100
    assert column["total_views"] == 400 and len(column["review"]) == 4
    assert all(r["confidence"] is None for r in column["clips"] + column["full"])
    tomorrow = daily_report(report, sources.sample_date + timedelta(days=1))
    assert tomorrow["slots"][1]["columns"][2]["total_views"] is None


@pytest.mark.parametrize(
    "damage",
    [
        "mirror_missing",
        "duration",
        "duplicate_full",
        "before_main",
        "after_mirror",
        "too_late",
        "upcoming",
        "generic_only",
        "model_unknown",
        "title_conflict",
        "description_conflict",
        "shorts",
        "missing_clip_copy",
    ],
)
def test_ambiguous_cases_are_not_automatically_included(evidence, damage):
    rows, sources = evidence
    raw = sources.model_dump(mode="json")
    videos = raw["videos"]
    if damage == "mirror_missing":
        videos.pop(4)
        rows.pop(4)
    elif damage == "duration":
        videos[4]["duration_seconds"] += 1
        rows[4]["duration_seconds"] += 1
    elif damage == "duplicate_full":
        videos.append({**videos[0], "video_id": "duplicate01"})
    elif damage in {"before_main", "after_mirror"}:
        boundary = datetime.fromisoformat(
            videos[0 if damage == "before_main" else 4]["published_at"]
        )
        videos[1]["published_at"] = rows[1]["published_at"] = (
            boundary + timedelta(seconds=-1 if damage == "before_main" else 1)
        ).isoformat()
    elif damage == "too_late":
        videos[4]["published_at"] = rows[4]["published_at"] = (
            datetime.fromisoformat(videos[0]["published_at"]) + timedelta(hours=37)
        ).isoformat()
    elif damage == "upcoming":
        videos[4]["live_status"] = "upcoming"
    elif damage == "generic_only":
        videos[1]["title"] = rows[1]["title"] = "Rana Ehsan interview"
        videos[1]["description"] = "Subscribe to our channel #offtherecord"
    elif damage == "model_unknown":
        rows[1]["classification"]["prediction"] = "unknown"
    elif damage == "title_conflict":
        videos[1]["title"] = rows[1]["title"] = "Off the Record | The Reporters clip"
    elif damage == "description_conflict":
        videos[1]["description"] = "Off The Record | 31 February 2026"
    elif damage == "shorts":
        videos[1]["description"] += " #shorts"
    elif damage == "missing_clip_copy":
        videos.pop(5)
        rows.pop(5)
    result = derive(rows, OffRecordSources.model_validate(raw))
    assert report_policy(result[1], "episode") is None


@pytest.mark.parametrize("damage", ["owner", "future", "expired", "duplicate_id", "sample_date"])
def test_bad_or_expired_source_evidence_is_rejected(evidence, damage):
    _, source = evidence
    raw = source.model_dump(mode="json")
    if damage == "owner":
        raw["videos"][0]["channel_id"] = "UC35hopk2N0bfT5e6yr9Em3g"
    elif damage == "duplicate_id":
        raw["videos"].append(raw["videos"][0])
    elif damage == "sample_date":
        raw["sample_date"] = "2000-01-01"
    else:
        raw["videos"][0]["observed_at"] = (
            datetime.now(UTC) + timedelta(days=1 if damage == "future" else -31)
        ).isoformat()
    with pytest.raises(ValidationError):
        OffRecordSources.model_validate(raw)


@pytest.mark.parametrize(
    "damage", [None, "episode_date", "source_channel_id", "anchor_video_id", "raw_evidence"]
)
def test_sample_is_revalidated_and_cannot_fill_october_or_rewrite_ml(evidence, tmp_path, damage):
    rows, sources = evidence
    sample = derive(rows, sources)
    parent = {**rows[0], "video_id": "othergeo001", "channel": "Geo", "title": "Other saved upload"}
    run = tmp_path / "run"
    run.mkdir()
    (run / "PRIVATE_RESEARCH_ONLY").write_text("Private offline classifier research v1\n")
    if damage == "raw_evidence":
        sample[4]["off_record_evidence"] = {"publisher_type": "full_program"}
    elif damage:
        sample[1][damage] = {
            "episode_date": "2000-01-01",
            "source_channel_id": OFF_RECORD,
            "anchor_video_id": "falsemain01",
        }[damage]
    report = dict(
        format="private-classifier-research-v1",
        synthetic=False,
        generated_at=datetime.now(UTC).isoformat(),
        model=dict(family="test", model_sha256="a" * 64, threshold=0.6),
        items=[parent],
        groups=[],
        collection_scope=dict(
            format="real-report-intake-v2",
            start_date="2026-10-22",
            end_date="2026-10-28",
            api_requests=0,
        ),
        off_record_sources=sources.model_dump(mode="json"),
        off_record_sample_items=sample,
    )
    (run / "predictions.json").write_text(json.dumps(report))
    if damage and damage != "raw_evidence":
        with pytest.raises(HTTPException) as error:
            load_results(tmp_path)
        assert error.value.status_code == 409
    else:
        result = load_results(tmp_path)
        assert (
            len(result["items"]) == 1
            and result["items"][0]["classification"] == parent["classification"]
        )
        study = result["off_record_research"]
        assert study["clip_candidates"] == 3 and study["full_candidates"] == 1
        assert study["saved_view_total"] == 400
        assert study["items"][4]["off_record_evidence"]["exclude_reason"]
        assert all(
            c["total_views"] is None for s in daily_report(result)["slots"] for c in s["columns"]
        )
