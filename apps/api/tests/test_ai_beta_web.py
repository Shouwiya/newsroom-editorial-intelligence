import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import ai_beta_web as beta
from app.enums import Role
from app.models import Channel, Transcript, Video

from .conftest import create_organization, create_user, login


def test_web_beta_isolated_and_authenticated(tmp_path, monkeypatch):
    root = tmp_path / "beta"
    beta.prepare(root)
    with pytest.raises(FileExistsError):
        beta.prepare(root)
    monkeypatch.setenv("NEI_AI_BETA_ROOT", str(root))
    monkeypatch.setattr(beta, "LocalBGE", lambda _: object())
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
        assert client.get("/api/ai-beta/program-report?report_date=bad").status_code == 422
        headers = {"x-csrf-token": response.json()["csrf_token"]}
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
        csrf = login(client, "other@example.test")
        assert client.get("/api/ai-beta/program-report").status_code == 404
        assert client.get("/api/ai-beta/program-report/export.xlsx").status_code == 404
        response = client.post(
            "/api/ai-beta/search", headers={"x-csrf-token": csrf}, json={"question": "test query"}
        )
        assert response.status_code == 404
        assert calls == ["test query"]


def test_web_beta_not_exposed_in_normal_app(harness):
    assert harness.client.get("/api/ai-beta/program-report").status_code == 404
    assert harness.client.get("/api/ai-beta/program-report/export.xlsx").status_code == 404
    assert (
        harness.client.post("/api/ai-beta/search", json={"question": "test query"}).status_code
        == 404
    )
