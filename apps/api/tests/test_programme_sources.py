from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from threading import Event, Thread

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from tools.program_playlist_research import discover

from app.enums import Role
from app.services import beta_programme_discovery as daily
from app.services.research_program_identity import RESEARCH_CHANNEL_IDS
from app.services.research_programme_sources import (
    full_playlist_candidate,
    inspect_candidate,
    monthly_playlist_candidate,
    playlist_month,
)

from .conftest import create_organization, create_user, login

NOW = datetime(2026, 11, 7, 7, tzinfo=UTC)
OWNER = RESEARCH_CHANNEL_IDS["Geo"]


class Reader:
    def __init__(self, title="Repor Card Full (Novermber 2026)"):
        self.requests, self.budget = 0, 150
        self.title, self.video_title = title, "Discussion | Report Card"
        self.channel = self.video_channel = OWNER
        self.repeat = False

    def get(self, endpoint, **params):
        self.requests += 1
        if self.requests > self.budget:
            raise ValueError("Budget reached")
        if endpoint == "playlists":
            value = {
                "id": "PLtest",
                "snippet": {"channelId": self.channel, "title": self.title},
                "contentDetails": {"itemCount": 1},
            }
            return {"items": [value]}
        if endpoint == "playlistItems":
            return {
                "items": [
                    {
                        "contentDetails": {"videoId": "abcdefghij0"},
                        "snippet": {"videoOwnerChannelId": OWNER},
                    }
                ],
                **({"nextPageToken": "same"} if self.repeat else {}),
            }
        assert endpoint == "videos"
        return {
            "items": [
                {
                    "id": "abcdefghij0",
                    "snippet": {
                        "channelId": self.video_channel,
                        "title": self.video_title,
                        "description": "Report Card | 4 November 2026",
                    },
                    "contentDetails": {"duration": "PT5M"},
                }
            ]
        }


@pytest.mark.parametrize(
    "title,program",
    [
        ("Report Card Full (October 2026)", "Report Card"),
        ("Repor Card - FULL PROGRAM - Novermber 2026", "Report Card"),
        ("REPORT-CARD full November 2026", "Report Card"),
        ("Capital Talk - Hamid Mir - Full Programs (November 2026)", "Capital Talk"),
        ("Aaj Shahzeb Khanzada Kay Saath - Full Program (Nov 2026)", "Shahzaib Khanzada"),
    ],
)
def test_full_candidates_tolerate_formatting_and_typos_without_claiming_accuracy(title, program):
    result = full_playlist_candidate(title, "Geo", {(2026, 10), (2026, 11)})
    assert result["program"] == program
    assert "confidence" not in result


@pytest.mark.parametrize(
    "title",
    [
        "Report Card Clips Nov 2026",
        "Report Card Full Clips Nov 2026",
        "Report Card Full Shorts Nov 2026",
        "Report Card Full HD Reels Nov 2026",
        "Report Card Full Vlogs Nov 2026",
        "Report Card November 2026",
        "Shahzeb Khanzada All HD Long Form Videos Nov 2026",
        "Capital Talk Full September 2026",
        "Report Card Full Nov 2025",
        "Report Card and Capital Talk Full Nov 2026",
        "Report Card Full Nov 2026 Dec 2026",
    ],
)
def test_nonfull_ambiguous_or_outside_month_sources_are_not_selected(title):
    assert full_playlist_candidate(title, "Geo", {(2026, 11)}) is None


def test_month_parsing_and_year_rollover():
    assert playlist_month("Repor Card Full (Novermber 2026)") == (2026, 11)
    assert daily.months_for(datetime(2027, 1, 1, tzinfo=UTC)) == {(2026, 12), (2027, 1)}


def test_discovery_is_owned_full_only_and_sample_support_never_classifies_video():
    reader = Reader()
    found = discover(reader, channel="Geo", months={(2026, 11)}, full_only=True)
    assert len(found["candidates"]) == 1
    result = inspect_candidate(reader, found["candidates"][0], "Geo", {(2026, 11)})
    assert result["state"] == "supporting"
    assert result["samples"][0]["duration_seconds"] == 300  # No arbitrary 25-minute decision.
    assert "classification" not in result and "episode_date" not in result
    assert "not proof" in result["reason"]


def test_other_channel_videos_and_repeated_tokens_fail_closed():
    reader = Reader()
    reader.channel = "other"
    with pytest.raises(ValueError):
        discover(reader, channel="Geo", months={(2026, 11)}, full_only=True)
    reader = Reader()
    candidate = discover(reader, channel="Geo", months={(2026, 11)}, full_only=True)["candidates"][
        0
    ]
    reader.video_channel = "other"
    assert inspect_candidate(reader, candidate, "Geo", {(2026, 11)})["state"] == "needs_review"
    reader.repeat = True
    with pytest.raises(ValueError, match="Repeated"):
        inspect_candidate(reader, candidate, "Geo", {(2026, 11)})


@pytest.fixture
def root(tmp_path):
    (tmp_path / "BETA_ONLY").write_text("beta")
    return tmp_path


def test_daily_guard_survives_restart_and_suppresses_page_refresh_network(root):
    reader = Reader()
    first = daily.refresh(root, lambda: reader, now=NOW)
    calls = reader.requests
    assert first["status"] == "checked" and calls == 4

    def forbidden():
        raise AssertionError("Second attempt must not acquire credentials or call API")

    assert daily.refresh(root, forbidden, now=NOW + timedelta(hours=4)) == first
    assert reader.requests == calls
    assert daily.refresh(root, lambda: Reader(), now=NOW + timedelta(days=1))["status"] == "checked"


def test_failed_attempt_is_persisted_without_secret_or_partial_results(root):
    def failure():
        raise ValueError("key=DO_NOT_PERSIST_SECRET")

    result = daily.refresh(root, failure, now=NOW)
    assert result["status"] == "degraded" and result["requests_used"] == 0
    assert "DO_NOT_PERSIST_SECRET" not in (root / "programme-playlists/Geo.json").read_text()
    assert (
        daily.refresh(root, lambda: pytest.fail("No retry today"), now=NOW)["status"] == "degraded"
    )


def test_failed_refresh_retains_original_observation_times_and_previous_month_sources(root):
    first = daily.refresh(root, lambda: Reader("Report Card Full October 2026"), now=NOW)
    assert first["missing_by_month"]["2026-11"] == [
        "Report Card",
        "Capital Talk",
        "Shahzaib Khanzada",
    ]

    def failure():
        raise ValueError("upstream failure")

    second = daily.refresh(root, failure, now=NOW + timedelta(days=1))
    assert second["status"] == "degraded"
    assert second["sources"] == first["sources"]  # No fake retention refresh.
    assert second["last_success_at"] == first["last_success_at"]


def test_expired_sources_disappear_even_without_live_refresh(root):
    past = datetime.now(UTC) - timedelta(days=31)
    state = daily.refresh(root, lambda: Reader(f"Report Card Full {past:%B %Y}"), now=past)
    assert state["sources"]
    result = daily.status(root, enabled=False)
    assert result["status"] == "stale" and result["sources"] == []


def test_concurrent_workers_make_at_most_one_daily_scan(root):
    entered, release = Event(), Event()
    readers = []

    def factory():
        readers.append(Reader())
        entered.set()
        assert release.wait(3)
        return readers[-1]

    worker = Thread(target=lambda: daily.refresh(root, factory, now=NOW))
    worker.start()
    try:
        assert entered.wait(3)
        assert (
            daily.refresh(root, lambda: pytest.fail("Duplicate worker"), now=NOW)["status"]
            == "already_running"
        )
    finally:
        release.set()
        worker.join(5)
    assert len(readers) == 1


def test_cache_is_isolated_and_corrupt_cache_never_triggers_scan(root):
    path = root / "programme-playlists"
    path.mkdir()
    (path / "Geo.json").write_text("not json")
    with pytest.raises(ValueError):
        daily.refresh(root, lambda: pytest.fail("Corrupt cache must fail closed"), now=NOW)
    assert daily.status(root, enabled=True)["status"] == "unavailable"


def test_missing_credentials_can_be_configured_without_spending_or_resetting_quota(root):
    assert daily.refresh(root, lambda: None, now=NOW)["status"] == "unconfigured"
    reader = Reader()
    state = daily.refresh(root, lambda: reader, now=NOW + timedelta(hours=1))
    assert state["status"] == "checked" and reader.requests == 4
    assert (
        daily.refresh(root, lambda: pytest.fail("Duplicate call"), now=NOW + timedelta(hours=2))[
            "status"
        ]
        == "checked"
    )


def test_scheduler_runs_from_beta_lifecycle_and_shuts_down_without_replacing_original(
    root, monkeypatch
):
    monkeypatch.setenv("NEI_PROGRAMME_PLAYLIST_REFRESH", "true")
    called = Event()
    lifecycle = []

    @asynccontextmanager
    async def original(app):
        lifecycle.append("started")
        yield
        lifecycle.append("stopped")

    def check(root_arg, factory):
        assert root_arg == root
        called.set()
        return {"status": "checked"}

    monkeypatch.setattr(daily, "refresh", check)
    app = FastAPI(lifespan=original)
    daily.mount_programme_discovery(app, "beta-org", root)
    with TestClient(app):
        assert called.wait(3)
    assert lifecycle == ["started", "stopped"]


def test_endpoint_is_tenant_scoped_read_only_and_does_not_discover(harness, root, monkeypatch):
    monkeypatch.delenv("NEI_PROGRAMME_PLAYLIST_REFRESH", raising=False)
    with harness.session() as db, db.begin():
        org = create_organization(db, slug="discovery-a")
        org_id = org.id
        create_user(db, org, email="a@test.local", role=Role.VIEWER)
        other = create_organization(db, slug="discovery-b")
        create_user(db, other, email="b@test.local", role=Role.ADMINISTRATOR)
    daily.mount_programme_discovery(harness.client.app, org_id, root)
    url = "/api/ai-beta/programme-playlists"
    assert harness.client.get(url).status_code == 401
    login(harness.client, "a@test.local")
    response = harness.client.get(url)
    assert response.status_code == 200
    assert response.json()["scope"] == "geo_monthly_playlists"
    assert response.json()["report_ingestion_automatic"] is False
    assert response.json()["clips_changed"] is False
    assert "no-store" in response.headers["cache-control"]  # Global security middleware owns this.
    assert not (root / "programme-playlists/Geo.json").exists()
    assert harness.client.post(url).status_code in {403, 405}
    login(harness.client, "b@test.local")
    assert harness.client.get(url).status_code == 404


@pytest.mark.parametrize(
    "title,kind,show",
    [
        ("Report Card Full December 2026", "full", "Report Card"),
        ("Repor Card Clips (Dec 2026)", "clips", "Report Card"),
        ("Capital Talk - Hamid Mir - Clips December 2026", "clips", "Capital Talk"),
        ("Shahzeb Khanzada | TV Clips | Dec 2026", "clips", "Shahzaib Khanzada"),
        (
            "Shahzeb Khanzada All HD Long Form Videos (December 2026)",
            "long_form",
            "Shahzaib Khanzada",
        ),
        ("Shahzaib Khanzada Vlogs (Dec 2026)", "long_form", "Shahzaib Khanzada"),
        ("Aaj Shahzeb Khanzada Kay Saath Long-Form January 2027", "long_form", "Shahzaib Khanzada"),
    ],
)
def test_monthly_formats_are_separate_and_do_not_need_hardcoded_ids(title, kind, show):
    candidate = monthly_playlist_candidate(title, "Geo", {(2026, 12), (2027, 1)})
    assert candidate["kind"] == kind and candidate["program"] == show
    assert "confidence" not in candidate and "episode_date" not in candidate
    assert monthly_playlist_candidate(title, "GNN", {(2026, 12), (2027, 1)}) is None


@pytest.mark.parametrize(
    "title",
    [
        "Shahzeb Khanzada All HD Long Form Videos",  # No monthly bucket.
        "Shahzeb Khanzada HD Reels (Dec 2026)",
        "Shahzeb Khanzada Shorts (Dec 2026)",
        "Shahzeb Khanzada Full Long Form (Dec 2026)",
        "Shahzeb Khanzada TV Clips and Vlogs (Dec 2026)",
        "Report Card Vlogs (Dec 2026)",
        "Report Card and Capital Talk Clips Dec 2026",
        "Shahzeb Khanzada Report Card Long Form Dec 2026",
        "Shahzeb Khanzada All HD Long Form November 2026",
        "Shahzeb Khanzada All HD Long Form Dec 2026 Jan 2027",
        "Random host Long Form Dec 2026",
    ],
)
def test_ambiguous_foreign_or_unregistered_families_are_not_monthly_sources(title):
    assert monthly_playlist_candidate(title, "Geo", {(2026, 12)}) is None


class MonthlyReader(Reader):
    """Future-month API fixture, wholly separate from the October video intake."""

    def __init__(self, period="November 2026"):
        super().__init__()
        self.inventory = [
            ("PLMonthlyFull", f"Aaj Shahzeb Khanzada Kay Saath Full {period}"),
            ("PLMonthlyClips", f"Shahzeb Khanzada TV Clips {period}"),
            ("PLBrandNewLongForm", f"Shahzeb Khanzada All HD Long Form Videos {period}"),
        ]
        self.video_title = "Aaj Shahzeb Khanzada Kay Saath"
        self.rename_kind = False

    def get(self, endpoint, **params):
        if endpoint == "playlists":
            self.requests += 1
            if self.requests > self.budget:
                raise ValueError("Budget reached")
            pairs = [p for p in self.inventory if not params.get("id") or p[0] == params["id"]]
            return {
                "items": [
                    {
                        "id": key,
                        "snippet": {
                            "channelId": self.channel,
                            "title": title.replace("Long Form", "TV Clips")
                            if self.rename_kind and params.get("id")
                            else title,
                        },
                        "contentDetails": {"itemCount": 1},
                    }
                    for key, title in pairs
                ]
            }
        result = super().get(endpoint, **params)
        if endpoint == "videos":
            result["items"][0]["snippet"]["description"] = (
                "Aaj Shahzeb Khanzada Kay Saath | 1 December 2026"
            )
        return result


def test_december_rollover_discovers_all_formats_and_retains_november_without_report_writes(root):
    november = daily.refresh(
        root, lambda: MonthlyReader(), now=datetime(2026, 11, 30, 17, tzinfo=UTC)
    )
    assert {s["kind"] for s in november["sources"]} == {"full", "clips", "long_form"}
    sentinel = root / "saved-predictions.json"
    sentinel.write_text("immutable research snapshot")
    reader = MonthlyReader("December 2026")
    reader.inventory = [
        (key + "December", title) for key, title in reader.inventory
    ] + MonthlyReader().inventory
    december = daily.refresh(
        root, lambda: reader, now=datetime(2026, 11, 30, 20, tzinfo=UTC)
    )  # 1 December PKT.
    assert december["discovery_scope"] == "geo_monthly_playlists"
    assert {s["kind"] for s in december["sources"] if s["month"] == 12} == {
        "full",
        "clips",
        "long_form",
    }
    assert {s["month"] for s in december["sources"]} == {11, 12}
    assert reader.requests == 10  # Inventory + 3 new sources; November reused.
    assert all(
        s["observed_at"] == november["sources"][0]["observed_at"]
        for s in december["sources"]
        if s["month"] == 11
    )
    assert "Shahzaib Khanzada" not in december["missing_by_kind"]["2026-12"]["long_form"]
    assert sentinel.read_text() == "immutable research snapshot"
    assert (
        daily.refresh(
            root,
            lambda: pytest.fail("Same PKT day may not rescan"),
            now=datetime(2026, 12, 1, 12, tzinfo=UTC),
        )
        == december
    )


def test_budget_and_format_recheck_do_not_promote_unverified_new_collections(root):
    reader = MonthlyReader()
    reader.budget = 4
    result = daily.refresh(root, lambda: reader, now=NOW)
    assert reader.requests == 4
    assert next(s for s in result["sources"] if s["kind"] == "long_form")["state"] == "supporting"
    assert all(s["state"] == "needs_review" for s in result["sources"] if s["kind"] != "long_form")
    reader = MonthlyReader()
    candidate = next(
        c
        for c in discover(reader, channel="Geo", months={(2026, 11)}, monthly_formats=True)[
            "candidates"
        ]
        if c["kind"] == "long_form"
    )
    reader.rename_kind = True
    with pytest.raises(ValueError, match="identity/count changed"):
        inspect_candidate(reader, candidate, "Geo", {(2026, 11)})


def test_unchanged_sources_are_rechecked_after_seven_days_and_missing_lists_are_not_seen(root):
    first_reader = MonthlyReader()
    first = daily.refresh(root, lambda: first_reader, now=NOW)
    next_reader = MonthlyReader()
    second = daily.refresh(root, lambda: next_reader, now=NOW + timedelta(days=1))
    assert next_reader.requests == 1 and first["sources"] == second["sources"]
    old_reader = MonthlyReader()
    third = daily.refresh(root, lambda: old_reader, now=NOW + timedelta(days=8))
    assert old_reader.requests == 10
    assert all(
        datetime.fromisoformat(s["observed_at"]) == datetime.fromisoformat(third["last_success_at"])
        for s in third["sources"]
    )
    missing = MonthlyReader()
    missing.inventory = missing.inventory[:2]
    fourth = daily.refresh(root, lambda: missing, now=NOW + timedelta(days=9))
    assert next(s for s in fourth["sources"] if s["kind"] == "long_form")["state"] == "not_seen"
    assert fourth["missing_by_kind"]["2026-11"]["long_form"] == ["Shahzaib Khanzada"]


def test_legacy_full_only_scan_is_labelled_and_upgrade_does_not_reset_same_day_quota(root):
    first = daily.refresh(root, lambda: Reader(), now=NOW)
    del first["discovery_scope"]  # Existing pre-extension cache, same schema/owner.
    daily._write(root / "programme-playlists", first)
    unchanged = daily.refresh(
        root,
        lambda: pytest.fail("Upgrade may not spend a second day's allowance"),
        now=NOW + timedelta(hours=1),
    )
    assert unchanged["requests_used"] == 4
    status = daily.status(root, enabled=True)
    assert status["scope"] == "geo_monthly_playlists"
    assert status["last_completed_scope"] == "full_programme_playlists_only"
    assert status["report_ingestion_automatic"] is False
