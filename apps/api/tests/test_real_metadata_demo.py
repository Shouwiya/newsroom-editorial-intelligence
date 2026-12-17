import csv
import json
from datetime import UTC, datetime, timedelta
from io import StringIO

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import real_metadata_demo as real
from app.db import Database
from app.enums import Provenance, Role
from app.models import (
    Channel,
    DerivedVideoMetric,
    Organization,
    Transcript,
    Video,
    VideoUploadClassification,
)

from .conftest import create_organization, create_user


@pytest.fixture
def intake(tmp_path):
    folder = tmp_path / "intake"
    folder.mkdir()
    observed = datetime.now(UTC) - timedelta(seconds=10)
    for i, name in enumerate(real.CHANNELS):
        identifier = f"v{i:010d}"
        payload = {
            "items": [
                {
                    "id": identifier,
                    "snippet": {
                        "title": f"Full statement on the economy {i}",
                        "publishedAt": (observed - timedelta(hours=3)).isoformat(),
                    },
                    "contentDetails": {"duration": "PT28M12S"},
                    "statistics": {"viewCount": "0", "likeCount": None},
                }
            ],
            "channel": {"id": "UC" + str(i) * 22, "snippet": {"title": name}},
            "collection": {
                "source": "youtube_api",
                "completed_at": observed.isoformat(),
                "observed_at_by_video": {identifier: observed.isoformat()},
            },
        }
        (folder / f"{name}.json").write_text(json.dumps(payload), encoding="utf-8")
    return folder


def test_actual_records_are_imported_without_synthetic_or_classifications(tmp_path, intake):
    root = tmp_path / "real"
    assert real.prepare(root, intake) == {"channels": 5, "videos": 5}
    with pytest.raises(FileExistsError):
        real.prepare(root, intake)
    database = Database(real.demo_settings(root).database_url)
    with database.session() as db:
        assert db.scalar(select(func.count(Video.id))) == 5
        assert db.scalar(select(func.count(Video.id)).where(Video.synthetic.is_(True))) == 0
        assert db.scalar(select(func.count(Channel.id)).where(Channel.synthetic.is_(True))) == 0
        for model in (VideoUploadClassification, DerivedVideoMetric, Transcript):
            assert db.scalar(select(func.count(model.id))) == 0
        org = db.scalar(select(Organization.id))
        data = real.report_data(db, org, None, None)
        assert data["dataset_total"] == 5
        assert data["synthetic"] is False and data["classification_enabled"] is False
        assert all(v["views"] == 0 and v["likes"] is None for v in data["items"])
        assert all(
            v["classification"] == "unassigned" and v["episode_date"] is None for v in data["items"]
        )
        # A mixed/manual channel must not leak into an official-API-only report.
        first_channel = db.scalars(select(Channel)).first()
        first_channel.provenance = Provenance.MANUAL
        db.flush()
        assert real.report_data(db, org, None, None)["total"] == 4
    database.engine.dispose()


def test_authenticated_scoped_report_export_and_expiry(tmp_path, intake, monkeypatch):
    root = tmp_path / "real"
    real.prepare(root, intake)
    monkeypatch.setenv("NEI_REAL_METADATA_ROOT", str(root))
    app = real.create_real_app()
    with TestClient(app) as client:
        assert client.get("/api/metadata-demo/report").status_code == 401
        assert client.get("/api/metadata-demo/report.csv").status_code == 401
        login = client.post(
            "/api/auth/login",
            json={
                "email": "admin@demo.gnn.local",
                "password": "DemoPassword!123",
                "privacy_policy_accepted": True,
            },
        )
        assert login.status_code == 200, login.text
        data = client.get("/api/metadata-demo/report").json()
        assert data["total"] == 5
        channel = data["channels"][0]["id"]
        assert (
            client.get("/api/metadata-demo/report", params={"channel_id": channel}).json()["total"]
            == 1
        )
        assert client.get("/api/metadata-demo/report?channel_id=other").status_code == 404
        assert client.get("/api/metadata-demo/report?offset=-1").status_code == 422
        assert client.get("/api/metadata-demo/report?report_date=bad").status_code == 422
        assert client.get("/api/metadata-demo/report?report_date=2020-01-01").json()["items"] == []
        export = client.get("/api/metadata-demo/report.csv")
        assert export.status_code == 200
        records = list(csv.DictReader(StringIO(export.text.lstrip("\ufeff"))))
        assert len(records) == 5
        assert all(not r["confirmed_class"] and not r["confirmed_program"] for r in records)
        assert all(r["youtube_url"].startswith("https://www.youtube.com/watch?v=") for r in records)
        assert client.get("/api/ai-beta/program-report").status_code == 404
        with app.state.database.session() as db, db.begin():
            other = create_organization(db, slug="other")
            create_user(db, other, email="other@example.test", role=Role.ADMINISTRATOR)
            for v in db.scalars(select(Video)):
                v.compliance_refresh_due_at = datetime.now(UTC) - timedelta(seconds=1)
        assert client.get("/api/metadata-demo/report").json()["dataset_total"] == 0
        response = client.post(
            "/api/auth/login",
            json={
                "email": "other@example.test",
                "password": "TestPassword!123",
                "privacy_policy_accepted": True,
            },
        )
        assert response.status_code == 200
        assert client.get("/api/metadata-demo/report").status_code == 404
        assert client.get("/api/metadata-demo/report.csv").status_code == 404


def test_non_api_source_cannot_create_dataset(tmp_path, intake):
    path = intake / "GNN.json"
    payload = json.loads(path.read_text())
    payload["collection"]["source"] = "ytdlp"
    path.write_text(json.dumps(payload))
    root = tmp_path / "real"
    with pytest.raises(ValueError, match="Official API"):
        real.prepare(root, intake)
    assert not root.exists()


def test_routes_not_mounted_in_normal_app(harness):
    assert harness.client.get("/api/metadata-demo/report").status_code == 404
    assert harness.client.get("/api/metadata-demo/report.csv").status_code == 404
