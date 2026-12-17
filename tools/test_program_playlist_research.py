import copy
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from app.services.research_program_identity import (
    RESEARCH_CHANNEL_IDS,
    research_playlist_kind,
)

from tools.collect_research_week import CollectionError, OfficialReader
from tools.program_playlist_research import (
    CHANNEL,
    FORMAT,
    PLAYLIST,
    PROGRAM,
    collect,
    collect_geo,
    collect_gnn,
    discover,
    enrich,
    enrich_gnn,
    enrich_reference_channels,
    geo_month_scope,
    merge_program_evidence,
)


def test_full_traversal_ignores_old_first_page_and_counts_budget(tmp_path):
    calls = []

    def respond(request):
        calls.append(request)
        if request.url.path.endswith("/playlists"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": PLAYLIST,
                            "snippet": {
                                "channelId": CHANNEL,
                                "title": "Khabar Hai | Saeed Qazi",
                            },
                            "contentDetails": {"itemCount": 2},
                        }
                    ]
                },
            )
        assert request.url.params["maxResults"] == "50"
        second = request.url.params.get("pageToken") == "next"
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "snippet": {
                            "title": "old" if not second else "new",
                            "videoOwnerChannelId": CHANNEL,
                            "publishedAt": "2026-10-29T00:00:00Z",
                            "position": 0,
                        },
                        "contentDetails": {
                            "videoId": "abcdefghij1" if not second else "abcdefghij2",
                            "videoPublishedAt": "2020-01-01T00:00:00Z"
                            if not second
                            else "2026-10-28T00:00:00Z",
                        },
                    }
                ],
                **({} if second else {"nextPageToken": "next"}),
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        result = collect(
            OfficialReader(client, "unit-secret", budget=8), tmp_path / "cache"
        )
    assert (
        result["pages"] == 2 and result["api_requests"] == 4 and result["scan_complete"]
    )
    assert len(calls) == 4 and result["members"][1]["title"] == "new"
    saved = (tmp_path / "cache/evidence.json").read_text()
    assert "unit-secret" not in saved and json.loads(saved)["item_count"] == 2
    with pytest.raises(CollectionError, match="already exists"):
        collect(None, tmp_path / "cache")


@pytest.mark.parametrize("owner", [RESEARCH_CHANNEL_IDS["Geo"], CHANNEL])
def test_explicit_khanzada_long_form_source_still_verifies_official_owner(
    tmp_path, owner
):
    def respond(request):
        if request.url.path.endswith("/playlists"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "PLe0qsaTDMuMI",
                            "snippet": {
                                "channelId": owner,
                                "title": "Shahzeb Khanzada All HD Long Form Videos (Oct 2026)",
                            },
                            "contentDetails": {"itemCount": 0},
                        }
                    ]
                },
            )
        return httpx.Response(200, json={"items": []})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        reader = OfficialReader(client, "test-secret", budget=4)
        if owner != RESEARCH_CHANNEL_IDS["Geo"]:
            with pytest.raises(CollectionError):
                collect(
                    reader,
                    tmp_path / "cache",
                    "PLe0qsaTDMuMI",
                    "Shahzaib Khanzada",
                    channel="Geo",
                )
            assert not (tmp_path / "cache").exists()
        else:
            result = collect(
                reader,
                tmp_path / "cache",
                "PLe0qsaTDMuMI",
                "Shahzaib Khanzada",
                channel="Geo",
            )
            assert result["scan_complete"] and result["api_requests"] == 3
            assert result["item_count"] == 0


@pytest.mark.parametrize("damage", ["owner", "budget", "repeated_token", "changed"])
def test_incomplete_or_unverified_scans_never_publish_complete_cache(tmp_path, damage):
    counter = 0

    def respond(request):
        nonlocal counter
        counter += 1
        if request.url.path.endswith("/playlists"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": PLAYLIST,
                            "snippet": {
                                "channelId": "another"
                                if damage == "owner"
                                else CHANNEL,
                                "title": PROGRAM,
                            },
                            "contentDetails": {"itemCount": 1 if counter == 1 else 2},
                        }
                    ]
                },
            )
        return httpx.Response(
            200,
            json={
                "items": [{"contentDetails": {"videoId": "abcdefghij1"}}],
                **({"nextPageToken": "repeat"} if damage == "repeated_token" else {}),
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        reader = OfficialReader(
            client, "unit-secret", budget=2 if damage == "budget" else 8
        )
        with pytest.raises(CollectionError):
            collect(reader, tmp_path / "cache")
    assert not (tmp_path / "cache").exists()


@pytest.fixture
def sample():
    now = datetime.now(UTC)
    previous = (now - timedelta(days=3)).replace(
        hour=15, minute=0, second=0, microsecond=0
    )
    following = previous + timedelta(days=1)
    items = [
        {
            "video_id": "abcdefghij1",
            "channel": "GNN",
            "channel_id": CHANNEL,
            "program": PROGRAM,
            "episode_date": previous.date().isoformat(),
            "date_basis": "Explicit title date",
            "title": f"{PROGRAM} | {previous:%d %B %Y}",
            "published_at": previous.isoformat(),
        },
        {
            "video_id": "abcdefghij2",
            "channel": "GNN",
            "channel_id": CHANNEL,
            "program": None,
            "episode_date": None,
            "date_basis": "No unique explicit title date; publication is not episode date",
            "title": "A sharp political exchange",
            "published_at": (previous + timedelta(hours=2)).isoformat(),
        },
    ]
    for row in items:
        row.update(
            observed_at=now.isoformat(),
            program_basis="Original phrase evidence",
            classification={"prediction": "clip", "confidence": 0.7},
            source="youtube_api",
        )
    # Playlist-added timestamps and positions deliberately contradict video chronology.
    members = [
        {
            "video_id": "abcdefghij3",
            "video_owner_channel_id": CHANNEL,
            "title": f"{PROGRAM} | {following:%d %B %Y}",
            "video_published_at": following.isoformat(),
            "position": 0,
        },
        {
            "video_id": "abcdefghij2",
            "video_owner_channel_id": CHANNEL,
            "title": "A sharp political exchange",
            "video_published_at": items[1]["published_at"],
            "position": 1,
        },
        {
            "video_id": "abcdefghij1",
            "video_owner_channel_id": CHANNEL,
            "title": items[0]["title"],
            "video_published_at": previous.isoformat(),
            "position": 2,
        },
    ]
    report = {
        "format": "private-classifier-research-v1",
        "synthetic": False,
        "items": items,
        "limitations": [],
    }
    evidence = {
        "format": FORMAT,
        "source": "youtube_api",
        "playlist_id": PLAYLIST,
        "channel_id": CHANNEL,
        "channel": "GNN",
        "program": PROGRAM,
        "title": PROGRAM,
        "observed_at": now.isoformat(),
        "scan_complete": True,
        "item_count": 3,
        "pages": 1,
        "api_requests": 3,
        "members": members,
    }
    return report, evidence


def test_sequence_uses_video_publication_not_playlist_position_and_preserves_classes(
    sample,
):
    report, evidence = sample
    original = copy.deepcopy(report)
    enriched = enrich(report, evidence)
    row = enriched["items"][1]
    assert row["program"] == PROGRAM
    assert row["episode_date"] == report["items"][0]["episode_date"]
    assert row["episode_method"] == "upload_sequence"
    assert (
        row["anchor_video_id"] == "abcdefghij1"
        and row["next_anchor_video_id"] == "abcdefghij3"
    )
    assert "Tentative" in row["date_basis"]
    assert enriched["playlist_research"]["new_program_matches"] == 1
    assert enriched["playlist_research"]["sequence_proposals"] == 1
    assert enriched["playlist_research"]["anchor_type_disagreements"] == 1
    assert report == original
    with pytest.raises(ValueError, match="original baseline"):
        enrich(enriched, evidence)
    assert [r["classification"] for r in report["items"]] == [
        r["classification"] for r in enriched["items"]
    ]


@pytest.fixture
def all_shows(sample):
    report, evidence = sample
    all_report = {**copy.deepcopy(report), "items": []}
    sources = []
    for index, (program, title) in enumerate(
        [
            ("Khabar Hai", "Khabar Hai | Saeed Qazi"),
            ("LWDSM", "Live With Dr. Shahid Masood Latest"),
            ("News Edge", "News Edge with Fereeha Idrees"),
        ]
    ):
        source = copy.deepcopy(evidence)
        source.update(program=program, title=title, playlist_id=f"PLshow{index}")
        replacement = {f"abcdefghij{j}": f"show{index}video{j}" for j in [1, 2, 3]}
        for member in source["members"]:
            member["video_id"] = replacement[member["video_id"]]
            member["title"] = member["title"].replace(PROGRAM, title)
        for original in report["items"]:
            row = copy.deepcopy(original)
            row["video_id"] = replacement[row["video_id"]]
            row["title"] = row["title"].replace(PROGRAM, title)
            row["program"] = program if row["program"] else None
            all_report["items"].append(row)
        sources.append(source)
    return all_report, sources


def test_all_reference_shows_use_independent_timelines_and_classes_stay_frozen(
    all_shows,
):
    report, sources = all_shows
    original = copy.deepcopy(report)
    result = enrich_gnn(report, sources)
    assert report == original
    assert [s["program"] for s in result["playlist_research"]] == [
        "Khabar Hai",
        "LWDSM",
        "News Edge",
    ]
    for i, program in enumerate(["Khabar Hai", "LWDSM", "News Edge"]):
        row = result["items"][2 * i + 1]
        assert row["program"] == program and row["episode_method"] == "upload_sequence"
        assert row["anchor_video_id"] == f"show{i}video1"
        assert row["next_anchor_video_id"] == f"show{i}video3"
        assert row["playlist_ids"] == [f"PLshow{i}"]
        assert result["playlist_research"][i]["sequence_proposals"] == 1
    assert [r["classification"] for r in result["items"]] == [
        r["classification"] for r in report["items"]
    ]
    with pytest.raises(ValueError, match="original baseline"):
        enrich_gnn(result, sources)


def test_cross_show_membership_is_quarantined_not_last_playlist_wins(all_shows):
    report, sources = all_shows
    shared = copy.deepcopy(sources[0]["members"][1])
    sources[1]["members"].append(shared)
    sources[1]["item_count"] += 1
    result = enrich_gnn(report, sources)
    row = result["items"][1]
    assert row["program"] is None and row["episode_date"] is None
    assert row["episode_method"] == "unresolved"
    assert "Conflicting official playlists" in row["program_basis"]
    assert [s["conflicts"] for s in result["playlist_research"]] == [1, 1, 0]


def test_cross_show_dated_upload_cannot_anchor_other_clips(all_shows):
    report, sources = all_shows
    sources[1]["members"].append(copy.deepcopy(sources[0]["members"][2]))
    sources[1]["item_count"] += 1
    result = enrich_gnn(report, sources)
    assert result["items"][0]["program"] is None
    clip = result["items"][1]
    assert clip["program"] == "Khabar Hai" and clip["episode_date"] is None
    assert result["playlist_research"][0]["sequence_proposals"] == 0


def test_short_year_news_edge_title_reaches_daily_report_without_playlist_membership(
    all_shows,
):
    from datetime import date

    from app.services.research_daily_report import daily_report

    report, sources = all_shows
    report["model"] = {"model_sha256": "test-model"}
    for upload in report["items"]:
        upload.update(view_count=100, duration_seconds=300)
    row = report["items"][4]
    expected_day = row["episode_date"]
    title = row["title"]
    year = datetime.fromisoformat(row["published_at"]).year
    row.update(
        title=title.replace(str(year), str(year)[-2:]),
        program=None,
        episode_date=None,
        classification={"prediction": "full_program", "confidence": 0.7},
        view_count=1234,
        duration_seconds=3423,
    )
    # Not in a show playlist at all. Its title still supplies program + explicit date.
    sources[2]["members"] = [
        m for m in sources[2]["members"] if m["video_id"] != row["video_id"]
    ]
    sources[2]["item_count"] -= 1
    result = enrich_gnn(report, sources)
    refreshed = result["items"][4]
    assert refreshed["program"] == "News Edge"
    assert refreshed["episode_date"] == expected_day
    assert refreshed["episode_method"] == "explicit_title"
    assert "playlist_id" not in refreshed
    assert refreshed["classification"] == row["classification"]
    column = daily_report(result, date.fromisoformat(expected_day))["slots"][2][
        "columns"
    ][0]
    assert len(column["full"]) == 1 and column["full_views"] == 1234


def test_merge_deduplicates_and_clip_playlist_does_not_create_anchors(sample):
    report, evidence = sample
    clips = copy.deepcopy(evidence)
    clips.update(playlist_id="PLclips", title="Khabar Hai Clips")
    # Only the clip playlist contains the dated uploads. Its name isn't a full-episode label.
    evidence["members"] = [evidence["members"][1]]
    evidence["item_count"] = 1
    merged = merge_program_evidence([evidence, clips])
    assert merged["item_count"] == 3
    assert next(m for m in merged["members"] if m["video_id"] == "abcdefghij2")[
        "playlist_ids"
    ] == [PLAYLIST, "PLclips"]
    result = enrich(report, merged)
    assert result["playlist_research"]["sequence_proposals"] == 0
    assert result["items"][1]["program"] == PROGRAM
    assert result["items"][1]["episode_date"] is None


@pytest.mark.parametrize(
    "damage", ["future", "expired", "source", "count", "owner", "title", "duplicate"]
)
def test_every_merged_source_is_validated_individually(sample, damage):
    _, evidence = sample
    other = copy.deepcopy(evidence)
    other["playlist_id"] = "PLother"
    if damage in {"future", "expired"}:
        other["observed_at"] = (
            datetime.now(UTC) + timedelta(days=1 if damage == "future" else -31)
        ).isoformat()
    elif damage == "source":
        other["source"] = "synthetic"
    elif damage == "count":
        other["item_count"] += 1
    elif damage == "owner":
        other["channel_id"] = "another"
    elif damage == "title":
        other["title"] = "Unrelated playlist"
    else:
        other["playlist_id"] = PLAYLIST
    with pytest.raises(ValueError):
        merge_program_evidence([evidence, other])


def test_discovery_maps_punctuated_show_names_and_does_not_guess_missing_shows(
    tmp_path,
):
    calls = []

    def respond(request):
        calls.append(request)
        assert request.url.params["channelId"] == CHANNEL
        titles = [
            "Khabar Hai Clips",
            "Dr. Shahid Masood Clips",
            "News Edge with Fereeha Idrees",
            "Breaking news",
        ]
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": f"PL{i}",
                        "snippet": {"channelId": CHANNEL, "title": title},
                        "contentDetails": {"itemCount": 1},
                    }
                    for i, title in enumerate(titles)
                ]
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        result = discover(OfficialReader(client, "unit-secret", budget=2))
        assert [r["program"] for r in result["candidates"]] == [
            "Khabar Hai",
            "LWDSM",
            "News Edge",
        ]
        assert result["missing_programs"] == [] and result["api_requests"] == 1
        with pytest.raises(CollectionError, match="budget"):
            collect_gnn(
                OfficialReader(client, "unit-secret", budget=2), tmp_path / "bounded"
            )
        assert not (tmp_path / "bounded").exists()
    assert (
        len(calls) == 2
    )  # Discovery only; no partial scans before insufficient budget failure.


@pytest.mark.parametrize(
    "titles", [["Khabar Hai", "Breaking news"], ["Khabar Hai and News Edge"]]
)
def test_missing_or_ambiguous_playlist_mapping_is_not_silently_substituted(
    tmp_path, titles
):
    def respond(request):
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": f"PL{i}",
                        "snippet": {"channelId": CHANNEL, "title": title},
                        "contentDetails": {"itemCount": 1},
                    }
                    for i, title in enumerate(titles)
                ]
            },
        )

    with (
        httpx.Client(transport=httpx.MockTransport(respond)) as client,
        pytest.raises(CollectionError, match="Missing|multiple"),
    ):
        collect_gnn(
            OfficialReader(client, "unit-secret", budget=10), tmp_path / "missing"
        )
    assert not (tmp_path / "missing").exists()


@pytest.mark.parametrize(
    "damage",
    [
        "wide",
        "duplicate_anchor",
        "open_boundary",
        "class_unknown",
        "title_conflict",
        "short_numeric_date",
        "incomplete_named_date",
        "explicit_date",
        "wrong_show",
    ],
)
def test_uncertain_cases_are_not_silently_assigned(sample, damage):
    report, evidence = sample
    row = report["items"][1]
    if damage == "wide":
        time = datetime.fromisoformat(
            evidence["members"][0]["video_published_at"]
        ) + timedelta(days=3)
        evidence["members"][0].update(
            video_published_at=time.isoformat(), title=f"{PROGRAM} | {time:%d %B %Y}"
        )
    elif damage == "duplicate_anchor":
        evidence["members"].append(
            {**evidence["members"][2], "video_id": "abcdefghij4"}
        )
        evidence["item_count"] += 1
    elif damage == "open_boundary":
        evidence["members"].pop(0)
        evidence["item_count"] -= 1
    elif damage == "class_unknown":
        row["classification"]["prediction"] = "unknown"
    elif damage == "title_conflict":
        row.update(
            title="Discussion | 11/12/2026", date_basis="Ambiguous numeric title date"
        )
    elif damage in {"short_numeric_date", "incomplete_named_date"}:
        from tools.private_classifier_demo import episode_candidate

        row["title"] = (
            "Discussion | 08/09/26"
            if damage == "short_numeric_date"
            else "Discussion | 27 Oct"
        )
        episode, reason = episode_candidate(
            row["title"], datetime.fromisoformat(row["published_at"])
        )
        assert (
            episode is None
            and reason
            != "No unique explicit title date; publication is not episode date"
        )
        row["date_basis"] = reason
    elif damage == "explicit_date":
        row.update(episode_date="2026-10-01", date_basis="Explicit title date")
    else:
        row["program"] = "News Edge"
    result = enrich(report, evidence)
    assert result["playlist_research"]["sequence_proposals"] == 0
    if damage == "explicit_date":
        assert result["items"][1]["episode_date"] == "2026-10-01"
    elif damage == "wrong_show":
        assert result["items"][1]["program"] is None


def test_foreign_channel_and_expired_incomplete_cache_are_rejected(sample):
    report, evidence = sample
    report["items"][1]["channel_id"] = "foreign"
    with pytest.raises(ValueError, match="Cross-channel"):
        enrich(report, evidence)
    report["items"][1]["channel_id"] = CHANNEL
    evidence["scan_complete"] = False
    with pytest.raises(ValueError, match="Complete verified"):
        enrich(report, evidence)
    evidence["scan_complete"] = True
    evidence["observed_at"] = (datetime.now(UTC) - timedelta(days=31)).isoformat()
    with pytest.raises(ValueError, match="expired"):
        enrich(report, evidence)


@pytest.fixture
def gnn_and_geo(all_shows, sample):
    report, gnn = all_shows
    _, base = sample
    sources = copy.deepcopy(gnn)
    for index, program in enumerate(
        ["Report Card", "Capital Talk", "Shahzaib Khanzada"]
    ):
        show_title = "Aaj Shahzeb Khanzada Kay Saath" if index == 2 else program
        source = copy.deepcopy(base)
        source.update(
            channel="Geo",
            channel_id=RESEARCH_CHANNEL_IDS["Geo"],
            program=program,
            title=f"{show_title} Full Programs (October 2026)",
            playlist_id=f"PLgeo{index}",
        )
        replacements = {f"abcdefghij{j}": f"geo{index}upload{j}" for j in [1, 2, 3]}
        for member in source["members"]:
            member["video_id"] = replacements[member["video_id"]]
            member["video_owner_channel_id"] = RESEARCH_CHANNEL_IDS["Geo"]
            member["title"] = member["title"].replace(PROGRAM, show_title)
        for original in sample[0]["items"]:
            row = copy.deepcopy(original)
            row.update(
                video_id=replacements[row["video_id"]],
                channel="Geo",
                channel_id=RESEARCH_CHANNEL_IDS["Geo"],
                program=None,
                episode_date=None,
            )
            row["title"] = row["title"].replace(PROGRAM, show_title)
            report["items"].append(row)
        sources.append(source)
    return report, sources


def test_geo_membership_deduplicates_panelists_but_never_inherits_gnn_sequence(
    gnn_and_geo,
):
    report, sources = gnn_and_geo
    panelist = copy.deepcopy(sources[3])
    panelist.update(
        playlist_id="PLreema", title="Reema Omer - Report Card - Clips (Oct 2026)"
    )
    sources.append(panelist)
    before = copy.deepcopy(report)
    result = enrich_reference_channels(report, sources)
    assert report == before
    assert len(result["playlist_research"]) == 6
    assert [r["classification"] for r in result["items"]] == [
        r["classification"] for r in before["items"]
    ]
    assert len(result["items"]) == len(before["items"])
    for index in range(3):
        full, clip = result["items"][6 + 2 * index : 8 + 2 * index]
        assert full["episode_date"] and full["episode_method"] == "explicit_title"
        assert (
            clip["program"]
            == ["Report Card", "Capital Talk", "Shahzaib Khanzada"][index]
        )
        assert clip["episode_date"] is None and clip["episode_method"] == "unresolved"
        assert "anchor_video_id" not in clip
    assert result["items"][7]["playlist_ids"] == ["PLgeo0", "PLreema"]
    assert result["playlist_research"][3]["sequence_enabled"] is False
    assert result["playlist_research"][3]["item_count"] == 3
    assert result["playlist_research"][3]["sequence_proposals"] == 0
    assert (
        result["playlist_research"][3]["unresolved_reasons"][
            "episode_requires_explicit_evidence"
        ]
        == 1
    )
    assert all(
        result["items"][i]["episode_method"] == "upload_sequence" for i in [1, 3, 5]
    )
    with pytest.raises(ValueError, match="original baseline"):
        enrich_reference_channels(result, sources)


def test_geo_cross_program_and_channel_conflicts_fail_closed(gnn_and_geo):
    report, sources = gnn_and_geo
    sources[4]["members"].append(copy.deepcopy(sources[3]["members"][1]))
    sources[4]["item_count"] += 1
    result = enrich_reference_channels(report, sources)
    assert result["items"][7]["program"] is None
    assert "multiple Geo shows" in result["items"][7]["program_basis"]
    report["items"][6]["channel_id"] = CHANNEL
    with pytest.raises(ValueError, match="Cross-channel"):
        enrich_reference_channels(report, sources)


def test_geo_discovery_combines_monthly_lists_and_approved_long_form_but_not_reels(
    tmp_path,
):
    titles = [
        "Report Card Full (October 2026)",
        "Report Card Clips OCT 2026",
        "Reema Omer - Report Card - Clips (Oct 2026)",
        "Capital Talk - Hamid Mir - Full Programs (October 2026)",
        "Capital Talk - Hamid Mir - Clips (Oct 2026)",
        "Aaj Shahzeb Khanzada Kay Saath - Full Program (Oct 2026)",
        "Shahzeb Khanzada | TV Clips | (October 2026)",
        "Shahzeb Khanzada All HD Long Form Videos (Oct 2026)",
        "Shahzeb Khanzada HD Reels (Oct 2026)",
        "Saleem Safi gives his opinion",
        "Report Card Clips March 2026",
        "Capital Talk Shorts (Oct 2026)",
        "Breaking News October 2026",
        "Saleem Safi - Report Card - (Oct 2026)",
    ]

    def respond(request):
        assert request.url.params["channelId"] == RESEARCH_CHANNEL_IDS["Geo"]
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": f"PLgeo{i}",
                        "snippet": {
                            "channelId": RESEARCH_CHANNEL_IDS["Geo"],
                            "title": title,
                        },
                        "contentDetails": {"itemCount": 1},
                    }
                    for i, title in enumerate(titles)
                ]
            },
        )

    from datetime import date

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        reader = OfficialReader(client, "unit-secret", budget=2)
        result = discover(
            reader,
            channel="Geo",
            months=geo_month_scope(date(2026, 10, 22), date(2026, 10, 28)),
        )
        assert len(result["candidates"]) == 9
        assert any("Long Form" in c["title"] for c in result["candidates"])
        assert not any("Reels" in c["title"] for c in result["candidates"])
        assert result["missing_programs"] == []
        assert len(result["excluded"]) == 2
        with pytest.raises(CollectionError, match="budget"):
            collect_geo(
                OfficialReader(client, "unit-secret", budget=2),
                tmp_path / "bounded",
                date(2026, 10, 22),
                date(2026, 10, 28),
            )
        assert not (tmp_path / "bounded").exists()
    assert research_playlist_kind("Geo Long Form") == "mixed"
    assert research_playlist_kind("Capital Talk Full Program and Clips") == "mixed"


@pytest.mark.parametrize("damage", [None, "expired", "owner", "incomplete"])
def test_geo_reuses_only_complete_channel_scoped_caches_without_resetting_observation_time(
    gnn_and_geo,
    tmp_path,
    damage,
):
    from datetime import date

    _, sources = gnn_and_geo
    geo = copy.deepcopy(sources[3:])
    cache = tmp_path / "stopped-cache"
    cache.mkdir()
    for index, source in enumerate(geo):
        directory = cache / f"playlist-{index:02d}"
        directory.mkdir()
        if index == 0 and damage == "expired":
            source["observed_at"] = (datetime.now(UTC) - timedelta(days=31)).isoformat()
        elif index == 0 and damage == "owner":
            source["channel_id"] = CHANNEL
        elif index == 0 and damage == "incomplete":
            source["scan_complete"] = False
        (directory / "evidence.json").write_text(json.dumps(source))
    (
        cache / "playlist-99"
    ).mkdir()  # Failed source: no evidence file, no fabricated cache.

    def respond(request):
        assert request.url.path.endswith("/playlists")
        assert request.url.params["channelId"] == RESEARCH_CHANNEL_IDS["Geo"]
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": source["playlist_id"],
                        "snippet": {
                            "channelId": RESEARCH_CHANNEL_IDS["Geo"],
                            "title": source["title"],
                        },
                        "contentDetails": {"itemCount": source["item_count"]},
                    }
                    for source in geo
                ]
            },
        )

    output = tmp_path / "new-cache"
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        reader = OfficialReader(client, "unit-secret", budget=1)
        if damage:
            with pytest.raises(ValueError):
                collect_geo(
                    reader, output, date(2026, 10, 22), date(2026, 10, 28), cache
                )
            assert not output.exists()
        else:
            result = collect_geo(
                reader, output, date(2026, 10, 22), date(2026, 10, 28), cache
            )
            assert result["api_requests_used_now"] == 1
            assert result["month_scope"] == [[2026, 10]]
            assert len(result["sources"]) == 3
            assert all(source["reused_cache"] for source in result["sources"])
            for index, original in enumerate(geo):
                assert (
                    json.loads(
                        (output / f"playlist-{index:02d}/evidence.json").read_text()
                    )
                    == original
                )


def test_conflicting_short_year_title_dates_cannot_be_hidden_by_gnn_upload_sequence(
    sample,
):
    from tools.private_classifier_demo import episode_candidate

    report, source = sample
    row = report["items"][1]
    published = datetime.fromisoformat(row["published_at"])
    first = published - timedelta(days=1)
    row["title"] = f"Discussion | {first:%d %b %y} versus {published:%d %b %y}"
    row["episode_date"], row["date_basis"] = episode_candidate(row["title"], published)
    assert "Conflicting" in row["date_basis"]
    result = enrich(report, source)
    assert result["items"][1]["episode_date"] is None
    assert result["playlist_research"]["sequence_proposals"] == 0
