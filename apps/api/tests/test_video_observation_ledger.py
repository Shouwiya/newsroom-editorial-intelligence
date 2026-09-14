from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.enums import AvailabilityStatus, EventState, Provenance, Role
from app.models import Channel, Video, VideoStatisticSnapshot

from .conftest import AppHarness, create_organization, create_user, login


def test_ledger_scope_lifecycle_and_raw_history(harness: AppHarness) -> None:
    now = datetime.now(UTC)
    with harness.session() as session:
        a = create_organization(session, slug="ledger-a")
        b = create_organization(session, slug="ledger-b")
        create_user(session, organization=a, email="ledger-a@example.test", role=Role.ADMINISTRATOR)
        create_user(session, organization=b, email="ledger-b@example.test", role=Role.VIEWER)
        channels = [
            Channel(
                organization_id=o.id,
                youtube_channel_id=f"ledger-{i}",
                name=f"Channel {i}",
                provenance=Provenance.YOUTUBE_PUBLIC,
            )
            for i, o in enumerate([a, b])
        ]
        session.add_all(channels)
        session.flush()
        a_id, b_id = [c.id for c in channels]
        for index, (title, age, values) in enumerate(
            [
                ("Changed", 2, [100, 125]),
                ("Unchanged", 2, [0, 0]),
                ("Missing", 2, []),
                ("Old", 72, [50]),
                ("Live", 72, []),
                ("Null latest", 2, [25, None]),
                ("Unavailable", 2, []),
            ]
        ):
            video = Video(
                channel_id=a_id,
                youtube_video_id=f"ledger-{index}",
                metadata_hash=f"ledger-{index}",
                title=title,
                published_at=now - timedelta(hours=age),
                provenance=Provenance.YOUTUBE_PUBLIC,
                event_state=EventState.IN_PROGRESS
                if title == "Live"
                else EventState.NOT_APPLICABLE,
                availability_status=AvailabilityStatus.PRIVATE
                if title == "Unavailable"
                else AvailabilityStatus.AVAILABLE,
            )
            session.add(video)
            session.flush()
            for position, value in enumerate(values):
                timestamp = now - timedelta(minutes=60 if position == 0 else 1)
                session.add(
                    VideoStatisticSnapshot(
                        video_id=video.id,
                        observed_at=timestamp,
                        observation_window_start=timestamp,
                        view_count=value,
                        source=Provenance.YOUTUBE_PUBLIC,
                        validity_status="valid",
                    )
                )
            # Neither foreign provenance nor invalid snapshots may win the comparison.
            session.add(
                VideoStatisticSnapshot(
                    video_id=video.id,
                    observed_at=now,
                    observation_window_start=now,
                    view_count=8888,
                    source=Provenance.YOUTUBE_PUBLIC,
                    validity_status="invalid",
                )
            )
            session.add(
                VideoStatisticSnapshot(
                    video_id=video.id,
                    observed_at=now,
                    observation_window_start=now,
                    view_count=9999,
                    source=Provenance.DEMO,
                )
            )
        session.add(
            Video(
                channel_id=b_id,
                youtube_video_id="secret",
                metadata_hash="secret",
                title="Tenant B secret",
                published_at=now,
                provenance=Provenance.YOUTUBE_PUBLIC,
            )
        )
        session.commit()
    assert harness.client.get("/api/system/video-observations").status_code == 401
    login(harness.client, "ledger-a@example.test")
    response = harness.client.get("/api/system/video-observations")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["total"] == 7 and data["can_refresh"] is True
    assert [c["id"] for c in data["channels"]] == [a_id]
    items = {item["title"]: item for item in data["items"]}
    assert items["Changed"]["view_change"] == 25
    assert items["Changed"]["status"] == "Waiting for next check"
    assert items["Unchanged"]["view_change"] == 0
    assert items["Missing"]["view_change"] is None
    assert items["Old"]["status"] == "Outside automatic horizon"
    assert items["Live"]["status"] == "Due for recheck"
    assert items["Null latest"]["view_change"] is None
    assert items["Null latest"]["status"] == "Due for recheck"
    assert items["Unavailable"]["status"] == "Unavailable at source"
    assert (
        harness.client.get(f"/api/system/video-observations?channel_id={b_id}").json()["total"] == 0
    )
    assert harness.client.get("/api/system/video-observations?q=Changed").json()["total"] == 2
    assert harness.client.get("/api/system/video-observations?page=2").json()["items"] == []
    assert harness.client.get("/api/system/video-observations?page=0").status_code == 422
    login(harness.client, "ledger-b@example.test")
    other = harness.client.get("/api/system/video-observations").json()
    assert other["can_refresh"] is False and other["total"] == 1
    assert other["items"][0]["title"] == "Tenant B secret"
    with harness.session() as session:
        assert session.scalar(select(func.count(Video.id))) == 8
