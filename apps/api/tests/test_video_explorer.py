from __future__ import annotations

import base64
import csv
import json
from datetime import UTC, datetime, timedelta
from io import StringIO

from app.enums import (
    ChannelKind,
    MomentumStatus,
    PriorityTier,
    Provenance,
    Role,
    VideoType,
)
from app.models import (
    AppSetting,
    Channel,
    DerivedVideoMetric,
    Program,
    ProgramAlias,
    Video,
    VideoProgramMatch,
    VideoStatisticSnapshot,
)
from app.search import normalize_search_text

from .conftest import AppHarness, create_organization, create_user, login


def _replace_cursor_payload(cursor: str, **changes: object) -> str:
    padding = "=" * (-len(cursor) % 4)
    payload = json.loads(base64.urlsafe_b64decode(cursor + padding).decode())
    payload.update(changes)
    encoded = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    return base64.urlsafe_b64encode(encoded).decode().rstrip("=")


def test_search_normalization_is_nfkc_casefolded_and_punctuation_safe() -> None:
    assert normalize_search_text("  ＬＩＶＥ — Leader’s   نقطۂ، نظر  ") == (
        "live leader s نقطۂ نظر"
    )


def _seed_video_explorer(
    harness: AppHarness,
    *,
    provenance: Provenance = Provenance.DEMO,
    approve_derived: bool = True,
) -> dict[str, str]:
    now = datetime.now(UTC)
    if approve_derived:
        harness.settings.youtube_derived_analytics_external_approval = True
        harness.settings.advanced_derived_metrics = True
        harness.settings.policy_amendment_accepted_at = now
    synthetic = provenance == Provenance.DEMO
    with harness.session() as session:
        organization = create_organization(session)
        if approve_derived:
            session.add(
                AppSetting(
                    organization_id=organization.id,
                    key="policy_amendment_accepted_at",
                    value=now.isoformat(),
                )
            )
        create_user(
            session,
            organization,
            email="video-explorer@example.test",
            role=Role.EDITOR,
        )
        alpha = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_VIDEO_ALPHA",
            name="Alpha News",
            kind=ChannelKind.COMPETITOR,
            priority=PriorityTier.HIGH,
            synthetic=synthetic,
            provenance=provenance,
        )
        beta = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_VIDEO_BETA",
            name="Beta News",
            kind=ChannelKind.COMPETITOR,
            priority=PriorityTier.STANDARD,
            synthetic=synthetic,
            provenance=provenance,
        )
        session.add_all([alpha, beta])
        session.flush()

        definitions = [
            (
                "newest",
                alpha,
                now - timedelta(hours=1),
                VideoType.STANDARD,
                600,
                100,
                now - timedelta(minutes=1),
                30.0,
                1.5,
                MomentumStatus.ACCELERATING,
            ),
            (
                "livestream",
                beta,
                now - timedelta(hours=24),
                VideoType.LIVESTREAM,
                3600,
                300,
                now - timedelta(minutes=5),
                None,
                0.5,
                MomentumStatus.UNDERPERFORMING,
            ),
            (
                "short",
                alpha,
                now - timedelta(hours=47),
                VideoType.SHORT,
                60,
                200,
                now - timedelta(minutes=10),
                10.0,
                0.8,
                MomentumStatus.STABLE,
            ),
            (
                "oldest",
                beta,
                now - timedelta(hours=49),
                VideoType.PREMIERE,
                120,
                None,
                None,
                20.0,
                2.0,
                MomentumStatus.BREAKOUT,
            ),
        ]
        videos: dict[str, Video] = {}
        for (
            key,
            channel,
            published_at,
            video_type,
            duration,
            views,
            observed_at,
            velocity,
            relative_performance,
            momentum,
        ) in definitions:
            video = Video(
                channel_id=channel.id,
                youtube_video_id=f"youtube-{key}",
                title=f"Video {key}",
                description="Video Explorer test record",
                tags=[],
                published_at=published_at,
                duration_seconds=duration,
                thumbnails={},
                video_type=video_type,
                live_status="completed" if key == "livestream" else None,
                metadata_hash=key.ljust(64, "x"),
                source_audit={},
                last_metadata_refresh_at=now if key == "oldest" else None,
                synthetic=synthetic,
                provenance=provenance,
            )
            session.add(video)
            session.flush()
            videos[key] = video
            if views is not None and observed_at is not None:
                if key == "livestream":
                    session.add(
                        VideoStatisticSnapshot(
                            video_id=video.id,
                            observed_at=observed_at - timedelta(minutes=1),
                            observation_window_start=(observed_at - timedelta(minutes=1)).replace(
                                second=0, microsecond=0
                            ),
                            view_count=999,
                            like_count=1,
                            comment_count=1,
                            source=provenance,
                        )
                    )
                session.add(
                    VideoStatisticSnapshot(
                        video_id=video.id,
                        observed_at=observed_at,
                        observation_window_start=observed_at.replace(second=0, microsecond=0),
                        view_count=views,
                        like_count=1,
                        comment_count=1,
                        source=provenance,
                    )
                )
                if key == "newest":
                    invalid_observed_at = observed_at + timedelta(minutes=1)
                    session.add(
                        VideoStatisticSnapshot(
                            video_id=video.id,
                            observed_at=invalid_observed_at,
                            observation_window_start=invalid_observed_at.replace(
                                second=0, microsecond=0
                            ),
                            view_count=9_999,
                            like_count=999,
                            comment_count=999,
                            source=provenance,
                            validity_status="invalid",
                        )
                    )
            session.add(
                DerivedVideoMetric(
                    video_id=video.id,
                    calculated_at=now,
                    video_age_hours=max(
                        0.0,
                        (now - published_at).total_seconds() / 3600,
                    ),
                    lifetime_views_per_hour=1.0,
                    recent_view_velocity=velocity,
                    view_acceleration=velocity,
                    public_engagement_rate=0.01,
                    performance_percentile=50,
                    expected_views=100,
                    actual_vs_expected_ratio=relative_performance,
                    outlier_score=0,
                    momentum_status=momentum,
                    confidence="medium",
                    explanation={"source": provenance.value},
                )
            )
            if key == "short" and provenance == Provenance.DEMO:
                session.add(
                    DerivedVideoMetric(
                        video_id=video.id,
                        calculated_at=now + timedelta(microseconds=1),
                        video_age_hours=47,
                        lifetime_views_per_hour=1,
                        recent_view_velocity=10_000,
                        view_acceleration=10_000,
                        public_engagement_rate=0.01,
                        performance_percentile=99,
                        expected_views=1,
                        actual_vs_expected_ratio=100,
                        outlier_score=100,
                        momentum_status=MomentumStatus.BREAKOUT,
                        confidence="high",
                        explanation={"source": Provenance.YOUTUBE_PUBLIC.value},
                    )
                )
        session.commit()
        identifiers = {
            "alpha": alpha.id,
            "beta": beta.id,
            **{key: video.id for key, video in videos.items()},
        }
    login(harness.client, "video-explorer@example.test")
    return identifiers


def _seed_search_records(harness: AppHarness) -> dict[str, str]:
    now = datetime.now(UTC)
    harness.settings.youtube_derived_analytics_external_approval = True
    harness.settings.advanced_derived_metrics = True
    harness.settings.policy_amendment_accepted_at = now
    with harness.session() as session:
        organization = create_organization(session, slug="video-search")
        session.add(
            AppSetting(
                organization_id=organization.id,
                key="policy_amendment_accepted_at",
                value=now.isoformat(),
            )
        )
        create_user(
            session,
            organization,
            email="video-search@example.test",
            role=Role.EDITOR,
        )
        alpha = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_SEARCH_ALPHA",
            name="Alpha—News",
            kind=ChannelKind.COMPETITOR,
            priority=PriorityTier.HIGH,
            synthetic=True,
            provenance=Provenance.DEMO,
        )
        beta = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_SEARCH_BETA",
            name="Beta News",
            kind=ChannelKind.COMPETITOR,
            priority=PriorityTier.STANDARD,
            synthetic=True,
            provenance=Provenance.DEMO,
        )
        session.add_all([alpha, beta])
        session.flush()

        definitions = (
            ("upper", alpha, "YT-LIVE-EXACT", "LIVE — پاکستان کی تازہ خبریں", 1),
            ("lower", beta, "yt-live-lower", "live: Punjab update", 2),
            ("punctuation", alpha, "yt-punctuation", "Election—2026: update", 3),
            ("apostrophe", alpha, "yt-apostrophe", "Leader’s briefing", 4),
            ("program", alpha, "yt-program", "Evening newsroom briefing", 5),
            ("unrelated", beta, "yt-unrelated", "Morning weather update", 6),
        )
        videos: dict[str, Video] = {}
        for key, channel, youtube_id, title, age_hours in definitions:
            video = Video(
                channel_id=channel.id,
                youtube_video_id=youtube_id,
                title=title,
                description="Search coverage fixture",
                tags=[],
                published_at=now - timedelta(hours=age_hours),
                duration_seconds=120,
                thumbnails={},
                video_type=VideoType.STANDARD,
                metadata_hash=key.ljust(64, "s"),
                source_audit={},
                synthetic=True,
                provenance=Provenance.DEMO,
            )
            session.add(video)
            session.flush()
            videos[key] = video

        program = Program(
            organization_id=organization.id,
            channel_id=alpha.id,
            canonical_name="Nadeem-Malik Live",
            normalized_name="nadeem-malik live",
            is_active=True,
        )
        program.aliases = [
            ProgramAlias(
                alias="نقطۂ، نظر",
                normalized_alias="نقطۂ، نظر",
                language="ur",
            )
        ]
        session.add(program)
        session.flush()
        session.add(
            VideoProgramMatch(
                video_id=videos["program"].id,
                program_id=program.id,
                method="approved_rule",
                confidence=0.9,
                evidence={"rule": "search-fixture"},
                review_status="auto_matched",
                matched_at=now,
            )
        )
        session.commit()
        identifiers = {
            "alpha": alpha.id,
            "beta": beta.id,
            **{key: video.id for key, video in videos.items()},
        }
    login(harness.client, "video-search@example.test")
    return identifiers


def test_search_normalizes_case_mixed_urdu_punctuation_and_apostrophes(
    harness: AppHarness,
) -> None:
    identifiers = _seed_search_records(harness)

    live = harness.client.get("/api/videos", params={"q": "live"})
    assert live.status_code == 200, live.text
    assert [item["id"] for item in live.json()["items"]] == [
        identifiers["upper"],
        identifiers["lower"],
        identifiers["program"],
    ]

    checks = {
        "پاکستان کی تازہ": "upper",
        "Election 2026": "punctuation",
        "Leader's briefing": "apostrophe",
        "Alpha News": "upper",
        "NADEEM MALIK": "program",
        "نقطۂ نظر": "program",
    }
    for query, expected in checks.items():
        response = harness.client.get("/api/videos", params={"q": query})
        assert response.status_code == 200, response.text
        ids = [item["id"] for item in response.json()["items"]]
        assert identifiers[expected] in ids, query

    description_only = harness.client.get("/api/videos", params={"q": "Search coverage fixture"})
    assert description_only.status_code == 200, description_only.text
    assert description_only.json()["items"] == []


def test_search_exact_video_id_filters_pagination_and_clear(
    harness: AppHarness,
) -> None:
    identifiers = _seed_search_records(harness)

    exact = harness.client.get("/api/videos", params={"q": "YT-LIVE-EXACT"})
    assert exact.status_code == 200, exact.text
    assert [item["id"] for item in exact.json()["items"]] == [identifiers["upper"]]

    filtered = harness.client.get(
        "/api/videos",
        params={"q": "live", "channels": identifiers["alpha"]},
    )
    assert filtered.status_code == 200, filtered.text
    assert [item["id"] for item in filtered.json()["items"]] == [
        identifiers["upper"],
        identifiers["program"],
    ]

    first = harness.client.get("/api/videos", params={"q": "live", "limit": 1})
    assert first.status_code == 200, first.text
    first_page = first.json()
    assert first_page["total"] == 3
    assert first_page["next_cursor"]
    second = harness.client.get(
        "/api/videos",
        params={"q": "live", "limit": 1, "cursor": first_page["next_cursor"]},
    )
    assert second.status_code == 200, second.text
    assert second.json()["total"] == 3
    assert second.json()["items"][0]["id"] != first_page["items"][0]["id"]

    cleared = harness.client.get("/api/videos")
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["total"] == 6


def test_last_48_hours_and_publication_sorts(harness: AppHarness) -> None:
    identifiers = _seed_video_explorer(harness)

    latest_window = harness.client.get("/api/videos", params={"window": "48h"})
    assert latest_window.status_code == 200, latest_window.text
    assert [item["id"] for item in latest_window.json()["items"]] == [
        identifiers["newest"],
        identifiers["livestream"],
        identifiers["short"],
    ]

    newest = harness.client.get("/api/videos", params={"sort": "-published_at"})
    oldest = harness.client.get("/api/videos", params={"sort": "published_at"})
    assert [item["id"] for item in newest.json()["items"]] == [
        identifiers["newest"],
        identifiers["livestream"],
        identifiers["short"],
        identifiers["oldest"],
    ]
    assert [item["id"] for item in oldest.json()["items"]] == [
        identifiers["oldest"],
        identifiers["short"],
        identifiers["livestream"],
        identifiers["newest"],
    ]


def test_custom_date_bounds_cover_the_complete_karachi_day(
    harness: AppHarness,
) -> None:
    with harness.session() as session:
        organization = create_organization(session)
        create_user(
            session,
            organization,
            email="karachi-dates@example.test",
            role=Role.EDITOR,
        )
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_KARACHI_DATES",
            name="Karachi Dates",
            kind=ChannelKind.COMPETITOR,
            priority=PriorityTier.STANDARD,
            synthetic=True,
            provenance=Provenance.DEMO,
        )
        session.add(channel)
        session.flush()
        timestamps = {
            "before": datetime(2026, 7, 29, 18, 59, 59, tzinfo=UTC),
            "start": datetime(2026, 7, 29, 19, 0, tzinfo=UTC),
            "end": datetime(2026, 7, 30, 18, 59, 59, tzinfo=UTC),
            "after": datetime(2026, 7, 30, 19, 0, tzinfo=UTC),
        }
        identifiers: dict[str, str] = {}
        for key, published_at in timestamps.items():
            video = Video(
                channel_id=channel.id,
                youtube_video_id=f"karachi-{key}",
                title=f"Karachi {key}",
                description="Date-boundary test",
                tags=[],
                published_at=published_at,
                duration_seconds=60,
                thumbnails={},
                video_type=VideoType.STANDARD,
                metadata_hash=key.ljust(64, "y"),
                source_audit={},
                synthetic=True,
                provenance=Provenance.DEMO,
            )
            session.add(video)
            session.flush()
            identifiers[key] = video.id
        session.commit()
    login(harness.client, "karachi-dates@example.test")

    response = harness.client.get(
        "/api/videos",
        params={
            "window": "custom",
            "published_from": "2026-07-30",
            "published_to": "2026-07-30",
        },
    )
    assert response.status_code == 200, response.text
    assert [item["id"] for item in response.json()["items"]] == [
        identifiers["end"],
        identifiers["start"],
    ]


def test_current_views_duration_and_freshness_sort_server_side(
    harness: AppHarness,
) -> None:
    identifiers = _seed_video_explorer(harness)

    views_desc = harness.client.get("/api/videos", params={"sort": "-views"}).json()
    views_asc = harness.client.get("/api/videos", params={"sort": "views"}).json()
    assert [item["id"] for item in views_desc["items"]] == [
        identifiers["livestream"],
        identifiers["short"],
        identifiers["newest"],
        identifiers["oldest"],
    ]
    assert [item["id"] for item in views_asc["items"]] == [
        identifiers["newest"],
        identifiers["short"],
        identifiers["livestream"],
        identifiers["oldest"],
    ]
    newest_item = next(item for item in views_desc["items"] if item["id"] == identifiers["newest"])
    assert newest_item["views"] == 100

    duration_desc = harness.client.get("/api/videos", params={"sort": "-duration"}).json()
    assert [item["id"] for item in duration_desc["items"]] == [
        identifiers["livestream"],
        identifiers["newest"],
        identifiers["oldest"],
        identifiers["short"],
    ]
    freshness_desc = harness.client.get("/api/videos", params={"sort": "-freshness"}).json()
    assert [item["id"] for item in freshness_desc["items"]] == [
        identifiers["newest"],
        identifiers["livestream"],
        identifiers["short"],
        identifiers["oldest"],
    ]
    oldest_item = next(
        item for item in freshness_desc["items"] if item["id"] == identifiers["oldest"]
    )
    assert oldest_item["freshness"]["state"] == "unknown"

    export = harness.client.get("/api/videos/export.csv", params={"sort": "-views"})
    assert export.status_code == 200, export.text
    rows = list(csv.DictReader(StringIO(export.text)))
    newest_row = next(row for row in rows if row["video_id"] == identifiers["newest"])
    completed_row = next(row for row in rows if row["video_id"] == identifiers["livestream"])
    assert newest_row["views"] == "100"
    assert newest_row["format"] == "standard"
    assert completed_row["format"] == "completed_livestream"
    assert completed_row["live_status"] == "completed"


def test_derived_sorts_use_existing_values_and_keep_nulls_last(
    harness: AppHarness,
) -> None:
    identifiers = _seed_video_explorer(harness)

    descending = harness.client.get("/api/videos", params={"sort": "-recent_velocity"})
    ascending = harness.client.get("/api/videos", params={"sort": "recent_velocity"})
    assert descending.status_code == 200, descending.text
    assert [item["id"] for item in descending.json()["items"]] == [
        identifiers["newest"],
        identifiers["oldest"],
        identifiers["short"],
        identifiers["livestream"],
    ]
    assert [item["id"] for item in ascending.json()["items"]] == [
        identifiers["short"],
        identifiers["oldest"],
        identifiers["newest"],
        identifiers["livestream"],
    ]
    assert descending.json()["sort_capabilities"]["-recent_velocity"] == {
        "available": True,
        "reason": None,
    }
    short_item = next(
        item for item in descending.json()["items"] if item["id"] == identifiers["short"]
    )
    assert short_item["recent_velocity"] == 10

    momentum = harness.client.get("/api/videos", params={"sort": "-momentum"})
    assert [item["id"] for item in momentum.json()["items"]] == [
        identifiers["oldest"],
        identifiers["newest"],
        identifiers["short"],
        identifiers["livestream"],
    ]


def test_derived_metric_timestamp_ties_use_metric_id_descending(
    harness: AppHarness,
) -> None:
    identifiers = _seed_video_explorer(harness)
    calculated_at = datetime.now(UTC)
    with harness.session() as session:
        for identifier, velocity, model_version in (
            ("10000000-0000-0000-0000-000000000000", 5.0, "tie-a"),
            ("20000000-0000-0000-0000-000000000000", 15.0, "tie-b"),
        ):
            session.add(
                DerivedVideoMetric(
                    id=identifier,
                    video_id=identifiers["livestream"],
                    calculated_at=calculated_at,
                    video_age_hours=24,
                    lifetime_views_per_hour=1,
                    recent_view_velocity=velocity,
                    view_acceleration=velocity,
                    public_engagement_rate=0.01,
                    performance_percentile=50,
                    expected_views=100,
                    actual_vs_expected_ratio=1,
                    outlier_score=0,
                    momentum_status=MomentumStatus.STABLE,
                    confidence="medium",
                    model_version=model_version,
                    explanation={"source": Provenance.DEMO.value},
                )
            )
        session.commit()

    response = harness.client.get("/api/videos", params={"sort": "-recent_velocity"})
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert [item["id"] for item in items] == [
        identifiers["newest"],
        identifiers["oldest"],
        identifiers["livestream"],
        identifiers["short"],
    ]
    livestream = next(item for item in items if item["id"] == identifiers["livestream"])
    assert livestream["recent_velocity"] == 15


def test_derived_sorts_fail_closed_when_live_policy_is_locked(
    harness: AppHarness,
) -> None:
    _seed_video_explorer(
        harness,
        provenance=Provenance.YOUTUBE_PUBLIC,
        approve_derived=False,
    )

    ordinary = harness.client.get("/api/videos", params={"sort": "-published_at"})
    assert ordinary.status_code == 200, ordinary.text
    assert "sort_capabilities" not in ordinary.json()

    locked = harness.client.get("/api/videos", params={"sort": "-recent_velocity"})
    assert locked.status_code == 409, locked.text
    assert locked.json()["error"]["code"] == "derived_sort_unavailable"


def test_channel_and_format_filters_support_independent_comparison_queries(
    harness: AppHarness,
) -> None:
    identifiers = _seed_video_explorer(harness)

    selected_channels = harness.client.get(
        "/api/videos",
        params={"channels": f"{identifiers['alpha']},{identifiers['beta']}"},
    )
    assert selected_channels.status_code == 200, selected_channels.text
    assert selected_channels.json()["total"] == 4

    alpha_only = harness.client.get(
        "/api/videos",
        params={"channels": identifiers["alpha"]},
    )
    assert {item["id"] for item in alpha_only.json()["items"]} == {
        identifiers["newest"],
        identifiers["short"],
    }

    standard = harness.client.get("/api/videos", params={"format": "standard"})
    livestream = harness.client.get("/api/videos", params={"format": "livestream"})
    completed = harness.client.get(
        "/api/videos",
        params={"format": "completed_livestream"},
    )
    live_now = harness.client.get("/api/videos", params={"format": "live_now"})
    assert [item["id"] for item in standard.json()["items"]] == [identifiers["newest"]]
    assert [item["id"] for item in livestream.json()["items"]] == [identifiers["livestream"]]
    assert [item["id"] for item in completed.json()["items"]] == [identifiers["livestream"]]
    assert live_now.json()["items"] == []
    assert standard.json()["total"] == 1
    assert livestream.json()["total"] == 1
    assert completed.json()["items"][0]["format"] == "completed_livestream"


def test_cursor_pages_have_previous_next_ranges_and_no_duplicates(
    harness: AppHarness,
) -> None:
    _seed_video_explorer(harness)

    first = harness.client.get(
        "/api/videos",
        params={"sort": "-published_at", "limit": 2},
    )
    assert first.status_code == 200, first.text
    first_page = first.json()
    assert first_page["previous_cursor"] is None
    assert first_page["next_cursor"]
    assert first_page["total"] == 4
    assert first_page["page"] == 1
    assert first_page["page_size"] == 2
    assert first_page["total_pages"] == 2
    assert (first_page["result_start"], first_page["result_end"]) == (1, 2)

    second = harness.client.get(
        "/api/videos",
        params={
            "sort": "-published_at",
            "limit": 2,
            "cursor": first_page["next_cursor"],
        },
    )
    assert second.status_code == 200, second.text
    second_page = second.json()
    assert second_page["previous_cursor"]
    assert second_page["next_cursor"] is None
    assert second_page["page"] == 2
    assert (second_page["result_start"], second_page["result_end"]) == (3, 4)
    assert {item["id"] for item in first_page["items"]}.isdisjoint(
        item["id"] for item in second_page["items"]
    )

    previous = harness.client.get(
        "/api/videos",
        params={
            "sort": "-published_at",
            "limit": 2,
            "cursor": second_page["previous_cursor"],
        },
    )
    assert [item["id"] for item in previous.json()["items"]] == [
        item["id"] for item in first_page["items"]
    ]

    empty = harness.client.get("/api/videos", params={"q": "not-present"}).json()
    assert empty["total"] == 0
    assert empty["page"] == 1
    assert empty["total_pages"] == 1
    assert (empty["result_start"], empty["result_end"]) == (0, 0)
    assert empty["previous_cursor"] is None
    assert empty["next_cursor"] is None


def test_video_cursor_freezes_collection_observations_and_new_records(
    harness: AppHarness,
) -> None:
    identifiers = _seed_video_explorer(harness)
    first = harness.client.get(
        "/api/videos",
        params={"sort": "-views", "limit": 2},
    )
    assert first.status_code == 200, first.text
    first_page = first.json()
    assert [item["id"] for item in first_page["items"]] == [
        identifiers["livestream"],
        identifiers["short"],
    ]
    snapshot_at = datetime.fromisoformat(first_page["pagination_snapshot_at"])
    after_snapshot = snapshot_at + timedelta(minutes=2)

    with harness.session() as session:
        session.add(
            VideoStatisticSnapshot(
                video_id=identifiers["newest"],
                observed_at=after_snapshot,
                observation_window_start=after_snapshot.replace(second=0, microsecond=0),
                view_count=5_000,
                like_count=50,
                comment_count=5,
                source=Provenance.DEMO,
            )
        )
        session.add(
            DerivedVideoMetric(
                video_id=identifiers["newest"],
                calculated_at=after_snapshot,
                video_age_hours=1,
                lifetime_views_per_hour=5_000,
                recent_view_velocity=5_000,
                view_acceleration=5_000,
                public_engagement_rate=0.5,
                performance_percentile=100,
                expected_views=100,
                actual_vs_expected_ratio=50,
                outlier_score=50,
                momentum_status=MomentumStatus.BREAKOUT,
                confidence="high",
                explanation={"source": Provenance.DEMO.value},
            )
        )
        new_video = Video(
            channel_id=identifiers["alpha"],
            youtube_video_id="after-pagination-started",
            title="Collected after pagination started",
            description="Must not enter an anchored result set",
            tags=[],
            published_at=snapshot_at,
            duration_seconds=60,
            thumbnails={},
            video_type=VideoType.STANDARD,
            metadata_hash="after".ljust(64, "z"),
            source_audit={},
            created_at=after_snapshot,
            updated_at=after_snapshot,
            synthetic=True,
            provenance=Provenance.DEMO,
        )
        session.add(new_video)
        session.commit()

    second = harness.client.get(
        "/api/videos",
        params={
            "sort": "-views",
            "limit": 2,
            "cursor": first_page["next_cursor"],
        },
    )
    assert second.status_code == 200, second.text
    second_page = second.json()
    assert second_page["total"] == 4
    assert [item["id"] for item in second_page["items"]] == [
        identifiers["newest"],
        identifiers["oldest"],
    ]
    anchored_newest = next(
        item for item in second_page["items"] if item["id"] == identifiers["newest"]
    )
    assert anchored_newest["views"] == 100
    assert anchored_newest["recent_velocity"] == 30
    assert datetime.fromisoformat(anchored_newest["freshness"]["observed_at"]) <= snapshot_at
    assert {item["id"] for item in first_page["items"]}.isdisjoint(
        item["id"] for item in second_page["items"]
    )


def test_video_cursor_rejects_changed_query_expiry_and_out_of_range(
    harness: AppHarness,
) -> None:
    _seed_video_explorer(harness)
    first = harness.client.get(
        "/api/videos",
        params={"sort": "-published_at", "limit": 2},
    ).json()
    cursor = first["next_cursor"]

    changed_sort = harness.client.get(
        "/api/videos",
        params={"sort": "published_at", "limit": 2, "cursor": cursor},
    )
    assert changed_sort.status_code == 409
    assert changed_sort.json()["error"]["code"] == "pagination_cursor_query_mismatch"

    changed_page_size = harness.client.get(
        "/api/videos",
        params={"sort": "-published_at", "limit": 25, "cursor": cursor},
    )
    assert changed_page_size.status_code == 409
    assert changed_page_size.json()["error"]["code"] == "pagination_cursor_page_size_mismatch"

    expired_cursor = _replace_cursor_payload(
        cursor,
        a=(datetime.now(UTC) - timedelta(days=2)).isoformat(),
    )
    expired = harness.client.get(
        "/api/videos",
        params={"sort": "-published_at", "limit": 2, "cursor": expired_cursor},
    )
    assert expired.status_code == 409
    assert expired.json()["error"]["code"] == "pagination_cursor_expired"

    out_of_range_cursor = _replace_cursor_payload(cursor, o=100)
    out_of_range = harness.client.get(
        "/api/videos",
        params={
            "sort": "-published_at",
            "limit": 2,
            "cursor": out_of_range_cursor,
        },
    )
    assert out_of_range.status_code == 409
    assert out_of_range.json()["error"]["code"] == "pagination_cursor_out_of_range"
