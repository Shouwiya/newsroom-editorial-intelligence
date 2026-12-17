import csv
import io
import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from app.enums import Role
from app.models import Channel, Video
from app.services.beta_classifier_review import load_results, mount_review
from app.services.research_dunya_programs import DUNYA_PROGRAMS
from app.services.research_program_identity import RESEARCH_CHANNEL_IDS
from app.services.research_report_policy import NUQTA_FULL_PLAYLIST, STRAIGHT_TALK_FULL_PLAYLIST

from .conftest import create_organization, create_user, login


@pytest.fixture
def research(tmp_path):
    parent = tmp_path / "private-classifier-demo"
    run = parent / "run-one"
    run.mkdir(parents=True)
    (run / "PRIVATE_RESEARCH_ONLY").write_text("Private offline classifier research v1\n")
    now = datetime.now(UTC)
    items = []
    for i in range(61):
        items.append(
            {
                "video_id": f"abcdefgh{i:03d}",
                "channel": "GNN" if i < 60 else "Geo",
                "title": f"Real saved discussion {i}",
                "duration_seconds": 240,
                "published_at": (now - timedelta(hours=2)).isoformat(),
                "observed_at": (now - timedelta(hours=1)).isoformat(),
                "source": "youtube_api",
                "view_count": i,
                "classification": {
                    "prediction": "clip",
                    "confidence": 0.7,
                    "probabilities": {"clip": 0.7, "full_program": 0.2, "unknown": 0.1},
                    "decision_type": "predicted",
                    "model_version": "test-model",
                },
                "program": "Khabar Hai" if i < 60 else None,
                "program_basis": "Exact phrase",
                "episode_date": None,
                "date_basis": "No explicit date",
                "ground_truth": "full_program",
                "private_evaluation": "must not ship",
            }
        )
    report = {
        "format": "private-classifier-research-v1",
        "synthetic": False,
        "generated_at": now.isoformat(),
        "model": {
            "family": "test",
            "threshold": 0.6,
            "model_sha256": "a" * 64,
            "ground_truth": "must not ship",
        },
        "items": items,
        "groups": [
            {
                "channel": "GNN",
                "program": "Khabar Hai",
                "episode_date": None,
                "videos": [r["video_id"] for r in items[:60]],
            }
        ],
    }
    path = run / "predictions.json"
    path.write_text(json.dumps(report))
    return parent, path, report


def test_beta_review_auth_scope_pagination_csv_and_no_real_db_insert(
    harness, research, monkeypatch
):
    parent, _, _ = research
    with harness.session() as db, db.begin():
        org = create_organization(db, slug="beta-review")
        org_id = org.id
        create_user(db, org, email="review@example.test", role=Role.VIEWER)
        other = create_organization(db, slug="unrelated")
        create_user(db, other, email="other-review@example.test", role=Role.ADMINISTRATOR)
    mount_review(harness.client.app, org_id, parent)
    endpoint = "/api/ai-beta/classifier-review"
    assert harness.client.get(endpoint).status_code == 401
    assert harness.client.get(endpoint + "/export.csv").status_code == 401
    assert harness.client.get(endpoint + "/daily-report").status_code == 401
    assert harness.client.get(endpoint + "/daily-report.xlsx").status_code == 401
    assert harness.client.get(endpoint + "/week.zip").status_code == 401
    login(harness.client, "review@example.test")
    response = harness.client.get(endpoint)
    assert response.status_code == 200, response.text
    assert "no-store" in response.headers["cache-control"]
    payload = response.json()
    assert payload["synthetic"] is False and payload["accuracy"] is None
    assert payload["totals"]["videos"] == 61
    assert payload["totals"]["counts"] == {"clip": 61}
    assert payload["groups"][0]["matching_uploads"] == 60
    assert len(payload["items"]) == 5  # Group previews do not serialize 2,500 rows.
    assert "ground_truth" not in response.text and "private_evaluation" not in response.text
    rows = harness.client.get(endpoint + "?view=uploads&channel=GNN&offset=20").json()
    assert rows["total"] == 60 and len(rows["items"]) == 20
    assert all(r["channel"] == "GNN" for r in rows["items"])
    assert harness.client.get(endpoint + "?view=uploads&channel=Geo").json()["total"] == 1
    assert harness.client.get(endpoint + "?q=NOTFOUND").json()["total"] == 0
    assert harness.client.get(endpoint + "?view=unassigned").json()["total"] == 61
    assert (
        harness.client.get(endpoint + "?view=uploads&prediction=full_program").json()["total"] == 0
    )
    for query in ("organization_id=other", "tenant=other", "limit=51", "offset=-1", "view=bad"):
        assert harness.client.get(endpoint + "?" + query).status_code == 422
    csv_response = harness.client.get(endpoint + "/export.csv?channel=Geo")
    assert csv_response.status_code == 200
    exported = list(csv.DictReader(io.StringIO(csv_response.text.lstrip("\ufeff"))))
    assert len(exported) == 1 and exported[0]["channel"] == "Geo"
    assert exported[0]["confirmed_class"] == exported[0]["confirmed_program"] == ""
    assert harness.client.post(endpoint, json={}).status_code == 405
    daily = harness.client.get(endpoint + "/daily-report")
    assert daily.status_code == 200 and daily.json()["research_only"] is True
    assert len(daily.json()["available_dates"]) == 7
    assert harness.client.get(endpoint + "/daily-report?organization_id=other").status_code == 422
    assert harness.client.get(endpoint + "/daily-report?report_date=1900-01-01").status_code == 422
    from app.services import beta_report_export

    monkeypatch.setattr(beta_report_export, "export_research_workbook", lambda report: b"test")
    assert harness.client.get(endpoint + "/daily-report.xlsx").status_code == 200
    week = harness.client.get(endpoint + "/week.zip")
    from zipfile import ZipFile

    with ZipFile(io.BytesIO(week.content)) as archive:
        assert len(archive.namelist()) == 7
    login(harness.client, "other-review@example.test")
    assert harness.client.get(endpoint).status_code == 404
    assert harness.client.get(endpoint + "/export.csv").status_code == 404
    assert harness.client.get(endpoint + "/daily-report").status_code == 404
    assert harness.client.get(endpoint + "/daily-report.xlsx").status_code == 404
    assert harness.client.get(endpoint + "/week.zip").status_code == 404
    with harness.session() as db:
        assert db.scalar(select(func.count(Video.id))) == 0
        assert db.scalar(select(func.count(Channel.id))) == 0


@pytest.mark.parametrize("damage", ["expired", "synthetic", "source", "group", "probabilities"])
def test_corrupt_or_expired_results_fail_closed(research, damage):
    parent, path, report = research
    if damage == "expired":
        for row in report["items"]:
            row["observed_at"] = (datetime.now(UTC) - timedelta(days=31)).isoformat()
            row["published_at"] = (datetime.now(UTC) - timedelta(days=32)).isoformat()
    elif damage == "synthetic":
        report["synthetic"] = True
    elif damage == "source":
        report["items"][0]["source"] = "synthetic"
    elif damage == "group":
        report["groups"][0]["channel"] = "Geo"
    else:
        report["items"][0]["classification"]["probabilities"] = {"clip": 1}
    path.write_text(json.dumps(report))
    with pytest.raises(HTTPException) as error:
        load_results(parent)
    assert error.value.status_code == (410 if damage == "expired" else 409)


def test_missing_results_are_not_replaced_with_synthetic_data(tmp_path):
    with pytest.raises(HTTPException) as error:
        load_results(tmp_path / "missing")
    assert error.value.status_code == 409


@pytest.mark.parametrize(
    "damage", [None, "cross_show", "extra_source", "future_child", "expired_child", "duplicate"]
)
def test_all_three_program_sources_remain_scoped_and_fail_closed(research, damage):
    parent, path, report = research
    now = datetime.now(UTC)
    summaries = []
    for i, program in enumerate(["Khabar Hai", "LWDSM", "News Edge"]):
        playlist = f"PLshow{i}"
        summaries.append(
            {
                "playlist_id": playlist,
                "channel_id": "UC35KuZBNIj4S5Ls0yjY-UHQ",
                "channel": "GNN",
                "program": program,
                "title": program,
                "item_count": 2,
                "pages": 1,
                "api_requests": 3,
                "observed_at": now.isoformat(),
                "scan_complete": True,
                "matched_uploads": 1,
                "new_program_matches": 1,
                "sequence_proposals": 1,
                "conflicts": 0,
                "dated_anchor_candidates": 2,
                "max_interval_hours": 36,
                "classifications_changed": 0,
                "unresolved_reasons": {},
                "playlists": [
                    {
                        "playlist_id": playlist,
                        "title": program,
                        "item_count": 2,
                        "api_requests": 3,
                        "observed_at": now.isoformat(),
                        "ground_truth": "private",
                    }
                ],
            }
        )
        report["items"][i].update(
            program=program,
            episode_date="2026-10-22",
            episode_method="upload_sequence",
            playlist_id=playlist,
            playlist_ids=[playlist],
            anchor_video_id=f"show{i}video1",
            next_anchor_video_id=f"show{i}video2",
        )
    report["groups"] = []
    report["playlist_research"] = summaries
    if damage == "cross_show":
        report["items"][1]["playlist_id"] = "PLshow0"
    elif damage == "extra_source":
        report["items"][1]["playlist_ids"].append("PLshow0")
    elif damage in {"future_child", "expired_child"}:
        summaries[1]["playlists"][0]["observed_at"] = (
            now + timedelta(days=1 if damage == "future_child" else -31)
        ).isoformat()
    elif damage == "duplicate":
        summaries[1]["program"] = "Khabar Hai"
    path.write_text(json.dumps(report))
    if damage:
        with pytest.raises(HTTPException) as error:
            load_results(parent)
        assert error.value.status_code == (410 if damage == "expired_child" else 409)
    else:
        loaded = load_results(parent)
        assert [p["program"] for p in loaded["playlist_programs"]] == [
            "Khabar Hai",
            "LWDSM",
            "News Edge",
        ]
        assert loaded["playlist_research"]["program"] == "Khabar Hai"  # Legacy alias.
        assert "ground_truth" not in json.dumps(loaded)
        assert loaded["items"][1]["playlist_ids"] == ["PLshow1"]


def test_sequence_requires_playlist_and_anchor_evidence_and_filters_private_keys(research):
    parent, path, report = research
    row = report["items"][0]
    row.update(
        episode_method="upload_sequence",
        episode_date="2026-10-22",
        playlist_id="PLNSD0EXJ-HpIpegrHsSBKLgCSym6cZflp",
        anchor_video_id="abcdefghij1",
        next_anchor_video_id="abcdefghij2",
    )
    path.write_text(json.dumps(report))
    with pytest.raises(HTTPException) as failure:
        load_results(parent)
    assert failure.value.status_code == 409
    report["playlist_research"] = {
        "playlist_id": row["playlist_id"],
        "channel_id": "UC35KuZBNIj4S5Ls0yjY-UHQ",
        "channel": "GNN",
        "program": "Khabar Hai",
        "title": "Khabar Hai",
        "item_count": 4935,
        "pages": 99,
        "api_requests": 101,
        "observed_at": datetime.now(UTC).isoformat(),
        "scan_complete": True,
        "matched_uploads": 28,
        "new_program_matches": 24,
        "sequence_proposals": 16,
        "conflicts": 0,
        "dated_anchor_candidates": 1238,
        "max_interval_hours": 36,
        "classifications_changed": 0,
        "unresolved_reasons": {},
        "ground_truth": "must not be exposed",
    }
    report["groups"][0]["videos"].remove(row["video_id"])
    report["groups"].append(
        {
            "channel": "GNN",
            "program": row["program"],
            "episode_date": row["episode_date"],
            "videos": [row["video_id"]],
        }
    )
    path.write_text(json.dumps(report))
    loaded = load_results(parent)
    assert loaded["items"][0]["episode_method"] == "upload_sequence"
    assert loaded["playlist_research"]["api_requests"] == 101
    assert "ground_truth" not in json.dumps(loaded)
    row["channel"] = "Geo"
    path.write_text(json.dumps(report))
    with pytest.raises(HTTPException) as failure:
        load_results(parent)
    assert failure.value.status_code == 409


def test_production_app_does_not_mount_research_routes(harness):
    assert harness.client.get("/api/ai-beta/classifier-review").status_code == 404
    assert harness.client.get("/api/ai-beta/classifier-review/export.csv").status_code == 404
    assert harness.client.get("/api/ai-beta/classifier-review/daily-report").status_code == 404
    assert harness.client.get("/api/ai-beta/classifier-review/daily-report.xlsx").status_code == 404
    assert harness.client.get("/api/ai-beta/classifier-review/week.zip").status_code == 404


def test_publication_basis_routes_keep_the_same_scope_and_match_exported_report(
    harness, research, monkeypatch
):
    from zipfile import ZipFile

    from app.services import beta_report_export

    parent, path, report = research
    # The selected date must not drift out of a week derived from today's clock.
    report["collection_scope"] = {
        "format": "real-report-intake-v2",
        "start_date": "2026-10-22",
        "end_date": "2026-10-28",
        "api_requests": 0,
    }
    row = report["items"][-1]
    row.update(program="Report Card", published_at="2026-10-27T15:00:00Z", episode_date=None)
    report["groups"].append(
        {
            "channel": "Geo",
            "program": "Report Card",
            "episode_date": None,
            "videos": [row["video_id"]],
        }
    )
    path.write_text(json.dumps(report))
    with harness.session() as db, db.begin():
        org = create_organization(db, slug="publication-beta")
        org_id = org.id
        create_user(db, org, email="publication@example.test", role=Role.VIEWER)
        other = create_organization(db, slug="publication-other")
        create_user(db, other, email="publication-other@example.test", role=Role.ADMINISTRATOR)
    mount_review(harness.client.app, org_id, parent)
    root = "/api/ai-beta/classifier-review"
    selector = "?report_date=2026-10-27&basis=publication"
    assert harness.client.get(root + "/daily-report" + selector).status_code == 401
    login(harness.client, "publication@example.test")
    data = harness.client.get(root + "/daily-report" + selector).json()
    assert data["report_basis"] == "publication"
    assert data["slots"][0]["columns"][1]["clips"][0]["episode_date"] is None
    assert harness.client.get(root + "/daily-report?basis=guess").status_code == 422
    assert (
        harness.client.get(
            root + "/daily-report" + selector + "&organization_id=elsewhere"
        ).status_code
        == 422
    )
    exported = []

    def export(value):
        exported.append(value)
        return b"mock-xlsx"

    monkeypatch.setattr(beta_report_export, "export_research_workbook", export)
    response = harness.client.get(root + "/daily-report.xlsx" + selector)
    assert response.status_code == 200 and exported[-1] == data
    assert "research-published-uploads-2026-10-27.xlsx" in response.headers["content-disposition"]
    zipped = harness.client.get(root + "/week.zip?basis=publication")
    assert zipped.status_code == 200
    with ZipFile(io.BytesIO(zipped.content)) as archive:
        assert len(archive.namelist()) == 7
        assert all(name.startswith("research-published-uploads-") for name in archive.namelist())
    assert all(value["report_basis"] == "publication" for value in exported)
    login(harness.client, "publication-other@example.test")
    for endpoint in ["/daily-report", "/daily-report.xlsx", "/week.zip"]:
        assert harness.client.get(root + endpoint + selector).status_code == 404


@pytest.mark.parametrize("damage", [None, "owner", "program", "sequence", "source", "missing_flag"])
@pytest.mark.parametrize(
    "channel,program",
    [("Geo", "Report Card"), ("ARY", "The Reporters"), ("Samaa", "Straight Talk")],
)
def test_non_gnn_show_membership_never_authorizes_upload_order_links(
    research, damage, channel, program
):
    parent, path, report = research
    row = report["items"][-1]
    row.update(
        channel=channel,
        program=program,
        program_basis="Verified official monthly/panelist membership",
        playlist_id="PLgeo",
        playlist_ids=["PLgeo"],
        episode_method="unresolved",
    )
    summary = {
        "playlist_id": "PLgeo",
        "title": "Report Card Full (October 2026)",
        "channel": channel,
        "channel_id": RESEARCH_CHANNEL_IDS[channel],
        "program": program,
        "item_count": 5,
        "pages": 1,
        "api_requests": 3,
        "observed_at": datetime.now(UTC).isoformat(),
        "scan_complete": True,
        "matched_uploads": 1,
        "new_program_matches": 1,
        "sequence_proposals": 0,
        "conflicts": 0,
        "dated_anchor_candidates": 1,
        "max_interval_hours": 36,
        "classifications_changed": 0,
        "unresolved_reasons": {"episode_requires_explicit_evidence": 1},
        "sequence_enabled": False,
    }
    report["playlist_research"] = [summary]
    report["groups"].append(
        {
            "channel": channel,
            "program": program,
            "episode_date": None,
            "videos": [row["video_id"]],
        }
    )
    if damage == "owner":
        summary["channel_id"] = "UC35KuZBNIj4S5Ls0yjY-UHQ"
    elif damage == "program":
        summary["program"] = "Khabar Hai"
    elif damage == "sequence":
        row.update(
            episode_method="upload_sequence",
            episode_date="2026-10-22",
            anchor_video_id="abcdefghij1",
            next_anchor_video_id="abcdefghij2",
        )
    elif damage == "source":
        row["playlist_ids"] = ["PLgnn"]
    elif damage == "missing_flag":
        summary.pop("sequence_enabled")
    path.write_text(json.dumps(report))
    if damage:
        with pytest.raises(HTTPException) as error:
            load_results(parent)
        assert error.value.status_code == 409
    else:
        loaded = load_results(parent)
        assert loaded["playlist_programs"][0]["channel"] == channel
        assert loaded["playlist_programs"][0]["sequence_enabled"] is False
        assert loaded["items"][-1]["program"] == program
        assert loaded["items"][-1]["episode_date"] is None
        assert loaded["accuracy"] is None


def test_approved_straight_talk_report_policy_keeps_frozen_model_and_file_unchanged(research):
    parent, path, report = research
    row = report["items"][-1]
    row.update(
        channel="Samaa",
        program="Straight Talk",
        playlist_id=STRAIGHT_TALK_FULL_PLAYLIST,
        playlist_ids=[STRAIGHT_TALK_FULL_PLAYLIST],
        playlist_kinds=["full"],
        playlist_type_conflict=True,
    )
    report["playlist_research"] = [
        {
            "playlist_id": STRAIGHT_TALK_FULL_PLAYLIST,
            "title": "Straight Talk - Full Programs (2026)",
            "channel": "Samaa",
            "channel_id": RESEARCH_CHANNEL_IDS["Samaa"],
            "program": "Straight Talk",
            "item_count": 10,
            "pages": 1,
            "api_requests": 3,
            "observed_at": datetime.now(UTC).isoformat(),
            "scan_complete": True,
            "matched_uploads": 1,
            "new_program_matches": 0,
            "sequence_proposals": 0,
            "conflicts": 0,
            "dated_anchor_candidates": 0,
            "max_interval_hours": 36,
            "classifications_changed": 0,
            "unresolved_reasons": {},
            "sequence_enabled": False,
            "playlist_type_conflicts": 1,
        }
    ]
    report["groups"].append(
        {
            "channel": "Samaa",
            "program": "Straight Talk",
            "episode_date": None,
            "videos": [row["video_id"]],
        }
    )
    path.write_text(json.dumps(report))
    original = path.read_bytes()
    result = load_results(parent)
    saved = result["items"][-1]
    assert saved["classification"]["prediction"] == "clip" and saved["episode_date"] is None
    assert saved["report_policy"]["classification"] == "full_program"
    assert result["playlist_programs"][0]["publisher_rule_uploads"] == 1
    assert result["playlist_programs"][0]["publisher_rule_conflicts"] == 1
    assert path.read_bytes() == original


@pytest.mark.parametrize(
    "damage", [None, "foreign_anchor", "digest", "date", "duplicate_full", "far", "not_clip"]
)
def test_nuqta_description_links_require_scoped_unique_anchor_evidence(research, damage):
    parent, path, report = research
    full, clip = report["items"][:2]
    day = full["published_at"][:10]
    for row in (full, clip):
        row.update(
            channel="Dunya",
            program="Nuqta e Nazar",
            episode_date=day,
            description_sha256="a" * 64,
            synopsis_sha256="b" * 64,
        )
    full.update(
        playlist_id=NUQTA_FULL_PLAYLIST,
        playlist_ids=[NUQTA_FULL_PLAYLIST],
        playlist_kinds=["mixed"],
        episode_method="explicit_description",
    )
    clip.update(episode_method="description_match", anchor_video_id=full["video_id"])
    report["items"] = [full, clip]
    report["groups"] = [
        {
            "channel": "Dunya",
            "program": "Nuqta e Nazar",
            "episode_date": day,
            "videos": [full["video_id"], clip["video_id"]],
        }
    ]
    report["playlist_research"] = [
        {
            "playlist_id": NUQTA_FULL_PLAYLIST,
            "title": "Nuqta e Nazar",
            "channel": "Dunya",
            "channel_id": RESEARCH_CHANNEL_IDS["Dunya"],
            "program": "Nuqta e Nazar",
            "item_count": 4,
            "pages": 1,
            "api_requests": 3,
            "observed_at": datetime.now(UTC).isoformat(),
            "scan_complete": True,
            "matched_uploads": 1,
            "new_program_matches": 0,
            "sequence_proposals": 0,
            "conflicts": 0,
            "dated_anchor_candidates": 0,
            "max_interval_hours": 36,
            "classifications_changed": 0,
            "unresolved_reasons": {},
            "sequence_enabled": False,
        }
    ]
    if damage == "foreign_anchor":
        clip["anchor_video_id"] = "notpresent1"
    elif damage == "digest":
        clip["synopsis_sha256"] = "c" * 64
    elif damage == "date":
        clip["episode_date"] = "2000-01-01"
    elif damage == "duplicate_full":
        report["items"].append(full | {"video_id": "duplicated1"})
    elif damage == "far":
        full["published_at"] = (datetime.now(UTC) - timedelta(days=4)).isoformat()
    elif damage == "not_clip":
        clip["classification"] = clip["classification"] | {"prediction": "unknown"}
    path.write_text(json.dumps(report))
    original = path.read_bytes()
    if damage:
        with pytest.raises(HTTPException) as error:
            load_results(parent)
        assert error.value.status_code == 409
    else:
        data = load_results(parent)
        assert data["items"][0]["report_policy"]["classification"] == "full_program"
        assert data["items"][0]["classification"]["prediction"] == "clip"
        assert data["items"][1]["episode_method"] == "description_match"
        assert data["accuracy"] is None
    assert path.read_bytes() == original


@pytest.mark.parametrize(
    "damage",
    [
        None,
        "foreign",
        "missing_next",
        "wrong_day",
        "skip_boundary",
        "wide",
        "unknown",
        "shorts",
        "false_support",
        "future",
    ],
)
@pytest.mark.parametrize("program", ["Nuqta e Nazar", "On the Front"])
def test_dunya_upload_sequence_validates_actual_closed_adjacent_boundaries(
    research, damage, program
):
    from zoneinfo import ZoneInfo

    parent, path, report = research
    config = DUNYA_PROGRAMS[program]
    full, clip = report["items"][:2]
    stamp = (datetime.now(UTC) - timedelta(days=3)).replace(hour=12)
    day = stamp.astimezone(ZoneInfo("Asia/Karachi")).date().isoformat()
    full.update(
        channel="Dunya",
        program=program,
        episode_date=day,
        published_at=stamp.isoformat(),
        description_sha256="a" * 64,
        playlist_id=config.full_playlist,
        playlist_ids=[config.full_playlist],
        playlist_kinds=["mixed" if program == "Nuqta e Nazar" else "full"],
        episode_method="explicit_description",
    )
    clip.update(
        channel="Dunya",
        program=program,
        episode_date=day,
        published_at=(stamp + timedelta(hours=2)).isoformat(),
        description_sha256="b" * 64,
        episode_method=config.sequence_method,
        anchor_video_id=full["video_id"],
        next_anchor_video_id="nextfull001",
        episode_check="unavailable",
    )
    boundary = {
        "video_id": "nextfull001",
        "published_at": (stamp + timedelta(days=1)).isoformat(),
        "report_date": (stamp + timedelta(days=1))
        .astimezone(ZoneInfo("Asia/Karachi"))
        .date()
        .isoformat(),
    }
    summary = {
        "playlist_id": config.full_playlist,
        "title": program,
        "channel": "Dunya",
        "channel_id": RESEARCH_CHANNEL_IDS["Dunya"],
        "program": program,
        "item_count": 4,
        "pages": 1,
        "api_requests": 3,
        "observed_at": datetime.now(UTC).isoformat(),
        "scan_complete": True,
        "matched_uploads": 1,
        "new_program_matches": 0,
        "sequence_proposals": 0,
        "conflicts": 0,
        "dated_anchor_candidates": 0,
        "max_interval_hours": 36,
        "classifications_changed": 0,
        "unresolved_reasons": {},
        "sequence_enabled": False,
        f"{config.sequence_prefix}_sequence_enabled": True,
        f"{config.sequence_prefix}_sequence_proposals": 1,
        f"{config.sequence_prefix}_sequence_anchors": [
            {"video_id": full["video_id"], "published_at": stamp.isoformat(), "report_date": day},
            boundary,
        ],
    }
    report["items"] = [full, clip]
    report["groups"] = [
        {
            "channel": "Dunya",
            "program": program,
            "episode_date": day,
            "videos": [r["video_id"] for r in report["items"]],
        }
    ]
    report["playlist_research"] = [summary]
    if program == "On the Front":
        clip["type_checks"] = {"possible_full_program": True, "automatic_duration_decision": True}
    if damage == "foreign":
        summary.update(channel="Samaa", program="Straight Talk")
    elif damage == "missing_next":
        summary[f"{config.sequence_prefix}_sequence_anchors"].pop()
    elif damage == "wrong_day":
        summary[f"{config.sequence_prefix}_sequence_anchors"][0]["report_date"] = "2000-01-01"
    elif damage == "skip_boundary":
        summary[f"{config.sequence_prefix}_sequence_anchors"].insert(
            1,
            {
                "video_id": "middle00001",
                "published_at": (stamp + timedelta(hours=1)).isoformat(),
                "report_date": day,
            },
        )
    elif damage == "wide":
        boundary.update(
            published_at=(stamp + timedelta(days=2)).isoformat(),
            report_date=(stamp + timedelta(days=2))
            .astimezone(ZoneInfo("Asia/Karachi"))
            .date()
            .isoformat(),
        )
    elif damage == "unknown":
        clip["classification"] = clip["classification"] | {"prediction": "unknown"}
    elif damage == "shorts":
        clip["description_scope_exclusion"] = "short_form"
    elif damage == "false_support":
        clip["episode_check"] = "supported"
    elif damage == "future":
        boundary.update(
            published_at=(stamp + timedelta(days=5)).isoformat(),
            report_date=(stamp + timedelta(days=5))
            .astimezone(ZoneInfo("Asia/Karachi"))
            .date()
            .isoformat(),
        )
    path.write_text(json.dumps(report))
    if damage:
        with pytest.raises(HTTPException) as error:
            load_results(parent)
        assert error.value.status_code == 409
    else:
        result = load_results(parent)
        assert result["items"][1]["episode_method"] == config.sequence_method
        assert result["items"][1]["episode_check"] == "unavailable"
        assert result["items"][1]["episode_date"] == day
        assert result["accuracy"] is None
        if program == "On the Front":
            # Recomputed only from validated metadata, never trusted cached hints.
            assert result["items"][1]["type_checks"]["possible_full_program"] is False
            assert result["items"][1]["type_checks"]["automatic_duration_decision"] is False
