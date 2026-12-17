from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import ai_beta_web as beta
from app.enums import Role
from app.models import AuditLog, Channel, Organization, Transcript, Video

from .conftest import create_organization, create_user, login


def test_web_beta_isolated_and_authenticated(tmp_path, monkeypatch):
    root = tmp_path / "beta"
    beta.prepare(root)
    with pytest.raises(FileExistsError):
        beta.prepare(root)
    monkeypatch.setenv("NEI_AI_BETA_ROOT", str(root))
    monkeypatch.setattr(beta, "LocalBGE", lambda _: object())
    monkeypatch.setattr(
        beta, "Classifier", lambda *args: SimpleNamespace(manifest={"model_sha256": "test"})
    )
    from app.services.beta_ml_classification import programs

    monkeypatch.setattr(beta, "import_metadata", lambda db, org, _: programs(db, org))
    monkeypatch.setattr(beta, "MiniLMScorer", lambda _: object())
    monkeypatch.setattr(beta, "build_index", lambda *args: None)
    monkeypatch.setattr(beta, "Retriever", lambda *args: object())
    calls = []

    def fake_rerank(*args):
        calls.append(args[1])
        return {"reranked": [], "cache_hit": True, "retrieval_ms": 1, "reranking_ms": 2}

    monkeypatch.setattr(beta, "rerank", fake_rerank)
    application = beta.create_beta_app()
    with TestClient(application) as client:
        assert client.get("/api/ai-beta/program-report").status_code == 401
        assert client.get("/api/ai-beta/program-report/export.xlsx").status_code == 401
        assert client.get("/api/ai-beta/classifier-review").status_code == 401
        assert client.get("/api/ai-beta/classifier-review/export.csv").status_code == 401
        assert client.post("/api/ai-beta/search", json={"question": "test query"}).status_code in {
            401,
            403,
        }
        response = client.post(
            "/api/auth/login",
            json={
                "email": "admin@demo.gnn.local",
                "password": "DemoPassword!123",
                "privacy_policy_accepted": True,
            },
        )
        assert response.status_code == 200, response.text
        report = client.get("/api/ai-beta/program-report")
        assert report.status_code == 200
        assert report.json()["synthetic"] is True
        assert client.get("/api/ai-beta/classifier-review").status_code == 409
        assert client.get("/api/ai-beta/program-report?report_date=bad").status_code == 422
        headers = {"x-csrf-token": response.json()["csrf_token"]}
        payload = {
            "broadcast_time": "09:30",
            "columns": [
                {"channel_id": col["channel_id"], "program": f"  Morning   show {i} "}
                for i, col in enumerate(report.json()["slots"][0]["columns"])
            ],
        }
        endpoint = "/api/ai-beta/program-report/slots"
        assert client.post(endpoint, json=payload).status_code == 403
        assert (
            client.post(
                endpoint, headers=headers, json={**payload, "organization_id": "x"}
            ).status_code
            == 422
        )
        bad = {**payload, "columns": [{**col, "program": " "} for col in payload["columns"]]}
        assert client.post(endpoint, headers=headers, json=bad).status_code == 422
        assert (
            client.post(
                endpoint, headers=headers, json={**payload, "broadcast_time": "25:00"}
            ).status_code
            == 422
        )
        cross = {
            **payload,
            "columns": [{**col, "channel_id": "other"} for col in payload["columns"]],
        }
        assert client.post(endpoint, headers=headers, json=cross).status_code == 422
        assert len(client.get("/api/ai-beta/program-report").json()["slots"]) == 3
        saved = client.post(endpoint, headers=headers, json=payload)
        assert saved.status_code == 201, saved.text
        slot = client.get("/api/ai-beta/program-report").json()["slots"][-1]
        assert slot["label"] == "9:30AM"
        assert slot["columns"][0]["program"] == "Morning show 0"
        assert all(col["total_views"] is None and not col["clips"] for col in slot["columns"])
        assert client.post(endpoint, headers=headers, json=payload).status_code == 409
        assert (
            client.post(
                endpoint, headers=headers, json={**payload, "broadcast_time": "19:00"}
            ).status_code
            == 409
        )
        assert (
            client.post("/api/ai-beta/search", json={"question": "test query"}).status_code == 403
        )
        assert (
            client.post(
                "/api/ai-beta/search", headers=headers, json={"question": "   "}
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/ai-beta/search",
                headers=headers,
                json={"question": "test query", "organization_id": "other"},
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/ai-beta/search", headers=headers, json={"question": "test query"}
            ).status_code
            == 200
        )
        with application.state.database.session() as session, session.begin():
            assert (
                session.scalar(
                    select(func.count(AuditLog.id)).where(
                        AuditLog.action == "beta.report_slot.create"
                    )
                )
                == 1
            )
            beta_org = session.scalars(select(Organization)).one()
            for role in (Role.VIEWER, Role.ANALYST, Role.EDITOR, Role.EXECUTIVE):
                create_user(session, beta_org, email=f"{role.value}@example.test", role=role)
            assert session.scalar(select(func.count(Transcript.id))) == 100
            assert (
                session.scalar(select(func.count(Video.id)).where(Video.synthetic.is_(False))) == 0
            )
            assert (
                session.scalar(select(func.count(Channel.id)).where(Channel.synthetic.is_(False)))
                == 0
            )
            other = create_organization(session, slug="other")
            create_user(session, other, email="other@example.test", role=Role.ADMINISTRATOR)
        for role in (Role.VIEWER, Role.ANALYST, Role.EDITOR, Role.EXECUTIVE):
            csrf = login(client, f"{role.value}@example.test")
            assert client.get("/api/ai-beta/program-report").json()["can_manage_slots"] is False
            assert (
                client.post(endpoint, headers={"x-csrf-token": csrf}, json=payload).status_code
                == 403
            )
        csrf = login(client, "other@example.test")
        assert (
            client.post(endpoint, headers={"x-csrf-token": csrf}, json=payload).status_code == 404
        )
        assert client.get("/api/ai-beta/program-report").status_code == 404
        assert client.get("/api/ai-beta/program-report/export.xlsx").status_code == 404
        assert client.get("/api/ai-beta/classifier-review").status_code == 404
        assert client.get("/api/ai-beta/classifier-review/export.csv").status_code == 404
        response = client.post(
            "/api/ai-beta/search", headers={"x-csrf-token": csrf}, json={"question": "test query"}
        )
        assert response.status_code == 404
        assert calls == ["test query"]


def test_web_beta_not_exposed_in_normal_app(harness):
    assert harness.client.post("/api/ai-beta/program-report/slots", json={}).status_code == 404
    assert harness.client.get("/api/ai-beta/program-report").status_code == 404
    assert harness.client.get("/api/ai-beta/program-report/export.xlsx").status_code == 404
    assert (
        harness.client.post("/api/ai-beta/search", json={"question": "test query"}).status_code
        == 404
    )
