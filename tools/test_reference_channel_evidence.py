"""Independent channel/evidence boundaries; no live API, model or database."""

import copy
import json
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
from app.services.research_program_identity import (
    RESEARCH_CHANNEL_IDS,
    RESEARCH_SHOW_ALIASES,
)

from tools.collect_research_week import CollectionError, OfficialReader
from tools.private_classifier_demo import program_candidate
from tools.program_playlist_research import (
    FORMAT,
    collect_reference,
    enrich_reference_channels,
    load_evidence_collection,
)


@pytest.mark.parametrize(
    "channel,title,expected",
    [
        ("ARY", "KHABAR Mohammad Malick Kay Saath | Policy debate", "Khabar"),
        ("ARY", "KHABAR Muhammad Malick Ke Saath || 27th Oct 26", "Khabar"),
        ("ARY", "KHABAR - Mohammad Malick Kay Sath | ARY News", "Khabar"),
        ("ARY", "The Reporters | 27th Oct 26 | ARY News", "The Reporters"),
        ("ARY", "Off-The-Record | Interview", "Off the Record"),
        ("ARY", "Khabar: Minister makes announcement", None),
        ("ARY", "Bakhabar Savera | Full Program", None),
        ("ARY", "Malick gives an interview", None),
        ("ARY", "The Reporters discuss Off The Record", None),
        ("Samaa", "PTI talks | Straight Talk | SAMAA TV", "Straight Talk"),
        ("Samaa", "Policy debate | Nadeem Malik Live", "Nadeem Malik"),
        ("Samaa", "Nadeem Malik Shocking Analysis", None),
        ("Samaa", "Debate | Red Line | SAMAA TV", "Red Line"),
        ("Samaa", "Red Line - Full Programs (2026)", "Red Line"),
        ("Samaa", "Red Line With Talat Hussain | Debate", "Red Line"),
        ("Samaa", "Government crossed a red line in negotiations", None),
        ("Samaa", "KHABAR Mohammad Malick Kay Saath", None),
        ("ARY", "Straight Talk | SAMAA TV", None),
    ],
)
def test_observed_aliases_are_channel_scoped_not_generic_names(
    channel, title, expected
):
    assert program_candidate(title, channel)[0] == expected


def channel_sample(channel):
    now = datetime.now(UTC)
    day = (now - timedelta(days=3)).date()
    rows, sources = [], []
    for i, (program, aliases) in enumerate(RESEARCH_SHOW_ALIASES[channel].items()):
        members = []
        for j in range(3):
            stamp = datetime.combine(
                day + timedelta(days=j // 2), datetime.min.time(), UTC
            )
            stamp += timedelta(hours=15 + j % 2)
            identifier = f"{1000 + i * 10 + j:011d}"
            title = (
                f"{aliases[0]} | {stamp:%d %B %Y}"
                if j != 1
                else "Minister discusses policy"
            )
            members.append(
                {
                    "video_id": identifier,
                    "title": title,
                    "video_owner_channel_id": RESEARCH_CHANNEL_IDS[channel],
                    "video_published_at": stamp.isoformat(),
                }
            )
            rows.append(
                {
                    "video_id": identifier,
                    "channel": channel,
                    "channel_id": RESEARCH_CHANNEL_IDS[channel],
                    "title": title,
                    "published_at": stamp.isoformat(),
                    "observed_at": now.isoformat(),
                    "view_count": 42,
                    "classification": {
                        "prediction": "clip" if j == 1 else "full_program"
                    },
                    "program": None,
                    "program_basis": "No phrase",
                    "episode_date": None,
                    "date_basis": "No title date",
                }
            )
        base = {
            "format": FORMAT,
            "source": "youtube_api",
            "channel": channel,
            "channel_id": RESEARCH_CHANNEL_IDS[channel],
            "program": program,
            "observed_at": now.isoformat(),
            "scan_complete": True,
            "pages": 1,
            "api_requests": 3,
        }
        for kind, selected in [
            ("Full Programs", [members[0], members[2]]),
            ("Clips", [members[1]]),
        ]:
            sources.append(
                {
                    **base,
                    "playlist_id": f"PL{channel}{i}{kind.split()[0]}",
                    "title": f"{aliases[0]} - {kind}",
                    "members": selected,
                    "item_count": len(selected),
                }
            )
    return {
        "format": "private-classifier-research-v1",
        "synthetic": False,
        "items": rows,
        "limitations": [],
    }, sources


@pytest.mark.parametrize("channel", ["ARY", "Samaa"])
def test_new_channels_never_inherit_gnn_sequence_or_rewrite_classes(channel):
    report, sources = channel_sample(channel)
    before = copy.deepcopy(report)
    result = enrich_reference_channels(report, sources)
    assert report == before
    assert [r["classification"] for r in result["items"]] == [
        r["classification"] for r in before["items"]
    ]
    for i in range(3):
        full, clip, next_full = result["items"][3 * i : 3 * i + 3]
        assert full["episode_date"] and next_full["episode_date"]
        assert clip["program"] == list(RESEARCH_SHOW_ALIASES[channel])[i]
        assert clip["episode_date"] is None and clip["episode_method"] == "unresolved"
        assert "anchor_video_id" not in clip
        assert clip["playlist_kinds"] == ["clips"]
        assert not clip["playlist_type_conflict"]
    assert all(
        not p["sequence_enabled"] and p["sequence_proposals"] == 0
        for p in result["playlist_research"]
    )


@pytest.mark.parametrize("channel", ["ARY", "Samaa"])
def test_publisher_model_disagreements_and_multi_show_membership_require_review(
    channel,
):
    report, sources = channel_sample(channel)
    report["items"][0]["classification"]["prediction"] = "clip"
    sources[2]["members"].append(copy.deepcopy(sources[1]["members"][0]))
    sources[2]["item_count"] += 1
    result = enrich_reference_channels(report, sources)
    assert result["items"][0]["playlist_type_conflict"]
    assert result["items"][0]["classification"]["prediction"] == "clip"
    assert result["playlist_research"][0]["playlist_type_conflicts"] == 1
    assert result["items"][1]["program"] is None
    assert "Conflicting official playlists" in result["items"][1]["program_basis"]
    report["items"][0]["channel_id"] = RESEARCH_CHANNEL_IDS["GNN"]
    with pytest.raises(ValueError, match="Cross-channel"):
        enrich_reference_channels(report, sources)


@pytest.mark.parametrize("channel", ["ARY", "Samaa"])
def test_audited_cache_collection_is_offline_complete_and_keeps_original_clock(
    tmp_path, channel
):
    _, sources = channel_sample(channel)
    directories = []
    for i, source in enumerate(sources):
        directory = tmp_path / f"source-{i}"
        directory.mkdir()
        (directory / "evidence.json").write_text(json.dumps(source))
        directories.append(directory)
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: pytest.fail("No API call for cache"))
    ) as client:
        reader = OfficialReader(client, "unit-secret", budget=1)
        destination = tmp_path / "collection"
        manifest = collect_reference(
            reader,
            destination,
            channel,
            date(2026, 10, 22),
            date(2026, 10, 28),
            [s["playlist_id"] for s in sources],
            directories,
        )
        assert manifest["api_requests_used_now"] == reader.requests == 0
        loaded, _ = load_evidence_collection(destination)
        assert loaded == sources
        assert all(s["reused_cache"] for s in manifest["sources"])
        with pytest.raises(CollectionError, match="new evidence"):
            collect_reference(
                reader,
                destination,
                channel,
                date(2026, 10, 22),
                date(2026, 10, 28),
                [s["playlist_id"] for s in sources],
                directories,
            )
    assert "unit-secret" not in (destination / "manifest.json").read_text()


@pytest.mark.parametrize("damage", ["owner", "budget", "missing"])
def test_audited_source_failures_do_not_publish_a_partial_collection(tmp_path, damage):
    def respond(_):
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": f"PLary{i}",
                        "snippet": {
                            "channelId": "foreign"
                            if damage == "owner"
                            else RESEARCH_CHANNEL_IDS["ARY"],
                            "title": aliases[0],
                        },
                        "contentDetails": {"itemCount": 100},
                    }
                    for i, aliases in enumerate(RESEARCH_SHOW_ALIASES["ARY"].values())
                    if damage != "missing" or i != 2
                ]
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        output = tmp_path / "must-not-exist"
        with pytest.raises(CollectionError):
            collect_reference(
                OfficialReader(client, "unit-secret", budget=2),
                output,
                "ARY",
                date(2026, 10, 22),
                date(2026, 10, 28),
                [f"PLary{i}" for i in range(3)],
            )
        assert not output.exists()
