"""All reference Geo shows share safeguards, never each other's episode anchors."""

import copy

import pytest

from app.services.research_geo_programs import geo_metadata, link_geo_programmes

SHOWS = ["Report Card", "Capital Talk", "Shahzaib Khanzada"]


def item(program, number, kind, published, prefix="", title=None):
    name = "Aaj Shahzeb Khanzada Kay Saath" if program == "Shahzaib Khanzada" else program
    row = {
        "video_id": f"abcdefgh{number:03d}",
        "channel": "Geo",
        "geo_sequence": True,
        "title": title or (name if kind == "Full" else "A generic political headline"),
        "published_at": published,
    }
    source = {
        "program": program,
        "playlist_id": f"PLSource{number}",
        "title": f"{name} {kind} November 2026",
    }
    row.update(geo_metadata(row, prefix, [source], programme_sequence=True))
    return row


@pytest.mark.parametrize("program", SHOWS)
def test_monthly_playlist_without_header_uses_only_its_own_show_boundaries(program):
    rows = []
    for i, show in enumerate(SHOWS):
        rows += [
            item(show, i * 10, "Full", "2026-11-01T15:00:00Z"),
            item(show, i * 10 + 1, "Clips", "2026-11-01T16:00:00Z"),
            item(show, i * 10 + 2, "Full", "2026-11-02T15:00:00Z"),
        ]
    before = copy.deepcopy(rows)
    linked = link_geo_programmes(rows)
    assert rows == before
    clip = next(
        r
        for r in linked
        if r["program"] == program and r["episode_method"] == "geo_upload_sequence"
    )
    base = SHOWS.index(program) * 10
    assert clip["anchor_video_id"] == f"abcdefgh{base:03d}"
    assert clip["next_anchor_video_id"] == f"abcdefgh{base + 2:03d}"
    assert clip["episode_date"] == "2026-11-01"
    assert not clip["geo_evidence"]["own_show_supported"]
    assert clip["geo_evidence"]["publisher_playlist_rule"]
    assert program in clip["date_basis"] and "unverified" in clip["date_basis"]
    # Removing this show's closing boundary must not borrow another show's full.
    without_own_next = [r for r in rows if r["video_id"] != f"abcdefgh{base + 2:03d}"]
    pending = next(
        r for r in link_geo_programmes(without_own_next) if r["video_id"] == clip["video_id"]
    )
    assert pending["episode_date"] is None and pending["anchor_video_id"] is None


@pytest.mark.parametrize("program", SHOWS)
@pytest.mark.parametrize(
    "situation", ["missing_next", "skipped_date", "dated_clip", "late_arrival"]
)
def test_delayed_or_missing_episodes_never_reuse_the_previous_programme(program, situation):
    from datetime import date

    from app.services.research_daily_report import daily_report

    name = "Aaj Shahzeb Khanzada Kay Saath" if program == "Shahzaib Khanzada" else program
    # A 1 November programme arrives on the 2nd. It is not the 2nd's programme.
    rows = [
        item(program, 0, "Full", "2026-11-02T03:00:00Z", f"{name} | 1 November 2026"),
        item(
            program,
            1,
            "Clips",
            "2026-11-02T04:00:00Z",
            f"{name} | 2 November 2026" if situation in {"dated_clip", "late_arrival"} else "",
        ),
    ]
    if situation in {"skipped_date", "dated_clip"}:
        # Only 24h between uploads, but two programme dates apart. The 2nd is absent.
        rows.append(item(program, 2, "Full", "2026-11-03T03:00:00Z", f"{name} | 3 November 2026"))
    for r in rows:
        r.update(
            observed_at="2026-11-08T00:00:00Z",
            duration_seconds=300,
            view_count=100,
            classification={"prediction": r["geo_evidence"]["publisher_type"], "confidence": 0.8},
        )
    before = copy.deepcopy(rows)
    linked = link_geo_programmes(rows)
    assert rows == before
    clip = linked[1]
    if situation in {"missing_next", "skipped_date"}:
        assert clip["episode_date"] is None and clip["anchor_video_id"] is None
        assert "boundary" in clip["geo_evidence"]["sequence_status"]
    else:
        assert clip["episode_date"] == "2026-11-02"
        assert clip["episode_method"] == "geo_description_header"

    report = {
        "items": linked,
        "model": {},
        "collection_scope": {"start_date": "2026-11-01", "end_date": "2026-11-07"},
    }

    def column(day):
        data = daily_report(report, date(2026, 11, day))
        return next(
            c
            for s in data["slots"]
            for c in s["columns"]
            if c["channel"] == "Geo" and c["program"] == program
        )

    assert [r["id"] for r in column(1)["full"]] == [rows[0]["video_id"]]
    missing = column(2)
    assert missing["full"] == [] and missing["full_views"] is None
    if situation in {"missing_next", "skipped_date"}:
        assert missing["clips"] == [] and missing["total_views"] is None
    else:
        assert [r["id"] for r in missing["clips"]] == [rows[1]["video_id"]]
    if situation == "late_arrival":
        late = item(program, 2, "Full", "2026-11-03T03:00:00Z", f"{name} | 2 November 2026")
        late.update(
            observed_at="2026-11-08T00:00:00Z",
            duration_seconds=2400,
            view_count=200,
            classification={"prediction": "full_program", "confidence": 0.8},
        )
        report["items"] = link_geo_programmes(rows + [late])
        assert [r["id"] for r in column(2)["full"]] == [late["video_id"]]
        assert column(2)["total_views"] == 300  # One dated clip + the newly arrived full.
        assert column(3)["full"] == [] and column(3)["total_views"] is None


@pytest.mark.parametrize("program", SHOWS)
@pytest.mark.parametrize(
    "damage",
    ["old_month", "vlog", "shorts", "long_form", "wrong_show", "invalid_date", "explicit_date"],
)
def test_all_geo_rules_retain_dates_exclusions_and_month_scope(program, damage):
    rows = [
        item(program, 0, "Full", "2026-11-01T15:00:00Z"),
        item(program, 1, "Clips", "2026-11-01T16:00:00Z"),
        item(program, 2, "Full", "2026-11-02T15:00:00Z"),
    ]
    clip = rows[1]
    name = "Aaj Shahzeb Khanzada Kay Saath" if program == "Shahzaib Khanzada" else program
    source = {"program": program, "playlist_id": "PLSource", "title": f"{name} Clips November 2026"}
    prefix = ""
    if damage == "old_month":
        source["title"] = source["title"].replace("November", "October")
    elif damage in {"vlog", "shorts"}:
        clip["title"] += f" {damage}"
    elif damage == "long_form":
        source["title"] += " All HD Long Form"
    elif damage == "wrong_show":
        prefix = "Capital Talk" if program != "Capital Talk" else "Report Card"
    elif damage == "invalid_date":
        prefix = f"{name} | 32 November 2026"
    else:
        prefix = f"{name} | 31 October 2026"
    clip.update(geo_metadata(clip, prefix, [source], programme_sequence=True))
    # Conflicted identities are never enabled by the builder.
    clip["geo_sequence"] = clip["program"] is not None
    actual = link_geo_programmes(rows)[1]
    if damage == "explicit_date":
        assert (
            actual["episode_date"] == "2026-10-31"
            and actual["episode_method"] == "geo_description_header"
        )
    else:
        assert actual["episode_date"] is None and actual.get("anchor_video_id") is None


def test_tv_clips_alias_is_valid_but_host_only_non_tv_collections_are_not():
    row = {"title": "New political analysis", "published_at": "2026-11-01T16:00:00Z"}
    source = {
        "program": "Shahzaib Khanzada",
        "playlist_id": "PLSource",
        "title": "Shahzeb Khanzada | TV Clips | (November 2026)",
    }
    result = geo_metadata(row, "", [source], programme_sequence=True)
    assert result["geo_evidence"]["publisher_type"] == "clip"
    for title in [
        "Shahzeb Khanzada All HD Long Form Videos November 2026",
        "Shahzeb Khanzada Vlogs Clips November 2026",
        "Shahzeb Khanzada Reels November 2026",
    ]:
        result = geo_metadata(row, "", [{**source, "title": title}], programme_sequence=True)
        assert result["geo_evidence"]["publisher_type"] is None


def test_generic_flag_cannot_enable_a_non_geo_or_unconfigured_show():
    for channel, program in [("GNN", "Capital Talk"), ("Geo", "Another Show")]:
        with pytest.raises(ValueError, match="boundaries"):
            link_geo_programmes(
                [
                    {
                        "video_id": "abcdefgh001",
                        "channel": channel,
                        "program": program,
                        "geo_sequence": True,
                    }
                ]
            )


@pytest.mark.parametrize("damage", [None, "expired", "wrong_month", "wrong_owner"])
def test_scoped_collection_reuses_recent_discovery_but_not_stale_or_wrong_scope(
    tmp_path, monkeypatch, damage
):
    import json
    from datetime import UTC, date, datetime, timedelta

    from tools import program_playlist_research as module
    from tools.collect_research_week import CollectionError

    cached = tmp_path / "cached"
    cached.mkdir()
    candidate = {
        "playlist_id": "PLClips",
        "program": "Capital Talk",
        "title": "Capital Talk Clips November 2026",
        "item_count": 1,
    }
    manifest = {
        "format": "geo-playlist-collection-v1",
        "channel": "Geo",
        "channel_id": module.RESEARCH_CHANNEL_IDS["Geo"],
        "month_scope": [[2026, 11]],
        "discovery": {
            "observed_at": datetime.now(UTC).isoformat(),
            "candidates": [candidate],
            "missing_programs": [],
        },
    }
    if damage == "expired":
        manifest["discovery"]["observed_at"] = (datetime.now(UTC) - timedelta(days=2)).isoformat()
    elif damage == "wrong_month":
        manifest["month_scope"] = [[2026, 10]]
    elif damage == "wrong_owner":
        manifest["channel_id"] = "UCOther"
    (cached / "manifest.json").write_text(json.dumps(manifest))
    monkeypatch.setattr(
        module, "discover", lambda *a, **k: pytest.fail("Inventory must not be rescanned")
    )
    collected = []
    monkeypatch.setattr(
        module,
        "collect",
        lambda reader, output, identifier, program, **kw: collected.append((identifier, program)),
    )

    class Reader:
        requests = 0
        budget = 3

    def run():
        return module.collect_geo(
            Reader(),
            tmp_path / "new",
            date(2026, 11, 1),
            date(2026, 11, 7),
            programs={"Capital Talk"},
            discovery_cache=cached,
        )

    if damage:
        with pytest.raises(CollectionError, match="recent"):
            run()
        assert collected == [] and not (tmp_path / "new").exists()
    else:
        assert run()["program_scope"] == ["Capital Talk"]
        assert collected == [("PLClips", "Capital Talk")]
