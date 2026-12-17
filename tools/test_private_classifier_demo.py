import csv
import hashlib
import http.client
import io
import json
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from http.server import ThreadingHTTPServer
from typing import ClassVar

import pytest

from tools.private_classifier_demo import (
    build_report,
    episode_candidate,
    feature_records,
    handler_for,
    load_intake,
    prediction_csv,
    program_candidate,
    refresh_title_proposals,
    write_report,
)


class FakeClassifier:
    manifest: ClassVar[dict] = {
        "family": "test-double",
        "model_sha256": "a" * 64,
        "encoder": "fake",
        "threshold": 0.6,
        "feature_version": "upload-metadata-v1",
    }

    def __init__(self, classes=None):
        self.classes = classes

    def predict(self, records, history=None):
        assert history == []  # No fictional history or capture-order pseudo-patterns.
        self.features = [r.model_dump(mode="json") for r in records]
        return [
            {
                "prediction": self.classes[i] if self.classes else "clip",
                "confidence": 0.7,
                "probabilities": {"clip": 0.7, "full_program": 0.2, "unknown": 0.1},
                "decision_type": "predicted",
                "model_version": "test",
            }
            for i, _ in enumerate(records)
        ]


@pytest.fixture
def intake(tmp_path):
    now = datetime.now(UTC)
    for i, channel in enumerate(["GNN", "Geo", "ARY", "Samaa", "Dunya"]):
        identifier = f"abcdefghij{i}"
        observed = now - timedelta(hours=1)
        payload = {
            "channel": {"id": f"UC{'a' * 21}{i}"},
            "collection": {
                "source": "youtube_api",
                "completed_at": now.isoformat(),
                "observed_at_by_video": {identifier: observed.isoformat()},
            },
            "items": [
                {
                    "id": identifier,
                    "snippet": {
                        "title": "Khabar Hai | 20 October 2026 | Discussion",
                        "publishedAt": (observed - timedelta(hours=1)).isoformat(),
                    },
                    "contentDetails": {"duration": "PT7M15S"},
                    "statistics": {"viewCount": "12"},
                    "ground_truth": "full_program",
                }
            ],
        }
        (tmp_path / f"{channel}.json").write_text(json.dumps(payload), encoding="utf-8")
    return tmp_path, now


def test_real_input_allowlist_no_title_rewrites_no_ground_truth_or_database(
    intake, monkeypatch
):
    root, now = intake
    source = root / "GNN.json"
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    monkeypatch.setattr(
        sqlite3, "connect", lambda *a, **kw: pytest.fail("No database allowed")
    )
    rows = load_intake(root, now)
    assert len(rows) == 5
    assert rows[0]["title"] == "Khabar Hai | 20 October 2026 | Discussion"
    assert rows[0]["duration_seconds"] == 435
    assert rows[0]["like_count"] is None
    first = feature_records(rows)
    assert all("ground_truth" not in r.model_dump() for r in first)
    assert all(
        r.playlist == "missing" and all(p.slot_minutes is None for p in r.programs)
        for r in first
    )
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before
    for path in root.glob("*.json"):
        payload = json.loads(path.read_text())
        payload["items"][0]["ground_truth"] = "clip"
        path.write_text(json.dumps(payload), encoding="utf-8")
    assert feature_records(load_intake(root, now)) == first


@pytest.mark.parametrize(
    "change", ["expired", "source", "future_observation", "cross_channel"]
)
def test_rejects_invalid_provenance_and_time(intake, change):
    root, now = intake
    path = root / "GNN.json"
    payload = json.loads(path.read_text())
    if change == "expired":
        payload["collection"]["observed_at_by_video"]["abcdefghij0"] = (
            now - timedelta(days=31)
        ).isoformat()
    elif change == "source":
        payload["collection"]["source"] = "synthetic"
    elif change == "future_observation":
        payload["collection"]["observed_at_by_video"]["abcdefghij0"] = (
            now + timedelta(days=1)
        ).isoformat()
    else:
        payload["items"][0]["snippet"]["channelId"] = "UC" + "z" * 22
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError):
        load_intake(root, now)


def test_program_names_are_channel_scoped_and_generic_names_do_not_force_assignment():
    assert (
        program_candidate("Khabar Hai | special discussion", "GNN")[0] == "Khabar Hai"
    )
    assert program_candidate("Khabar Hai | special discussion", "Geo")[0] is None
    assert program_candidate("Khabar: what happened?", "ARY")[0] is None
    assert program_candidate("Capital Talk about Report Card", "Geo")[0] is None
    assert (
        program_candidate("Capital-Talk: policy discussion", "Geo")[0] == "Capital Talk"
    )
    assert (
        program_candidate("News Edge | Fereeha Idrees | 27 Oct 26 | GNN", "GNN")[0]
        == "News Edge"
    )
    assert (
        program_candidate("Live With Dr. Shahid Masood | 27 Oct 26", "GNN")[0]
        == "LWDSM"
    )
    assert (
        program_candidate("Live With Dr. Shahid Masood | 27 Oct 26", "Geo")[0] is None
    )
    assert program_candidate("Dr Shahid Masood gives an interview", "GNN")[0] is None


@pytest.mark.parametrize(
    "title,expected",
    [
        ("Capital Talk | 20 October 2026", "2026-10-20"),
        ("Capital Talk | October 20, 2026", "2026-10-20"),
        ("Capital Talk | 20-10-2026", "2026-10-20"),
        ("Capital Talk | 2026-10-20", "2026-10-20"),
        ("Capital Talk | 20th Oct 2026", "2026-10-20"),
        ("Report Card | 20th October, 2026", "2026-10-20"),
        ("Report Card | October 20th, 2026", "2026-10-20"),
        ("Capital Talk | 20.10.2026", "2026-10-20"),
        ("Capital Talk | 10/20/2026", "2026-10-20"),
        ("Capital Talk | 20-10-26", "2026-10-20"),
        ("Capital Talk | 2026/10/20", "2026-10-20"),
        ("Capital Talk | 2026.10.20", "2026-10-20"),
        ("Capital Talk | 20–Oct–2026", "2026-10-20"),
        ("Capital Talk | 20\u00a0October\u00a02026", "2026-10-20"),
        ("Capital Talk | 20October2026", "2026-10-20"),
        ("News Headlines | 6AM | 26OCT 2026 | GNN", "2026-10-26"),
        ("Report Card | ۲۰ اکتوبر ۲۰۲۶", "2026-10-20"),
        ("Report Card | ٢٠/١٠/٢٠٢٦", "2026-10-20"),
        ("News Edge | Fereeha Idrees | 27 Oct 26 | GNN", "2026-10-27"),
        ("News Edge | Oct 27, 26 | GNN", "2026-10-27"),
        ("News Edge | 27th October 26 | GNN", "2026-10-27"),
        ("News Edge | 27-Oct-26 | GNN", "2026-10-27"),
        ("News Edge | 31 Feb 26", None),
        ("News Edge | 27 Oct 99", None),
        ("News Edge | 29 Oct 26", None),
        ("News Edge | 27 Oct 26 versus 26 October 2026", None),
        ("News Edge | 08/09/26", None),
        ("News Edge | 27 Oct 126", None),
        ("Capital Talk | 08/09/2026", None),
        ("Capital Talk | 32 October 2026", None),
        ("Capital Talk | 2026-10-20 vs 2026-10-19", None),
        ("Capital Talk tonight | 2026-10-29", None),
        ("Capital Talk | 28 Oct", None),
        ("Capital Talk | 20 October 2026 / 21 Oct", None),
        ("Report Card | 26–27 October 2026", None),
        ("Report Card | October 26–27, 2026", None),
        ("Report Card | 26 & 27 Oct 26", None),
        ("Capital Talk | 2026/13/20", None),
        ("Capital Talk | 00.10.2026", None),
        ("Capital Talk | 20/10/126", None),
        ("Capital Talk | 29–Oct–26", None),
        ("Capital Talk | A discussion", None),
    ],
)
def test_explicit_dates_not_publication_guesses(title, expected):
    assert episode_candidate(title, datetime(2026, 10, 28, tzinfo=UTC))[0] == expected


def test_short_year_uses_publication_context_without_century_pivot_or_future_guess():
    assert (
        episode_candidate("News Edge | 31 Dec 99", datetime(2000, 1, 1, tzinfo=UTC))[0]
        == "1999-12-31"
    )
    assert (
        episode_candidate("News Edge | 1 Jan 27", datetime(2026, 12, 31, tzinfo=UTC))[0]
        is None
    )


def test_geo_aliases_do_not_conflate_a_tv_program_with_host_vlogs():
    assert (
        program_candidate("Aaj Shahzeb Khanzada Kay Saath | 27 Oct 26", "Geo")[0]
        == "Shahzaib Khanzada"
    )
    assert (
        program_candidate("Aaj Shahzeb Khanzada Kay Saath | 27 Oct 26", "GNN")[0]
        is None
    )
    assert program_candidate("Shahzeb Khanzada Vlog | 27 Oct 26", "Geo")[0] is None
    assert program_candidate("Shahzaib Khanzada Vlog | 27 Oct 26", "Geo")[0] is None
    assert program_candidate("Saleem Safi talks about politics", "Geo")[0] is None


@pytest.mark.parametrize(
    "title",
    [
        "Car prices may drop by Rs. 10–15 Lakh",
        "Gas theft worth 1.7 million",
        "Who took 1.5 Crore Rupees?",
        "Toshakhana records for July–September 2026 made public",
    ],
)
def test_prices_decimal_amounts_and_monthly_ranges_are_not_partial_episode_dates(title):
    assert episode_candidate(title, datetime(2026, 10, 28, tzinfo=UTC)) == (
        None,
        "No unique explicit title date; publication is not episode date",
    )


def test_reparse_cached_title_proposals_without_playlist_or_model_calls(intake):
    root, now = intake
    row = next(r for r in load_intake(root, now) if r["channel"] == "GNN")
    row.update(
        title="News Edge | Fereeha Idrees | 27 Oct 26 | GNN",
        published_at="2026-10-27T19:30:20+00:00",
    )
    baseline = build_report([row], FakeClassifier(["full_program"]))
    # Emulate the saved result produced by the buggy four-digit-only parser.
    baseline["items"][0].update(
        program=None,
        episode_date=None,
        date_basis="No unique explicit title date; publication is not episode date",
    )
    before = json.dumps(baseline, sort_keys=True)
    refreshed = refresh_title_proposals(baseline)
    assert json.dumps(baseline, sort_keys=True) == before
    result = refreshed["items"][0]
    assert result["program"] == "News Edge" and result["episode_date"] == "2026-10-27"
    assert result["episode_method"] == "explicit_title"
    assert result["classification"] == baseline["items"][0]["classification"]
    assert result["observed_at"] == baseline["items"][0]["observed_at"]
    assert "playlist_id" not in result
    assert refreshed["groups"][0]["episode_date"] == "2026-10-27"
    refreshed["playlist_research"] = [{"program": "News Edge"}]
    with pytest.raises(ValueError, match="original baseline"):
        refresh_title_proposals(refreshed)


def test_grouping_clips_only_duplicate_fulls_unknown_and_missing_dates(intake):
    root, now = intake
    base = next(r for r in load_intake(root, now) if r["channel"] == "GNN")
    rows = [{**base, "video_id": f"abcdefghij{i}"} for i in range(5)]
    rows[-1]["title"] = "Khabar Hai without a date"
    model = FakeClassifier(["clip", "full_program", "full_program", "unknown", "clip"])
    report = build_report(rows, model)
    assert report["accuracy"] is None and report["ground_truth_count"] == 0
    assert len(report["items"]) == 5 and len(report["groups"]) == 2
    group = next(g for g in report["groups"] if g["episode_date"])
    assert group["counts"] == {"clip": 1, "full_program": 2, "unknown": 1}
    assert "Multiple full" in group["state"]
    assert rows[-1]["video_id"] not in group["videos"]
    inbox = next(g for g in report["groups"] if g["episode_date"] is None)
    assert inbox["videos"] == [rows[-1]["video_id"]]
    assert inbox["state"] == "Program inbox; episode unresolved"
    clips = build_report(rows[:2], FakeClassifier())
    assert "Clips only" in clips["groups"][0]["state"]
    assert all("truth" not in feature for feature in model.features)


def test_exports_never_fill_confirmed_labels_and_escape_formulas(intake):
    root, now = intake
    rows = load_intake(root, now)
    rows[0]["title"] = '=HYPERLINK("bad")'
    report = build_report(rows, FakeClassifier())
    exported = list(csv.DictReader(io.StringIO(prediction_csv(report))))
    assert exported[0]["title"].startswith("'")
    assert all(
        r["confirmed_class"]
        == r["confirmed_program"]
        == r["confirmed_episode_date"]
        == ""
        for r in exported
    )
    assert all(r["predicted_class"] == "clip" for r in exported)


def test_loopback_server_allowlist_expiry_no_writes_and_no_script_injection(
    intake, tmp_path
):
    root, now = intake
    rows = load_intake(root, now)
    rows[0]["title"] = "</script><script>window.injected=true</script>"
    report = build_report(rows, FakeClassifier())
    output = tmp_path / "generated"
    write_report(report, output)
    with pytest.raises(FileExistsError):
        write_report(report, output)
    assert "</script>" not in (output / "index.html").read_text().split("</head>")[1]
    assert "innerHTML" not in (output / "demo.js").read_text()
    server = ThreadingHTTPServer(("127.0.0.1", 0), lambda *args: None)
    server.RequestHandlerClass = handler_for(output, server.server_port)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port)
        for route, status in [
            ("/", 200),
            ("/predictions.json", 200),
            ("/.env", 404),
            ("/../.env", 404),
            ("/PRIVATE_RESEARCH_ONLY", 404),
        ]:
            connection.request("GET", route)
            response = connection.getresponse()
            assert response.status == status
            if status == 200:
                assert response.getheader("Cache-Control") == "no-store"
                assert "script-src 'self'" in response.getheader(
                    "Content-Security-Policy"
                )
            response.read()
        connection.request("GET", "/", headers={"Host": "attacker.example"})
        assert connection.getresponse().status == 403
        connection.close()
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port)
        connection.request("POST", "/predictions.json", body=b"{}")
        assert connection.getresponse().status == 501
        connection.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
    report["expires_at"] = (now - timedelta(seconds=1)).isoformat()
    (output / "predictions.json").write_text(json.dumps(report))
    server = ThreadingHTTPServer(("127.0.0.1", 0), lambda *args: None)
    server.RequestHandlerClass = handler_for(output, server.server_port)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port)
        connection.request("GET", "/")
        assert connection.getresponse().status == 410
        connection.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
