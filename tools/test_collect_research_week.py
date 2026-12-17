import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs

import httpx
import pytest

from tools.collect_research_week import (
    CollectionError,
    OfficialReader,
    bounds,
    collect_channel,
    run,
)
from tools.private_classifier_demo import load_intake


def test_week_boundaries_are_pkt_and_exactly_seven_completed_dates():
    today = datetime.now(UTC).date()
    start, end = bounds(today - timedelta(days=8), today - timedelta(days=2))
    assert (end - start).days == 7 and start.hour == end.hour == 19
    with pytest.raises(CollectionError):
        bounds(today - timedelta(days=2), today)


def test_budget_errors_and_redirects_do_not_leak_api_keys():
    secret = "PRIVATE_TEST_TOKEN"
    calls = []

    def transport(request):
        calls.append(request)
        return httpx.Response(403, json={"error": {"message": secret}})

    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        reader = OfficialReader(client, secret, budget=1)
        with pytest.raises(CollectionError) as error:
            reader.get("channels", id="x")
        assert secret not in str(error.value)
        with pytest.raises(CollectionError, match="budget"):
            reader.get("channels", id="x")
        assert len(calls) == 1
        with pytest.raises(CollectionError, match="Unsupported"):
            reader.get("search", q="anything")


def test_paginated_backfill_and_import_preserve_real_metadata_and_observation_times(
    tmp_path,
):
    today = datetime.now(UTC).date()
    first, last = today - timedelta(days=8), today - timedelta(days=2)
    start, end = bounds(first, last)
    source = tmp_path / "source"
    source.mkdir()
    names = ["GNN", "Geo", "ARY", "Samaa", "Dunya"]
    for i, name in enumerate(names):
        (source / f"{name}.json").write_text(
            json.dumps({"channel": {"id": "UC" + "a" * 21 + str(i)}})
        )

    def transport(request):
        params = parse_qs(request.url.query.decode())
        endpoint = request.url.path.split("/")[-1]
        if endpoint == "channels":
            cid = params["id"][0]
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": cid,
                            "snippet": {"title": cid},
                            "contentDetails": {
                                "relatedPlaylists": {"uploads": "UU" + cid[2:]}
                            },
                        }
                    ]
                },
            )
        if endpoint == "playlistItems":
            index = params["playlistId"][0][-1]
            token = params.get("pageToken", ["first"])[0]
            if token == "first":
                values = [
                    (f"video{index}00000", start),
                    (f"video{index}00001", end - timedelta(seconds=1)),
                    (f"video{index}00002", end),
                ]
                next_token = "old-one"
            else:
                values = [(f"video{index}00003", start - timedelta(days=1))]
                next_token = "old-two" if token == "old-one" else "should-not-fetch"
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "contentDetails": {
                                "videoId": vid,
                                "videoPublishedAt": stamp.isoformat(),
                            }
                        }
                        for vid, stamp in values
                    ],
                    "nextPageToken": next_token,
                },
            )
        assert endpoint == "videos"
        ids = params["id"][0].split(",")
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": vid,
                        "snippet": {
                            "channelId": "UC" + "a" * 21 + vid[5],
                            "title": "Original title, not a generated class",
                            "publishedAt": (
                                start
                                if vid.endswith("0")
                                else end - timedelta(seconds=1)
                            ).isoformat(),
                        },
                        "contentDetails": {"duration": "PT42M"},
                        "statistics": {"viewCount": "123"},
                    }
                    for vid in ids
                ]
            },
        )

    output = tmp_path / "intake"
    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        reader = OfficialReader(client, "TEST-KEY", budget=30)
        manifest = run(reader, source, output, first, last)
        assert reader.requests == 25
    assert manifest["total"] == 10
    assert manifest["api_requests"] == 25
    assert all(
        c["scan_reached_boundary"] and c["collected"] == 2 for c in manifest["channels"]
    )
    rows = load_intake(output, datetime.now(UTC))
    assert len(rows) == 10
    assert all(start <= datetime.fromisoformat(r["published_at"]) < end for r in rows)
    assert all(datetime.fromisoformat(r["observed_at"]) > end for r in rows)
    assert all(
        r["title"] == "Original title, not a generated class" and r["view_count"] == 123
        for r in rows
    )
    assert "TEST-KEY" not in (output / "manifest.json").read_text()
    # Missing source files / count mismatches never silently produce a smaller complete week.
    manifest["total"] = 11
    (output / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="reconcile"):
        load_intake(output, datetime.now(UTC))
    with pytest.raises(CollectionError, match="already exists"):
        run(None, source, output, first, last)


def test_record_cap_stops_before_details_are_fetched():
    start = datetime.now(UTC) - timedelta(days=7)
    end = start + timedelta(days=6)
    calls = []

    def transport(request):
        calls.append(request.url.path)
        if request.url.path.endswith("channels"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "UC" + "a" * 22,
                            "contentDetails": {
                                "relatedPlaylists": {"uploads": "playlist"}
                            },
                        }
                    ]
                },
            )
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "contentDetails": {
                            "videoId": "abcdefghijk",
                            "videoPublishedAt": start.isoformat(),
                        }
                    }
                ]
            },
        )

    with (
        httpx.Client(transport=httpx.MockTransport(transport)) as client,
        pytest.raises(CollectionError, match="bound"),
    ):
        collect_channel(
            OfficialReader(client, "key"), "UC" + "a" * 22, start, end, remaining=0
        )
    assert len(calls) == 2 and not any(path.endswith("videos") for path in calls)
